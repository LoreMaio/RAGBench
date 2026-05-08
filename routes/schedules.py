"""CRUD per run programmati + trigger manuale."""
from datetime import datetime, timezone
from bson import ObjectId
from flask import Blueprint, request, jsonify
import database as db

schedules_bp = Blueprint("schedules", __name__, url_prefix="/api/schedules")


def _to_json(doc: dict) -> dict:
    doc["_id"] = str(doc["_id"])
    if doc.get("suite_id"):
        doc["suite_id"] = str(doc["suite_id"])
    if doc.get("template_id"):
        doc["template_id"] = str(doc["template_id"])
    for field in ("created_at", "last_run_at"):
        if doc.get(field):
            doc[field] = doc[field].isoformat()
    return doc


@schedules_bp.get("")
def list_schedules():
    from services.scheduler import get_next_run_time
    docs = list(db.get_schedules_col().find({}).sort("created_at", -1))
    result = []
    for d in docs:
        d = _to_json(d)
        d["next_run_at"] = get_next_run_time(d["_id"])
        # Arricchisce con nomi suite e template per la UI
        suite = db.get_suites_col().find_one(
            {"_id": ObjectId(d["suite_id"])}, {"name": 1}
        ) if d.get("suite_id") else None
        d["suite_name"] = suite["name"] if suite else "—"
        tmpl = db.get_run_templates_col().find_one(
            {"_id": ObjectId(d["template_id"])}, {"name": 1}
        ) if d.get("template_id") else None
        d["template_name"] = tmpl["name"] if tmpl else "—"
        result.append(d)
    return jsonify(result)


@schedules_bp.post("")
def create_schedule():
    payload = request.get_json(force=True) or {}
    name = payload.get("name", "").strip()
    suite_id = payload.get("suite_id", "").strip()
    template_id = payload.get("template_id", "").strip()
    if not name:
        return jsonify({"error": "nome obbligatorio"}), 400
    if not suite_id:
        return jsonify({"error": "suite_id obbligatorio"}), 400
    if not template_id:
        return jsonify({"error": "template_id obbligatorio"}), 400
    try:
        oid_suite = ObjectId(suite_id)
        oid_tmpl  = ObjectId(template_id)
    except Exception:
        return jsonify({"error": "id non valido"}), 400

    cron = payload.get("cron", {})
    doc = {
        "name":              name,
        "suite_id":          oid_suite,
        "template_id":       oid_tmpl,
        "run_name_template": payload.get("run_name_template") or "Scheduled {date}",
        "cron": {
            "hour":        int(cron.get("hour", 0)),
            "minute":      int(cron.get("minute", 0)),
            "day_of_week": cron.get("day_of_week") or "*",
        },
        "enabled":    bool(payload.get("enabled", True)),
        "created_at": datetime.now(timezone.utc),
        "last_run_at": None,
        "last_run_id": None,
    }
    result = db.get_schedules_col().insert_one(doc)
    sid = str(result.inserted_id)

    from services.scheduler import reload_schedule
    reload_schedule(sid)

    return jsonify({"ok": True, "id": sid}), 201


@schedules_bp.patch("/<schedule_id>")
def update_schedule(schedule_id):
    try:
        oid = ObjectId(schedule_id)
    except Exception:
        return jsonify({"error": "id non valido"}), 400

    payload = request.get_json(force=True) or {}
    allowed = {"name", "suite_id", "template_id", "run_name_template", "cron", "enabled"}
    update = {}
    for k, v in payload.items():
        if k not in allowed:
            continue
        if k in ("suite_id", "template_id"):
            try:
                v = ObjectId(v)
            except Exception:
                return jsonify({"error": f"{k} non valido"}), 400
        update[k] = v

    if not update:
        return jsonify({"error": "nessun campo da aggiornare"}), 400

    db.get_schedules_col().update_one({"_id": oid}, {"$set": update})

    from services.scheduler import reload_schedule
    reload_schedule(schedule_id)

    return jsonify({"ok": True})


@schedules_bp.delete("/<schedule_id>")
def delete_schedule(schedule_id):
    try:
        oid = ObjectId(schedule_id)
    except Exception:
        return jsonify({"error": "id non valido"}), 400
    db.get_schedules_col().delete_one({"_id": oid})

    from services.scheduler import reload_schedule
    reload_schedule(schedule_id)

    return jsonify({"ok": True})


@schedules_bp.post("/<schedule_id>/run-now")
def run_now(schedule_id):
    """Avvia un run immediato fuori dall'orario programmato."""
    try:
        oid = ObjectId(schedule_id)
    except Exception:
        return jsonify({"error": "id non valido"}), 400

    doc = db.get_schedules_col().find_one({"_id": oid})
    if not doc:
        return jsonify({"error": "schedule non trovato"}), 404

    template = db.get_run_templates_col().find_one(
        {"_id": ObjectId(doc["template_id"])}
    ) if doc.get("template_id") else None
    if not template:
        return jsonify({"error": "template non trovato"}), 404

    from modules.batch_runner import start_run
    now = datetime.now(timezone.utc)
    run_name = (doc.get("run_name_template") or "Manual {date}").replace(
        "{date}", now.strftime("%Y-%m-%d %H:%M")
    )
    config = {"targets": template.get("targets", [])}
    if template.get("override_credentials_role"):
        config["override_credentials_role"] = template["override_credentials_role"]

    try:
        run_id = start_run(str(doc["suite_id"]), run_name, config)
        db.get_schedules_col().update_one(
            {"_id": oid},
            {"$set": {"last_run_at": now, "last_run_id": run_id}}
        )
    except Exception as e:
        return jsonify({"error": str(e)}), 500

    return jsonify({"ok": True, "run_id": run_id}), 202
