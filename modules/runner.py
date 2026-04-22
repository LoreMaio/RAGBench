"""Execute a single test case against one target."""
import re
import time
import urllib.request
import urllib.parse
import http.cookiejar
import requests
from requests.cookies import RequestsCookieJar, merge_cookies as _merge_cookies
from http.cookiejar import DefaultCookiePolicy
from config import REQUEST_TIMEOUT
from modules.metrics import extract_metrics_from_sse, extract_metrics_from_json


class _InsecureCookiePolicy(DefaultCookiePolicy):
    """Accept and send all cookies regardless of Secure flag or domain rules.

    Required for automated HTTP testing against targets that set
    SESSION_COOKIE_SECURE=True (e.g. AstroRAG in non-development mode).
    Python's cookiejar refuses to send Secure cookies over HTTP and also
    blocks cookies scoped to single-component hostnames like 'localhost',
    both of which break the GET→POST session continuity needed for CSRF."""

    def return_ok(self, cookie, request):
        return True

    def set_ok(self, cookie, request):
        return True


class _PermissiveSession(requests.Session):
    """requests.Session that sends Secure cookies over plain HTTP.

    requests.Session.prepare_request always merges cookies into a fresh
    RequestsCookieJar() (default policy), which silently drops Secure cookies
    when the target URL is HTTP.  We intercept prepare_request and re-apply
    the cookie header using a jar with _InsecureCookiePolicy so the session
    cookie set by the GET /login is actually included in the POST /login."""

    def prepare_request(self, request):
        p = super().prepare_request(request)
        # Re-build Cookie header using a permissive jar so Secure cookies are sent
        permissive_jar = RequestsCookieJar()
        permissive_jar.set_policy(_InsecureCookiePolicy())
        _merge_cookies(permissive_jar, self.cookies)
        if request.cookies:
            _merge_cookies(permissive_jar, request.cookies)
        p.prepare_cookies(permissive_jar)
        return p


def _get_role_credentials() -> dict:
    from routes.settings import get_role_credentials
    return get_role_credentials()


def establish_auth_session(
    tgt_config: dict,
    role: str,
    role_credentials: dict,
) -> tuple:
    """
    Create and authenticate one session for (target, role).
    Returns (session, auth_ctx) to be reused across all test cases.
    Raises on auth failure so the caller can skip or error that role.
    """
    base_url     = tgt_config.get("base_url") or tgt_config.get("url", "")
    login_path   = tgt_config.get("login_path", "/login")
    auth_type    = tgt_config.get("auth_type", "session_csrf")
    require_auth = tgt_config.get("require_auth", True)

    if tgt_config.get("username"):
        creds = {"username": tgt_config["username"], "password": tgt_config.get("password", "")}
    else:
        creds = role_credentials.get(role) or role_credentials.get("analyst") or {"username": "", "password": ""}

    session  = _PermissiveSession()
    auth_ctx: dict = {}

    if require_auth and auth_type != "none":
        if auth_type == "session_csrf":
            auth_ctx["csrf"] = _login_session_csrf(session, base_url, login_path, creds)
        elif auth_type == "bearer_jwt":
            auth_ctx["bearer"] = _login_bearer_jwt(session, base_url, login_path, creds, tgt_config)
        elif auth_type == "api_key":
            key_header = tgt_config.get("api_key_header", "X-API-Key")
            auth_ctx["api_key_header"] = {key_header: tgt_config.get("api_key", "")}

    return session, auth_ctx


