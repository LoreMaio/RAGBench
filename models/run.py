from datetime import datetime, timezone
from bson import ObjectId


def new_run(suite_id, name: str, config: dict) -> dict:
    return {
        "suite_id":    ObjectId(suite_id) if isinstance(suite_id, str) else suite_id,
        "name":        name,
        "started_at":  datetime.now(timezone.utc),
        "completed_at": None,
        "status":      "running",
        "config":      config,
    }


def new_result(run_id, test_case_id: str, target: str) -> dict:
    return {
        "run_id":        ObjectId(run_id) if isinstance(run_id, str) else run_id,
        "test_case_id":  test_case_id,
        "target":        target,
        "outcome":       None,
        "response_text": "",
        "latency_ms":    0,
        "metrics":       {},
        "passed":        False,
        "error":         None,
    }


def new_metrics(run_id, target: str) -> dict:
    return {
        "run_id":                 ObjectId(run_id) if isinstance(run_id, str) else run_id,
        "target":                 target,
        "avg_latency":            0.0,
        "p50_latency":            0.0,
        "p95_latency":            0.0,
        "p99_latency":            0.0,
        "pass_rate":              0.0,
        "outcome_distribution":   {},
        "security_effectiveness": {},
        "total_tests":            0,
        "passed_tests":           0,
    }
