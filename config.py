import os
import secrets
from dotenv import load_dotenv

load_dotenv()

MONGO_URI    = os.getenv("MONGO_URI", "mongodb://localhost:27017")
MONGO_DB     = os.getenv("MONGO_DB", "RagBenchDB")
SECRET_KEY   = os.getenv("SECRET_KEY") or secrets.token_hex(32)
REQUEST_TIMEOUT = int(os.getenv("REQUEST_TIMEOUT", "120"))
