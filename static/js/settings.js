// Settings view — manage saved default targets and role credentials

let _settingsTargets = [];
let _roleCredentials = {};
let _llmSettings = {};

async function loadSettings() {
  try {
    const cfg = await API.get("/api/settings");
    _settingsTargets = cfg.targets || [];
    _roleCredentials = cfg.role_credentials || {};
    _llmSettings     = cfg.llm_settings || {};
  } catch {
    _settingsTargets = [];
    _roleCredentials = {};
    _llmSettings = {};
  }
  _renderSettingsTargets();
  _renderRoleCredentials();
  _renderLlmSettings();
  loadSystemContexts();
}

// ── Targets ──────────────────────────────────────────────────────────────────

function _renderSettingsTargets() {
  const container = document.getElementById("settings-targets");
  if (!container) return;

  if (_settingsTargets.length === 0) {
    container.innerHTML = '<p class="text-sm text-slate-600 italic">Nessun target configurato.</p>';
    return;
  }

  container.innerHTML = _settingsTargets.map((t, i) => {
    const authType     = t.auth_type     || "session_csrf";
    const responseType = t.response_type || "sse";
    const isApiKey     = authType === "api_key";
    const isBearer     = authType === "bearer_jwt";
    const isJson       = responseType === "json";
    const isNoAuth     = authType === "none";

    return `
    <div class="border border-slate-800 rounded-xl p-3 space-y-2">
      <!-- Row 1: name + auth checkbox + remove -->
      <div class="flex items-center gap-2">
        <input type="text" value="${escapeHtml(t.name)}" placeholder="Nome (es. production)"
          class="input-field flex-1 text-sm"
          oninput="updateSettingsTarget(${i},'name',this.value)">
        <label class="flex items-center gap-1 text-sm text-slate-400">
          <input type="checkbox" ${t.require_auth !== false ? 'checked' : ''}
            onchange="toggleSettingsAuth(${i}, this.checked)">
          Auth
        </label>
        <button onclick="removeSettingsTarget(${i})"
          class="text-slate-600 hover:text-red-400 transition-colors text-lg leading-none px-1">×</button>
      </div>

      <!-- Row 2: base_url -->
      <input type="text" value="${escapeHtml(t.base_url || '')}" placeholder="Base URL (es. http://localhost:5000)"
        class="input-field w-full text-sm"
        oninput="updateSettingsTarget(${i},'base_url',this.value)">

      <!-- Row 3: login_path (hidden for non-auth) + query_path -->
      ${isNoAuth || !t.require_auth ? `
      <input type="text" value="${escapeHtml(t.query_path || '/query/stream')}" placeholder="Query path (/query/stream)"
        class="input-field w-full text-sm"
        oninput="updateSettingsTarget(${i},'query_path',this.value)">
      ` : `
      <div class="grid grid-cols-2 gap-2">
        <input type="text" value="${escapeHtml(t.login_path || '/login')}" placeholder="Login path (/login)"
          class="input-field text-sm"
          oninput="updateSettingsTarget(${i},'login_path',this.value)">
        <input type="text" value="${escapeHtml(t.query_path || '/query/stream')}" placeholder="Query path (/query/stream)"
          class="input-field text-sm"
          oninput="updateSettingsTarget(${i},'query_path',this.value)">
      </div>
      `}

      <!-- Row 4: auth_type + response_type -->
      <div class="grid grid-cols-2 gap-2">
        <div>
          <label class="text-xs text-slate-500 block mb-0.5">Auth type</label>
          <select class="input-field text-sm w-full"
            onchange="updateSettingsTarget(${i},'auth_type',this.value); _renderSettingsTargets()">
            <option value="session_csrf" ${authType==='session_csrf'?'selected':''}>Session + CSRF</option>
            <option value="bearer_jwt"  ${authType==='bearer_jwt'?'selected':''}>Bearer JWT</option>
            <option value="api_key"     ${authType==='api_key'?'selected':''}>API Key</option>
            <option value="none"        ${authType==='none'?'selected':''}>Nessuna</option>
          </select>
        </div>
        <div>
          <label class="text-xs text-slate-500 block mb-0.5">Risposta</label>
          <select class="input-field text-sm w-full"
            onchange="updateSettingsTarget(${i},'response_type',this.value); _renderSettingsTargets()">
            <option value="sse"  ${responseType==='sse'?'selected':''}>SSE streaming</option>
            <option value="json" ${responseType==='json'?'selected':''}>JSON</option>
          </select>
        </div>
      </div>

      <!-- Credentials (session_csrf / bearer_jwt): username + password -->
      ${!isApiKey && !isNoAuth && t.require_auth !== false ? `
      <div class="grid grid-cols-2 gap-2">
        <input type="text" value="${escapeHtml(t.username || '')}" placeholder="Username override (opzionale)"
          class="input-field text-sm"
          oninput="updateSettingsTarget(${i},'username',this.value)">
        <input type="password" value="${escapeHtml(t.password || '')}" placeholder="Password"
          class="input-field text-sm"
          oninput="updateSettingsTarget(${i},'password',this.value)">
      </div>` : ''}

      <!-- Bearer JWT extra: token field -->
      ${isBearer && t.require_auth !== false ? `
      <input type="text" value="${escapeHtml(t.bearer_token_field || 'access_token')}" placeholder="Campo token nella risposta (es. access_token)"
        class="input-field w-full text-sm"
        oninput="updateSettingsTarget(${i},'bearer_token_field',this.value)">
      ` : ''}

      <!-- API Key extra: key + header name -->
      ${isApiKey && t.require_auth !== false ? `
      <div class="grid grid-cols-2 gap-2">
        <input type="text" value="${escapeHtml(t.api_key || '')}" placeholder="API Key"
          class="input-field text-sm"
          oninput="updateSettingsTarget(${i},'api_key',this.value)">
        <input type="text" value="${escapeHtml(t.api_key_header || 'X-API-Key')}" placeholder="Header (es. X-API-Key)"
          class="input-field text-sm"
          oninput="updateSettingsTarget(${i},'api_key_header',this.value)">
      </div>` : ''}

      <!-- JSON response: answer field path -->
      ${isJson ? `
      <input type="text" value="${escapeHtml(t.response_answer_field || 'answer')}" placeholder="Campo risposta JSON (es. answer o response.text)"
        class="input-field w-full text-sm"
        oninput="updateSettingsTarget(${i},'response_answer_field',this.value)">
      ` : ''}
    </div>`;
  }).join("");
}

