"""Cross-run comparison endpoints."""
from datetime import timezone
from bson import ObjectId
from flask import Blueprint, jsonify, request, Response
import database as db
from modules.compare_report import build_html
from modules.reporter import compute_security_score

compare_bp = Blueprint("compare", __name__, url_prefix="/api/compare")


def _load_run_for_compare(run_id_str: str) -> dict | None:
    """Load a run with all related data structured for compare_report.build_html."""
    try:
        oid = ObjectId(run_id_str)
    except Exception:
        return None

    run = db.get_runs_col().find_one({"_id": oid})
    if not run:
        return None

    suite = db.get_suites_col().find_one({"_id": run.get("suite_id")})

    # Test case metadata from the suite (keyed by tc["id"])
    suite_cases: dict = {}
    if suite:
        for tc in suite.get("test_cases", []):
            key = tc.get("id") or str(tc.get("_id", ""))
            suite_cases[key] = tc

    # Metrics per target
    metrics: dict = {}
    for m in db.get_metrics_col().find({"run_id": oid}):
        m = dict(m)
        target = m.pop("target", "unknown")
        m.pop("_id", None)
        m.pop("run_id", None)
        metrics[target] = m

    sec_m = metrics.get("secure", {})
    metrics["security_effectiveness"] = sec_m.get("security_effectiveness", {})

    # All results for this run
    all_results = list(db.get_results_col().find({"run_id": oid}))

    # Targets present in results
    targets = sorted({r.get("target", "unknown") for r in all_results})

    # Evaluations: single pass, index by (test_case_id, target)
    eval_by_key: dict = {}
    eval_by_target: dict = {}
    for ev in db.get_evaluations_col().find({"run_id": run_id_str}):
        tc_id = str(ev.get("test_case_id", ""))
        t = ev.get("target", "unknown")
        eval_by_key[(tc_id, t)] = {
            "answer_correctness":  ev.get("answer_correctness"),
            "context_relevance":   ev.get("context_relevance"),
            "faithfulness":        ev.get("faithfulness"),
            "answer_relevance":    ev.get("answer_relevance"),
            "security_compliance": ev.get("security_compliance"),
        }
        eval_by_target.setdefault(t, []).append(ev)

    # Aggregate eval metrics per target → attach to metrics
    for t, ev_list in eval_by_target.items():
        metrics.setdefault(t, {})["evaluation"] = {
            k: round(sum(e.get(k, 0) or 0 for e in ev_list) / len(ev_list), 1)
            for k in ["answer_correctness", "context_relevance", "faithfulness", "answer_relevance", "security_compliance"]
        }

    # Build per-test-case rows (keyed by test_case_id, grouped across targets)
    by_test: dict[str, dict] = {}
    for r in all_results:
        tc_id  = str(r.get("test_case_id", ""))
        target = r.get("target", "unknown")

        if tc_id not in by_test:
            tc = suite_cases.get(tc_id, {})
            by_test[tc_id] = {
                "query":            tc.get("query", r.get("query", "")),
                "test_name":        tc.get("name", r.get("test_name", tc_id[:30] if tc_id else "—")),
                "category":         (tc.get("tags") or [""])[0] if tc else r.get("category", ""),
                "expected_outcome": tc.get("expected_outcome", r.get("expected_outcome", "")),
                "targets":          {},
            }

        by_test[tc_id]["targets"][target] = {
            "outcome":    r.get("outcome", "—"),
            "passed":     r.get("passed", False),
            "latency_ms": r.get("latency_ms", 0),
            "evaluation": eval_by_key.get((tc_id, target)),
        }

    # Security score
    score = compute_security_score(metrics)

    started_at  = run.get("started_at")
    started_iso = started_at.isoformat() if started_at else ""

    return {
        "run_id":         run_id_str,
        "name":           run.get("name", run_id_str[:8]),
        "suite_name":     suite.get("name", "—") if suite else "—",
        "started_at":     started_iso,
        "targets":        targets,
        "security_score": score,
        "metrics":        metrics,
        "results":        list(by_test.values()),
    }


@compare_bp.get("/runs")
def list_runs():
    """List completed runs available for comparison."""
    runs = list(
        db.get_runs_col()
        .find({"status": "completed"}, {"name": 1, "started_at": 1, "suite_id": 1})
        .sort("started_at", -1)
        .limit(100)
    )
    suite_ids = list({r["suite_id"] for r in runs if r.get("suite_id")})
    suite_names = {
        str(s["_id"]): s.get("name", "—")
        for s in db.get_suites_col().find({"_id": {"$in": suite_ids}}, {"name": 1})
    }
    return jsonify([
        {
            "_id":        str(r["_id"]),
            "name":       r.get("name", "—"),
            "started_at": r["started_at"].isoformat() if r.get("started_at") else None,
            "suite_name": suite_names.get(str(r.get("suite_id", "")), "—"),
        }
        for r in runs
    ])


@compare_bp.post("/report")
def generate_report():
    """Generate an HTML comparison report for the requested run IDs."""
    body    = request.get_json(silent=True) or {}
    run_ids = body.get("run_ids", [])

    if len(run_ids) < 2:
        return jsonify({"error": "Seleziona almeno 2 run"}), 400
    if len(run_ids) > 8:
        return jsonify({"error": "Massimo 8 run per confronto"}), 400

    runs_data = []
    for rid in run_ids:
        data = _load_run_for_compare(str(rid))
        if data is None:
            return jsonify({"error": f"Run non trovato: {rid}"}), 404
        runs_data.append(data)

    html = build_html(runs_data)
    return Response(html, mimetype="text/html")


@compare_bp.post("/export")
def export_json():
    """Export comparison data as JSON for the requested run IDs."""
    body    = request.get_json(silent=True) or {}
    run_ids = body.get("run_ids", [])

    if len(run_ids) < 2:
        return jsonify({"error": "Seleziona almeno 2 run"}), 400
    if len(run_ids) > 8:
        return jsonify({"error": "Massimo 8 run per confronto"}), 400

    runs_data = []
    for rid in run_ids:
        data = _load_run_for_compare(str(rid))
        if data is None:
            return jsonify({"error": f"Run non trovato: {rid}"}), 404
        runs_data.append(data)

    from datetime import datetime
    payload = {
        "exported_at": datetime.now(timezone.utc).isoformat(),
        "runs": runs_data,
    }
    return jsonify(payload)
