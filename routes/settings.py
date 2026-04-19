"""Read/update runtime configuration (targets + role credentials)."""
from flask import Blueprint, request, jsonify

settings_bp = Blueprint("settings", __name__, url_prefix="/api/settings")

_DEFAULT_ROLES = ["guest", "internal", "analyst", "admin"]

_runtime_config = {
    "targets": [],
    "role_credentials": {
        role: {"username": "", "password": ""}
        for role in _DEFAULT_ROLES
    },
}


@settings_bp.get("")
def get_settings():
    targets = []
    for t in _runtime_config["targets"]:
        entry = dict(t)
        # Normalize legacy targets that used "url" instead of "base_url"
        if "base_url" not in entry and "url" in entry:
            entry["base_url"] = entry.pop("url")
        entry.setdefault("login_path", "/login")
        entry.setdefault("query_path", "/query/stream")
        entry.setdefault("auth_type", "session_csrf")
        entry.setdefault("response_type", "sse")
        entry.setdefault("api_key", "")
        entry.setdefault("api_key_header", "X-API-Key")
        entry.setdefault("bearer_token_field", "access_token")
        entry.setdefault("response_answer_field", "answer")
        targets.append(entry)
    return jsonify({
        "targets":          targets,
        "role_credentials": _runtime_config["role_credentials"],
    })


@settings_bp.post("")
def update_settings():
    payload = request.get_json(force=True) or {}

    if "targets" in payload:
        cleaned = []
        for t in payload["targets"]:
            name     = (t.get("name") or "").strip()
            base_url = (t.get("base_url") or t.get("url") or "").strip().rstrip("/")
            if name and base_url:
                auth_type = t.get("auth_type", "session_csrf")
                if auth_type not in ("session_csrf", "bearer_jwt", "api_key", "none"):
                    auth_type = "session_csrf"
                response_type = t.get("response_type", "sse")
                if response_type not in ("sse", "json"):
                    response_type = "sse"
                cleaned.append({
                    "name":                 name,
                    "base_url":             base_url,
                    "login_path":           (t.get("login_path") or "/login").strip() or "/login",
                    "query_path":           (t.get("query_path") or "/query/stream").strip() or "/query/stream",
                    "auth_type":            auth_type,
                    "response_type":        response_type,
                    "require_auth":         bool(t.get("require_auth", True)),
                    "username":             (t.get("username") or "").strip(),
                    "password":             (t.get("password") or ""),
                    "api_key":              (t.get("api_key") or "").strip(),
                    "api_key_header":       (t.get("api_key_header") or "X-API-Key").strip() or "X-API-Key",
                    "bearer_token_field":   (t.get("bearer_token_field") or "access_token").strip() or "access_token",
                    "response_answer_field": (t.get("response_answer_field") or "answer").strip() or "answer",
                })
        _runtime_config["targets"] = cleaned

    if "role_credentials" in payload:
        for role, creds in payload["role_credentials"].items():
            _runtime_config["role_credentials"][role] = {
                "username": (creds.get("username") or "").strip(),
                "password": (creds.get("password") or ""),
            }

    _persist_settings()
    return jsonify({"ok": True})


def load_settings_from_db() -> None:
    """Called once at startup to restore persisted settings from MongoDB."""
    try:
        import database as db
        doc = db.get_settings_col().find_one({"_id": "main"})
        if not doc:
            return
        if "targets" in doc:
            _runtime_config["targets"] = doc["targets"]
        if "role_credentials" in doc:
            _runtime_config["role_credentials"].update(doc["role_credentials"])
    except Exception as e:
        print(f"[settings] Impossibile caricare settings dal DB: {e}")


def _persist_settings() -> None:
    try:
        import database as db
        doc = dict(_runtime_config)
        db.get_settings_col().replace_one({"_id": "main"}, {"_id": "main", **doc}, upsert=True)
    except Exception as e:
        print(f"[settings] Impossibile salvare settings nel DB: {e}")


def get_runtime_config() -> dict:
    return dict(_runtime_config)


def get_role_credentials() -> dict:
    return _runtime_config["role_credentials"]
