"""Read/update runtime configuration (targets + role credentials)."""
from flask import Blueprint, request, jsonify
import config as _cfg

settings_bp = Blueprint("settings", __name__, url_prefix="/api/settings")

_DEFAULT_ROLES = ["guest", "internal", "analyst", "admin"]

_LLM_DEFAULTS = {
    "llm_provider":       _cfg.LLM_PROVIDER,
    "ollama_base_url":    _cfg.OLLAMA_BASE_URL,
    "ollama_model":       _cfg.OLLAMA_MODEL,
    "google_api_key":     _cfg.GOOGLE_API_KEY,
    "google_model":       _cfg.GOOGLE_MODEL,
    "gemini_url":         _cfg.GEMINI_URL,
    "question_gen_model": _cfg.QUESTION_GEN_MODEL,
    "evaluator_model":    _cfg.EVALUATOR_MODEL,
    "eval_temperature":   _cfg.EVAL_TEMPERATURE,
}

_runtime_config = {
    "targets": [],
    "role_credentials": {
        role: {"username": "", "password": ""}
        for role in _DEFAULT_ROLES
    },
    "llm_settings": dict(_LLM_DEFAULTS),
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
        "llm_settings":     _runtime_config.get("llm_settings", _LLM_DEFAULTS),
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

    if "llm_settings" in payload:
        llm = payload["llm_settings"]
        _runtime_config["llm_settings"] = {
            "llm_provider":       llm.get("llm_provider", "ollama"),
            "ollama_base_url":    llm.get("ollama_base_url", "http://localhost:11434").strip(),
            "ollama_model":       llm.get("ollama_model", "llama3.2").strip(),
            "google_api_key":     llm.get("google_api_key", "").strip(),
            "google_model":       llm.get("google_model", "gemini-2.0-flash").strip(),
            "gemini_url":         llm.get("gemini_url", "").strip(),
            "question_gen_model": llm.get("question_gen_model", "").strip(),
            "evaluator_model":    llm.get("evaluator_model", "").strip(),
            "eval_temperature":   str(llm.get("eval_temperature", "0.2")).strip(),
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
        if "llm_settings" in doc:
            _runtime_config["llm_settings"].update(doc["llm_settings"])
    except Exception as e:
        print(f"[settings] Impossibile caricare settings dal DB: {e}")


def _persist_settings() -> None:
    try:
        import database as db
        doc = dict(_runtime_config)
        db.get_settings_col().replace_one({"_id": "main"}, {"_id": "main", **doc}, upsert=True)
    except Exception as e:
        print(f"[settings] Impossibile salvare settings nel DB: {e}")


@settings_bp.post("/test-llm")
def test_llm():
    """Make a minimal LLM call to verify connectivity."""
    from services.llm_client import get_llm_client
    llm_settings = _runtime_config.get("llm_settings", _LLM_DEFAULTS)
    try:
        client = get_llm_client(llm_settings, role="default")
        result = client.generate("Rispondi solo con 'ok'.", temperature=0.0)
        return jsonify({"ok": True, "response": result[:200]})
    except Exception as exc:
        import traceback
        return jsonify({"ok": False, "error": str(exc), "detail": traceback.format_exc()[-600:]}), 500


def get_runtime_config() -> dict:
    return dict(_runtime_config)


def get_role_credentials() -> dict:
    return _runtime_config["role_credentials"]
