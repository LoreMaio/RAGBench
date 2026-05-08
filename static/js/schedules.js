// Run Schedules UI
let _schedulesSuites    = [];
let _schedulesTemplates = [];

async function initSchedules() {
  await Promise.all([_loadSchedulesMeta(), loadSchedules()]);
}

async function _loadSchedulesMeta() {
  try {
    [_schedulesSuites, _schedulesTemplates] = await Promise.all([
      API.get("/api/suites"),
      API.get("/api/run-templates/"),
    ]);
  } catch {}
}

async function loadSchedules() {
  const list    = document.getElementById("schedules-list");
  const empty   = document.getElementById("schedules-empty");
  const loading = document.getElementById("schedules-loading");
  if (!list) return;

  loading?.classList.remove("hidden");
  list.classList.add("hidden");
  empty?.classList.add("hidden");

  try {
    const schedules = await API.get("/api/schedules");
    loading?.classList.add("hidden");

    if (!schedules.length) {
      empty?.classList.remove("hidden");
      return;
    }

    list.classList.remove("hidden");
    list.innerHTML = schedules.map(s => _renderScheduleCard(s)).join("");
  } catch (e) {
    loading?.classList.add("hidden");
    toast(e.message, false);
  }
}

function _cronLabel(cron) {
  if (!cron) return "—";
  const h   = String(cron.hour).padStart(2, "0");
  const m   = String(cron.minute).padStart(2, "0");
  const dow = cron.day_of_week || "*";
  const dowLabel = {
    "*":       "ogni giorno",
    "mon-fri": "lun–ven",
    "sat,sun": "weekend",
    "mon": "lunedì", "tue": "martedì", "wed": "mercoledì",
    "thu": "giovedì", "fri": "venerdì", "sat": "sabato", "sun": "domenica",
  }[dow] || dow;
  return `${dowLabel} alle ${h}:${m} UTC`;
}

function _renderScheduleCard(s) {
  const nextRun  = s.next_run_at  ? new Date(s.next_run_at).toLocaleString("it-IT")  : "—";
  const lastRun  = s.last_run_at  ? new Date(s.last_run_at).toLocaleString("it-IT")  : "Mai";
  const enabled  = s.enabled;
  return `
    <div class="glass rounded-2xl p-4 border ${enabled ? "border-slate-700/60" : "border-slate-800/40 opacity-60"}">
      <div class="flex items-start justify-between gap-3">
        <div class="flex-1 min-w-0">
          <div class="flex items-center gap-2 mb-1">
            <span class="text-sm font-bold text-slate-200">${escapeHtml(s.name)}</span>
            <span class="text-xs px-1.5 py-0.5 rounded-full border ${enabled ? "text-green-400 border-green-500/30 bg-green-500/10" : "text-slate-500 border-slate-700"}">
              ${enabled ? "attivo" : "disattivato"}
            </span>
          </div>
          <div class="grid grid-cols-2 gap-x-4 gap-y-0.5 text-xs text-slate-500 mt-1">
            <span>Suite: <span class="text-slate-400">${escapeHtml(s.suite_name)}</span></span>
            <span>Template: <span class="text-slate-400">${escapeHtml(s.template_name)}</span></span>
            <span>Orario: <span class="text-slate-400">${_cronLabel(s.cron)}</span></span>
            <span>Prossimo run: <span class="text-cyan-400">${nextRun}</span></span>
            <span>Ultimo run: <span class="text-slate-400">${lastRun}</span></span>
            <span>Nome run: <span class="text-slate-400 font-mono">${escapeHtml(s.run_name_template || "Scheduled {date}")}</span></span>
          </div>
        </div>
        <div class="flex items-center gap-1.5 shrink-0">
          <button onclick="toggleSchedule('${s._id}', ${!enabled})"
            class="btn-secondary text-xs px-2.5 py-1.5" title="${enabled ? "Disattiva" : "Attiva"}">
            ${enabled ? "⏸" : "▶"}
          </button>
          <button onclick="runScheduleNow('${s._id}')"
            class="btn-secondary text-xs px-2.5 py-1.5" title="Avvia ora">⚡</button>
          <button onclick="deleteSchedule('${s._id}')"
            class="text-xs text-slate-600 hover:text-red-400 transition-colors px-1.5 py-1.5" title="Elimina">✕</button>
        </div>
      </div>
    </div>`;
}

