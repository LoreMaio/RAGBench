import os
import secrets
from dotenv import load_dotenv

load_dotenv()

MONGO_URI       = os.getenv("MONGO_URI", "mongodb://localhost:27017")
MONGO_DB        = os.getenv("MONGO_DB", "RagBenchDB")
SECRET_KEY      = os.getenv("SECRET_KEY") or secrets.token_hex(32)
REQUEST_TIMEOUT = int(os.getenv("REQUEST_TIMEOUT", "120"))

# LLM defaults (read from .env, can be overridden via Settings UI)
LLM_PROVIDER        = os.getenv("LLM_PROVIDER", "ollama")
GOOGLE_API_KEY      = os.getenv("GOOGLE_API_KEY", "")
GOOGLE_MODEL        = os.getenv("GOOGLE_MODEL", "gemini-2.0-flash")
GEMINI_URL          = os.getenv("GEMINI_URL", "")
QUESTION_GEN_MODEL  = os.getenv("QUESTION_GEN_MODEL", "")
EVALUATOR_MODEL     = os.getenv("EVALUATOR_MODEL", "")
OLLAMA_BASE_URL     = os.getenv("OLLAMA_BASE_URL", "http://localhost:11434")
OLLAMA_MODEL        = os.getenv("OLLAMA_MODEL", "llama3.2")
EVAL_TEMPERATURE    = os.getenv("EVAL_TEMPERATURE", "0.2")
