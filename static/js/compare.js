// Compare View — cross-run comparison report
let _compareRuns = [];
let _compareSelected = new Set();
let _compareReportVisible = false;

async function initCompare() {
  _compareSelected.clear();
  _compareReportVisible = false;

  const list  = document.getElementById("compare-run-list");
  const empty = document.getElementById("compare-empty-list");
  const btn   = document.getElementById("btn-compare-generate");

  list.innerHTML = '<p class="text-sm text-slate-600 italic px-1">Caricamento…</p>';
  if (btn) btn.disabled = true;

  try {
    const runs = await API.get("/api/compare/runs");
    _compareRuns = runs;

    if (!runs.length) {
      list.innerHTML = "";
      empty.classList.remove("hidden");
      return;
    }
    empty.classList.add("hidden");

    list.innerHTML = runs.map(r => {
      const date = r.started_at ? new Date(r.started_at).toLocaleDateString("it-IT") : "—";
      return `
        <label class="flex items-start gap-2.5 hover:bg-slate-800/40 rounded-lg p-2 cursor-pointer transition-colors group">
          <input type="checkbox" class="compare-run-check mt-0.5 accent-blue-500" value="${r._id}"
                 onchange="updateCompareSelection()">
          <span class="flex-1 min-w-0">
            <span class="text-sm text-slate-200 font-medium block truncate">${escapeHtml(r.name)}</span>
            <span class="text-xs text-slate-500 block">${escapeHtml(r.suite_name)} · ${date}</span>
          </span>
        </label>`;
    }).join("");

    updateCompareSelection();
  } catch (e) {
    list.innerHTML = `<p class="text-sm text-red-400 px-1">${escapeHtml(e.message)}</p>`;
  }
}

function updateCompareSelection() {
  const checked = [...document.querySelectorAll(".compare-run-check:checked")];
  _compareSelected = new Set(checked.map(cb => cb.value));

  const btn   = document.getElementById("btn-compare-generate");
  const count = document.getElementById("compare-sel-count");
  if (count) count.textContent = `${_compareSelected.size} selezionati`;
  if (btn)   btn.disabled = _compareSelected.size < 2;
}

function selectAllCompare(state) {
  document.querySelectorAll(".compare-run-check").forEach(cb => { cb.checked = state; });
  updateCompareSelection();
}

async function generateCompareReport() {
  if (_compareSelected.size < 2) {
    toast("Seleziona almeno 2 run", false);
    return;
  }

  const btn        = document.getElementById("btn-compare-generate");
  const reportWrap = document.getElementById("compare-report-wrap");
  const frame      = document.getElementById("compare-iframe");
  const loading    = document.getElementById("compare-loading");

  btn.disabled = true;
  btn.textContent = "Generazione…";
  reportWrap.classList.remove("hidden");
  loading.classList.remove("hidden");
  frame.classList.add("hidden");
  frame.src = "about:blank";

  try {
    const res = await fetch("/api/compare/report", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ run_ids: [..._compareSelected] }),
    });

    if (!res.ok) {
      const err = await res.json().catch(() => ({ error: res.statusText }));
      throw new Error(err.error || "Errore generazione report");
    }

    const html = await res.text();
    const blob = new Blob([html], { type: "text/html" });
    const url  = URL.createObjectURL(blob);

    frame.onload = () => {
      loading.classList.add("hidden");
      frame.classList.remove("hidden");
      document.getElementById("compare-placeholder")?.classList.add("hidden");
      _resizeIframe(frame);
      _compareReportVisible = true;
    };
    frame.src = url;

  } catch (e) {
    loading.classList.add("hidden");
    toast(e.message, false);
  } finally {
    btn.disabled = _compareSelected.size < 2;
    btn.textContent = "▶ Genera Report";
  }
}

function downloadCompareReport() {
  const frame = document.getElementById("compare-iframe");
  if (!frame || !_compareReportVisible) {
    toast("Genera prima il report", false);
    return;
  }
  const a = document.createElement("a");
  a.href = frame.src;
  a.download = `ragbench_compare_${Date.now()}.html`;
  a.click();
}

async function exportCompareJson() {
  if (_compareSelected.size < 2) {
    toast("Seleziona almeno 2 run per esportare", false);
    return;
  }

  try {
    const res = await fetch("/api/compare/export", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ run_ids: [..._compareSelected] }),
    });

    if (!res.ok) {
      const err = await res.json().catch(() => ({ error: res.statusText }));
      throw new Error(err.error || "Errore export JSON");
    }

    const data = await res.json();
    const blob = new Blob([JSON.stringify(data, null, 2)], { type: "application/json" });
    const url  = URL.createObjectURL(blob);
    const a    = document.createElement("a");
    a.href     = url;
    a.download = `ragbench_compare_${Date.now()}.json`;
    a.click();
    URL.revokeObjectURL(url);
    toast("JSON esportato", true);
  } catch (e) {
    toast(e.message, false);
  }
}

function _resizeIframe(frame) {
  try {
    const h = frame.contentDocument?.documentElement?.scrollHeight;
    if (h && h > 200) frame.style.height = h + "px";
  } catch {}
}

window.addEventListener("message", function (e) {
  if (!e.data || e.data.type !== "ragbench-png") return;
  const a = document.createElement("a");
  a.href = e.data.dataUrl;
  a.download = e.data.filename;
  document.body.appendChild(a);
  a.click();
  document.body.removeChild(a);
});
