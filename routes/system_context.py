"""System context document management — dedicated collection for RAG system descriptions."""
from datetime import datetime, timezone

from bson import ObjectId
from flask import Blueprint, request, jsonify

import database as db
from services.doc_parser import parse_document, SUPPORTED_EXTENSIONS

system_context_bp = Blueprint("system_context", __name__, url_prefix="/api/system-context")

MAX_FILE_SIZE = 5 * 1024 * 1024  # 5 MB


@system_context_bp.get("")
def list_documents():
    docs = list(db.get_system_contexts_col().find({}, {"content": 0}).sort("created_at", -1))
    for d in docs:
        d["_id"] = str(d["_id"])
        if d.get("created_at"):
            d["created_at"] = d["created_at"].isoformat()
    return jsonify(docs)


@system_context_bp.post("")
def upload_document():
    if "file" not in request.files:
        return jsonify({"error": "Nessun file allegato"}), 400

    f = request.files["file"]
    filename = f.filename or ""
    ext = "." + filename.rsplit(".", 1)[-1].lower() if "." in filename else ""

    if ext not in SUPPORTED_EXTENSIONS:
        return jsonify({"error": f"Formato non supportato. Usa: {', '.join(SUPPORTED_EXTENSIONS)}"}), 400

    raw = f.read(MAX_FILE_SIZE + 1)
    if len(raw) > MAX_FILE_SIZE:
        return jsonify({"error": "File troppo grande (max 5 MB)"}), 400

    try:
        content = parse_document(filename, raw)
    except Exception as exc:
        return jsonify({"error": f"Errore parsing: {exc}"}), 422

    doc = {
        "filename":   filename,
        "name":       filename,
        "content":    content,
        "size_chars": len(content),
        "created_at": datetime.now(timezone.utc),
    }
    result = db.get_system_contexts_col().insert_one(doc)
    return jsonify({"ok": True, "_id": str(result.inserted_id), "name": filename}), 201


@system_context_bp.delete("/<doc_id>")
def delete_document(doc_id):
    try:
        res = db.get_system_contexts_col().delete_one({"_id": ObjectId(doc_id)})
    except Exception:
        return jsonify({"error": "ID non valido"}), 400
    if res.deleted_count == 0:
        return jsonify({"error": "Documento non trovato"}), 404
    return jsonify({"ok": True})
