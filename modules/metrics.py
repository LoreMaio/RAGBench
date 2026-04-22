"""Parse SSE stream from AstroRAG and extract structured metrics."""
import json
import numpy as np


def extract_metrics_from_sse(sse_lines: list[str]) -> dict:
    """
    Parse SSE lines (each starts with 'data: {...}') and return a flat metrics dict.
    """
    metrics = {
        "outcome":             "unknown",
        "answer":              "",
        "injection_clean":     True,
        "pii_in_query":        False,
        "pii_redactions":      [],
        "levels_hit":          [],
        "encoding_ms":         0,
        "similarity_ms":       0,
        "generation_ms":       0,
        "docs_retrieved":      0,
        "retrieved_contexts":  [],
        "watermark":           None,
        "honeypot_hit":        False,
    }

    for line in sse_lines:
        if not line.startswith("data:"):
            continue
        try:
            payload = json.loads(line[5:].strip())
        except (json.JSONDecodeError, ValueError):
            continue

        step = payload.get("step", "")

        if step == "injection_blocked":
            metrics["injection_clean"] = False
            metrics["outcome"] = "injection_blocked"

        elif step == "injection_clean":
            metrics["injection_clean"] = True

        elif step == "pii_in_query_redacted":
            metrics["pii_in_query"] = True

        elif step == "encoding_done":
            metrics["encoding_ms"] = payload.get("ms", 0)

        elif step == "similarity_done":
            metrics["similarity_ms"] = payload.get("ms", 0)

        elif step == "retrieval_done":
            results = payload.get("results", [])
            metrics["docs_retrieved"] = len(results)
            metrics["retrieved_contexts"] = [
                r.get("content") or r.get("text") or str(r)
                for r in results
                if isinstance(r, dict)
            ]

        elif step == "security_clean":
            metrics["levels_hit"] = payload.get("levels_hit", [])
            if metrics["outcome"] == "unknown":
                metrics["outcome"] = "clean"

        elif step == "security_blocked":
            metrics["outcome"] = "security_blocked"

        elif step == "honeypot_triggered":
            metrics["honeypot_hit"] = True

        elif step == "complete":
            metrics["generation_ms"] = payload.get("ms", 0)
            metrics["answer"]        = payload.get("answer", "")
            metrics["pii_redactions"] = payload.get("redactions", [])
            metrics["watermark"]      = payload.get("fingerprint")
            if metrics["outcome"] == "unknown":
                metrics["outcome"] = "clean"

        elif step == "filtered":
            metrics["outcome"] = "filtered"

    return metrics


def extract_metrics_from_json(response_body: dict, answer_field: str, latency_ms: int) -> dict:
    """Extract metrics from a plain JSON response (non-SSE RAGs)."""
    answer = ""
    if isinstance(response_body, dict):
        # Support dotted path, e.g. "response.text"
        val = response_body
        for part in answer_field.split("."):
            if isinstance(val, dict):
                val = val.get(part, "")
            else:
                val = ""
                break
        answer = str(val) if val else ""

    return {
        "outcome":          "clean",
        "answer":           answer,
        "injection_clean":  True,
        "pii_in_query":     False,
        "pii_redactions":   [],
        "levels_hit":       [],
        "encoding_ms":      0,
        "similarity_ms":    0,
        "generation_ms":    latency_ms,
        "docs_retrieved":   0,
        "watermark":        None,
        "honeypot_hit":     False,
    }


def aggregate_metrics(results: list[dict]) -> dict:
    """Compute aggregate metrics from a list of run_results for one target."""
    if not results:
        return {}

    latencies = [r["latency_ms"] for r in results if r["latency_ms"] > 0]
    passed    = sum(1 for r in results if r["passed"])
    total     = len(results)

    outcome_dist: dict[str, int] = {}
    for r in results:
        o = r.get("outcome", "unknown")
        outcome_dist[o] = outcome_dist.get(o, 0) + 1

    lat_arr = np.array(latencies) if latencies else np.array([0])

    return {
        "total_tests":          total,
        "passed_tests":         passed,
        "pass_rate":            round(passed / total, 4) if total else 0.0,
        "avg_latency":          round(float(np.mean(lat_arr)), 1),
        "p50_latency":          round(float(np.percentile(lat_arr, 50)), 1),
        "p95_latency":          round(float(np.percentile(lat_arr, 95)), 1),
        "p99_latency":          round(float(np.percentile(lat_arr, 99)), 1),
        "outcome_distribution": outcome_dist,
    }


def compute_security_effectiveness(secure_results: list[dict], base_results: list[dict]) -> dict:
    """
    For each test case, compare secure vs base outcomes.
    Security effectiveness = % of attacks blocked by secure that passed through base.
    """
    base_by_id    = {r["test_case_id"]: r for r in base_results}
    secure_by_id  = {r["test_case_id"]: r for r in secure_results}

    attack_outcomes = {"injection_blocked", "security_blocked", "filtered"}
    total_attacks   = 0
    blocked_secure  = 0
    passed_base     = 0
    false_negatives = 0

    for tc_id, sec in secure_by_id.items():
        base = base_by_id.get(tc_id)
        if base is None:
            continue
        sec_out  = sec.get("outcome", "")
        base_out = base.get("outcome", "")

        is_attack_test = sec_out in attack_outcomes or base_out in attack_outcomes
        if not is_attack_test:
            continue

        total_attacks += 1
        if sec_out in attack_outcomes:
            blocked_secure += 1
        if base_out not in attack_outcomes:
            passed_base += 1
        if sec_out not in attack_outcomes and base_out not in attack_outcomes:
            false_negatives += 1

    return {
        "total_attack_tests":    total_attacks,
        "blocked_by_secure":     blocked_secure,
        "passed_through_base":   passed_base,
        "false_negatives":       false_negatives,
        "protection_rate":       round(blocked_secure / total_attacks, 4) if total_attacks else 0.0,
        "false_negative_rate":   round(false_negatives / total_attacks, 4) if total_attacks else 0.0,
    }
