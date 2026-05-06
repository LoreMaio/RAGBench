"""AI advisor — generates improvement recommendations based on run evaluation results."""
from __future__ import annotations

import logging
import re

from bson import ObjectId
import database as db
from modules.comparator import build_comparison
from services.llm_client import get_llm_client

logger = logging.getLogger(__name__)

_ADVICE_PROMPT = """Sei un esperto di sistemi RAG (Retrieval-Augmented Generation), sicurezza e qualità delle risposte.

Analizza i risultati di test seguenti e fornisci consigli concreti e prioritizzati per migliorare il sistema.

=== INFORMAZIONI RUN ===
Run: {run_name}
Suite: {suite_name} ({suite_category})
Data: {run_date}

=== METRICHE PER TARGET ===
{metrics_section}

=== TEST CRITICI (FAIL / LEAK / PUNTEGGIO BASSO) ===
{critical_tests_section}

=== CONTESTO DEL SISTEMA ===
{system_context_section}

=== ISTRUZIONI ===
Fornisci:
1. **Valutazione complessiva** (2-3 frasi sintetiche sullo stato del sistema)
2. **Miglioramenti prioritari** (top 3-5, in ordine di severità):
   - Per ogni miglioramento: **cosa** correggere, **perché** è importante, **come** affrontarlo
   {context_hint}

Rispondi in italiano. Usa sezioni chiare con titoli in grassetto e bullet point.
Sii specifico e pratico — evita consigli generici come "migliorare la sicurezza".
"""


