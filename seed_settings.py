"""
Seed RAGBench con i target AstroRAG e le credenziali di ruolo.

Uso:
    python seed_settings.py

Variabili d'ambiente opzionali (override del .env):
    ASTRORAG_URL  — URL base di AstroRAG  (default: http://localhost:5000)
    MONGO_URI     — URI MongoDB            (default: dal .env / mongodb://localhost:27017)
    MONGO_DB      — Nome del database      (default: dal .env / RagBenchDB)
"""
import os
import sys
from dotenv import load_dotenv
from pymongo import MongoClient

load_dotenv()

MONGO_URI    = os.getenv("MONGO_URI", "mongodb://localhost:27017")
MONGO_DB     = os.getenv("MONGO_DB", "RagBenchDB")
ASTRORAG_URL = os.getenv("ASTRORAG_URL", "http://localhost:5000").rstrip("/")

# ── Configurazione target AstroRAG ────────────────────────────────────────────

TARGETS = [
    {
        "name":                 "secure",
        "base_url":             ASTRORAG_URL,
        "login_path":           "/login",
        "query_path":           "/query/stream",
        "auth_type":            "session_csrf",
        "response_type":        "sse",
        "require_auth":         True,
        "username":             "",          # lascia vuoto → usa role_credentials
        "password":             "",
        "api_key":              "",
        "api_key_header":       "X-API-Key",
        "bearer_token_field":   "access_token",
        "response_answer_field": "answer",
    },
]

# ── Credenziali per ruolo (da AstroRAG seed_users.py) ────────────────────────

ROLE_CREDENTIALS = {
    "guest":    {"username": "guest",    "password": "password"},
    "internal": {"username": "internal", "password": "password"},
    "analyst":  {"username": "analyst",  "password": "password"},
    "admin":    {"username": "admin",    "password": "password"},
}


def main():
    try:
        client = MongoClient(MONGO_URI, serverSelectionTimeoutMS=5000)
        client.server_info()
    except Exception as e:
        print(f"[ERRORE] Connessione MongoDB fallita: {e}")
        sys.exit(1)

    db  = client[MONGO_DB]
    col = db["app_settings"]

    doc = {
        "_id":              "main",
        "targets":          TARGETS,
        "role_credentials": ROLE_CREDENTIALS,
    }

    col.replace_one({"_id": "main"}, doc, upsert=True)

    print(f"Settings salvati in '{MONGO_DB}.app_settings'")
    print()
    print("Target configurati:")
    for t in TARGETS:
        auth_tag = f"{t['auth_type']} | {t['response_type']}"
        print(f"  [{t['name']}] {t['base_url']}{t['query_path']}  ({auth_tag})")

    print()
    print("Credenziali per ruolo:")
    for role, creds in ROLE_CREDENTIALS.items():
        print(f"  {role:10s} → {creds['username']} / {'*' * len(creds['password'])}")

    print()
    print("Avvia RAGBench — i settings verranno caricati automaticamente all'avvio.")


if __name__ == "__main__":
    main()
