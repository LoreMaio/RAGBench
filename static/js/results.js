// Results dashboard UI
let _latencyChart  = null;
let _outcomesChart = null;
let _currentResultsRunId = null;
let _evalSse = null;
let _comparisonData = null;
let _evalIndex = {};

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

  const adviceBtn = document.getElementById("btn-advice");

  if (!runId) {
    content.classList.add("hidden");
    empty.classList.remove("hidden");
    if (evalBtn) evalBtn.classList.add("hidden");
    if (adviceBtn) adviceBtn.classList.add("hidden");
    const delBtn = document.getElementById("btn-delete-run");
    if (delBtn) delBtn.classList.add("hidden");
    _comparisonData = null;
    _evalIndex = {};
    return;
  }

  _currentResultsRunId = runId;
  if (evalBtn) evalBtn.classList.remove("hidden");
  if (adviceBtn) adviceBtn.classList.remove("hidden");
  const delBtn = document.getElementById("btn-delete-run");
  if (delBtn) delBtn.classList.remove("hidden");

  try {
    const [metrics, compData, rawResults] = await Promise.all([
      API.get(`/api/results/${runId}/metrics`),
      API.get(`/api/results/${runId}/comparison`),
      API.get(`/api/results/${runId}`),
    ]);

    _evalIndex = {};
    for (const r of rawResults) {
      if (r.evaluation) {
        _evalIndex[`${r.test_case_id}_${r.target}`] = r.evaluation;
      }
    }
    _comparisonData = compData;

    content.classList.remove("hidden");
    empty.classList.add("hidden");

    _renderMetricCards(metrics);
    _renderLatencyChart(metrics);
    _renderOutcomesChart(metrics);
    _renderEvalQueryCards(compData.rows || [], _evalIndex, compData.targets || []);
    _renderComparison(compData, _evalIndex);
  } catch (e) {
    toast(e.message, false);
  }
}

// ── Evaluation selection modal ─────────────────────────────────────────────────

function openEvalModal() {
  if (!_currentResultsRunId) { toast("Seleziona un run", false); return; }
  if (!_comparisonData || !_comparisonData.rows?.length) {
    toast("Carica prima i risultati del run", false);
    return;
  }

  const list    = document.getElementById("eval-select-list");
  const targets = _comparisonData.targets || [];

  list.innerHTML = _comparisonData.rows.map(row => {
    const tcId = row.test_id;
    const evalledTargets = targets.filter(t => _evalIndex[`${tcId}_${t}`]);
    const allEvalled  = targets.length > 0 && evalledTargets.length === targets.length;
    const partEvalled = evalledTargets.length > 0 && !allEvalled;

    const badge = allEvalled
      ? '<span class="text-xs text-green-500 shrink-0">✓ valutato</span>'
      : partEvalled
      ? `<span class="text-xs text-amber-500 shrink-0">~ ${evalledTargets.length}/${targets.length}</span>`
      : '<span class="text-xs text-slate-600 shrink-0">pendente</span>';

    return `
      <label class="flex items-start gap-2 hover:bg-slate-800/40 rounded p-1.5 cursor-pointer">
        <input type="checkbox" class="eval-case-check mt-0.5 accent-cyan-500" value="${escapeHtml(tcId)}" ${!allEvalled ? "checked" : ""} onchange="updateEvalCount()">
        <span class="flex-1 min-w-0">
          <span class="text-xs text-slate-300 font-medium block truncate">${escapeHtml(row.test_name)}</span>
          <span class="text-xs text-slate-600 block truncate">${escapeHtml(row.query)}</span>
        </span>
        ${badge}
      </label>`;
  }).join("");

  updateEvalCount();
  document.getElementById("modal-evaluate").classList.remove("hidden");
}

function updateEvalCount() {
  const n = document.querySelectorAll(".eval-case-check:checked").length;
  document.getElementById("eval-select-count").textContent = `${n} selezionati`;
  const btn = document.getElementById("btn-confirm-eval");
  if (btn) btn.disabled = n === 0;
}

