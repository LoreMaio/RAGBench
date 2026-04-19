"""Build per-test-case comparison table across N targets."""


def build_comparison(suite: dict, by_target: dict[str, list], target_names: list) -> list[dict]:
    """
    Returns a list of rows, one per test case.
    Each row has the result for every target keyed by target name.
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
                "outcome":    r.get("outcome", "—"),
                "passed":     r.get("passed", False),
                "latency_ms": r.get("latency_ms", 0),
                "error":      r.get("error"),
            }

        rows.append({
            "test_id":          tc_id,
            "test_name":        tc.get("name", tc_id),
            "query":            tc.get("query", "")[:120],
            "category":         (tc.get("tags") or ["—"])[0],
            "expected_outcome": expected,
            "targets":          target_results,
        })

    rows.sort(key=lambda r: r["test_name"])
    return rows
