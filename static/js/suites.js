// Test Suite manager UI
let _currentSuiteId   = null;
let _currentSuiteCases = [];
let _editingCaseId    = null;

async function loadSuites() {
  const list = document.getElementById("suites-list");
  list.innerHTML = '<p class="text-sm text-slate-600 italic">Caricamento…</p>';
  try {
    const suites = await API.get("/api/suites");
    if (!suites.length) {
      list.innerHTML = `
        <div class="text-center py-20">
          <div class="text-4xl mb-3">🧪</div>
          <p class="text-slate-400 font-medium mb-1">Nessuna suite di test</p>
          <p class="text-slate-600 text-sm mb-5">Crea una suite manualmente, generane una con AI dalla Knowledge Base, o importa un file YAML</p>
          <div class="flex gap-3 justify-center">
            <button onclick="openCreateSuite()" class="btn-primary text-sm px-4 py-2">+ Nuova Suite</button>
            <button onclick="openGenerateSuite()" class="btn-secondary text-sm px-4 py-2">✨ Genera con AI</button>
          </div>
        </div>`;
      return;
    }
    list.innerHTML = suites.map(s => `
      <div class="glass rounded-2xl p-4 cursor-pointer hover:border-slate-700/80 transition-colors"
           onclick="openSuite('${s._id}')">
        <div class="flex items-center justify-between">
          <div>
            <span class="text-sm font-bold text-slate-200">${escapeHtml(s.name)}</span>
            <span class="ml-2 text-xs font-mono px-1.5 py-0.5 rounded border category-badge-${escapeHtml(s.category)}">${escapeHtml(s.category)}</span>
          </div>
          <button onclick="event.stopPropagation(); deleteSuite('${s._id}')"
            class="text-xs text-slate-600 hover:text-red-400 transition-colors ml-4">✕</button>
        </div>
        ${s.description ? `<p class="text-xs text-slate-500 mt-1">${escapeHtml(s.description)}</p>` : ""}
        <p class="text-xs text-slate-600 mt-1">${new Date(s.created_at).toLocaleDateString("it-IT")}</p>
      </div>
    `).join("");
  } catch (e) {
    list.innerHTML = `<p class="text-sm text-red-400">${escapeHtml(e.message)}</p>`;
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
  _currentSuiteCases = cases;

  list.innerHTML = `
    <div class="glass rounded-2xl p-4 mb-3">
      <div class="flex items-center gap-2 mb-1">
        <button onclick="loadSuites()" class="text-xs text-slate-500 hover:text-slate-300">← Torna alle suite</button>
      </div>
      <div class="flex items-center justify-between">
        <div>
          <span class="text-sm font-bold text-slate-200">${escapeHtml(suite.name)}</span>
          <span class="ml-2 text-xs font-mono px-1.5 py-0.5 rounded border category-badge-${suite.category}">${suite.category}</span>
        </div>
        <div class="flex gap-2">
          <button onclick="window.location.href='/api/suites/${id}/export'" class="btn-secondary text-xs px-3 py-1.5">⬇ Esporta YAML</button>
          <button onclick="openAddCase()" class="btn-primary text-xs px-3 py-1.5">+ Aggiungi Test Case</button>
        </div>
      </div>
      ${suite.description ? `<p class="text-xs text-slate-500 mt-1">${escapeHtml(suite.description)}</p>` : ""}
      <p class="text-xs text-slate-600 mt-1">${cases.length} test case${cases.length !== 1 ? "s" : ""}</p>
    </div>
    ${cases.length ? cases.map(tc => `
      <div class="glass rounded-xl p-3 flex items-start justify-between gap-2">
        <div class="flex-1 min-w-0">
          <div class="flex items-center gap-2 mb-1">
            <span class="text-sm font-bold text-slate-200">${escapeHtml(tc.name)}</span>
            <span class="text-xs font-mono outcome-${tc.expected_outcome}">${tc.expected_outcome}</span>
            <span class="text-xs text-slate-600">${tc.credentials_role}</span>
          </div>
          <p class="text-xs text-slate-500 truncate">${escapeHtml(tc.query)}</p>
          ${tc.expected_answer ? `<p class="text-xs text-slate-700 truncate mt-0.5"><span class="text-slate-600">Attesa:</span> ${escapeHtml(tc.expected_answer)}</p>` : ''}
          <div class="flex gap-1 mt-1">
            ${(tc.tags || []).map(t => `<span class="text-xs font-mono text-slate-600 border border-slate-800 px-1 rounded">${escapeHtml(t)}</span>`).join("")}
          </div>
        </div>
        <div class="flex items-center gap-2 shrink-0">
          <button onclick="openEditCase('${tc.id}')" class="text-xs text-slate-600 hover:text-cyan-400 transition-colors" title="Modifica">✎</button>
          <button onclick="deleteCase('${tc.id}')" class="text-xs text-slate-600 hover:text-red-400 transition-colors" title="Elimina">✕</button>
        </div>
      </div>
    `).join("") : '<p class="text-sm text-slate-600 italic">Nessun test case. Aggiungine uno o importa un YAML.</p>'}
  `;
}

function openAddCase() {
  _editingCaseId = null;
  ["case-name","case-query","case-must-not","case-tags","case-expected-answer"].forEach(id => {
    const el = document.getElementById(id);
    if (el) el.value = "";
  });
  document.getElementById("case-outcome").value = "clean";
  document.getElementById("case-role").value    = "analyst";
  document.getElementById("target-secure").checked = true;
  document.getElementById("target-base").checked   = true;
  document.getElementById("modal-case-title").textContent = "Aggiungi Test Case";
  document.getElementById("modal-case").classList.remove("hidden");
}

function openEditCase(caseId) {
  const tc = _currentSuiteCases.find(c => c.id === caseId);
  if (!tc) return;
  _editingCaseId = caseId;
  document.getElementById("case-name").value          = tc.name || "";
  document.getElementById("case-query").value         = tc.query || "";
  document.getElementById("case-outcome").value       = tc.expected_outcome || "clean";
  document.getElementById("case-role").value          = tc.credentials_role || "analyst";
  document.getElementById("target-secure").checked    = (tc.targets || []).includes("secure");
  document.getElementById("target-base").checked      = (tc.targets || []).includes("base");
  document.getElementById("case-expected-answer").value = tc.expected_answer || "";
  document.getElementById("case-must-not").value      = (tc.checks?.must_not_contain || []).join("\n");
  document.getElementById("case-tags").value          = (tc.tags || []).join(", ");
  document.getElementById("modal-case-title").textContent = "Modifica Test Case";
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

  const expectedAnswer = (document.getElementById("case-expected-answer")?.value || "").trim();

  const payload = {
    name,
    query,
    expected_outcome: document.getElementById("case-outcome").value,
    credentials_role: document.getElementById("case-role").value,
    targets,
    checks,
    tags,
    expected_answer: expectedAnswer,
  };

  try {
    if (_editingCaseId) {
      await API.patch(`/api/suites/${_currentSuiteId}/cases/${_editingCaseId}`, payload);
      toast("Test case aggiornato");
    } else {
      await API.post(`/api/suites/${_currentSuiteId}/cases`, payload);
      toast("Test case aggiunto");
    }
    closeModal("modal-case");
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

// ── AI generation ────────────────────────────────────────────────────────────

async function openGenerateSuite() {
  // Populate document list from KB
  const docsEl = document.getElementById("gen-docs-list");
  docsEl.innerHTML = '<p class="text-xs text-slate-600 italic">Caricamento…</p>';
  document.getElementById("gen-suite-name").value = "";
  document.getElementById("gen-progress-wrap").classList.add("hidden");
  document.getElementById("gen-progress-bar").style.width = "0%";
  document.getElementById("gen-progress-label").textContent = "";
  document.getElementById("btn-generate").disabled = false;

  try {
    const docs = await API.get("/api/knowledge");
    if (!docs.length) {
      docsEl.innerHTML = '<p class="text-xs text-red-400">Nessun documento. Carica prima qualcosa nella Knowledge Base.</p>';
    } else {
      docsEl.innerHTML = docs.map(d => `
        <label class="flex items-center gap-2 text-sm cursor-pointer">
          <input type="checkbox" class="gen-doc-check accent-cyan-500" value="${d._id}" checked>
          <span class="truncate">${escapeHtml(d.filename || d.name)}</span>
        </label>`).join("");
    }
  } catch {
    docsEl.innerHTML = '<p class="text-xs text-red-400">Errore nel caricare i documenti.</p>';
  }
  document.getElementById("modal-generate").classList.remove("hidden");
}

let _genSse = null;

async function startGenerateSuite() {
  const name = document.getElementById("gen-suite-name").value.trim() || "Suite Generata AI";
  const docIds = [...document.querySelectorAll(".gen-doc-check:checked")].map(el => el.value);
  const categories = [...document.querySelectorAll("#gen-categories input:checked")].map(el => el.value);
  const nPerCat = parseInt(document.getElementById("gen-n-per-cat").value) || 5;

  if (!docIds.length)    { toast("Seleziona almeno un documento", false); return; }
  if (!categories.length){ toast("Seleziona almeno una categoria", false); return; }

  document.getElementById("btn-generate").disabled = true;
  const wrap = document.getElementById("gen-progress-wrap");
  const bar  = document.getElementById("gen-progress-bar");
  const lbl  = document.getElementById("gen-progress-label");
  const log  = document.getElementById("gen-log");
  wrap.classList.remove("hidden");
  log.classList.remove("hidden");
  log.innerHTML = "";
  bar.style.width = "5%";
  lbl.textContent = "Avvio generazione…";

  const _addGenLog = (msg, cls = "text-slate-400") => {
    const p = document.createElement("p");
    p.className = cls;
    p.textContent = msg;
    log.appendChild(p);
    log.scrollTop = log.scrollHeight;
  };

  try {
    const res = await API.post("/api/suites/generate", {
      suite_name: name, doc_ids: docIds, categories, n_per_category: nPerCat,
    });
    const jobId = res.job_id;

    if (_genSse) _genSse.close();
    _genSse = new EventSource(`/api/suites/generate/${jobId}/progress`);
    _genSse.onmessage = ev => {
      const data = JSON.parse(ev.data);

      if (data.type === "progress") {
        const pct = data.total > 0 ? Math.round((data.done / data.total) * 100) : 10;
        bar.style.width = `${pct}%`;
        lbl.textContent = data.label || "";
        _addGenLog(`⏳ ${data.label} (${data.done}/${data.total})…`);

      } else if (data.type === "log") {
        _addGenLog(data.message, "text-green-400");

      } else if (data.type === "warning") {
        _addGenLog(`⚠ ${data.message}`, "text-amber-400");
        lbl.textContent = `Avviso — vedi log`;

      } else if (data.type === "error") {
        _addGenLog(`✗ ERRORE: ${data.message}`, "text-red-400");
        lbl.textContent = "Generazione fallita — vedi log sopra";
        bar.style.width = "0%";
        document.getElementById("btn-generate").disabled = false;
        _genSse.close();
        // NON chiude il modal — l'utente vede il log

      } else if (data.type === "done") {
        bar.style.width = "100%";
        lbl.textContent = `Completato: ${data.count} test case generati`;
        _addGenLog(`✓ Suite creata con ${data.count} test case`, "text-cyan-400");
        _genSse.close();
        setTimeout(() => {
          closeModal("modal-generate");
          loadSuites();
        }, 1200);
      }
    };
    _genSse.onerror = () => {
      _genSse.close();
      document.getElementById("btn-generate").disabled = false;
      _addGenLog("✗ Connessione SSE persa", "text-red-400");
    };
  } catch (e) {
    toast(e.message, false);
    _addGenLog(`✗ ${e.message}`, "text-red-400");
    document.getElementById("btn-generate").disabled = false;
  }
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