function openNewScheduleModal() {
  // Popola suite dropdown
  const suitesSel = document.getElementById("sched-suite-select");
  if (suitesSel) {
    suitesSel.innerHTML = '<option value="">— seleziona suite —</option>' +
      _schedulesSuites.map(s =>
        `<option value="${s._id}">${escapeHtml(s.name)}</option>`
      ).join("");
  }
  // Popola template dropdown
  const tmplSel = document.getElementById("sched-template-select");
  if (tmplSel) {
    tmplSel.innerHTML = '<option value="">— seleziona template —</option>' +
      _schedulesTemplates.map(t =>
        `<option value="${t._id}">${escapeHtml(t.name)} (${t.target_count} target)</option>`
      ).join("");
  }
  // Reset campi
  ["sched-name", "sched-run-name-tmpl", "sched-hour", "sched-minute"].forEach(id => {
    const el = document.getElementById(id);
    if (el) el.value = id === "sched-hour" ? "2" : id === "sched-minute" ? "0" : "";
  });
  const dowEl = document.getElementById("sched-dow");
  if (dowEl) dowEl.value = "*";
  const enabledEl = document.getElementById("sched-enabled");
  if (enabledEl) enabledEl.checked = true;

  document.getElementById("modal-schedule").classList.remove("hidden");
}

async function saveSchedule() {
  const name       = document.getElementById("sched-name")?.value.trim();
  const suiteId    = document.getElementById("sched-suite-select")?.value;
  const templateId = document.getElementById("sched-template-select")?.value;
  const hour       = parseInt(document.getElementById("sched-hour")?.value ?? "0", 10);
  const minute     = parseInt(document.getElementById("sched-minute")?.value ?? "0", 10);
  const dow        = document.getElementById("sched-dow")?.value || "*";
  const runNameTpl = document.getElementById("sched-run-name-tmpl")?.value.trim() || "Scheduled {date}";
  const enabled    = document.getElementById("sched-enabled")?.checked ?? true;

  if (!name)       { toast("Inserisci un nome", false); return; }
  if (!suiteId)    { toast("Seleziona una suite", false); return; }
  if (!templateId) { toast("Seleziona un run template", false); return; }

  try {
    await API.post("/api/schedules", {
      name, suite_id: suiteId, template_id: templateId,
      run_name_template: runNameTpl,
      cron: { hour, minute, day_of_week: dow },
      enabled,
    });
    toast("Schedule creato");
    closeModal("modal-schedule");
    loadSchedules();
  } catch (e) { toast(e.message, false); }
}

async function toggleSchedule(id, enabled) {
  try {
    await API.patch(`/api/schedules/${id}`, { enabled });
    toast(enabled ? "Schedule attivato" : "Schedule disattivato");
    loadSchedules();
  } catch (e) { toast(e.message, false); }
}

async function runScheduleNow(id) {
  if (!confirm("Avviare un run immediato per questo schedule?")) return;
  try {
    const res = await API.post(`/api/schedules/${id}/run-now`, {});
    toast(`Run avviato — ID: ${res.run_id}`);
    loadSchedules();
  } catch (e) { toast(e.message, false); }
}

async function deleteSchedule(id) {
  if (!confirm("Eliminare questo schedule?")) return;
  try {
    await API.delete(`/api/schedules/${id}`);
    toast("Schedule eliminato");
    loadSchedules();
  } catch (e) { toast(e.message, false); }
}