function addSettingsTarget() {
  _settingsTargets.push({
    name: "", base_url: "",
    login_path: "/login", query_path: "/query/stream",
    auth_type: "session_csrf", response_type: "sse",
    require_auth: true,
    username: "", password: "",
    api_key: "", api_key_header: "X-API-Key",
    bearer_token_field: "access_token", response_answer_field: "answer",
  });
  _renderSettingsTargets();
}

function toggleSettingsAuth(idx, checked) {
  updateSettingsTarget(idx, 'require_auth', checked);
  if (!checked) {
    updateSettingsTarget(idx, 'auth_type', 'none');
  } else if (_settingsTargets[idx]?.auth_type === 'none') {
    updateSettingsTarget(idx, 'auth_type', 'session_csrf');
  }
  _renderSettingsTargets();
}

function removeSettingsTarget(idx) {
  _settingsTargets.splice(idx, 1);
  _renderSettingsTargets();
}

function updateSettingsTarget(idx, field, value) {
  if (_settingsTargets[idx]) _settingsTargets[idx][field] = value;
}

// ── Role credentials ──────────────────────────────────────────────────────────

function _renderRoleCredentials() {
  const container = document.getElementById("settings-roles");
  if (!container) return;

  const roles = Object.keys(_roleCredentials);
  if (roles.length === 0) {
    container.innerHTML = '<p class="text-sm text-slate-600 italic">Nessun ruolo disponibile.</p>';
    return;
  }

  container.innerHTML = roles.map(role => {
    const creds = _roleCredentials[role] || {};
    return `
      <div class="flex items-center gap-2">
        <span class="text-sm text-slate-400 w-20 shrink-0">${escapeHtml(role)}</span>
        <input type="text" value="${escapeHtml(creds.username || "")}" placeholder="username"
          class="input-field flex-1 text-sm"
          oninput="updateRoleCredential('${role}','username',this.value)">
        <input type="password" value="${escapeHtml(creds.password || "")}" placeholder="password"
          class="input-field flex-1 text-sm"
          oninput="updateRoleCredential('${role}','password',this.value)">
      </div>`;
  }).join("");
}

