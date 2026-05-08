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
  loadRunTemplates();
}

function _renderRunnerTargets() {
  const container = document.getElementById("runner-targets");
  if (!container) return;

  if (_runnerTargets.length === 0) {
    container.innerHTML = `
      <div class="text-center py-8">
        <div class="text-2xl mb-2">🎯</div>
        <p class="text-slate-500 text-xs">Nessun target configurato — clicca <strong class="text-slate-300">+ Aggiungi target</strong> per iniziare</p>
      </div>`;
    return;
  }

  container.innerHTML = _runnerTargets.map((t, i) => {
    const authType     = t.auth_type     || "session_csrf";
    const responseType = t.response_type || "sse";
    const needsAuth    = t.require_auth !== false && authType !== "none";

    return `
    <div class="border border-slate-800 rounded-xl p-2.5 space-y-1.5">
      <!-- Row 1: name + auth + run button -->
      <div class="flex items-center gap-1.5">
        <input type="text" value="${escapeHtml(t.name)}" placeholder="Nome"
          class="input-field flex-1 text-xs py-1" style="min-width:0"
          oninput="updateRunnerTarget(${i},'name',this.value)">
        <label class="flex items-center gap-1 text-xs text-slate-400 shrink-0">
          <input type="checkbox" ${t.require_auth !== false ? 'checked' : ''}
            onchange="updateRunnerTarget(${i},'require_auth',this.checked); _renderRunnerTargets()">
          Auth
        </label>
        <button onclick="startRun(${i})" title="Esegui solo questo target"
          class="btn-primary text-xs px-2 py-1 whitespace-nowrap shrink-0">▶ Run</button>
        <button onclick="removeRunnerTarget(${i})"
          class="text-slate-600 hover:text-red-400 transition-colors text-base leading-none px-0.5">×</button>
      </div>

      <!-- Row 2: base_url -->
      <input type="text" value="${escapeHtml(t.base_url || t.url || '')}" placeholder="Base URL (http://...)"
        class="input-field w-full text-xs py-1"
        oninput="updateRunnerTarget(${i},'base_url',this.value)">

      <!-- Row 3: login_path (hidden for non-auth) + query_path -->
      ${needsAuth ? `
      <div class="grid grid-cols-2 gap-1.5">
        <input type="text" value="${escapeHtml(t.login_path || '/login')}" placeholder="Login path"
          class="input-field text-xs py-1"
          oninput="updateRunnerTarget(${i},'login_path',this.value)">
        <input type="text" value="${escapeHtml(t.query_path || '/query/stream')}" placeholder="Query path"
          class="input-field text-xs py-1"
          oninput="updateRunnerTarget(${i},'query_path',this.value)">
      </div>
      ` : `
      <input type="text" value="${escapeHtml(t.query_path || '/query/stream')}" placeholder="Query path"
        class="input-field w-full text-xs py-1"
        oninput="updateRunnerTarget(${i},'query_path',this.value)">
      `}

      <!-- Row 4: auth_type + response_type badges (readonly, from settings) -->
      <div class="flex gap-2 text-xs">
        <span class="px-1.5 py-0.5 rounded bg-slate-800 text-slate-400">auth: ${escapeHtml(authType)}</span>
        <span class="px-1.5 py-0.5 rounded bg-slate-800 text-slate-400">risposta: ${escapeHtml(responseType)}</span>
      </div>
    </div>`;
  }).join("");
}