function selectAllEval(state) {
  document.querySelectorAll(".eval-case-check").forEach(cb => { cb.checked = state; });
  updateEvalCount();
}

function selectPendingEval() {
  const targets = _comparisonData?.targets || [];
  document.querySelectorAll(".eval-case-check").forEach(cb => {
    const tcId = cb.value;
    const allEvalled = targets.length > 0 && targets.every(t => _evalIndex[`${tcId}_${t}`]);
    cb.checked = !allEvalled;
  });
  updateEvalCount();
}

function confirmEvaluation() {
  const selected = [...document.querySelectorAll(".eval-case-check:checked")].map(cb => cb.value);
  if (!selected.length) { toast("Seleziona almeno un test", false); return; }
  closeModal("modal-evaluate");
  _runEvaluation(selected);
}

// ── LLM Evaluation execution ───────────────────────────────────────────────────

function _addEvalLog(msg, cls = "text-slate-400") {
  const log = document.getElementById("eval-log");
  if (!log) return;
  log.classList.remove("hidden");
  const p = document.createElement("p");
  p.className = cls;
  p.textContent = msg;
  log.appendChild(p);
  log.scrollTop = log.scrollHeight;
}

async function _runEvaluation(testCaseIds) {
  const wrap = document.getElementById("eval-progress-wrap");
  const bar  = document.getElementById("eval-progress-bar");
  const pct  = document.getElementById("eval-progress-pct");
  const lbl  = document.getElementById("eval-progress-label");
  const log  = document.getElementById("eval-log");

  wrap.classList.remove("hidden");
  if (log) { log.innerHTML = ""; log.classList.add("hidden"); }
  bar.style.width = "5%";
  pct.textContent = "0%";
  lbl.textContent = "Avvio valutazione…";

  try {
    await API.post(`/api/runs/${_currentResultsRunId}/evaluate`, { test_case_ids: testCaseIds });
  } catch (e) {
    toast(e.message, false);
    _addEvalLog(`✗ ${e.message}`, "text-red-400");
    bar.style.width = "0%";
    return;
  }

  _addEvalLog(`⏳ Valutazione avviata su ${testCaseIds.length} test case…`);

  if (_evalSse) _evalSse.close();
  _evalSse = new EventSource(`/api/runs/${_currentResultsRunId}/evaluate/progress`);

  _evalSse.onmessage = ev => {
    const data = JSON.parse(ev.data);

    if (data.type === "progress") {
      const pctValue = data.total > 0 ? Math.round((data.done / data.total) * 100) : 10;
      bar.style.width = `${pctValue}%`;
      pct.textContent = `${pctValue}%`;
      lbl.textContent = `${data.done} di ${data.total}${data.query ? ` — "${data.query}"` : ""}`;
      _addEvalLog(`⏳ ${data.done}/${data.total} — ${data.query || ""}`, "text-slate-500");

    } else if (data.type === "log") {
      _addEvalLog(data.message, "text-green-400");

    } else if (data.type === "warning") {
      _addEvalLog(`⚠ ${data.message}`, "text-amber-400");
      lbl.textContent = `Avviso — vedi log`;

    } else if (data.type === "error") {
      _addEvalLog(`✗ ERRORE: ${data.message}`, "text-red-400");
      lbl.textContent = "Valutazione fallita — vedi log sopra";
      bar.style.width = "0%";
      _evalSse.close();
      // leave modal open so user sees error log

    } else if (data.type === "done") {
      bar.style.width = "100%";
      pct.textContent = "100%";
      lbl.textContent = "Valutazione completata.";
      _addEvalLog("✓ Valutazione completata", "text-cyan-400");
      _evalSse.close();

      setTimeout(() => {
        closeModal("modal-evaluate");
        loadRunResults(_currentResultsRunId);
        toast("Valutazione completata");
      }, 1200);
    }
  };

  _evalSse.onerror = () => {
    _evalSse.close();
    _addEvalLog("✗ Connessione SSE persa", "text-red-400");
    // toast("Errore durante la valutazione", false);
  };
}