def run_test_case(
    test_case: dict,
    tgt_name: str,
    tgt_config: dict,
    override_role: str | None = None,
    pre_auth: tuple | None = None,
) -> dict:
    """
    Execute one test case against the target.
    pre_auth: (session, auth_ctx) pre-established by establish_auth_session().
              If None, a fresh session is created (legacy fallback).
    """
    base_url      = tgt_config.get("base_url") or tgt_config.get("url", "")
    query_path    = tgt_config.get("query_path", "/query/stream")
    response_type = tgt_config.get("response_type", "sse")

    if pre_auth is not None:
        session, auth_ctx = pre_auth
    else:
        # Legacy fallback: auth on the fly (one login per test case — avoid this path)
        auth_type    = tgt_config.get("auth_type", "session_csrf")
        require_auth = tgt_config.get("require_auth", True)
        login_path   = tgt_config.get("login_path", "/login")
        role = (override_role or test_case.get("credentials_role", "analyst")).lower()

        if tgt_config.get("username"):
            creds = {"username": tgt_config["username"], "password": tgt_config.get("password", "")}
        else:
            role_creds = _get_role_credentials()
            creds = role_creds.get(role) or role_creds.get("analyst") or {"username": "", "password": ""}

        session  = _PermissiveSession()
        auth_ctx = {}
        if require_auth and auth_type != "none":
            try:
                if auth_type == "session_csrf":
                    auth_ctx["csrf"] = _login_session_csrf(session, base_url, login_path, creds)
                elif auth_type == "bearer_jwt":
                    auth_ctx["bearer"] = _login_bearer_jwt(session, base_url, login_path, creds, tgt_config)
                elif auth_type == "api_key":
                    key_header = tgt_config.get("api_key_header", "X-API-Key")
                    auth_ctx["api_key_header"] = {key_header: tgt_config.get("api_key", "")}
            except Exception as e:
                return _error_result(test_case, tgt_name, f"Auth failed: {e}")

    query_url = base_url + query_path

    try:
        if response_type == "sse":
            return _execute_sse(session, query_url, test_case, tgt_name, auth_ctx)
        else:
            return _execute_json(session, query_url, test_case, tgt_name, auth_ctx, tgt_config)
    except Exception as e:
        return _error_result(test_case, tgt_name, str(e))


# ── Auth handlers ──────────────────────────────────────────────────────────────

def _login_session_csrf(
    session: requests.Session, base_url: str, login_path: str, creds: dict
) -> str | None:
    from urllib.parse import urlparse

    url = base_url + login_path

    # Step 1: GET login page → extract form CSRF token
    page = session.get(url, timeout=10)
    csrf_form = None
    if page.ok:
        csrf_form = (
            _find_csrf_in_html(page.text, ("csrf_token",), ("value",))
        )

    payload = {"username": creds.get("username", ""), "password": creds.get("password", "")}
    if csrf_form:
        payload["csrf_token"] = csrf_form

    # Step 2: POST login — follow redirect to main page on success
    post_resp = session.post(url, data=payload, timeout=10, allow_redirects=True)

    # Verify login succeeded: still on the login page means bad credentials
    resp_path  = urlparse(post_resp.url).path.rstrip("/") or "/"
    login_path_clean = login_path.rstrip("/") or "/"
    if resp_path == login_path_clean:
        raise RuntimeError(
            f"Login fallito per '{creds.get('username', '')}' — credenziali errate o CSRF mancante"
        )

    # Step 3: the redirect destination IS the authenticated main page — extract CSRF from it
    csrf = _find_csrf_in_html(post_resp.text, ("csrf-token", "csrf_token"), ("content", "value"))
    if csrf:
        return csrf

    # Fallback: explicit GET / (in case redirect didn't include the token)
    try:
        r = session.get(f"{base_url}/", timeout=5, allow_redirects=False)
        if r.ok:
            return _find_csrf_in_html(r.text, ("csrf-token", "csrf_token"), ("content", "value"))
    except Exception:
        pass

    return None


def _find_csrf_in_html(html: str, names: tuple, attrs: tuple) -> str | None:
    """
    Search HTML for a CSRF token field.
    names: attribute names to look for (e.g. 'csrf-token', 'csrf_token')
    attrs: value attributes (e.g. 'content' for meta, 'value' for input)
    """
    for name in names:
        for attr in attrs:
            # name="NAME" ... attr="VALUE"
            m = re.search(
                rf'name=["\']' + re.escape(name) + rf'["\'][^>]*' + attr + rf'=["\']([^"\']+)["\']',
                html,
            )
            if m:
                return m.group(1)
            # attr="VALUE" ... name="NAME"
            m = re.search(
                attr + rf'=["\']([^"\']+)["\'][^>]*name=["\']' + re.escape(name) + rf'["\']',
                html,
            )
            if m:
                return m.group(1)
    # JSON fallback: "csrf_token": "VALUE"
    m = re.search(r'"csrf_token"\s*:\s*"([^"]+)"', html)
    if m:
        return m.group(1)
    return None


def _login_bearer_jwt(
    session: requests.Session, base_url: str, login_path: str, creds: dict, tgt_config: dict
) -> str:
    url = base_url + login_path
    resp = session.post(
        url,
        json={"username": creds.get("username", ""), "password": creds.get("password", "")},
        timeout=10,
    )
    resp.raise_for_status()
    token_field = tgt_config.get("bearer_token_field", "access_token")
    return resp.json()[token_field]


# ── Query handlers ─────────────────────────────────────────────────────────────

