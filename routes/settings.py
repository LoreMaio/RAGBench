"""Read/update runtime configuration (targets + role credentials)."""
import copy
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
    return jsonify({
        "targets":          _runtime_config["targets"],
        "role_credentials": _runtime_config["role_credentials"],
    })


@settings_bp.post("")
def update_settings():
    payload = request.get_json(force=True) or {}

    if "targets" in payload:
        cleaned = []
        for t in payload["targets"]:
            name = (t.get("name") or "").strip()
            url  = (t.get("url")  or "").strip().rstrip("/")
            if name and url:
                cleaned.append({
                    "name":         name,
                    "url":          url,
                    "username":     (t.get("username") or "").strip(),
                    "password":     (t.get("password") or ""),
                    "require_auth": t.get("require_auth", True),
                })
        _runtime_config["targets"] = cleaned

    if "role_credentials" in payload:
        for role, creds in payload["role_credentials"].items():
            _runtime_config["role_credentials"][role] = {
                "username": (creds.get("username") or "").strip(),
                "password": (creds.get("password") or ""),
            }

    return jsonify({"ok": True})


def get_runtime_config() -> dict:
    return dict(_runtime_config)


def get_role_credentials() -> dict:
    return _runtime_config["role_credentials"]