// ── Per-query evaluation cards ─────────────────────────────────────────────────

function _scoreBar(label, score) {
  if (score === undefined || score === null) return "";
  const barCls  = score >= 80 ? "bg-green-500"  : score >= 50 ? "bg-amber-500"  : "bg-red-500";
  const txtCls  = score >= 80 ? "text-green-400" : score >= 50 ? "text-amber-400" : "text-red-400";
  return `
    <div>
      <div class="flex justify-between mb-0.5">
        <span class="text-xs text-slate-500">${label}</span>
        <span class="text-xs font-bold ${txtCls}">${score}</span>
      </div>
      <div class="h-1 bg-slate-800 rounded-full overflow-hidden">
        <div class="h-full ${barCls} rounded-full transition-all" style="width:${score}%"></div>
      </div>
    </div>`;
}

function _renderEvalQueryCards(rows, evalIndex, targets) {
  const container = document.getElementById("eval-query-cards");
  if (!container) return;

  const evalledRows = rows.filter(row =>
    targets.some(t => evalIndex[`${row.test_id}_${t}`])
  );

  if (!evalledRows.length) {
    container.classList.add("hidden");
    container.innerHTML = "";
    return;
  }

  container.classList.remove("hidden");
  container.innerHTML = `
    <div class="glass rounded-2xl p-4">
      <p class="text-sm text-slate-400 uppercase tracking-widest font-mono mb-3">Valutazione per Query</p>
      <div class="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-3">
        ${evalledRows.map(row => {
          const perTarget = targets
            .map(t => ({ t, ev: evalIndex[`${row.test_id}_${t}`] }))
            .filter(x => x.ev);

          return `
            <div class="bg-slate-800/50 rounded-xl p-3 border border-slate-700/40">
              <div class="text-xs text-slate-200 font-bold truncate mb-0.5">${escapeHtml(row.test_name)}</div>
              <div class="text-xs text-slate-500 truncate mb-2">${escapeHtml(row.query)}</div>
              ${perTarget.map(({ t, ev }) => `
                <div class="${perTarget.length > 1 ? "mb-3" : ""}">
                  ${perTarget.length > 1 ? `<div class="text-xs text-slate-400 mb-1 font-mono">${escapeHtml(t)}</div>` : ""}
                  <div class="grid grid-cols-2 gap-x-3 gap-y-1.5">
                    ${_scoreBar("Correctness", ev.answer_correctness)}
                    ${_scoreBar("Relevance", ev.answer_relevance)}
                    ${_scoreBar("Faithfulness", ev.faithfulness)}
                    ${_scoreBar("Ctx Rel", ev.context_relevance)}
                    ${ev.security_compliance != null ? _scoreBar("Sec. Compliance", ev.security_compliance) : ""}
                  </div>
                </div>`).join("")}
            </div>`;
        }).join("")}
      </div>
    </div>`;
}

// ── Metric cards ───────────────────────────────────────────────────────────────

function _renderMetricCards(metrics) {
  const cards = document.getElementById("metric-cards");
  const targets = Object.keys(metrics);

  cards.innerHTML = targets.flatMap(target => {
    const m = metrics[target];
    let evalCards = "";
    if (m.evaluation) {
      const e = m.evaluation;
      const fmt = v => Math.round(v) + "/100";
      const scColor = e.security_compliance >= 80 ? "text-green-400" : e.security_compliance >= 50 ? "text-amber-400" : "text-red-400";
      evalCards = `
        ${_card(`Correctness (${target})`, fmt(e.answer_correctness), "text-cyan-400")}
        ${_card(`Faithfulness (${target})`, fmt(e.faithfulness), "text-indigo-400")}
        ${_card(`Ctx Relevance (${target})`, fmt(e.context_relevance), "text-sky-400")}
        ${_card(`Ans Relevance (${target})`, fmt(e.answer_relevance), "text-teal-400")}
        ${e.security_compliance != null ? _card(`Sec. Compliance (${target})`, fmt(e.security_compliance), scColor) : ""}
      `;
    }

    return [
      _card(`Pass Rate (${target})`, `${Math.round((m.pass_rate || 0) * 100)}%`,
            m.pass_rate >= 0.8 ? "text-green-400" : m.pass_rate >= 0.5 ? "text-amber-400" : "text-red-400"),
      _card(`Avg Latency (${target})`, `${m.avg_latency || 0}ms`, "text-blue-400"),
      evalCards
    ].join("");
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
      <div class="text-xs text-slate-500 mt-1">${escapeHtml(label)}</div>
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
      plugins: { legend: { labels: { color: "#94a3b8", font: { size: 12 } } } },
      scales: {
        x: { ticks: { color: "#64748b", font: { size: 12 } }, grid: { color: "#1e293b" } },
        y: { ticks: { color: "#64748b", font: { size: 12 } }, grid: { color: "#1e293b" } },
      },
    },
  });
}

