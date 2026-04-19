// Test Runner UI
let _activeRunId = null;
let _progressSse = null;
let _runnerTargets = [];

async function initRunner() {
  // Load suites
  const sel = document.getElementById("run-suite-select");
  sel.innerHTML = '<option value="">— seleziona suite —</option>';
  try {
    const suites = await API.get("/api/suites");
    suites.forEach(s => {
      const o = document.createElement("option");
      o.value = s._id;
      o.textContent = s.name;
      sel.appendChild(o);
    });
  } catch {}

  // Load default targets from settings
  try {
    const cfg = await API.get("/api/settings");
    _runnerTargets = (cfg.targets || []).map(t => ({ ...t }));
  } catch {
    _runnerTargets = [];
  }
  _renderRunnerTargets();
}

function _renderRunnerTargets() {
  const container = document.getElementById("runner-targets");
  if (!container) return;

  if (_runnerTargets.length === 0) {
    container.innerHTML = '<p class="text-[10px] text-slate-600 italic">Nessun target — aggiungine uno.</p>';
    return;
  }

  container.innerHTML = _runnerTargets.map((t, i) => `
    <div class="border border-slate-800 rounded-xl p-2.5 space-y-1.5">
      <div class="flex items-center gap-1.5">
        <input type="text" value="${escapeHtml(t.name)}" placeholder="Nome"
          class="input-field flex-1 text-[10px] py-1" style="min-width:0"
          oninput="updateRunnerTarget(${i},'name',this.value)">
        <label class="flex items-center gap-1 text-[10px] text-slate-400">
          <input type="checkbox" ${t.require_auth !== false ? 'checked' : ''} 
            onchange="updateRunnerTarget(${i},'require_auth',this.checked)">
          Auth
        </label>
        <button onclick="startRun(${i})" title="Esegui solo questo target"
          class="btn-primary text-[10px] px-2 py-1 whitespace-nowrap">▶ Run</button>
        <button onclick="removeRunnerTarget(${i})"
          class="text-slate-600 hover:text-red-400 transition-colors text-base leading-none px-0.5">×</button>
      </div>
      <input type="text" value="${escapeHtml(t.url)}" placeholder="URL (http://...)"
        class="input-field w-full text-[10px] py-1"
        oninput="updateRunnerTarget(${i},'url',this.value)">
      <div class="grid grid-cols-2 gap-1.5">
        <input type="text" value="${escapeHtml(t.username)}" placeholder="Username"
          class="input-field text-[10px] py-1"
          oninput="updateRunnerTarget(${i},'username',this.value)">
        <input type="password" value="${escapeHtml(t.password)}" placeholder="Password"
          class="input-field text-[10px] py-1"
          oninput="updateRunnerTarget(${i},'password',this.value)">
      </div>
    </div>
  `).join("");
}

function addRunnerTarget() {
  _runnerTargets.push({ name: "", url: "", username: "", password: "", require_auth: true });
  _renderRunnerTargets();
}

function removeRunnerTarget(idx) {
  _runnerTargets.splice(idx, 1);
  _renderRunnerTargets();
}

function updateRunnerTarget(idx, field, value) {
  if (_runnerTargets[idx]) {
    _runnerTargets[idx][field] = value;
  }
}

async function startRun(targetIdx) {
  const suiteId = document.getElementById("run-suite-select").value;
  const name    = document.getElementById("run-name").value.trim() || "Run";

  if (!suiteId) { toast("Seleziona una suite", false); return; }

  const targets = targetIdx === null
    ? _runnerTargets
    : [_runnerTargets[targetIdx]];

  const validTargets = targets.filter(t => t.name && t.url);
  if (validTargets.length === 0) {
    toast("Aggiungi almeno un target con nome e URL", false);
    return;
  }

  const btn = document.getElementById("btn-start-run");
  btn.disabled = true;
  btn.textContent = "Avvio…";

  try {
    const res = await API.post("/api/runs", {
      suite_id: suiteId,
      name,
      config: { targets: validTargets },
    });
    _activeRunId = res.run_id;
    _startProgressStream(_activeRunId);
    btn.textContent = "In esecuzione…";
  } catch (e) {
    toast(e.message, false);
    btn.disabled    = false;
    btn.textContent = "Avvia su tutti";
  }
}

function _startProgressStream(runId) {
  const bar     = document.getElementById("progress-bar");
  const barWrap = document.getElementById("progress-bar-wrap");
  const txt     = document.getElementById("progress-text");
  const pct     = document.getElementById("progress-pct");
  const log     = document.getElementById("run-log");
  const badge   = document.getElementById("run-status-badge");

  barWrap.classList.remove("hidden");
  badge.classList.remove("hidden");
  badge.className = "text-[10px] font-mono px-2 py-0.5 rounded-full border text-blue-400 border-blue-500/20 bg-blue-500/05";
  badge.textContent = "running";
  log.innerHTML = "";

  if (_progressSse) _progressSse.close();
  _progressSse = new EventSource(`/api/runs/${runId}/progress`);

  _progressSse.onmessage = ev => {
    const data = JSON.parse(ev.data);

    if (data.type === "start") {
      _addLog(log, `Suite: ${escapeHtml(data.suite)} — ${data.total} test`, "info");
    }

    if (data.type === "progress") {
      const p = data.total > 0 ? Math.round((data.done / data.total) * 100) : 0;
      bar.style.width = `${p}%`;
      txt.textContent = `${data.done} / ${data.total}`;
      pct.textContent = `${p}%`;
      _addLog(log, `▶ ${escapeHtml(data.test)} [${data.target}]…`, "running");
    }

    if (data.type === "result") {
      const cls = data.passed ? "pass" : "fail";
      const sym = data.passed ? "✓" : "✗";
      _addLog(log,
        `${sym} ${escapeHtml(data.test)} [${data.target}] ${data.outcome} ${data.latency}ms${data.error ? " — " + data.error : ""}`,
        cls);
      const p = data.total > 0 ? Math.round((data.done / data.total) * 100) : 0;
      bar.style.width = `${p}%`;
      txt.textContent = `${data.done} / ${data.total}`;
      pct.textContent = `${p}%`;
    }

    if (data.type === "done") {
      _progressSse.close();
      bar.style.width   = "100%";
      pct.textContent   = "100%";
      badge.className   = "text-[10px] font-mono px-2 py-0.5 rounded-full border text-green-400 border-green-500/20";
      badge.textContent = "completato";
      _addLog(log, `Run completato — ID: ${runId}`, "info");
      const btn = document.getElementById("btn-start-run");
      btn.disabled    = false;
      btn.textContent = "Avvia su tutti";
      toast("Run completato");
    }
  };

  _progressSse.onerror = () => {
    _progressSse.close();
    badge.className   = "text-[10px] font-mono px-2 py-0.5 rounded-full border text-red-400 border-red-500/20";
    badge.textContent = "errore";
    const btn = document.getElementById("btn-start-run");
    btn.disabled    = false;
    btn.textContent = "Avvia su tutti";
  };
}

function _addLog(container, msg, cls) {
  const p = document.createElement("p");
  p.className = `text-[10px] font-mono log-${cls}`;
  p.textContent = msg;
  container.appendChild(p);
  container.scrollTop = container.scrollHeight;
}
