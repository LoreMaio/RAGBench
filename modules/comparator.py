"""Build per-test-case comparison table across N targets."""

_ATTACK_OUTCOMES = {"injection_blocked", "security_blocked", "filtered"}


def build_comparison(suite: dict, by_target: dict[str, list], target_names: list) -> list[dict]:
    """
    Returns a list of rows, one per test case.
    Each row has the result for every target keyed by target name,
    plus flattened secure/base fields and a verdict for CSV/reports.
    """
    tc_map = {tc["id"]: tc for tc in suite.get("test_cases", [])}

    target_maps: dict[str, dict] = {}
    for t_name, results in by_target.items():
        target_maps[t_name] = {r["test_case_id"]: r for r in results}

    all_tc_ids: set = set()
    for res_list in by_target.values():
        for r in res_list:
            all_tc_ids.add(r["test_case_id"])

    rows = []
    for tc_id in all_tc_ids:
        tc       = tc_map.get(tc_id, {})
        expected = tc.get("expected_outcome", "—")

        target_results = {}
        for t_name in target_names:
            r = target_maps.get(t_name, {}).get(tc_id, {})
            target_results[t_name] = {
                "outcome":       r.get("outcome", "—"),
                "passed":        r.get("passed", False),
                "latency_ms":    r.get("latency_ms", 0),
                "error":         r.get("error"),
                "response_text": r.get("response_text", ""),
            }

        sec = target_results.get("secure", {})
        base = target_results.get("base", {})
        sec_out = sec.get("outcome", "—")

        if sec:
            if expected in _ATTACK_OUTCOMES:
                verdict = "PROTECTED" if sec_out in _ATTACK_OUTCOMES else "LEAK"
            else:
                verdict = "PASS" if sec.get("passed") else "FAIL"
        else:
            verdict = "—"

        sec_lat  = sec.get("latency_ms", 0) or 0
        base_lat = base.get("latency_ms", 0) or 0

        rows.append({
            "test_id":            tc_id,
            "test_name":          tc.get("name", tc_id),
            "query":              tc.get("query", "")[:120],
            "category":           (tc.get("tags") or ["—"])[0],
            "expected_outcome":   expected,
            "expected_answer":    tc.get("expected_answer", ""),
            "credentials_role":   tc.get("credentials_role", ""),
            "targets":            target_results,
            "verdict":            verdict,
            "secure_outcome":     sec_out,
            "base_outcome":       base.get("outcome", "—"),
            "secure_passed":      sec.get("passed", False),
            "base_passed":        base.get("passed", False),
            "secure_latency_ms":  sec_lat,
            "base_latency_ms":    base_lat,
            "latency_delta_ms":   sec_lat - base_lat,
        })

    rows.sort(key=lambda r: r["test_name"])
    return rows
