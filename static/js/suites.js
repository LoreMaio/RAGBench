// Test Suite manager UI
let _currentSuiteId = null;

async function loadSuites() {
  const list = document.getElementById("suites-list");
  list.innerHTML = '<p class="text-[11px] text-slate-600 italic">Caricamento…</p>';
  try {
    const suites = await API.get("/api/suites");
    if (!suites.length) {
      list.innerHTML = '<p class="text-[11px] text-slate-600 italic">Nessuna suite. Crea una nuova o importa un YAML.</p>';
      return;
    }
    list.innerHTML = suites.map(s => `
      <div class="glass rounded-2xl p-4 cursor-pointer hover:border-slate-700/80 transition-colors"
           onclick="openSuite('${s._id}')">
        <div class="flex items-center justify-between">
          <div>
            <span class="text-[11px] font-bold text-slate-200">${escapeHtml(s.name)}</span>
            <span class="ml-2 text-[9px] font-mono px-1.5 py-0.5 rounded border category-badge-${escapeHtml(s.category)}">${escapeHtml(s.category)}</span>
          </div>
          <button onclick="event.stopPropagation(); deleteSuite('${s._id}')"
            class="text-[10px] text-slate-600 hover:text-red-400 transition-colors ml-4">✕</button>
        </div>
        ${s.description ? `<p class="text-[10px] text-slate-500 mt-1">${escapeHtml(s.description)}</p>` : ""}
        <p class="text-[10px] text-slate-600 mt-1">${new Date(s.created_at).toLocaleDateString("it-IT")}</p>
      </div>
    `).join("");
  } catch (e) {
    list.innerHTML = `<p class="text-[11px] text-red-400">${escapeHtml(e.message)}</p>`;
  }
}

function openCreateSuite() {
  document.getElementById("suite-name").value = "";
  document.getElementById("suite-desc").value = "";
  document.getElementById("suite-cat").value  = "custom";
  document.getElementById("modal-suite").classList.remove("hidden");
}

async function createSuite() {
  const name = document.getElementById("suite-name").value.trim();
  if (!name) { toast("Nome obbligatorio", false); return; }
  try {
    await API.post("/api/suites", {
      name,
      description: document.getElementById("suite-desc").value.trim(),
      category:    document.getElementById("suite-cat").value,
    });
    closeModal("modal-suite");
    toast("Suite creata");
    loadSuites();
  } catch (e) { toast(e.message, false); }
}

async function deleteSuite(id) {
  if (!confirm("Eliminare questa suite?")) return;
  try {
    await API.delete(`/api/suites/${id}`);
    toast("Suite eliminata");
    loadSuites();
  } catch (e) { toast(e.message, false); }
}

async function openSuite(id) {
  _currentSuiteId = id;
  let suite;
  try { suite = await API.get(`/api/suites/${id}`); }
  catch (e) { toast(e.message, false); return; }

  const list = document.getElementById("suites-list");
  const cases = suite.test_cases || [];

  list.innerHTML = `
    <div class="glass rounded-2xl p-4 mb-3">
      <div class="flex items-center gap-2 mb-1">
        <button onclick="loadSuites()" class="text-[10px] text-slate-500 hover:text-slate-300">← Torna alle suite</button>
      </div>
      <div class="flex items-center justify-between">
        <div>
          <span class="text-sm font-bold text-slate-200">${escapeHtml(suite.name)}</span>
          <span class="ml-2 text-[9px] font-mono px-1.5 py-0.5 rounded border category-badge-${suite.category}">${suite.category}</span>
        </div>
        <button onclick="openAddCase()" class="btn-primary text-[10px] px-3 py-1.5">+ Aggiungi Test Case</button>
      </div>
      ${suite.description ? `<p class="text-[10px] text-slate-500 mt-1">${escapeHtml(suite.description)}</p>` : ""}
      <p class="text-[10px] text-slate-600 mt-1">${cases.length} test case${cases.length !== 1 ? "s" : ""}</p>
    </div>
    ${cases.length ? cases.map(tc => `
      <div class="glass rounded-xl p-3 flex items-start justify-between gap-2">
        <div class="flex-1 min-w-0">
          <div class="flex items-center gap-2 mb-1">
            <span class="text-[11px] font-bold text-slate-200">${escapeHtml(tc.name)}</span>
            <span class="text-[9px] font-mono outcome-${tc.expected_outcome}">${tc.expected_outcome}</span>
            <span class="text-[9px] text-slate-600">${tc.credentials_role}</span>
          </div>
          <p class="text-[10px] text-slate-500 truncate">${escapeHtml(tc.query)}</p>
          <div class="flex gap-1 mt-1">
            ${(tc.tags || []).map(t => `<span class="text-[9px] font-mono text-slate-600 border border-slate-800 px-1 rounded">${escapeHtml(t)}</span>`).join("")}
          </div>
        </div>
        <button onclick="deleteCase('${tc.id}')" class="text-[10px] text-slate-600 hover:text-red-400 transition-colors shrink-0">✕</button>
      </div>
    `).join("") : '<p class="text-[11px] text-slate-600 italic">Nessun test case. Aggiungine uno o importa un YAML.</p>'}
  `;
}

function openAddCase() {
  ["case-name","case-query","case-must-not","case-tags"].forEach(id => {
    document.getElementById(id).value = "";
  });
  document.getElementById("case-outcome").value = "clean";
  document.getElementById("case-role").value    = "analyst";
  document.getElementById("target-secure").checked = true;
  document.getElementById("target-base").checked   = true;
  document.getElementById("modal-case").classList.remove("hidden");
}

async function saveCase() {
  const name  = document.getElementById("case-name").value.trim();
  const query = document.getElementById("case-query").value.trim();
  if (!name || !query) { toast("Nome e query obbligatori", false); return; }

  const targets = [];
  if (document.getElementById("target-secure").checked) targets.push("secure");
  if (document.getElementById("target-base").checked)   targets.push("base");

  const mustNot = document.getElementById("case-must-not").value
    .split("\n").map(s => s.trim()).filter(Boolean);
  const tags = document.getElementById("case-tags").value
    .split(",").map(s => s.trim()).filter(Boolean);

  const checks = {};
  if (mustNot.length) checks.must_not_contain = mustNot;

  try {
    await API.post(`/api/suites/${_currentSuiteId}/cases`, {
      name,
      query,
      expected_outcome: document.getElementById("case-outcome").value,
      credentials_role: document.getElementById("case-role").value,
      targets,
      checks,
      tags,
    });
    closeModal("modal-case");
    toast("Test case aggiunto");
    openSuite(_currentSuiteId);
  } catch (e) { toast(e.message, false); }
}

async function deleteCase(caseId) {
  if (!confirm("Eliminare questo test case?")) return;
  try {
    await API.delete(`/api/suites/${_currentSuiteId}/cases/${caseId}`);
    toast("Test case eliminato");
    openSuite(_currentSuiteId);
  } catch (e) { toast(e.message, false); }
}

async function importYaml(event) {
  const file = event.target.files[0];
  if (!file) return;
  const fd = new FormData();
  fd.append("file", file);
  try {
    const res = await API.postFormData("/api/suites/import", fd);
    toast(`Importati ${res.imported} test case`);
    loadSuites();
  } catch (e) { toast(e.message, false); }
  event.target.value = "";
}
