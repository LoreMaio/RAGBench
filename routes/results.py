"""Query results, aggregate metrics, and comparison data."""
from bson import ObjectId
from flask import Blueprint, jsonify
import database as db
from modules.comparator import build_comparison

results_bp = Blueprint("results", __name__, url_prefix="/api/results")


@results_bp.get("/<run_id>")
def get_results(run_id):
    try:
        oid = ObjectId(run_id)
    except Exception:
        return jsonify({"error": "id non valido"}), 400

    results = list(db.get_results_col().find({"run_id": oid}, {"_id": 0, "run_id": 0}))

    # Attach evaluation scores keyed by (test_case_id, target)
    evals_index = {
        (ev["test_case_id"], ev["target"]): {
            "answer_correctness":  ev.get("answer_correctness"),
            "context_relevance":   ev.get("context_relevance"),
            "faithfulness":        ev.get("faithfulness"),
            "answer_relevance":    ev.get("answer_relevance"),
            "security_compliance": ev.get("security_compliance"),
        }
        for ev in db.get_evaluations_col().find({"run_id": run_id})
    }
    for r in results:
        key = (r.get("test_case_id"), r.get("target"))
        if key in evals_index:
            r["evaluation"] = evals_index[key]

    return jsonify(results)


@results_bp.get("/<run_id>/metrics")
def get_metrics(run_id):
    try:
        oid = ObjectId(run_id)
    except Exception:
        return jsonify({"error": "id non valido"}), 400

    metrics_docs = list(db.get_metrics_col().find({"run_id": oid}, {"_id": 0, "run_id": 0}))
    out: dict = {}
    for m in metrics_docs:
        target = m.pop("target", "unknown")
        out[target] = m
        
    evals = list(db.get_evaluations_col().find({"run_id": run_id}))
    if evals:
        eval_by_target = {}
        for ev in evals:
            t = ev.get("target", "unknown")
            eval_by_target.setdefault(t, []).append(ev)
            
        for t, ev_list in eval_by_target.items():
            if not ev_list:
                continue
            if t not in out:
                out[t] = {}
            out[t]["evaluation"] = {
                "answer_correctness":  sum(e.get("answer_correctness", 0) for e in ev_list) / len(ev_list),
                "context_relevance":   sum(e.get("context_relevance", 0) for e in ev_list) / len(ev_list),
                "faithfulness":        sum(e.get("faithfulness", 0) for e in ev_list) / len(ev_list),
                "answer_relevance":    sum(e.get("answer_relevance", 0) for e in ev_list) / len(ev_list),
                "security_compliance": sum(e.get("security_compliance", 100) for e in ev_list) / len(ev_list),
            }

    return jsonify(out)


@results_bp.get("/<run_id>/comparison")
def get_comparison(run_id):
    try:
        oid = ObjectId(run_id)
    except Exception:
        return jsonify({"error": "id non valido"}), 400

    run = db.get_runs_col().find_one({"_id": oid})
    if not run:
        return jsonify({"error": "run non trovato"}), 404

    suite = db.get_suites_col().find_one({"_id": run["suite_id"]})
    if not suite:
        return jsonify({"error": "suite non trovata"}), 404

    all_results = list(db.get_results_col().find({"run_id": oid}, {"_id": 0, "run_id": 0}))

    by_target: dict[str, list] = {}
    for r in all_results:
        t = r.get("target", "unknown")
        by_target.setdefault(t, []).append(r)

    target_names = list(by_target.keys())
    rows = build_comparison(suite, by_target, target_names)
    return jsonify({"targets": target_names, "rows": rows})
