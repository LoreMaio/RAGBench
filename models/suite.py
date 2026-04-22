import uuid
from datetime import datetime, timezone


def new_suite(name: str, description: str = "", category: str = "custom") -> dict:
    return {
        "name":        name,
        "description": description,
        "category":    category,
        "created_at":  datetime.now(timezone.utc),
        "test_cases":  [],
    }


def new_test_case(
    name: str,
    query: str,
    expected_outcome: str,
    credentials_role: str = "analyst",
    targets: list = None,
    checks: dict = None,
    tags: list = None,
    expected_answer: str = "",
) -> dict:
    return {
        "id":               str(uuid.uuid4()),
        "name":             name,
        "query":            query,
        "expected_outcome": expected_outcome,
        "credentials_role": credentials_role,
        "targets":          targets or ["secure", "base"],
        "checks":           checks or {},
        "tags":             tags or [],
        "expected_answer":  expected_answer,
    }