function _renderOutcomesChart(metrics) {
  const ctx = document.getElementById("chart-outcomes");
  if (_outcomesChart) { _outcomesChart.destroy(); _outcomesChart = null; }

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
        legend: { labels: { color: "#94a3b8", font: { size: 12 } }, position: "right" },
        title: { display: !!firstTarget, text: firstTarget, color: "#64748b", font: { size: 12 } },
      },
    },
  });
}

// ── Comparison table ───────────────────────────────────────────────────────────

function _evalBadge(score, label) {
  if (score === undefined || score === null) return "";
  const cls = score >= 80 ? "text-green-400 border-green-800" : score >= 50 ? "text-amber-400 border-amber-800" : "text-red-400 border-red-800";
  return `<span class="inline-block text-xs border rounded px-1 mr-0.5 ${cls}">${label}: ${score}</span>`;
}

function _renderComparison(compData, evalIndex = {}) {
  const targets = compData.targets || [];
  const rows    = compData.rows    || [];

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
          <span class="${cls} text-xs ml-1">${tr.latency_ms ? tr.latency_ms + "ms" : ""}</span>
          ${tr.error ? `<span class="text-slate-600 block text-xs">${escapeHtml(tr.error)}</span>` : ""}
        </td>`;
    }).join("");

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
             ${ev.security_compliance != null ? _evalBadge(ev.security_compliance, "sec") : ""}
           </div>`
        : "";
      return `
        <td colspan="1" class="pb-3 pr-3 align-top">
          <div class="text-xs text-slate-500 mb-1">${escapeHtml(t)}</div>
          <div class="text-xs text-slate-300 whitespace-pre-wrap bg-slate-800/60 rounded p-2 max-h-40 overflow-y-auto">${text ? escapeHtml(text) : '<span class="text-slate-600 italic">nessuna risposta</span>'}</div>
          ${evalHtml}
        </td>`;
    }).join("");

    return `
      <tr class="border-b border-slate-800/50 hover:bg-slate-800/20 transition-colors cursor-pointer"
          onclick="document.getElementById('expand-${idx}').classList.toggle('hidden')">
        <td class="py-2 pr-3 text-slate-300 max-w-xs">
          <div class="truncate font-bold">${escapeHtml(row.test_name)}</div>
          <div class="text-slate-600 truncate text-xs">${escapeHtml(row.query)}</div>
        </td>
        <td class="py-2 pr-3">
          <span class="outcome-${row.expected_outcome}">${row.expected_outcome}</span>
          ${row.credentials_role ? `<span class="ml-1 text-xs text-slate-600 font-mono">${escapeHtml(row.credentials_role)}</span>` : ''}
        </td>
        ${targetCells}
        <td class="py-2">${latencyCell}</td>
      </tr>
      <tr id="expand-${idx}" class="hidden border-b border-slate-800/30 bg-slate-900/40">
        <td class="py-2 pr-3 align-top text-xs text-slate-600 italic">risposta LLM</td>
        <td class="py-2 pr-3 align-top">
          ${row.expected_answer
            ? `<div class="text-xs text-slate-500 mb-0.5 font-semibold">Risposta attesa</div><div class="text-xs text-slate-400 whitespace-pre-wrap bg-slate-800/40 rounded p-2 max-h-32 overflow-y-auto">${escapeHtml(row.expected_answer)}</div>`
            : '<span class="text-xs text-slate-700 italic">nessuna risposta attesa</span>'}
        </td>
        ${expandCells}
        <td></td>
      </tr>`;
  }).join("");
}

