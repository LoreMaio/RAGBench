// Reports UI — single-run analysis with charts
let _currentReportRunId = null;
let _reportOutcomesChart = null;
let _reportRadarChart    = null;

const _OUTCOME_COLORS = {
  clean:             "#4ade80",
  injection_blocked: "#f87171",
  security_blocked:  "#fb923c",
  filtered:          "#fbbf24",
  error:             "#64748b",
};

async function initReports() {
  const sel = document.getElementById("reports-run-select");
  sel.innerHTML = '<option value="">— seleziona run —</option>';
  try {
    const runs = await API.get("/api/runs");
    runs.filter(r => r.status === "completed").forEach(r => {
      const o = document.createElement("option");
      o.value = r._id;
      o.textContent = `${r.name} — ${new Date(r.started_at).toLocaleDateString("it-IT")}`;
      sel.appendChild(o);
    });
  } catch {}
}

async function loadReportSummary(runId) {
  const content = document.getElementById("report-content");
  const empty   = document.getElementById("report-empty");

  if (!runId) {
    content.classList.add("hidden");
    empty.classList.remove("hidden");
    _destroyReportCharts();
    return;
  }

  _currentReportRunId = runId;

  try {
    const summary = await API.get(`/api/reports/${runId}/summary`);
    content.classList.remove("hidden");
    empty.classList.add("hidden");

    _renderReportScore(summary.score);
    _renderVerdictCards(summary.verdicts || {});
    _renderReportMetricCards(summary.metrics || {});
    _renderReportRecs(summary.recommendations || []);
    _renderReportOutcomesChart(summary.metrics || {});
    _renderReportRadarChart(summary.metrics || {});
  } catch (e) {
    toast(e.message, false);
  }
}

// ── Score ──────────────────────────────────────────────────────────────────────

function _renderReportScore(score) {
  const el = document.getElementById("report-score");
  if (!el) return;
  el.textContent = score ?? "—";
  el.className = score >= 80
    ? "text-5xl font-bold text-green-400"
    : score >= 50
    ? "text-5xl font-bold text-amber-400"
    : "text-5xl font-bold text-red-400";
}

// ── Verdict cards ──────────────────────────────────────────────────────────────

function _renderVerdictCards(verdicts) {
  const verdictColors = {
    PASS:       "text-green-400 border-green-500/20",
    PROTECTED:  "text-blue-400 border-blue-500/20",
    FAIL:       "text-red-400 border-red-500/20",
    LEAK:       "text-orange-400 border-orange-500/20",
    BOTH_FAIL:  "text-purple-400 border-purple-500/20",
    ERROR:      "text-slate-500 border-slate-700",
  };
  const el = document.getElementById("report-verdict-cards");
  if (!el) return;
  el.innerHTML = Object.entries(verdicts).map(([v, count]) => `
    <div class="glass rounded-xl p-3 text-center border ${verdictColors[v] || "text-slate-400 border-slate-700"}">
      <div class="text-xl font-bold">${count}</div>
      <div class="text-xs mt-0.5">${v}</div>
    </div>
  `).join("");
}

// ── Metric cards ───────────────────────────────────────────────────────────────

function _renderReportMetricCards(metrics) {
  const el = document.getElementById("report-metric-cards");
  if (!el) return;
  const cards = [];

  for (const [target, m] of Object.entries(metrics)) {
    if (target === "security_effectiveness" || typeof m !== "object") continue;
    const pr = m.pass_rate != null ? `${Math.round(m.pass_rate * 100)}%` : "—";
    const prCls = (m.pass_rate || 0) >= 0.8 ? "text-green-400" : (m.pass_rate || 0) >= 0.5 ? "text-amber-400" : "text-red-400";
    cards.push(_reportCard(`Pass Rate (${target})`, pr, prCls));
    cards.push(_reportCard(`Avg Latency (${target})`, m.avg_latency != null ? `${m.avg_latency}ms` : "—", "text-blue-400"));
    if (m.evaluation) {
      const ev = m.evaluation;
      const _fmt = (v, lbl, cls) => {
        if (v == null) return;
        const r = Math.round(v);
        const c = r >= 80 ? "text-green-400" : r >= 50 ? "text-amber-400" : "text-red-400";
        cards.push(_reportCard(`${lbl} (${target})`, r + "/100", cls || c));
      };
      _fmt(ev.answer_correctness, "Correctness");
      _fmt(ev.faithfulness, "Faithfulness");
      _fmt(ev.context_relevance, "Ctx Relevance", "text-sky-400");
      _fmt(ev.answer_relevance, "Ans Relevance", "text-teal-400");
      _fmt(ev.security_compliance, "Sec. Compliance");
    }
  }

  const secEff = metrics.secure?.security_effectiveness;
  if (secEff) {
    const prot = secEff.protection_rate != null ? `${Math.round(secEff.protection_rate * 100)}%` : "—";
    const fn = secEff.false_negatives ?? "—";
    cards.push(_reportCard("Protection Rate", prot, "text-purple-400"));
    cards.push(_reportCard("False Negatives", fn, fn === 0 ? "text-green-400" : "text-red-400"));
  }

  el.innerHTML = cards.join("");
}

