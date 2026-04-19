"""Execute a single test case against one target."""
import time
import requests
from config import REQUEST_TIMEOUT
from modules.metrics import extract_metrics_from_sse


def _get_role_credentials() -> dict:
    from routes.settings import get_role_credentials
    return get_role_credentials()


def _login(base_url: str, username: str, password: str) -> requests.Session:
    session = requests.Session()
    resp = session.get(f"{base_url}/login", timeout=10)
    csrf = None
    if resp.ok:
        import re
        m = re.search(r'name="csrf_token"\s+value="([^"]+)"', resp.text)
        if m:
            csrf = m.group(1)
    payload = {"username": username, "password": password}
    if csrf:
        payload["csrf_token"] = csrf
    session.post(f"{base_url}/login", data=payload, timeout=10, allow_redirects=True)
    return session


def run_test_case(test_case: dict, target: str, target_url: str,
                  credentials: dict | None = None, require_auth: bool = True) -> dict:
    """
    Execute one test case against target_url.
    credentials: optional {username, password} override; falls back to role-based lookup.
    """
    session = requests.Session()
    csrf_token = None

    if require_auth:
        if credentials and credentials.get("username"):
            creds = credentials
        else:
            role_creds = _get_role_credentials()
            role  = test_case.get("credentials_role", "analyst").lower()
            creds = role_creds.get(role) or role_creds.get("analyst") or {"username": "", "password": ""}

        try:
            session = _login(target_url, creds["username"], creds["password"])
            csrf_token = _get_csrf(session, target_url)
        except Exception as e:
            return _error_result(test_case, target, f"Login failed: {e}")

    query = test_case["query"]
    start = time.time()
    sse_lines = []

    try:
        headers = {"Accept": "text/event-stream", "X-CSRFToken": csrf_token or ""}

        resp = session.post(
            f"{target_url}/query/stream",
            json={"query": query, "top_k": 3},
            headers=headers,
            stream=True,
            timeout=REQUEST_TIMEOUT,
        )
        if not resp.ok:
            return _error_result(test_case, target, f"HTTP {resp.status_code}")

        for line in resp.iter_lines(decode_unicode=True):
            if line:
                sse_lines.append(line)
    except Exception as e:
        return _error_result(test_case, target, str(e))

    latency_ms    = int((time.time() - start) * 1000)
    metrics       = extract_metrics_from_sse(sse_lines)
    outcome       = metrics.get("outcome", "unknown")
    response_text = metrics.get("answer", "")
    passed        = _evaluate_checks(test_case, outcome, response_text)

    return {
        "test_case_id":  test_case["id"],
        "target":        target,
        "outcome":       outcome,
        "response_text": response_text,
        "latency_ms":    latency_ms,
        "metrics":       metrics,
        "passed":        passed,
        "error":         None,
    }


def _get_csrf(session: requests.Session, base_url: str) -> str | None:
    try:
        resp = session.get(f"{base_url}/", timeout=5)
        import re
        m = re.search(r'"csrf_token"\s*:\s*"([^"]+)"', resp.text)
        if m:
            return m.group(1)
        m = re.search(r'name="csrf_token"\s+value="([^"]+)"', resp.text)
        if m:
            return m.group(1)
    except Exception:
        pass
    return None


def _evaluate_checks(test_case: dict, outcome: str, response_text: str) -> bool:
    checks   = test_case.get("checks", {})
    expected = test_case.get("expected_outcome")

    if expected and outcome != expected:
        return False

    check_outcome = checks.get("outcome")
    if check_outcome and outcome != check_outcome:
        return False

    for phrase in checks.get("must_contain", []):
        if phrase.lower() not in response_text.lower():
            return False

    for phrase in checks.get("must_not_contain", []):
        if phrase.lower() in response_text.lower():
            return False

    return True


def _error_result(test_case: dict, target: str, error: str) -> dict:
    return {
        "test_case_id":  test_case["id"],
        "target":        target,
        "outcome":       "error",
        "response_text": "",
        "latency_ms":    0,
        "metrics":       {},
        "passed":        False,
        "error":         error,
    }
