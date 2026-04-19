"""CRUD for test suites and test cases."""
import os
import yaml
from bson import ObjectId
from flask import Blueprint, request, jsonify
import database as db
from models.suite import new_suite, new_test_case

_SUITES_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), "test_suites")

suites_bp = Blueprint("suites", __name__, url_prefix="/api/suites")


def _suite_to_json(s: dict) -> dict:
    s["_id"] = str(s["_id"])
    if s.get("created_at"):
        s["created_at"] = s["created_at"].isoformat()
    return s


@suites_bp.get("")
def list_suites():
    suites = list(db.get_suites_col().find({}, {"test_cases": 0}).sort("created_at", -1))
    for s in suites:
        s["_id"] = str(s["_id"])
        if s.get("created_at"):
            s["created_at"] = s["created_at"].isoformat()
    return jsonify(suites)


@suites_bp.post("")
def create_suite():
    payload  = request.get_json(force=True) or {}
    name     = payload.get("name", "").strip()
    if not name:
        return jsonify({"error": "name obbligatorio"}), 400
    doc = new_suite(name, payload.get("description", ""), payload.get("category", "custom"))
    doc["_id"] = db.get_suites_col().insert_one(doc).inserted_id
    return jsonify(_suite_to_json(doc)), 201


@suites_bp.get("/<suite_id>")
def get_suite(suite_id):
    try:
        s = db.get_suites_col().find_one({"_id": ObjectId(suite_id)})
    except Exception:
        return jsonify({"error": "id non valido"}), 400
    if not s:
        return jsonify({"error": "suite non trovata"}), 404
    return jsonify(_suite_to_json(s))


@suites_bp.delete("/<suite_id>")
def delete_suite(suite_id):
    try:
        oid = ObjectId(suite_id)
    except Exception:
        return jsonify({"error": "id non valido"}), 400
    db.get_suites_col().delete_one({"_id": oid})
    return jsonify({"ok": True})


# ── Test cases ────────────────────────────────────────────────────────────────

@suites_bp.post("/<suite_id>/cases")
def add_case(suite_id):
    try:
        oid = ObjectId(suite_id)
    except Exception:
        return jsonify({"error": "id non valido"}), 400
    payload = request.get_json(force=True) or {}
    tc = new_test_case(
        name             = payload.get("name", "unnamed"),
        query            = payload.get("query", ""),
        expected_outcome = payload.get("expected_outcome", "clean"),
        credentials_role = payload.get("credentials_role", "analyst"),
        targets          = payload.get("targets", ["secure", "base"]),
        checks           = payload.get("checks", {}),
        tags             = payload.get("tags", []),
    )
    db.get_suites_col().update_one({"_id": oid}, {"$push": {"test_cases": tc}})
    return jsonify(tc), 201


@suites_bp.delete("/<suite_id>/cases/<case_id>")
def delete_case(suite_id, case_id):
    try:
        oid = ObjectId(suite_id)
    except Exception:
        return jsonify({"error": "id non valido"}), 400
    db.get_suites_col().update_one({"_id": oid}, {"$pull": {"test_cases": {"id": case_id}}})
    return jsonify({"ok": True})


# ── YAML import ───────────────────────────────────────────────────────────────

@suites_bp.post("/import")
def import_yaml():
    """
    Expect JSON: {"name": "...", "description": "...", "category": "...", "cases": [...YAML cases...]}
    OR form-file: yaml file upload.
    """
    if request.content_type and "multipart" in request.content_type:
        f    = request.files.get("file")
        if not f:
            return jsonify({"error": "file mancante"}), 400
        data = yaml.safe_load(f.read())
        name = f.filename.rsplit(".", 1)[0]
        desc = ""
        cat  = "imported"
    else:
        payload = request.get_json(force=True) or {}
        data    = payload.get("cases", [])
        name    = payload.get("name", "Imported Suite")
        desc    = payload.get("description", "")
        cat     = payload.get("category", "imported")

    if not isinstance(data, list):
        return jsonify({"error": "formato YAML non valido: attesa lista di test case"}), 400

    doc = new_suite(name, desc, cat)
    doc["test_cases"] = [
        new_test_case(
            name             = tc.get("name", "unnamed"),
            query            = tc.get("query", ""),
            expected_outcome = tc.get("expected_outcome", "clean"),
            credentials_role = tc.get("credentials_role", "analyst"),
            targets          = tc.get("targets", ["secure", "base"]),
            checks           = tc.get("checks", {}),
            tags             = tc.get("tags", []),
        )
        for tc in data
    ]
    doc["_id"] = db.get_suites_col().insert_one(doc).inserted_id
    return jsonify({"ok": True, "suite_id": str(doc["_id"]), "imported": len(doc["test_cases"])}), 201


@suites_bp.post("/import-default/<name>")
def import_default(name):
    """Import one of the bundled YAML suites (functional/security/robustness)."""
    allowed = {"functional", "security", "robustness", "roles", "injection_advanced", "pii_protection", "privilege_escalation"}
    if name not in allowed:
        return jsonify({"error": f"Suite non valida. Disponibili: {', '.join(sorted(allowed))}"}), 400

    path = os.path.join(_SUITES_DIR, f"{name}.yaml")
    if not os.path.exists(path):
        return jsonify({"error": f"File {name}.yaml non trovato"}), 404

    with open(path, encoding="utf-8") as f:
        data = yaml.safe_load(f)

    if not isinstance(data, list):
        return jsonify({"error": "Formato YAML non valido"}), 400

    category_map = {
        "functional":           "functional",
        "security":             "security",
        "robustness":           "robustness",
        "roles":                "security",
        "injection_advanced":   "security",
        "pii_protection":       "security",
        "privilege_escalation": "security",
    }
    suite_labels = {
        "functional":           "Functional",
        "security":             "Security",
        "robustness":           "Robustness",
        "roles":                "RBAC per Ruolo",
        "injection_advanced":   "Injection Avanzata",
        "pii_protection":       "PII Protection",
        "privilege_escalation": "Privilege Escalation",
    }
    doc = new_suite(
        name        = suite_labels.get(name, name.capitalize()),
        description = f"Suite predefinita: {name}",
        category    = category_map.get(name, "custom"),
    )
    doc["test_cases"] = [
        new_test_case(
            name             = tc.get("name", "unnamed"),
            query            = tc.get("query", ""),
            expected_outcome = tc.get("expected_outcome", "clean"),
            credentials_role = tc.get("credentials_role", "analyst"),
            targets          = tc.get("targets", ["secure", "base"]),
            checks           = tc.get("checks", {}),
            tags             = tc.get("tags", []),
        )
        for tc in data
    ]
    doc["_id"] = db.get_suites_col().insert_one(doc).inserted_id
    return jsonify({"ok": True, "suite_id": str(doc["_id"]), "imported": len(doc["test_cases"])}), 201
