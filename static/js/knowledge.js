// Knowledge Base view

let _kbDocs = [];

async function loadKnowledgeDocs() {
  try {
    _kbDocs = await API.get("/api/knowledge");
  } catch {
    _kbDocs = [];
  }
  _renderKbDocs();
}

function _renderKbDocs() {
  const list  = document.getElementById("kb-docs-list");
  const empty = document.getElementById("kb-empty");
  if (!list) return;

  if (_kbDocs.length === 0) {
    list.innerHTML = "";
    empty.classList.remove("hidden");
    return;
  }
  empty.classList.add("hidden");

  list.innerHTML = _kbDocs.map(d => `
    <div class="glass border border-slate-800 rounded-xl p-3 flex items-center gap-3">
      <span class="text-cyan-400 text-lg">◧</span>
      <div class="flex-1 min-w-0">
        <p class="text-[11px] text-slate-200 font-mono truncate">${escapeHtml(d.filename || d.name)}</p>
        <p class="text-[10px] text-slate-500">${(d.size_chars || 0).toLocaleString()} caratteri · ${_fmtDate(d.created_at)}</p>
      </div>
      <button onclick="deleteKnowledgeDoc('${d._id}')"
        class="text-slate-600 hover:text-red-400 transition-colors text-lg leading-none px-1 shrink-0">×</button>
    </div>`).join("");
}

async function uploadKnowledgeDoc(event) {
  const file = event.target.files[0];
  if (!file) return;
  event.target.value = "";

  const fd = new FormData();
  fd.append("file", file);

  try {
    await API.postFormData("/api/knowledge", fd);
    toast(`"${file.name}" caricato`);
    await loadKnowledgeDocs();
  } catch (e) {
    toast(e.message, false);
  }
}

async function deleteKnowledgeDoc(id) {
  try {
    await API.delete(`/api/knowledge/${id}`);
    _kbDocs = _kbDocs.filter(d => d._id !== id);
    _renderKbDocs();
    toast("Documento eliminato");
  } catch (e) {
    toast(e.message, false);
  }
}

function _fmtDate(iso) {
  if (!iso) return "";
  try { return new Date(iso).toLocaleDateString("it-IT"); } catch { return iso; }
}
