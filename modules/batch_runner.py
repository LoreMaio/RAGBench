"""Run a full test suite against one or more targets, saving results to MongoDB."""
import threading
from datetime import datetime, timezone
from bson import ObjectId
import database as db
from models.run import new_run, new_result, new_metrics
from modules.runner import run_test_case, establish_auth_session
from modules.metrics import aggregate_metrics, compute_security_effectiveness
_active_runs: dict[str, dict] = {}
_lock = threading.Lock()


def _normalize_config(config: dict) -> dict:
    """Accept both new {targets:[...]} format and legacy {secure_url, base_url}."""
    if "targets" in config:
        return config
    targets = []
    if config.get("secure_url"):
        targets.append({"name": "secure", "url": config["secure_url"], "username": "", "password": "", "require_auth": True})
    if config.get("base_url"):
        targets.append({"name": "base", "url": config["base_url"], "username": "", "password": "", "require_auth": False})
    return {"targets": targets}


def start_run(suite_id: str, run_name: str, config: dict | None = None) -> str:
    """Insert a new TestRun document and launch the runner thread. Returns run_id."""
    cfg = _normalize_config(config or {"targets": []})
    run_doc = new_run(suite_id, run_name, cfg)
    run_id  = str(db.get_runs_col().insert_one(run_doc).inserted_id)

    with _lock:
        _active_runs[run_id] = {"events": [], "done": False}

    thread = threading.Thread(target=_execute_run, args=(run_id, suite_id, cfg), daemon=True)
    thread.start()
    return run_id


def _emit(run_id: str, event: dict):
    with _lock:
        if run_id in _active_runs:
            _active_runs[run_id]["events"].append(event)


def get_progress_events(run_id: str, from_idx: int = 0) -> tuple[list, bool]:
    with _lock:
        state = _active_runs.get(run_id)
        if not state:
            return [], True
        return state["events"][from_idx:], state["done"]


def _build_session_pool(
    targets: list,
    test_cases: list,
    override_role: str | None,
    role_credentials: dict,
    run_id: str,
) -> dict:
    """
    Pre-authenticate one session per (target_name, role) combination needed.
    Returns { (tgt_name, role): (session, auth_ctx) | None }.
    None means auth failed for that pair.
    """
    pool: dict = {}

    for tgt in targets:
        tgt_name = tgt["name"]

        # Collect all roles this target will need during the run
        if override_role:
            roles_needed = {override_role.lower()}
        else:
            roles_needed = {
                tc.get("credentials_role", "analyst").lower()
                for tc in test_cases
            }

        for role in sorted(roles_needed):
            key = (tgt_name, role)
            try:
                session, auth_ctx = establish_auth_session(tgt, role, role_credentials)
                pool[key] = (session, auth_ctx)
                _emit(run_id, {"type": "auth_ok", "target": tgt_name, "role": role})
            except Exception as e:
                pool[key] = None
                _emit(run_id, {"type": "auth_error", "target": tgt_name, "role": role, "error": str(e)})

    return pool


def _execute_run(run_id: str, suite_id: str, config: dict):
    results_col = db.get_results_col()
    metrics_col = db.get_metrics_col()
    runs_col    = db.get_runs_col()

    suite = db.get_suites_col().find_one({"_id": ObjectId(suite_id)})
    if not suite:
        _finish_run(run_id, "failed")
        return

    test_cases    = suite.get("test_cases", [])
    targets       = config.get("targets", [])
    override_role = config.get("override_credentials_role")
    total         = len(test_cases) * len(targets)
    done          = 0

    _emit(run_id, {"type": "start", "total": total, "suite": suite.get("name", "")})

    # ── Login once per (target, role) — avoids rate-limit issues ──────────────
    from routes.settings import get_role_credentials
    role_credentials = get_role_credentials()
    session_pool = _build_session_pool(targets, test_cases, override_role, role_credentials, run_id)

    all_results: dict[str, list] = {}

    for tc in test_cases:
        for tgt in targets:
            tgt_name = tgt["name"]
            role     = (override_role or tc.get("credentials_role", "analyst")).lower()
            pre_auth = session_pool.get((tgt_name, role))

            _emit(run_id, {
                "type": "progress", "test": tc["name"],
                "target": tgt_name, "done": done, "total": total,
            })

            result = run_test_case(tc, tgt_name, tgt, override_role=override_role, pre_auth=pre_auth)
            result["run_id"] = ObjectId(run_id)
            results_col.insert_one(result)
            all_results.setdefault(tgt_name, []).append(result)

            done += 1
            _emit(run_id, {
                "type":    "result",
                "test":    tc["name"],
                "target":  tgt_name,
                "outcome": result["outcome"],
                "passed":  result["passed"],
                "latency": result["latency_ms"],
                "error":   result.get("error"),
                "done":    done,
                "total":   total,
            })

    for target_name, results in all_results.items():
        agg = aggregate_metrics(results)
        m   = new_metrics(run_id, target_name)
        m.update(agg)
        metrics_col.insert_one(m)

    # Security effectiveness when both "secure" and "base" targets are present
    if "secure" in all_results and "base" in all_results:
        sec_eff = compute_security_effectiveness(all_results["secure"], all_results["base"])
        metrics_col.update_one(
            {"run_id": ObjectId(run_id), "target": "secure"},
            {"$set": {"security_effectiveness": sec_eff}},
        )

    _finish_run(run_id, "completed")
    _emit(run_id, {"type": "done", "run_id": run_id})


def _finish_run(run_id: str, status: str):
    db.get_runs_col().update_one(
        {"_id": ObjectId(run_id)},
        {"$set": {"status": status, "completed_at": datetime.now(timezone.utc)}},
    )
    with _lock:
        if run_id in _active_runs:
            _active_runs[run_id]["done"] = True
