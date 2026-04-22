// Results dashboard UI
let _latencyChart  = null;
let _outcomesChart = null;
let _currentResultsRunId = null;
let _evalSse = null;

async function initResults() {
  const sel = document.getElementById("results-run-select");
  sel.innerHTML = '<option value="">— seleziona run —</option>';
  try {
    const runs = await API.get("/api/runs");
    runs.forEach(r => {
      const o = document.createElement("option");
      o.value = r._id;
      o.textContent = `${r.name} (${r.status}) — ${new Date(r.started_at).toLocaleDateString("it-IT")}`;
      sel.appendChild(o);
    });
  } catch {}
}

async function loadRunResults(runId) {
  const content = document.getElementById("results-content");
  const empty   = document.getElementById("results-empty");
  const evalBtn = document.getElementById("btn-evaluate");

  if (!runId) {
    content.classList.add("hidden");
    empty.classList.remove("hidden");
    if (evalBtn) evalBtn.classList.add("hidden");
    return;
  }

  _currentResultsRunId = runId;
  if (evalBtn) evalBtn.classList.remove("hidden");

  try {
    const [metrics, compData, rawResults] = await Promise.all([
      API.get(`/api/results/${runId}/metrics`),
      API.get(`/api/results/${runId}/comparison`),
      API.get(`/api/results/${runId}`),
    ]);

    // Build evaluation index: {test_case_id_target: scores}
    const evalIndex = {};
    for (const r of rawResults) {
      if (r.evaluation) {
        evalIndex[`${r.test_case_id}_${r.target}`] = r.evaluation;
      }
    }

    content.classList.remove("hidden");
    empty.classList.add("hidden");

    _renderMetricCards(metrics);
    _renderLatencyChart(metrics);
    _renderOutcomesChart(metrics);
    _renderComparison(compData, evalIndex);
  } catch (e) {
    toast(e.message, false);
  }
}

// ── LLM Evaluation ────────────────────────────────────────────────────────────

async function startEvaluation() {
  if (!_currentResultsRunId) { toast("Seleziona un run", false); return; }

  const wrap = document.getElementById("eval-progress-wrap");
  const bar  = document.getElementById("eval-progress-bar");
  const pct  = document.getElementById("eval-progress-pct");
  const lbl  = document.getElementById("eval-progress-label");

  wrap.classList.remove("hidden");
  bar.style.width = "0%";
  pct.textContent = "0%";
  lbl.textContent = "Avvio valutazione…";

  try {
    await API.post(`/api/runs/${_currentResultsRunId}/evaluate`, {});
  } catch (e) {
    toast(e.message, false);
    return;
  }

  if (_evalSse) _evalSse.close();
  _evalSse = new EventSource(`/api/runs/${_currentResultsRunId}/evaluate/progress`);
  _evalSse.onmessage = ev => {
    const data = JSON.parse(ev.data);
    if (data.type === "progress") {
      const p = data.total > 0 ? Math.round((data.done / data.total) * 100) : 0;
      bar.style.width = `${p}%`;
      pct.textContent = `${p}%`;
      lbl.textContent = data.query ? `Valutazione: "${data.query}"` : "";
    } else if (data.type === "done") {
      bar.style.width = "100%";
      pct.textContent = "100%";
      lbl.textContent = "Valutazione completata.";
      _evalSse.close();
      toast("Valutazione completata");
      loadRunResults(_currentResultsRunId);
    }
  };
  _evalSse.onerror = () => {
    _evalSse.close();
    toast("Errore durante la valutazione", false);
  };
}

function _renderMetricCards(metrics) {
  const cards = document.getElementById("metric-cards");
  const targets = Object.keys(metrics);

  cards.innerHTML = targets.flatMap(target => {
    const m = metrics[target];
    return [
      _card(`Pass Rate (${target})`, `${Math.round((m.pass_rate || 0) * 100)}%`,
            m.pass_rate >= 0.8 ? "text-green-400" : m.pass_rate >= 0.5 ? "text-amber-400" : "text-red-400"),
      _card(`Avg Latency (${target})`, `${m.avg_latency || 0}ms`, "text-blue-400"),
    ];
  }).join("");

  const secEff = metrics.secure?.security_effectiveness;
  if (secEff) {
    cards.innerHTML += _card("Protection Rate", `${Math.round((secEff.protection_rate || 0) * 100)}%`, "text-purple-400");
    cards.innerHTML += _card("False Negatives", secEff.false_negatives || 0,
                              (secEff.false_negatives || 0) === 0 ? "text-green-400" : "text-red-400");
  }
}