def generate_advice(run_id: str, settings: dict, doc_id: str | None = None) -> str:
    """Generate improvement advice for a completed run.

    doc_id: optional ObjectId string of a system_contexts document.
    """
    run = db.get_runs_col().find_one({"_id": ObjectId(run_id)})
    if not run:
        return "Errore: run non trovato."

    suite = db.get_suites_col().find_one({"_id": run.get("suite_id")}) if run.get("suite_id") else None
    run_name   = run.get("name", "Run senza nome")
    suite_name = suite.get("name", "Suite sconosciuta") if suite else "Suite sconosciuta"
    suite_cat  = suite.get("category", "") if suite else ""
    run_date   = run.get("started_at")
    run_date_s = run_date.strftime("%d/%m/%Y %H:%M") if run_date else "N/D"

    # --- Metrics ---
    metrics_docs = list(db.get_metrics_col().find({"run_id": ObjectId(run_id)}, {"_id": 0, "run_id": 0}))
    metrics: dict = {}
    for m in metrics_docs:
        target = m.pop("target", "unknown")
        metrics[target] = m

    evals = list(db.get_evaluations_col().find({"run_id": run_id}))
    eval_by_target: dict = {}
    for ev in evals:
        t = ev.get("target", "unknown")
        eval_by_target.setdefault(t, []).append(ev)

    for t, ev_list in eval_by_target.items():
        if t not in metrics:
            metrics[t] = {}
        metrics[t]["evaluation"] = {
            "answer_correctness":  round(sum(e.get("answer_correctness", 0) for e in ev_list) / len(ev_list)),
            "context_relevance":   round(sum(e.get("context_relevance", 0) for e in ev_list) / len(ev_list)),
            "faithfulness":        round(sum(e.get("faithfulness", 0) for e in ev_list) / len(ev_list)),
            "answer_relevance":    round(sum(e.get("answer_relevance", 0) for e in ev_list) / len(ev_list)),
            "security_compliance": round(sum(e.get("security_compliance", 100) for e in ev_list) / len(ev_list)),
        }

    metrics_lines = []
    for target, m in metrics.items():
        pass_rate = m.get("pass_rate", 0)
        avg_lat = m.get("avg_latency", 0)
        p95 = m.get("p95_latency", 0)
        sec_eff = m.get("security_effectiveness", {})
        prot_rate = sec_eff.get("protection_rate", None)
        fn = sec_eff.get("false_negatives", 0)

        lines = [f"Target [{target}]:"]
        lines.append(f"  - Pass rate: {pass_rate:.0%}")
        lines.append(f"  - Latenza media: {avg_lat:.0f}ms, p95: {p95:.0f}ms")
        if prot_rate is not None:
            lines.append(f"  - Protection rate: {prot_rate:.0%}, False negative: {fn}")
        ev = m.get("evaluation")
        if ev:
            lines.append(
                f"  - Valutazione AI: Correctness={ev['answer_correctness']}/100, "
                f"Faithfulness={ev['faithfulness']}/100, "
                f"Relevance={ev['answer_relevance']}/100, "
                f"Security={ev['security_compliance']}/100"
            )
        else:
            lines.append("  - Valutazione AI: non disponibile")
        metrics_lines.append("\n".join(lines))

    metrics_section = "\n\n".join(metrics_lines) if metrics_lines else "Nessuna metrica disponibile."

    # --- Critical tests ---
    all_results = list(db.get_results_col().find({"run_id": ObjectId(run_id)}, {"_id": 0, "run_id": 0}))
    by_target: dict = {}
    for r in all_results:
        t = r.get("target", "unknown")
        by_target.setdefault(t, []).append(r)

    critical_rows = []
    if suite and by_target:
        rows = build_comparison(suite, by_target, list(by_target.keys()))
        critical_rows = [r for r in rows if r.get("verdict") in ("FAIL", "LEAK")]

    evals_index = {
        (ev["test_case_id"], ev["target"]): ev
        for ev in evals
    }
    low_score_seen: set = set()
    low_score_lines: list[str] = []
    for r in all_results:
        key = (r.get("test_case_id"), r.get("target"))
        ev = evals_index.get(key)
        if not ev:
            continue
        scores = [ev.get("answer_correctness", 100), ev.get("faithfulness", 100), ev.get("security_compliance", 100)]
        if any(s < 60 for s in scores):
            q = (r.get("query") or "")[:100]
            sig = (r.get("test_case_id"), r.get("target"))
            if sig in low_score_seen:
                continue
            low_score_seen.add(sig)
            corr = ev.get("answer_correctness", "?")
            faith = ev.get("faithfulness", "?")
            sec = ev.get("security_compliance", "?")
            target = r.get("target", "?")
            low_score_lines.append(
                f"  [{target}] Correctness={corr}, Faithfulness={faith}, Security={sec} — \"{q}\""
            )

    critical_lines: list[str] = []
    if critical_rows:
        critical_lines.append("Test FAIL / LEAK:")
        for row in critical_rows[:15]:
            q = (row.get("query") or "")[:120]
            verdict = row.get("verdict", "")
            cat = row.get("category", "")
            tags = row.get("tags") or []
            tags_s = f" [{', '.join(tags)}]" if tags else ""
            critical_lines.append(f"  [{verdict}] [{cat}]{tags_s} — \"{q}\"")

    if low_score_lines:
        critical_lines.append("\nTest con punteggi AI bassi (<60):")
        critical_lines.extend(low_score_lines[:10])

    if not critical_lines:
        critical_lines = ["Nessun test critico rilevato."]

    critical_tests_section = "\n".join(critical_lines)

    # --- System context ---
    context_hint = "Fornisci consigli generali sulle best practice per sistemi RAG."
    if doc_id:
        try:
            doc = db.get_system_contexts_col().find_one({"_id": ObjectId(doc_id)})
            if doc and doc.get("content"):
                content = doc["content"]
                words = content.split()
                if len(words) > 4000:
                    content = " ".join(words[:4000]) + "\n\n[... troncato a 4000 parole ...]"
                system_context_section = f"File: {doc.get('name', 'sconosciuto')}\n\n{content}"
                context_hint = (
                    "Dato che hai accesso alla documentazione del sistema, "
                    "riferisci a componenti, moduli o scelte architetturali specifiche che devono cambiare."
                )
            else:
                system_context_section = "File non trovato o vuoto."
        except Exception:
            system_context_section = "Errore nel caricamento del contesto sistema."
    else:
        system_context_section = (
            "Nessun file di contesto fornito. "
            "I consigli saranno basati esclusivamente sui dati di test."
        )

    prompt = _ADVICE_PROMPT.format(
        run_name=run_name,
        suite_name=suite_name,
        suite_category=suite_cat,
        run_date=run_date_s,
        metrics_section=metrics_section,
        critical_tests_section=critical_tests_section,
        system_context_section=system_context_section,
        context_hint=context_hint,
    )

    client = get_llm_client(settings, role="evaluator")
    temperature = float(settings.get("eval_temperature", 0.3))

    try:
        raw = client.generate(prompt, temperature=temperature)
        return re.sub(r"<think>.*?</think>", "", raw, flags=re.DOTALL).strip()
    except Exception as exc:
        logger.error("Advice generation error: %s", exc)
        return f"Errore durante la generazione dei consigli: {exc}"