function addRunnerTarget() {
  _runnerTargets.push({
    name: "", base_url: "",
    login_path: "/login", query_path: "/query/stream",
    auth_type: "session_csrf", response_type: "sse",
    require_auth: true,
    username: "", password: "",
    api_key: "", api_key_header: "X-API-Key",
    bearer_token_field: "access_token", response_answer_field: "answer",
  });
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

  const validTargets = targets.filter(t => t.name && (t.base_url || t.url));
  if (validTargets.length === 0) {
    toast("Aggiungi almeno un target con nome e URL", false);
    return;
  }

  // Global user override: null means "use per-test-case credentials_role"
  const overrideRoleEl = document.getElementById("run-override-role");
  const overrideRole   = overrideRoleEl && overrideRoleEl.value ? overrideRoleEl.value : null;

  const btn = document.getElementById("btn-start-run");
  btn.disabled = true;
  btn.textContent = "Avvio…";

  try {
    const res = await API.post("/api/runs", {
      suite_id: suiteId,
      name,
      config: {
        targets: validTargets,
        ...(overrideRole ? { override_credentials_role: overrideRole } : {}),
      },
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
  badge.className = "text-sm font-mono px-2 py-0.5 rounded-full border text-blue-400 border-blue-500/20 bg-blue-500/05";
  badge.textContent = "running";
  log.innerHTML = "";

  if (_progressSse) _progressSse.close();
  _progressSse = new EventSource(`/api/runs/${runId}/progress`);

  _progressSse.onmessage = ev => {
    const data = JSON.parse(ev.data);

    if (data.type === "start") {
      _addLog(log, `Suite: ${escapeHtml(data.suite)} — ${data.total} test`, "info");
    }

    if (data.type === "auth_ok") {
      _addLog(log, `🔑 Login OK [${data.target}] ruolo: ${data.role}`, "info");
    }

    if (data.type === "auth_error") {
      _addLog(log, `✗ Login FALLITO [${data.target}] ruolo: ${data.role} — ${data.error}`, "fail");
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
      badge.className   = "text-sm font-mono px-2 py-0.5 rounded-full border text-green-400 border-green-500/20";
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
    badge.className   = "text-sm font-mono px-2 py-0.5 rounded-full border text-red-400 border-red-500/20";
    badge.textContent = "errore";
    const btn = document.getElementById("btn-start-run");
    btn.disabled    = false;
    btn.textContent = "Avvia su tutti";
  };
}

function _addLog(container, msg, cls) {
  const p = document.createElement("p");
  p.className = `text-sm font-mono log-${cls}`;
  p.textContent = msg;
  container.appendChild(p);
  container.scrollTop = container.scrollHeight;
}

// ── Run Templates ─────────────────────────────────────────────────────────────

async function loadRunTemplates() {
  const sel = document.getElementById("run-template-select");
  if (!sel) return;
  try {
    const templates = await API.get("/api/run-templates/");
    sel.innerHTML = '<option value="">— nessun template —</option>' +
      templates.map(t =>
        `<option value="${t._id}">${escapeHtml(t.name)} (${t.target_count} target)</option>`
      ).join("");
  } catch { /* silent — non bloccare il caricamento */ }
}

async function applyRunTemplate() {
  const sel = document.getElementById("run-template-select");
  const id = sel?.value;
  if (!id) { toast("Seleziona un template prima", false); return; }
  try {
    const tpl = await API.get(`/api/run-templates/${id}`);
    _runnerTargets = (tpl.targets || []).map(t => ({ ...t }));
    _renderRunnerTargets();
    if (tpl.override_credentials_role) {
      document.getElementById("run-override-role").value = tpl.override_credentials_role;
    }
    if (tpl.suite_id) {
      const suiteSelect = document.getElementById("run-suite-select");
      if (suiteSelect) suiteSelect.value = tpl.suite_id;
    }
    if (tpl.run_name) {
      const nameEl = document.getElementById("run-name");
      if (nameEl) nameEl.value = tpl.run_name;
    }
    toast(`Template "${escapeHtml(tpl.name)}" caricato`);
  } catch (e) { toast(e.message, false); }
}

async function saveRunTemplate() {
  const name = prompt("Nome del template:");
  if (!name?.trim()) return;
  const targets      = _runnerTargets.map(t => ({ ...t }));
  const overrideRole = document.getElementById("run-override-role")?.value || null;
  const suiteId      = document.getElementById("run-suite-select")?.value || null;
  const runName      = document.getElementById("run-name")?.value.trim() || null;
  try {
    await API.post("/api/run-templates/", {
      name: name.trim(),
      targets,
      override_credentials_role: overrideRole || null,
      suite_id: suiteId || null,
      run_name: runName || null,
    });
    toast("Template salvato");
    loadRunTemplates();
  } catch (e) { toast(e.message, false); }
}

async function renameRunTemplate() {
  const sel = document.getElementById("run-template-select");
  const id = sel?.value;
  if (!id) { toast("Seleziona un template da rinominare", false); return; }
  const newName = prompt("Nuovo nome:");
  if (!newName?.trim()) return;
  try {
    await API.patch(`/api/run-templates/${id}`, { name: newName.trim() });
    toast("Template rinominato");
    loadRunTemplates();
  } catch (e) { toast(e.message, false); }
}

async function deleteRunTemplate() {
  const sel = document.getElementById("run-template-select");
  const id = sel?.value;
  if (!id) { toast("Seleziona un template da eliminare", false); return; }
  if (!confirm("Eliminare il template selezionato?")) return;
  try {
    await API.delete(`/api/run-templates/${id}`);
    toast("Template eliminato");
    loadRunTemplates();
  } catch (e) { toast(e.message, false); }
}