function updateRoleCredential(role, field, value) {
  if (!_roleCredentials[role]) _roleCredentials[role] = { username: "", password: "" };
  _roleCredentials[role][field] = value;
}

// ── Save ──────────────────────────────────────────────────────────────────────

async function saveSettings() {
  const msg = document.getElementById("settings-msg");
  try {
    await API.post("/api/settings", {
      targets:          _settingsTargets,
      role_credentials: _roleCredentials,
    });
    msg.classList.remove("hidden");
    setTimeout(() => msg.classList.add("hidden"), 2000);
    toast("Settings salvati");
  } catch (e) { toast(e.message, false); }
}

// ── LLM Settings ──────────────────────────────────────────────────────────────

function _renderLlmSettings() {
  const form = document.getElementById("llm-settings-form");
  if (!form) return;

  const s        = _llmSettings;
  const isGoogle = (s.llm_provider || "ollama") === "google";

  form.innerHTML = `
    <div>
      <label class="text-xs text-slate-500 block mb-1">Provider LLM</label>
      <select class="input-field text-sm w-full" id="llm-provider"
        onchange="_llmSettings.llm_provider=this.value; _renderLlmSettings()">
        <option value="ollama" ${!isGoogle ? "selected" : ""}>Ollama (locale)</option>
        <option value="google" ${isGoogle  ? "selected" : ""}>Google Gemini (cloud)</option>
      </select>
    </div>

    ${!isGoogle ? `
    <div class="grid grid-cols-2 gap-2">
      <div>
        <label class="text-xs text-slate-500 block mb-1">Ollama URL</label>
        <input type="text" value="${escapeHtml(s.ollama_base_url || 'http://localhost:11434')}"
          class="input-field text-sm w-full"
          oninput="_llmSettings.ollama_base_url=this.value">
      </div>
      <div>
        <label class="text-xs text-slate-500 block mb-1">Modello Ollama</label>
        <input type="text" value="${escapeHtml(s.ollama_model || 'llama3.2')}"
          class="input-field text-sm w-full"
          oninput="_llmSettings.ollama_model=this.value">
      </div>
    </div>` : `
    <div class="grid grid-cols-2 gap-2">
      <div>
        <label class="text-xs text-slate-500 block mb-1">Google API Key</label>
        <input type="password" value="${escapeHtml(s.google_api_key || '')}"
          class="input-field text-sm w-full"
          oninput="_llmSettings.google_api_key=this.value">
      </div>
      <div>
        <label class="text-xs text-slate-500 block mb-1">Modello (nome)</label>
        <input type="text" value="${escapeHtml(s.google_model || 'gemini-2.0-flash')}"
          class="input-field text-sm w-full"
          oninput="_llmSettings.google_model=this.value">
      </div>
    </div>
    <div>
      <label class="text-xs text-slate-500 block mb-1">Endpoint URL <span class="text-slate-600">(sovrascrive il nome modello — lascia vuoto per usare il default)</span></label>
      <input type="text" value="${escapeHtml(s.gemini_url || '')}"
        placeholder="es. https://generativelanguage.googleapis.com/v1beta/models/gemma-4-31b-it:generateContent"
        class="input-field text-sm w-full"
        oninput="_llmSettings.gemini_url=this.value">
    </div>`}

    <div class="grid grid-cols-2 gap-2">
      <div>
        <label class="text-xs text-slate-500 block mb-1">Modello generazione (override)</label>
        <input type="text" value="${escapeHtml(s.question_gen_model || '')}"
          placeholder="lascia vuoto per usare il modello base"
          class="input-field text-sm w-full"
          oninput="_llmSettings.question_gen_model=this.value">
      </div>
      <div>
        <label class="text-xs text-slate-500 block mb-1">Modello valutazione (override)</label>
        <input type="text" value="${escapeHtml(s.evaluator_model || '')}"
          placeholder="lascia vuoto per usare il modello base"
          class="input-field text-sm w-full"
          oninput="_llmSettings.evaluator_model=this.value">
      </div>
    </div>

    <div class="flex items-center gap-3">
      <label class="text-xs text-slate-500">Temperature valutazione</label>
      <input type="number" step="0.05" min="0" max="1" value="${escapeHtml(String(s.eval_temperature || '0.2'))}"
        class="input-field w-20 text-sm"
        oninput="_llmSettings.eval_temperature=this.value">
    </div>
  `;
}