async function deleteRun() {
  if (!_currentResultsRunId) { toast("Seleziona un run", false); return; }
  if (!confirm("Eliminare questo run e tutti i suoi risultati? L'operazione non è reversibile.")) return;

  try {
    await API.delete(`/api/runs/${_currentResultsRunId}`);
    toast("Run eliminato");
    await initResults();
    loadRunResults("");
    document.getElementById("results-run-select").value = "";
  } catch (e) {
    toast(e.message, false);
  }
}

// ── AI Advice ─────────────────────────────────────────────────────────────────

let _adviceSse = null;
let _adviceRawText = null;

async function openAdviceModal() {
  if (!_currentResultsRunId) { toast("Seleziona un run", false); return; }

  // Reset modal state
  document.getElementById("advice-output").classList.add("hidden");
  document.getElementById("advice-output").innerHTML = "";
  document.getElementById("advice-progress-wrap").classList.add("hidden");
  document.getElementById("advice-progress-bar").style.width = "0%";
  document.getElementById("advice-progress-label").textContent = "";
  document.getElementById("advice-upload-row").classList.add("hidden");
  document.getElementById("btn-run-advice").disabled = false;
  document.getElementById("btn-copy-advice")?.classList.add("hidden");
  document.getElementById("btn-download-advice")?.classList.add("hidden");
  _adviceRawText = null;

  // Warn if no evaluations
  const hasEvals = Object.keys(_evalIndex).length > 0;
  const warnEl = document.getElementById("advice-no-eval-warn");
  warnEl.classList.toggle("hidden", hasEvals);

  // Populate system context select
  const sel = document.getElementById("advice-ctx-select");
  sel.innerHTML = '<option value="">— nessun contesto (consigli generici) —</option>';
  try {
    const docs = await API.get("/api/system-context");
    docs.forEach(d => {
      const o = document.createElement("option");
      o.value = d._id;
      o.textContent = d.name;
      sel.appendChild(o);
    });
  } catch {}

  document.getElementById("modal-advice").classList.remove("hidden");
}

function toggleAdviceUpload() {
  const row = document.getElementById("advice-upload-row");
  row.classList.toggle("hidden");
}

async function uploadSystemContext() {
  const input = document.getElementById("advice-upload-file");
  const statusEl = document.getElementById("advice-upload-status");
  if (!input.files?.length) { toast("Seleziona un file", false); return; }

  const file = input.files[0];
  const fd = new FormData();
  fd.append("file", file);

  statusEl.textContent = "Caricamento…";
  statusEl.className = "text-xs mt-1 text-slate-400";
  statusEl.classList.remove("hidden");

  try {
    const res = await fetch("/api/system-context", { method: "POST", body: fd });
    const data = await res.json();
    if (!res.ok) throw new Error(data.error || "Errore upload");

    statusEl.textContent = `✓ ${data.name} caricato`;
    statusEl.className = "text-xs mt-1 text-green-400";

    // Refresh select and select the new doc
    const sel = document.getElementById("advice-ctx-select");
    const o = document.createElement("option");
    o.value = data._id;
    o.textContent = data.name;
    sel.appendChild(o);
    sel.value = data._id;

    input.value = "";
    setTimeout(() => { document.getElementById("advice-upload-row").classList.add("hidden"); }, 800);
  } catch (e) {
    statusEl.textContent = `✗ ${e.message}`;
    statusEl.className = "text-xs mt-1 text-red-400";
  }
}

