from pymongo import MongoClient, ASCENDING
from config import MONGO_URI, MONGO_DB

_client = None

def get_client():
    global _client
    if _client is None:
        _client = MongoClient(MONGO_URI)
    return _client

def get_db():
    return get_client()[MONGO_DB]

def get_suites_col():
    return get_db()["test_suites"]

def get_runs_col():
    return get_db()["test_runs"]

def get_results_col():
    return get_db()["run_results"]

def get_metrics_col():
    return get_db()["run_metrics"]

def get_settings_col():
    return get_db()["app_settings"]

def get_knowledge_col():
    return get_db()["knowledge_docs"]

def get_evaluations_col():
    return get_db()["evaluations"]

def get_system_contexts_col():
    return get_db()["system_contexts"]

def get_run_templates_col():
    return get_db()["run_templates"]

def get_schedules_col():
    return get_db()["run_schedules"]

def create_indexes():
    get_runs_col().create_index([("suite_id", ASCENDING)])
    get_results_col().create_index([("run_id", ASCENDING)])
    get_results_col().create_index([("run_id", ASCENDING), ("target", ASCENDING)])
    get_metrics_col().create_index([("run_id", ASCENDING)])
    get_evaluations_col().create_index([("run_id", ASCENDING)])
    get_evaluations_col().create_index([("result_id", ASCENDING)])