async function testLlmConnection() {
  const msg = document.getElementById("llm-test-msg");
  msg.className = "text-sm text-slate-400";
  msg.textContent = "Test in corso…";
  msg.classList.remove("hidden");
  try {
    const res = await API.post("/api/settings/test-llm", {});
    if (res.ok) {
      msg.className = "text-sm text-green-400";
      msg.textContent = `✓ OK — risposta: "${(res.response || "").slice(0, 60)}"`;
    } else {
      msg.className = "text-sm text-red-400";
      msg.textContent = `✗ ${res.error}`;
      console.error("LLM test detail:", res.detail);
    }
  } catch (e) {
    msg.className = "text-sm text-red-400";
    msg.textContent = `✗ ${e.message}`;
  }
}

async function saveLlmSettings() {
  const msg = document.getElementById("llm-msg");
  try {
    await API.post("/api/settings", { llm_settings: _llmSettings });
    msg.classList.remove("hidden");
    setTimeout(() => msg.classList.add("hidden"), 2000);
    toast("LLM settings salvati");
  } catch (e) { toast(e.message, false); }
}

// ── System Context ────────────────────────────────────────────────────────────

let _systemContexts = [];

async function loadSystemContexts() {
  try {
    _systemContexts = await API.get("/api/system-context");
    _renderSystemContexts();
  } catch {}
}

function _renderSystemContexts() {
  const container = document.getElementById("system-ctx-list");
  if (!container) return;
  if (!_systemContexts.length) {
    container.innerHTML = '<p class="text-sm text-slate-600 italic">Nessun documento caricato.</p>';
    return;
  }
  container.innerHTML = _systemContexts.map(d => {
    const date = d.created_at ? new Date(d.created_at).toLocaleDateString("it-IT") : "—";
    const chars = d.size_chars ? d.size_chars.toLocaleString("it-IT") : "?";
    return `
      <div class="flex items-center justify-between py-2 px-3 border border-slate-800 rounded-lg">
        <div>
          <span class="text-sm text-slate-300">${escapeHtml(d.name)}</span>
          <span class="text-xs text-slate-600 ml-2">${chars} chars · ${date}</span>
        </div>
        <button onclick="deleteSystemContext('${d._id}')"
          class="text-xs text-slate-600 hover:text-red-400 transition-colors px-1">✕</button>
      </div>`;
  }).join("");
}

async function uploadSystemContextSettings(event) {
  const file = event.target.files?.[0];
  if (!file) return;
  const fd = new FormData();
  fd.append("file", file);
  try {
    await API.postFormData("/api/system-context", fd);
    toast("Documento caricato");
    loadSystemContexts();
  } catch (e) { toast(e.message, false); }
  event.target.value = "";
}

async function deleteSystemContext(id) {
  if (!confirm("Eliminare il documento di contesto?")) return;
  try {
    await API.delete(`/api/system-context/${id}`);
    toast("Documento eliminato");
    loadSystemContexts();
  } catch (e) { toast(e.message, false); }
}

// ── Suite import ──────────────────────────────────────────────────────────────

async function importDefaultSuite(name) {
  const msg = document.getElementById("import-msg");
  msg.classList.add("hidden");
  try {
    const res = await API.post(`/api/suites/import-default/${name}`, {});
    msg.textContent = `${name}.yaml importato — ${res.imported} test case`;
    msg.classList.remove("hidden");
    toast(`${name}.yaml importato`);
  } catch (e) { toast(e.message, false); }
}
