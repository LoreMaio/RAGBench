// Reports UI
let _currentReportRunId = null;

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
    return;
  }

  _currentReportRunId = runId;

  try {
    const summary = await API.get(`/api/reports/${runId}/summary`);
    content.classList.remove("hidden");
    empty.classList.add("hidden");

    // Score
    document.getElementById("report-score").textContent = summary.score;

    // Verdict cards
    const verdictColors = {
      PASS:       "text-green-400 border-green-500/20",
      PROTECTED:  "text-blue-400 border-blue-500/20",
      FAIL:       "text-red-400 border-red-500/20",
      LEAK:       "text-orange-400 border-orange-500/20",
      BOTH_FAIL:  "text-purple-400 border-purple-500/20",
      ERROR:      "text-slate-500 border-slate-700",
    };
    const cardsEl = document.getElementById("report-verdict-cards");
    cardsEl.innerHTML = Object.entries(summary.verdicts || {}).map(([v, count]) => `
      <div class="glass rounded-xl p-3 text-center border ${verdictColors[v] || "text-slate-400 border-slate-700"}">
        <div class="text-xl font-bold">${count}</div>
        <div class="text-[9px] mt-0.5">${v}</div>
      </div>
    `).join("");

    // Recommendations
    const recsEl = document.getElementById("report-recs");
    recsEl.innerHTML = (summary.recommendations || []).map(r => `
      <li class="flex items-start gap-2 text-[11px] text-slate-400">
        <span class="text-blue-400 shrink-0 mt-0.5">›</span>
        <span>${escapeHtml(r)}</span>
      </li>
    `).join("");

  } catch (e) {
    toast(e.message, false);
  }
}

function downloadReport(fmt) {
  if (!_currentReportRunId) { toast("Seleziona un run", false); return; }
  window.open(`/api/reports/${_currentReportRunId}/${fmt}`, "_blank");
}