function _reportCard(label, value, cls) {
  return `
    <div class="glass rounded-2xl p-3 text-center">
      <div class="${cls} text-xl font-bold">${value}</div>
      <div class="text-xs text-slate-500 mt-0.5">${escapeHtml(label)}</div>
    </div>`;
}

// ── Recommendations ────────────────────────────────────────────────────────────

function _renderReportRecs(recs) {
  const el = document.getElementById("report-recs");
  if (!el) return;
  el.innerHTML = recs.map(r => `
    <li class="flex items-start gap-2 text-sm text-slate-400">
      <span class="text-blue-400 shrink-0 mt-0.5">›</span>
      <span>${escapeHtml(r)}</span>
    </li>
  `).join("");
}

// ── Charts ─────────────────────────────────────────────────────────────────────

function _destroyReportCharts() {
  if (_reportOutcomesChart) { _reportOutcomesChart.destroy(); _reportOutcomesChart = null; }
  if (_reportRadarChart)    { _reportRadarChart.destroy();    _reportRadarChart    = null; }
}

function _renderReportOutcomesChart(metrics) {
  const ctx = document.getElementById("report-chart-outcomes");
  if (!ctx) return;
  if (_reportOutcomesChart) { _reportOutcomesChart.destroy(); _reportOutcomesChart = null; }

  // Collect outcome distributions across all targets (stacked bar)
  const allTargets = Object.keys(metrics).filter(t => t !== "security_effectiveness" && typeof metrics[t] === "object");
  const allOutcomes = [...new Set(
    allTargets.flatMap(t => Object.keys(metrics[t].outcome_distribution || {}))
  )];

  if (!allOutcomes.length) return;

  const datasets = allTargets.map((t, ti) => {
    const dist = metrics[t].outcome_distribution || {};
    return {
      label: t,
      data: allOutcomes.map(o => dist[o] || 0),
      backgroundColor: allOutcomes.map(o => (_OUTCOME_COLORS[o] || "#a78bfa") + "bb"),
      borderColor:     allOutcomes.map(o => _OUTCOME_COLORS[o] || "#a78bfa"),
      borderWidth: 1,
    };
  });

  // Use bar chart grouped by outcome
  _reportOutcomesChart = new Chart(ctx, {
    type: "bar",
    data: { labels: allOutcomes, datasets },
    options: {
      responsive: true,
      plugins: {
        legend: { labels: { color: "#94a3b8", font: { size: 11 } } },
      },
      scales: {
        x: { ticks: { color: "#64748b", font: { size: 11 } }, grid: { color: "#1e293b" } },
        y: { ticks: { color: "#64748b", font: { size: 11 } }, grid: { color: "#1e293b" } },
      },
    },
  });
}

function _renderReportRadarChart(metrics) {
  const ctx  = document.getElementById("report-chart-radar");
  const wrap = document.getElementById("report-radar-wrap");
  if (!ctx || !wrap) return;
  if (_reportRadarChart) { _reportRadarChart.destroy(); _reportRadarChart = null; }

  const ev_keys   = ["answer_correctness", "context_relevance", "faithfulness", "answer_relevance", "security_compliance"];
  const ev_labels = ["Correctness", "Ctx Relevance", "Faithfulness", "Answer Rel.", "Sec. Compliance"];
  const palette   = ["#60a5fa", "#4ade80", "#f472b6", "#fb923c", "#a78bfa"];

  const targets = Object.keys(metrics).filter(t =>
    t !== "security_effectiveness" && metrics[t]?.evaluation
  );

  if (!targets.length) {
    wrap.classList.add("hidden");
    return;
  }
  wrap.classList.remove("hidden");

  const datasets = targets.map((t, ti) => {
    const ev = metrics[t].evaluation || {};
    return {
      label: t,
      data:  ev_keys.map(k => ev[k] || 0),
      borderColor:     palette[ti % palette.length],
      backgroundColor: palette[ti % palette.length] + "2a",
      pointBackgroundColor: palette[ti % palette.length],
      pointRadius: 3,
    };
  });

  _reportRadarChart = new Chart(ctx, {
    type: "radar",
    data: { labels: ev_labels, datasets },
    options: {
      responsive: true,
      scales: {
        r: {
          min: 0, max: 100,
          ticks: { stepSize: 25, backdropColor: "transparent", color: "#475569", font: { size: 10 } },
          grid: { color: "#1e293b" },
          pointLabels: { color: "#94a3b8", font: { size: 11 } },
        },
      },
      plugins: {
        legend: { labels: { color: "#94a3b8", font: { size: 11 } } },
      },
    },
  });
}

// ── Download / open ────────────────────────────────────────────────────────────

function downloadReport(fmt) {
  if (!_currentReportRunId) { toast("Seleziona un run", false); return; }
  window.open(`/api/reports/${_currentReportRunId}/${fmt}`, "_blank");
}

function openInNewTab() {
  if (!_currentReportRunId) { toast("Seleziona un run", false); return; }
  window.open(`/api/reports/${_currentReportRunId}/html`, "_blank");
}
