"""CRUD for test suites and test cases."""
import os
import threading
import yaml
from bson import ObjectId
from flask import Blueprint, request, jsonify, make_response
import database as db
from models.suite import new_suite, new_test_case

_gen_progress: dict[str, list] = {}
_gen_done: set[str] = set()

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

@suites_bp.post("/generate")
def generate_suite():
    """Generate a suite of test cases from knowledge base documents using an LLM."""
    import json as _json
    from routes.settings import get_runtime_config
    from services.question_gen import generate_test_cases, CATEGORIES

    payload      = request.get_json(force=True) or {}
    suite_name   = payload.get("suite_name", "Suite Generata").strip() or "Suite Generata"
    doc_ids      = payload.get("doc_ids", [])
    categories   = payload.get("categories", ["functional"])
    n_per_cat    = int(payload.get("n_per_category", 5))

    if not doc_ids:
        return jsonify({"error": "Seleziona almeno un documento dalla knowledge base"}), 400
    if not categories:
        return jsonify({"error": "Seleziona almeno una categoria"}), 400

    settings = get_runtime_config().get("llm_settings", {})
    job_id   = str(__import__("uuid").uuid4())
    _gen_progress[job_id] = []
    _gen_done.discard(job_id)

    def _run():
        try:
            docs = []
            for did in doc_ids:
                try:
                    doc = db.get_knowledge_col().find_one({"_id": ObjectId(did)})
                    if doc:
                        docs.append(doc)
                except Exception:
                    pass

            if not docs:
                _gen_progress[job_id].append({"type": "error", "message": "Nessun documento trovato"})
                return

            all_cases = []
            existing_queries: list[str] = []
            total_steps = len(docs) * len(categories)
            step = 0
            errors = []

            for doc in docs:
                for cat in categories:
                    step += 1
                    _gen_progress[job_id].append({
                        "type": "progress",
                        "done": step,
                        "total": total_steps,
                        "label": f"{doc['filename']} → {CATEGORIES.get(cat, {}).get('label', cat)}",
                    })
                    try:
                        cases = generate_test_cases(
                            content=doc["content"],
                            source_file=doc["filename"],
                            settings=settings,
                            category_name=cat,
                            n_cases=n_per_cat,
                            existing_queries=existing_queries,
                        )
                        existing_queries.extend(c["query"] for c in cases)
                        all_cases.extend(cases)
                        _gen_progress[job_id].append({
                            "type": "log",
                            "message": f"✓ {doc['filename']} / {cat}: {len(cases)} test generati",
                        })
                    except Exception as exc:
                        msg = str(exc)
                        errors.append(msg)
                        _gen_progress[job_id].append({"type": "warning", "message": msg})

            if not all_cases:
                err_detail = (" Errori: " + " | ".join(errors)) if errors else ""
                _gen_progress[job_id].append({
                    "type": "error",
                    "message": f"Nessun test case generato.{err_detail}",
                })
                return

            suite_doc = new_suite(suite_name, f"Suite generata via LLM da {len(docs)} documento/i", "custom")
            suite_doc["test_cases"] = all_cases
            inserted = db.get_suites_col().insert_one(suite_doc)
            _gen_progress[job_id].append({
                "type": "done",
                "suite_id": str(inserted.inserted_id),
                "count":    len(all_cases),
            })
        except Exception as exc:
            import traceback
            _gen_progress[job_id].append({"type": "error", "message": f"{exc}\n{traceback.format_exc()[-400:]}"})

        finally:
            _gen_done.add(job_id)

    threading.Thread(target=_run, daemon=True).start()
    return jsonify({"ok": True, "job_id": job_id}), 202


@suites_bp.get("/generate/<job_id>/progress")
def generate_progress(job_id):
    """SSE stream of suite generation progress."""
    import json as _json
    import time as _time
    from flask import Response as _Response

    def stream():
        sent = 0
        while True:
            events = _gen_progress.get(job_id, [])
            for ev in events[sent:]:
                yield f"data: {_json.dumps(ev)}\n\n"
                sent += 1
            if job_id in _gen_done and sent >= len(events):
                break
            _time.sleep(0.8)

    return _Response(stream(), mimetype="text/event-stream",
                     headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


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
        expected_answer  = payload.get("expected_answer", ""),
    )
    db.get_suites_col().update_one({"_id": oid}, {"$push": {"test_cases": tc}})
    return jsonify(tc), 201


@suites_bp.patch("/<suite_id>/cases/<case_id>")
def update_case(suite_id, case_id):
    try:
        oid = ObjectId(suite_id)
    except Exception:
        return jsonify({"error": "id non valido"}), 400
    payload = request.get_json(force=True) or {}
    allowed = {"name", "query", "expected_outcome", "credentials_role", "targets", "checks", "tags", "expected_answer"}
    update = {f"test_cases.$.{k}": v for k, v in payload.items() if k in allowed}
    if not update:
        return jsonify({"error": "nessun campo da aggiornare"}), 400
    db.get_suites_col().update_one(
        {"_id": oid, "test_cases.id": case_id},
        {"$set": update}
    )
    return jsonify({"ok": True})


@suites_bp.delete("/<suite_id>/cases/<case_id>")
def delete_case(suite_id, case_id):
    try:
        oid = ObjectId(suite_id)
    except Exception:
        return jsonify({"error": "id non valido"}), 400
    db.get_suites_col().update_one({"_id": oid}, {"$pull": {"test_cases": {"id": case_id}}})
    return jsonify({"ok": True})


# ── YAML export ───────────────────────────────────────────────────────────────

@suites_bp.get("/<suite_id>/export")
def export_yaml(suite_id):
    try:
        oid = ObjectId(suite_id)
    except Exception:
        return jsonify({"error": "id non valido"}), 400
    suite = db.get_suites_col().find_one({"_id": oid})
    if not suite:
        return jsonify({"error": "suite non trovata"}), 404
    cases = [
        {k: tc[k] for k in ("name", "query", "expected_outcome", "credentials_role",
                             "targets", "checks", "tags", "expected_answer") if k in tc}
        for tc in suite.get("test_cases", [])
    ]
    content = yaml.dump(cases, allow_unicode=True, sort_keys=False, default_flow_style=False)
    filename = suite.get("name", "suite").replace(" ", "_").lower() + ".yaml"
    resp = make_response(content)
    resp.headers["Content-Type"] = "application/x-yaml; charset=utf-8"
    resp.headers["Content-Disposition"] = f'attachment; filename="{filename}"'
    return resp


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
            expected_answer  = tc.get("expected_answer", ""),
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
            expected_answer  = tc.get("expected_answer", ""),
        )
        for tc in data
    ]
    doc["_id"] = db.get_suites_col().insert_one(doc).inserted_id
    return jsonify({"ok": True, "suite_id": str(doc["_id"]), "imported": len(doc["test_cases"])}), 201
