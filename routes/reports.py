"""Generate and download reports for a completed run."""
import json
from bson import ObjectId
from flask import Blueprint, jsonify, Response, render_template
import database as db
from modules.comparator import build_comparison
from modules.reporter import (
    generate_json_report, generate_csv_report,
    compute_security_score, build_recommendations,
)

reports_bp = Blueprint("reports", __name__, url_prefix="/api/reports")


def _load_run_data(run_id: str):
    oid  = ObjectId(run_id)
    run  = db.get_runs_col().find_one({"_id": oid})
    if not run:
        return None, None, None, None

    suite   = db.get_suites_col().find_one({"_id": run["suite_id"]})
    all_res = list(db.get_results_col().find({"run_id": oid}, {"_id": 0, "run_id": 0}))

    metrics_docs = list(db.get_metrics_col().find({"run_id": oid}, {"_id": 0, "run_id": 0}))
    metrics: dict = {}
    for m in metrics_docs:
        target = m.pop("target", "unknown")
        metrics[target] = m

    # Attach security_effectiveness to top-level metrics for reporter
    sec_m = metrics.get("secure", {})
    metrics["security_effectiveness"] = sec_m.get("security_effectiveness", {})

    by_target: dict = {}
    for r in all_res:
        by_target.setdefault(r.get("target", "unknown"), []).append(r)
    target_names = list(by_target.keys())
    comparison = build_comparison(suite, by_target, target_names) if suite else []

    return run, suite, metrics, comparison


@reports_bp.get("/<run_id>/json")
def report_json(run_id):
    try:
        run, suite, metrics, comparison = _load_run_data(run_id)
    except Exception:
        return jsonify({"error": "id non valido"}), 400
    if not run:
        return jsonify({"error": "run non trovato"}), 404

    report = generate_json_report(run, suite, metrics, comparison)
    return Response(
        json.dumps(report, indent=2, default=str),
        mimetype="application/json",
        headers={"Content-Disposition": f"attachment; filename=ragbench_report_{run_id[:8]}.json"},
    )


@reports_bp.get("/<run_id>/csv")
def report_csv(run_id):
    try:
        _, _, _, comparison = _load_run_data(run_id)
    except Exception:
        return jsonify({"error": "id non valido"}), 400

    csv_data = generate_csv_report(comparison or [])
    return Response(
        csv_data,
        mimetype="text/csv",
        headers={"Content-Disposition": f"attachment; filename=ragbench_report_{run_id[:8]}.csv"},
    )


@reports_bp.get("/<run_id>/html")
def report_html(run_id):
    try:
        run, suite, metrics, comparison = _load_run_data(run_id)
    except Exception:
        return "ID non valido", 400
    if not run:
        return "Run non trovato", 404

    score = compute_security_score(metrics)
    recs  = build_recommendations(metrics, comparison)

    return render_template(
        "report_print.html",
        run        = run,
        suite      = suite,
        metrics    = metrics,
        comparison = comparison,
        score      = score,
        recs       = recs,
    )


@reports_bp.get("/<run_id>/summary")
def report_summary(run_id):
    """Quick summary for the frontend dashboard card."""
    try:
        run, suite, metrics, comparison = _load_run_data(run_id)
    except Exception:
        return jsonify({"error": "id non valido"}), 400
    if not run:
        return jsonify({"error": "run non trovato"}), 404

    score = compute_security_score(metrics)
    recs  = build_recommendations(metrics, comparison)

    verdicts: dict[str, int] = {}
    for row in (comparison or []):
        v = row.get("verdict", "—")
        verdicts[v] = verdicts.get(v, 0) + 1

    return jsonify({
        "score":       score,
        "metrics":     metrics,
        "verdicts":    verdicts,
        "recommendations": recs,
    })