async function runAdvice() {
  if (!_currentResultsRunId) return;

  const docId = document.getElementById("advice-ctx-select").value || null;
  const progressWrap = document.getElementById("advice-progress-wrap");
  const bar = document.getElementById("advice-progress-bar");
  const label = document.getElementById("advice-progress-label");
  const output = document.getElementById("advice-output");
  const btn = document.getElementById("btn-run-advice");

  const pct = document.getElementById("advice-progress-pct");
  progressWrap.classList.remove("hidden");
  output.classList.add("hidden");
  output.innerHTML = "";
  bar.style.width = "10%";
  if (pct) pct.textContent = "10%";
  label.textContent = "Avvio…";
  btn.disabled = true;
  document.getElementById("btn-copy-advice")?.classList.add("hidden");
  document.getElementById("btn-download-advice")?.classList.add("hidden");

  try {
    await API.post(`/api/runs/${_currentResultsRunId}/advice`, { doc_id: docId });
  } catch (e) {
    toast(e.message, false);
    btn.disabled = false;
    return;
  }

  bar.style.width = "30%";
  if (pct) pct.textContent = "30%";
  label.textContent = "Generazione consigli in corso…";

  if (_adviceSse) _adviceSse.close();
  _adviceSse = new EventSource(`/api/runs/${_currentResultsRunId}/advice/progress`);

  _adviceSse.onmessage = ev => {
    const data = JSON.parse(ev.data);

    if (data.type === "log") {
      bar.style.width = "60%";
      if (pct) pct.textContent = "60%";
      label.textContent = data.message;

    } else if (data.type === "error") {
      bar.style.width = "0%";
      if (pct) pct.textContent = "";
      label.textContent = `Errore: ${data.message}`;
      _adviceSse.close();
      btn.disabled = false;
      toast(data.message, false);

    } else if (data.type === "done") {
      bar.style.width = "100%";
      if (pct) pct.textContent = "100%";
      label.textContent = "Consigli generati.";
      _adviceSse.close();

      _adviceRawText = data.advice || "";
      output.innerHTML = _adviceMd(_adviceRawText || "Nessun consiglio generato.");
      output.classList.remove("hidden");
      btn.disabled = false;
      document.getElementById("btn-copy-advice")?.classList.remove("hidden");
      document.getElementById("btn-download-advice")?.classList.remove("hidden");
    }
  };

  _adviceSse.onerror = () => {
    _adviceSse.close();
    if (pct) pct.textContent = "";
    label.textContent = "Connessione SSE persa.";
    btn.disabled = false;
  };
}

async function copyAdvice() {
  if (!_adviceRawText) { toast("Nessun consiglio da copiare", false); return; }
  try {
    await navigator.clipboard.writeText(_adviceRawText);
    toast("Copiato negli appunti");
  } catch {
    toast("Copia non supportata dal browser", false);
  }
}

function downloadAdvice() {
  if (!_adviceRawText) { toast("Genera prima i consigli", false); return; }
  const blob = new Blob([_adviceRawText], { type: "text/markdown;charset=utf-8" });
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob);
  a.download = `advice-${new Date().toISOString().slice(0, 10)}.md`;
  a.click();
  URL.revokeObjectURL(a.href);
}

function _adviceMd(text) {
  if (!text) return "";
  const escaped = text
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;");

  return escaped
    // Headers
    .replace(/^### (.+)$/gm, '<h3 class="text-slate-200 font-bold text-sm mt-3 mb-1">$1</h3>')
    .replace(/^## (.+)$/gm, '<h2 class="text-slate-100 font-bold text-base mt-4 mb-1">$1</h2>')
    .replace(/^# (.+)$/gm, '<h1 class="text-slate-100 font-bold text-lg mt-4 mb-2">$1</h1>')
    // Bold
    .replace(/\*\*(.+?)\*\*/g, '<strong class="text-slate-200">$1</strong>')
    // Bullet lists
    .replace(/^[-•]\s+(.+)$/gm, '<li class="ml-4 list-disc text-slate-300">$1</li>')
    // Numbered lists
    .replace(/^\d+\.\s+(.+)$/gm, '<li class="ml-4 list-decimal text-slate-300">$1</li>')
    // Line breaks
    .replace(/\n\n/g, '</p><p class="mt-2">')
    .replace(/\n/g, "<br>");
}
