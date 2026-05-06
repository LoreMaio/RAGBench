"""CRUD for run configuration templates."""
from datetime import datetime, timezone
from bson import ObjectId
from flask import Blueprint, request, jsonify
import database as db

run_templates_bp = Blueprint("run_templates", __name__, url_prefix="/api/run-templates")


@run_templates_bp.get("/")
def list_templates():
    templates = list(db.get_run_templates_col().find(
        {}, {"_id": 1, "name": 1, "targets": 1, "override_credentials_role": 1, "suite_id": 1, "created_at": 1}
    ).sort("created_at", -1))
    for t in templates:
        t["_id"] = str(t["_id"])
        t["target_count"] = len(t.get("targets", []))
    return jsonify(templates)


@run_templates_bp.post("/")
def save_template():
    payload = request.get_json(force=True) or {}
    name = payload.get("name", "").strip()
    if not name:
        return jsonify({"error": "nome obbligatorio"}), 400
    doc = {
        "name": name,
        "targets": payload.get("targets", []),
        "override_credentials_role": payload.get("override_credentials_role") or None,
        "suite_id": payload.get("suite_id") or None,
        "created_at": datetime.now(timezone.utc),
    }
    result = db.get_run_templates_col().insert_one(doc)
    return jsonify({"ok": True, "id": str(result.inserted_id)}), 201


@run_templates_bp.delete("/<template_id>")
def delete_template(template_id):
    try:
        oid = ObjectId(template_id)
    except Exception:
        return jsonify({"error": "id non valido"}), 400
    db.get_run_templates_col().delete_one({"_id": oid})
    return jsonify({"ok": True})
