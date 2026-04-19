"""Run a full test suite against one or more targets, saving results to MongoDB."""
import threading
from datetime import datetime, timezone
from bson import ObjectId
import database as db
from models.run import new_run, new_result, new_metrics
from modules.runner import run_test_case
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


def _execute_run(run_id: str, suite_id: str, config: dict):
    results_col = db.get_results_col()
    metrics_col = db.get_metrics_col()
    runs_col    = db.get_runs_col()

    suite = db.get_suites_col().find_one({"_id": ObjectId(suite_id)})
    if not suite:
        _finish_run(run_id, "failed")
        return

    test_cases = suite.get("test_cases", [])
    targets    = config.get("targets", [])
    total      = len(test_cases) * len(targets)
    done       = 0

    _emit(run_id, {"type": "start", "total": total, "suite": suite.get("name", "")})

    all_results: dict[str, list] = {}

    for tc in test_cases:
        for tgt in targets:
            tgt_name = tgt["name"]
            tgt_url  = tgt["url"]
            tgt_creds = (
                {"username": tgt["username"], "password": tgt["password"]}
                if tgt.get("username") else None
            )
            require_auth = tgt.get("require_auth", True)

            _emit(run_id, {
                "type": "progress", "test": tc["name"],
                "target": tgt_name, "done": done, "total": total,
            })

            result = run_test_case(tc, tgt_name, tgt_url, tgt_creds, require_auth=require_auth)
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