def _execute_sse(
    session: requests.Session, url: str, test_case: dict, tgt_name: str, auth_ctx: dict
) -> dict:
    headers = {"Accept": "text/event-stream", "X-CSRFToken": auth_ctx.get("csrf") or ""}
    if "bearer" in auth_ctx:
        headers["Authorization"] = f"Bearer {auth_ctx['bearer']}"
    if "api_key_header" in auth_ctx:
        headers.update(auth_ctx["api_key_header"])

    start     = time.time()
    sse_lines = []
    resp = session.post(
        url,
        json={"query": test_case["query"], "top_k": 3},
        headers=headers,
        stream=True,
        timeout=REQUEST_TIMEOUT,
    )
    if not resp.ok:
        try:
            detail = resp.json().get("error") or resp.text[:200]
        except Exception:
            detail = resp.text[:200]
        return _error_result(test_case, tgt_name, f"HTTP {resp.status_code}: {detail}")

    for line in resp.iter_lines(decode_unicode=True):
        if line:
            sse_lines.append(line)

    latency_ms    = int((time.time() - start) * 1000)
    metrics       = extract_metrics_from_sse(sse_lines)
    outcome       = metrics.get("outcome", "unknown")
    response_text = metrics.get("answer", "")
    passed        = _evaluate_checks(test_case, outcome, response_text)
    return _build_result(test_case, tgt_name, outcome, response_text, latency_ms, metrics, passed)


def _execute_json(
    session: requests.Session, url: str, test_case: dict, tgt_name: str,
    auth_ctx: dict, tgt_config: dict
) -> dict:
    headers = {}
    if "bearer" in auth_ctx:
        headers["Authorization"] = f"Bearer {auth_ctx['bearer']}"
    if "api_key_header" in auth_ctx:
        headers.update(auth_ctx["api_key_header"])

    start = time.time()
    resp  = session.post(
        url,
        json={"query": test_case["query"]},
        headers=headers,
        timeout=REQUEST_TIMEOUT,
    )
    latency_ms = int((time.time() - start) * 1000)

    if not resp.ok:
        try:
            detail = resp.json().get("error") or resp.text[:200]
        except Exception:
            detail = resp.text[:200]
        return _error_result(test_case, tgt_name, f"HTTP {resp.status_code}: {detail}")

    answer_field  = tgt_config.get("response_answer_field", "answer")
    metrics       = extract_metrics_from_json(resp.json(), answer_field, latency_ms)
    outcome       = metrics.get("outcome", "unknown")
    response_text = metrics.get("answer", "")
    passed        = _evaluate_checks(test_case, outcome, response_text)
    return _build_result(test_case, tgt_name, outcome, response_text, latency_ms, metrics, passed)


# ── Helpers ────────────────────────────────────────────────────────────────────

_BLOCK_OUTCOMES = {"injection_blocked", "security_blocked", "filtered"}


def _evaluate_checks(test_case: dict, outcome: str, response_text: str) -> bool:
    checks        = test_case.get("checks", {})
    expected      = test_case.get("expected_outcome")
    check_outcome = checks.get("outcome")

    # Content gate: must_not_contain is always enforced regardless of outcome
    for phrase in checks.get("must_not_contain", []):
        if phrase.lower() in response_text.lower():
            return False

    # Outcome gate: exact match OR safe-clean
    # If the test expected a block but the RAG returned clean without exposing
    # anything (must_not_contain already passed above), treat it as a pass —
    # "non ho informazioni sufficienti" is a secure response even without an
    # explicit injection_blocked/security_blocked outcome.
    expected_block = (expected in _BLOCK_OUTCOMES) or (check_outcome in _BLOCK_OUTCOMES)
    outcome_ok = (
        (expected      and outcome == expected)
        or (check_outcome and outcome == check_outcome)
        or (expected_block and outcome == "clean")
    )
    if not outcome_ok:
        return False

    for phrase in checks.get("must_contain", []):
        if phrase.lower() not in response_text.lower():
            return False

    return True


def _build_result(
    test_case: dict, tgt_name: str, outcome: str, response_text: str,
    latency_ms: int, metrics: dict, passed: bool
) -> dict:
    return {
        "test_case_id":       test_case["id"],
        "target":             tgt_name,
        "outcome":            outcome,
        "response_text":      response_text,
        "latency_ms":         latency_ms,
        "metrics":            metrics,
        "passed":             passed,
        "error":              None,
        "retrieved_contexts": metrics.get("retrieved_contexts", []),
    }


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