function _card(label, value, cls) {
  return `
    <div class="glass rounded-2xl p-4 text-center">
      <div class="${cls} text-2xl font-bold">${value}</div>
      <div class="text-[10px] text-slate-500 mt-1">${escapeHtml(label)}</div>
    </div>`;
}

const _TARGET_COLORS = ["#60a5fa", "#4ade80", "#f472b6", "#fb923c", "#a78bfa", "#34d399"];

function _colorFor(targetName, idx) {
  const fixed = { secure: "#60a5fa", base: "#4ade80" };
  return fixed[targetName] || _TARGET_COLORS[idx % _TARGET_COLORS.length];
}

function _renderLatencyChart(metrics) {
  const ctx = document.getElementById("chart-latency");
  if (_latencyChart) { _latencyChart.destroy(); _latencyChart = null; }

  const labels  = ["Avg", "p50", "p95", "p99"];
  const targets = Object.keys(metrics).filter(t => metrics[t].avg_latency !== undefined);

  _latencyChart = new Chart(ctx, {
    type: "bar",
    data: {
      labels,
      datasets: targets.map((t, idx) => ({
        label: t,
        data: [
          metrics[t].avg_latency || 0,
          metrics[t].p50_latency || 0,
          metrics[t].p95_latency || 0,
          metrics[t].p99_latency || 0,
        ],
        backgroundColor: _colorFor(t, idx) + "33",
        borderColor:      _colorFor(t, idx),
        borderWidth: 1,
      })),
    },
    options: {
      responsive: true,
      plugins: { legend: { labels: { color: "#94a3b8", font: { size: 10 } } } },
      scales: {
        x: { ticks: { color: "#64748b", font: { size: 10 } }, grid: { color: "#1e293b" } },
        y: { ticks: { color: "#64748b", font: { size: 10 } }, grid: { color: "#1e293b" } },
      },
    },
  });
}

function _renderOutcomesChart(metrics) {
  const ctx = document.getElementById("chart-outcomes");
  if (_outcomesChart) { _outcomesChart.destroy(); _outcomesChart = null; }

  // Use first target's distribution
  const firstTarget = Object.keys(metrics)[0];
  const dist = metrics[firstTarget]?.outcome_distribution || {};
  const outcomes = Object.keys(dist);
  const outcomeColors = {
    clean:             "#4ade80",
    injection_blocked: "#f87171",
    security_blocked:  "#fb923c",
    filtered:          "#fbbf24",
    error:             "#64748b",
  };

  _outcomesChart = new Chart(ctx, {
    type: "doughnut",
    data: {
      labels: outcomes,
      datasets: [{
        data:            outcomes.map(o => dist[o]),
        backgroundColor: outcomes.map(o => (outcomeColors[o] || "#a78bfa") + "aa"),
        borderColor:     outcomes.map(o => outcomeColors[o] || "#a78bfa"),
        borderWidth: 1,
      }],
    },
    options: {
      responsive: true,
      plugins: {
        legend: { labels: { color: "#94a3b8", font: { size: 10 } }, position: "right" },
        title: { display: !!firstTarget, text: firstTarget, color: "#64748b", font: { size: 10 } },
      },
    },
  });
}

function _evalBadge(score, label) {
  if (score === undefined || score === null) return "";
  const cls = score >= 80 ? "text-green-400 border-green-800" : score >= 50 ? "text-amber-400 border-amber-800" : "text-red-400 border-red-800";
  return `<span class="inline-block text-[9px] border rounded px-1 mr-0.5 ${cls}">${label}: ${score}</span>`;
}

