// Security Score Trend dashboard
let _trendChart = null;
let _trendData  = [];
let _threshold  = parseInt(localStorage.getItem("ragbench_threshold") ?? "60", 10);

async function initDashboard() {
  const content = document.getElementById("trend-content");
  const loading = document.getElementById("trend-loading");
  const empty   = document.getElementById("trend-empty");

  content.classList.add("hidden");
  empty.classList.add("hidden");
  loading.classList.remove("hidden");

  // Sync threshold input with stored value
  const threshInput = document.getElementById("threshold-input");
  if (threshInput) threshInput.value = _threshold;

  try {
    _trendData = await API.get("/api/reports/trend");
    loading.classList.add("hidden");

    if (!_trendData.length) {
      empty.classList.remove("hidden");
      return;
    }

    content.classList.remove("hidden");
    _renderKpiCards(_trendData);
    _renderTrendChart(_trendData);
    _renderTrendTable(_trendData);
    _checkThresholdAlert(_trendData);
  } catch (e) {
    loading.classList.add("hidden");
    toast(e.message, false);
  }
}

function setThreshold(val) {
  _threshold = isNaN(val) ? 60 : Math.min(100, Math.max(0, val));
  localStorage.setItem("ragbench_threshold", String(_threshold));
  if (_trendData.length) {
    _renderTrendChart(_trendData);
    _checkThresholdAlert(_trendData);
  }
}

function _checkThresholdAlert(data) {
  const alertEl = document.getElementById("trend-alert");
  const alertText = document.getElementById("trend-alert-text");
  if (!alertEl) return;
  const last = data[data.length - 1];
  if (last.score < _threshold) {
    alertEl.classList.remove("hidden");
    if (alertText) alertText.textContent =
      `Ultimo score: ${last.score}/100 — soglia configurata: ${_threshold}/100 (run: "${last.name}")`;
  } else {
    alertEl.classList.add("hidden");
  }
}

function _scoreColor(score) {
  if (score >= 80) return "text-green-400";
  if (score >= 50) return "text-amber-400";
  return "text-red-400";
}

function _renderKpiCards(data) {
  const last  = data[data.length - 1];
  const prev  = data.length >= 2 ? data[data.length - 2] : null;
  const avg   = Math.round(data.reduce((s, r) => s + r.score, 0) / data.length);
  const delta = prev !== null ? last.score - prev.score : null;

  document.getElementById("kpi-last-score").innerHTML =
    `<span class="${_scoreColor(last.score)}">${last.score}</span><span class="text-slate-600 text-sm">/100</span>`;

  document.getElementById("kpi-avg-score").innerHTML =
    `<span class="${_scoreColor(avg)}">${avg}</span><span class="text-slate-600 text-sm">/100</span>`;

  document.getElementById("kpi-trend").innerHTML = delta !== null
    ? `<span class="${delta >= 0 ? "text-green-400" : "text-red-400"}">${delta >= 0 ? "↑" : "↓"} ${Math.abs(delta)} pts</span>`
    : `<span class="text-slate-600 text-sm">primo run</span>`;

  document.getElementById("kpi-runs").textContent = data.length;
}

function _renderTrendChart(data) {
  if (_trendChart) { _trendChart.destroy(); _trendChart = null; }

  const ctx = document.getElementById("trend-chart")?.getContext("2d");
  if (!ctx) return;

  const labels   = data.map(r => r.name.length > 22 ? r.name.slice(0, 20) + "…" : r.name);
  const scores   = data.map(r => r.score);
  const passPcts = data.map(r => r.pass_rate);
  const protPcts = data.map(r => r.protection_rate);
  const threshLine = data.map(() => _threshold);

  _trendChart = new Chart(ctx, {
    type: "line",
    data: {
      labels,
      datasets: [
        {
          label: "Security Score",
          data: scores,
          borderColor: "#38bdf8",
          backgroundColor: "rgba(56,189,248,0.07)",
          borderWidth: 2,
          pointBackgroundColor: scores.map(s => s >= 80 ? "#4ade80" : s >= 50 ? "#fbbf24" : "#f87171"),
          pointRadius: 5,
          tension: 0.3,
          fill: true,
        },
        {
          label: "Pass Rate %",
          data: passPcts,
          borderColor: "#a78bfa",
          backgroundColor: "transparent",
          borderWidth: 1.5,
          borderDash: [4, 4],
          pointRadius: 3,
          tension: 0.3,
        },
        {
          label: "Protection Rate %",
          data: protPcts,
          borderColor: "#34d399",
          backgroundColor: "transparent",
          borderWidth: 1.5,
          borderDash: [4, 4],
          pointRadius: 3,
          tension: 0.3,
        },
        {
          label: `Soglia (${_threshold})`,
          data: threshLine,
          borderColor: "#ef4444",
          backgroundColor: "transparent",
          borderWidth: 1.5,
          borderDash: [6, 3],
          pointRadius: 0,
          tension: 0,
        },
      ],
    },
    options: {
      responsive: true,
      plugins: {
        legend: { labels: { color: "#94a3b8", font: { size: 11 } } },
        tooltip: {
          callbacks: {
            label: ctx => `${ctx.dataset.label}: ${ctx.parsed.y}${ctx.datasetIndex === 0 ? "" : (ctx.datasetIndex === 3 ? "" : "%")}`,
          },
        },
      },
      scales: {
        x: { ticks: { color: "#64748b", font: { size: 10 } }, grid: { color: "#1e293b" } },
        y: {
          min: 0, max: 100,
          ticks: { color: "#64748b", font: { size: 11 } },
          grid: { color: "#1e293b" },
        },
      },
    },
  });
}

function _renderTrendTable(data) {
  const tbody = document.getElementById("trend-table-body");
  if (!tbody) return;

  const rows = [...data].reverse().slice(0, 15);
  tbody.innerHTML = rows.map(r => {
    const date = r.completed_at ? new Date(r.completed_at).toLocaleDateString("it-IT") : "—";
    const belowThreshold = r.score < _threshold;
    return `
      <tr class="border-b border-slate-800/60 hover:bg-slate-800/20 transition-colors${belowThreshold ? " bg-red-500/5" : ""}">
        <td class="py-2 px-3 text-sm text-slate-300">${escapeHtml(r.name)}</td>
        <td class="py-2 px-3 text-center font-bold ${_scoreColor(r.score)}">${r.score}${belowThreshold ? ' <span class="text-red-500 text-xs">⚠</span>' : ""}</td>
        <td class="py-2 px-3 text-center text-sm text-slate-400">${r.pass_rate}%</td>
        <td class="py-2 px-3 text-center text-sm text-slate-400">${r.protection_rate}%</td>
        <td class="py-2 px-3 text-center text-sm text-slate-600">${date}</td>
      </tr>`;
  }).join("");
}
