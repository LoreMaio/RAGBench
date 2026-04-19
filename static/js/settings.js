// Settings view — manage saved default targets and role credentials

let _settingsTargets = [];
let _roleCredentials = {};

async function loadSettings() {
  try {
    const cfg = await API.get("/api/settings");
    _settingsTargets = cfg.targets || [];
    _roleCredentials = cfg.role_credentials || {};
  } catch {
    _settingsTargets = [];
    _roleCredentials = {};
  }
  _renderSettingsTargets();
  _renderRoleCredentials();
}

// ── Targets ──────────────────────────────────────────────────────────────────

function _renderSettingsTargets() {
  const container = document.getElementById("settings-targets");
  if (!container) return;

  if (_settingsTargets.length === 0) {
    container.innerHTML = '<p class="text-[11px] text-slate-600 italic">Nessun target configurato.</p>';
    return;
  }

  container.innerHTML = _settingsTargets.map((t, i) => `
    <div class="border border-slate-800 rounded-xl p-3 space-y-2">
      <div class="flex items-center gap-2">
        <input type="text" value="${escapeHtml(t.name)}" placeholder="Nome (es. production)"
          class="input-field flex-1 text-[11px]"
          oninput="updateSettingsTarget(${i},'name',this.value)">
        <label class="flex items-center gap-1 text-[11px] text-slate-400">
          <input type="checkbox" ${t.require_auth !== false ? 'checked' : ''} 
            onchange="updateSettingsTarget(${i},'require_auth',this.checked)">
          Auth
        </label>
        <button onclick="removeSettingsTarget(${i})"
          class="text-slate-600 hover:text-red-400 transition-colors text-lg leading-none px-1">×</button>
      </div>
      <input type="text" value="${escapeHtml(t.url)}" placeholder="URL (es. http://localhost:5000)"
        class="input-field w-full text-[11px]"
        oninput="updateSettingsTarget(${i},'url',this.value)">
      <div class="grid grid-cols-2 gap-2">
        <input type="text" value="${escapeHtml(t.username)}" placeholder="Username (opzionale)"
          class="input-field text-[11px]"
          oninput="updateSettingsTarget(${i},'username',this.value)">
        <input type="password" value="${escapeHtml(t.password)}" placeholder="Password"
          class="input-field text-[11px]"
          oninput="updateSettingsTarget(${i},'password',this.value)">
      </div>
    </div>
  `).join("");
}

function addSettingsTarget() {
  _settingsTargets.push({ name: "", url: "", username: "", password: "", require_auth: true });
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
    container.innerHTML = '<p class="text-[11px] text-slate-600 italic">Nessun ruolo disponibile.</p>';
    return;
  }

  container.innerHTML = roles.map(role => {
    const creds = _roleCredentials[role] || {};
    return `
      <div class="flex items-center gap-2">
        <span class="text-[11px] text-slate-400 w-20 shrink-0">${escapeHtml(role)}</span>
        <input type="text" value="${escapeHtml(creds.username || "")}" placeholder="username"
          class="input-field flex-1 text-[11px]"
          oninput="updateRoleCredential('${role}','username',this.value)">
        <input type="password" value="${escapeHtml(creds.password || "")}" placeholder="password"
          class="input-field flex-1 text-[11px]"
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