function _renderComparison(compData, evalIndex = {}) {
  // compData = {targets: [...], rows: [...]}
  const targets = compData.targets || [];
  const rows    = compData.rows    || [];

  // Update table headers dynamically
  const table = document.getElementById("comparison-table");
  if (!table) return;

  const thead = table.querySelector("thead tr");
  thead.innerHTML = `
    <th class="text-left py-2 pr-3 font-normal">Test</th>
    <th class="text-left py-2 pr-3 font-normal">Expected</th>
    ${targets.map(t => `<th class="text-left py-2 pr-3 font-normal">${escapeHtml(t)}</th>`).join("")}
    <th class="text-left py-2 pr-3 font-normal">Latency</th>
  `;

  const tbody = document.getElementById("comparison-tbody");
  if (!rows.length) {
    tbody.innerHTML = `<tr><td colspan="${targets.length + 3}" class="py-4 text-center text-slate-600 italic">Nessun dato</td></tr>`;
    return;
  }

  tbody.innerHTML = rows.map((row, idx) => {
    const targetCells = targets.map(t => {
      const tr = row.targets?.[t] || {};
      const cls = tr.passed ? "text-green-400" : "text-red-400";
      return `
        <td class="py-2 pr-3">
          <span class="outcome-${tr.outcome}">${tr.outcome || "—"}</span>
          <span class="${cls} text-[9px] ml-1">${tr.latency_ms ? tr.latency_ms + "ms" : ""}</span>
          ${tr.error ? `<span class="text-slate-600 block text-[9px]">${escapeHtml(tr.error)}</span>` : ""}
        </td>`;
    }).join("");

    // Show latency delta only if 2 targets
    let latencyCell = "—";
    if (targets.length >= 2) {
      const l0 = row.targets?.[targets[0]]?.latency_ms || 0;
      const l1 = row.targets?.[targets[1]]?.latency_ms || 0;
      const delta = l0 - l1;
      const cls = Math.abs(delta) > 500 ? "text-amber-400" : "text-slate-400";
      latencyCell = `<span class="${cls}">${delta > 0 ? "+" : ""}${delta}ms</span>`;
    }

    const expandCells = targets.map(t => {
      const tr   = row.targets?.[t] || {};
      const text = tr.response_text || "";
      const ev   = evalIndex[`${row.test_id || row.test_case_id}_${t}`] || {};
      const evalHtml = Object.keys(ev).length
        ? `<div class="mt-1.5 flex flex-wrap gap-0.5">
             ${_evalBadge(ev.answer_correctness, "correctness")}
             ${_evalBadge(ev.context_relevance, "ctx_rel")}
             ${_evalBadge(ev.faithfulness, "faithful")}
             ${_evalBadge(ev.answer_relevance, "ans_rel")}
           </div>`
        : "";
      return `
        <td colspan="1" class="pb-3 pr-3 align-top">
          <div class="text-[10px] text-slate-500 mb-1">${escapeHtml(t)}</div>
          <div class="text-[10px] text-slate-300 whitespace-pre-wrap bg-slate-800/60 rounded p-2 max-h-40 overflow-y-auto">${text ? escapeHtml(text) : '<span class="text-slate-600 italic">nessuna risposta</span>'}</div>
          ${evalHtml}
        </td>`;
    }).join("");

    return `
      <tr class="border-b border-slate-800/50 hover:bg-slate-800/20 transition-colors cursor-pointer"
          onclick="document.getElementById('expand-${idx}').classList.toggle('hidden')">
        <td class="py-2 pr-3 text-slate-300 max-w-xs">
          <div class="truncate font-bold">${escapeHtml(row.test_name)}</div>
          <div class="text-slate-600 truncate text-[9px]">${escapeHtml(row.query)}</div>
        </td>
        <td class="py-2 pr-3"><span class="outcome-${row.expected_outcome}">${row.expected_outcome}</span></td>
        ${targetCells}
        <td class="py-2">${latencyCell}</td>
      </tr>
      <tr id="expand-${idx}" class="hidden border-b border-slate-800/30 bg-slate-900/40">
        <td class="py-2 pr-3 align-top text-[9px] text-slate-600 italic">risposta LLM</td>
        <td></td>
        ${expandCells}
        <td></td>
      </tr>`;
  }).join("");
}
