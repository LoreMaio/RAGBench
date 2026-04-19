"""Start/stop/list test runs; SSE progress stream."""
import json
import time
from bson import ObjectId
from flask import Blueprint, request, jsonify, Response
import database as db
from modules.batch_runner import start_run, get_progress_events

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
