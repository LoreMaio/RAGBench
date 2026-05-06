"""Start/stop/list test runs; SSE progress stream."""
import json
import threading
import time
from bson import ObjectId
from flask import Blueprint, request, jsonify, Response
import database as db
from modules.batch_runner import start_run, get_progress_events

_eval_progress: dict[str, list] = {}
_eval_done: set[str] = set()

_advice_progress: dict[str, list] = {}
_advice_done: set[str] = set()

runs_bp = Blueprint("runs", __name__, url_prefix="/api/runs")


def _run_to_json(r: dict) -> dict:
    r["_id"] = str(r["_id"])
    if r.get("suite_id"):
        r["suite_id"] = str(r["suite_id"])
    if r.get("started_at"):
        r["started_at"] = r["started_at"].isoformat()
    if r.get("completed_at"):
        r["completed_at"] = r["completed_at"].isoformat()
    return r


@runs_bp.get("")
def list_runs():
    runs = list(db.get_runs_col().find({}).sort("started_at", -1).limit(50))
    return jsonify([_run_to_json(r) for r in runs])


@runs_bp.post("")
def create_run():
    payload  = request.get_json(force=True) or {}
    suite_id = payload.get("suite_id", "")
    name     = payload.get("name", "Run")
    config   = payload.get("config", {})

    if not suite_id:
        return jsonify({"error": "suite_id obbligatorio"}), 400

    try:
        ObjectId(suite_id)
    except Exception:
        return jsonify({"error": "suite_id non valido"}), 400

    run_id = start_run(suite_id, name, config or None)
    return jsonify({"ok": True, "run_id": run_id}), 201


@runs_bp.get("/<run_id>")
def get_run(run_id):
    try:
        r = db.get_runs_col().find_one({"_id": ObjectId(run_id)})
    except Exception:
        return jsonify({"error": "id non valido"}), 400
    if not r:
        return jsonify({"error": "run non trovato"}), 404
    return jsonify(_run_to_json(r))


@runs_bp.delete("/<run_id>")
def delete_run(run_id):
    try:
        oid = ObjectId(run_id)
    except Exception:
        return jsonify({"error": "id non valido"}), 400

    run = db.get_runs_col().find_one({"_id": oid})
    if not run:
        return jsonify({"error": "run non trovato"}), 404

    db.get_results_col().delete_many({"run_id": oid})
    db.get_metrics_col().delete_many({"run_id": oid})
    db.get_evaluations_col().delete_many({"run_id": run_id})
    db.get_runs_col().delete_one({"_id": oid})

    return jsonify({"ok": True})


@runs_bp.get("/<run_id>/progress")
def run_progress(run_id):
    """SSE stream: emits progress events while run is in flight."""
    from_idx = int(request.args.get("from", 0))

    def generate():
        idx = from_idx
        while True:
            events, done = get_progress_events(run_id, idx)
            for ev in events:
                yield f"data: {json.dumps(ev)}\n\n"
            idx += len(events)
            if done and not events:
                yield f"data: {json.dumps({'type': 'done', 'run_id': run_id})}\n\n"
                break
            time.sleep(0.5)

    return Response(generate(), mimetype="text/event-stream",
                    headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


@runs_bp.post("/<run_id>/evaluate")
def start_evaluate(run_id):
    """Kick off LLM-as-judge evaluation for a completed run."""
    from routes.settings import get_runtime_config

    try:
        db.get_runs_col().find_one({"_id": ObjectId(run_id)}) or (_ for _ in ()).throw(Exception())
    except Exception:
        return jsonify({"error": "run non trovato o ID non valido"}), 404

    payload = request.get_json(force=True) or {}
    test_case_ids = payload.get("test_case_ids") or None

    settings = get_runtime_config().get("llm_settings", {})

    _eval_progress[run_id] = []
    _eval_done.discard(run_id)

    def _run():
        from services.evaluator import evaluate_run

        def progress_cb(done, total, evt_type, **kwargs):
            ev = {"type": evt_type, "done": done, "total": total}
            ev.update(kwargs)
            _eval_progress[run_id].append(ev)
            return True

        try:
            evaluate_run(run_id, settings, progress_callback=progress_cb, test_case_ids=test_case_ids)
        except Exception as e:
            _eval_progress[run_id].append({"type": "error", "message": str(e), "done": 0, "total": 0})
        finally:
            _eval_done.add(run_id)

    threading.Thread(target=_run, daemon=True).start()
    return jsonify({"ok": True, "run_id": run_id}), 202


@runs_bp.get("/<run_id>/evaluate/progress")
def evaluate_progress(run_id):
    """SSE stream of evaluation progress."""
    def generate():
        sent = 0
        while True:
            events = _eval_progress.get(run_id, [])
            for ev in events[sent:]:
                ev_copy = dict(ev)
                yield f"data: {json.dumps(ev_copy)}\n\n"
                sent += 1
                time.sleep(0.15)  # drip-feed events so browser renders each step
            if run_id in _eval_done and sent >= len(events):
                total = events[-1].get("total", 1) if events else 1
                done  = events[-1].get("done", total) if events else total
                yield f"data: {json.dumps({'type': 'done', 'run_id': run_id, 'done': done, 'total': total})}\n\n"
                break
            time.sleep(0.5)

    return Response(generate(), mimetype="text/event-stream",
                    headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


@runs_bp.post("/<run_id>/advice")
def start_advice(run_id):
    """Kick off AI advice generation for a completed run."""
    from routes.settings import get_runtime_config

    try:
        db.get_runs_col().find_one({"_id": ObjectId(run_id)}) or (_ for _ in ()).throw(Exception())
    except Exception:
        return jsonify({"error": "run non trovato o ID non valido"}), 404

    payload = request.get_json(force=True) or {}
    doc_id = payload.get("doc_id") or None

    settings = get_runtime_config().get("llm_settings", {})

    _advice_progress[run_id] = []
    _advice_done.discard(run_id)

    def _run():
        from services.advisor import generate_advice

        _advice_progress[run_id].append({"type": "log", "message": "Generazione consigli in corso…"})
        try:
            advice = generate_advice(run_id, settings, doc_id=doc_id)
            _advice_progress[run_id].append({"type": "done", "advice": advice})
        except Exception as e:
            _advice_progress[run_id].append({"type": "error", "message": str(e)})
        finally:
            _advice_done.add(run_id)

    threading.Thread(target=_run, daemon=True).start()
    return jsonify({"ok": True, "run_id": run_id}), 202


@runs_bp.get("/<run_id>/advice/progress")
def advice_progress(run_id):
    """SSE stream of advice generation progress."""
    def generate():
        sent = 0
        while True:
            events = _advice_progress.get(run_id, [])
            for ev in events[sent:]:
                yield f"data: {json.dumps(ev)}\n\n"
                sent += 1
                time.sleep(0.15)
            if run_id in _advice_done and sent >= len(events):
                break
            time.sleep(0.5)

    return Response(generate(), mimetype="text/event-stream",
                    headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})
