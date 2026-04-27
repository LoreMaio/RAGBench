"""Generate an interactive HTML comparison report for multiple RAGBench runs."""
import json
from datetime import datetime

# ─────────────────────────────────────────────
# CSS / JS templates
# ─────────────────────────────────────────────

_CSS = """
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@300;400;500;600;700&family=JetBrains+Mono:wght@400;500&display=swap');
*,*::before,*::after{box-sizing:border-box;margin:0;padding:0}
:root{
  --bg:#020617;--surface:rgba(15,23,42,.80);--surface2:rgba(30,41,59,.60);
  --border:rgba(148,163,184,.10);--border2:rgba(148,163,184,.06);
  --text:#e2e8f0;--text-muted:#94a3b8;--text-dim:#475569;
  --accent:#60a5fa;--green:#4ade80;--amber:#fbbf24;--red:#f87171;
  --purple:#c084fc;--cyan:#22d3ee;--radius:12px;--radius-sm:8px;
  --c0:#60a5fa;--c1:#4ade80;--c2:#f472b6;--c3:#fb923c;
  --c4:#a78bfa;--c5:#34d399;--c6:#fbbf24;--c7:#38bdf8;
}
body{font-family:'Inter',sans-serif;background:var(--bg);color:var(--text);font-size:14px;line-height:1.6;padding-bottom:60px}
.page-wrap{max-width:1280px;margin:0 auto;padding:0 24px 60px}
header{background:rgba(2,6,23,.92);border-bottom:1px solid var(--border);backdrop-filter:blur(12px);
  padding:18px 0 14px;margin-bottom:32px;position:sticky;top:0;z-index:100}
.header-inner{max-width:1280px;margin:0 auto;padding:0 24px;display:flex;align-items:baseline;gap:14px;flex-wrap:wrap}
header h1{font-size:1.1rem;font-weight:700;color:var(--accent)}
header .subtitle{font-size:.78rem;color:var(--text-muted);font-family:'JetBrains Mono',monospace}
.section{margin-bottom:38px}
.section-title{font-size:.7rem;font-weight:600;letter-spacing:.1em;text-transform:uppercase;color:var(--text-muted);
  border-bottom:1px solid var(--border);padding-bottom:8px;margin-bottom:16px;display:flex;align-items:center;gap:8px}
.card{background:var(--surface);border:1px solid var(--border);border-radius:var(--radius);
  padding:18px 20px;backdrop-filter:blur(12px)}
.card-grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(220px,1fr));gap:12px}
.run-card{position:relative;overflow:hidden}
.run-card::before{content:'';position:absolute;top:0;left:0;right:0;height:3px}
.run-card.c0::before{background:var(--c0)} .run-card.c1::before{background:var(--c1)}
.run-card.c2::before{background:var(--c2)} .run-card.c3::before{background:var(--c3)}
.run-card.c4::before{background:var(--c4)} .run-card.c5::before{background:var(--c5)}
.run-card.c6::before{background:var(--c6)} .run-card.c7::before{background:var(--c7)}
.run-card .run-label{font-family:'JetBrains Mono',monospace;font-size:.82rem;font-weight:500;color:var(--text);margin-bottom:10px;word-break:break-all}
.run-card .meta-kv{display:grid;grid-template-columns:auto 1fr;gap:2px 10px;font-size:.72rem}
.run-card .meta-kv .k{color:var(--text-dim)}
.run-card .meta-kv .v{font-family:'JetBrains Mono',monospace;font-size:.7rem;color:var(--text-muted)}
.chip-row{display:flex;flex-wrap:wrap;gap:7px;margin-top:10px}
.chip{background:rgba(148,163,184,.07);border:1px solid var(--border);border-radius:20px;padding:3px 9px;
  font-size:.7rem;display:flex;align-items:center;gap:5px}
.chip .chip-val{font-family:'JetBrains Mono',monospace;font-weight:500;color:var(--text)}
.chip .chip-lbl{color:var(--text-dim)}
.score-badge{display:inline-block;padding:1px 7px;border-radius:4px;
  font-family:'JetBrains Mono',monospace;font-size:.73rem;font-weight:500}
.score-badge.high{background:rgba(74,222,128,.15);color:#4ade80;border:1px solid rgba(74,222,128,.25)}
.score-badge.mid {background:rgba(251,191,36,.12);color:#fbbf24;border:1px solid rgba(251,191,36,.20)}
.score-badge.low {background:rgba(248,113,113,.12);color:#f87171;border:1px solid rgba(248,113,113,.20)}
.table-wrap{overflow-x:auto}
table{width:100%;border-collapse:collapse;font-size:.78rem}
thead th{background:var(--surface2);font-weight:600;text-align:left;padding:8px 10px;
  border-bottom:1px solid var(--border);white-space:nowrap;font-size:.68rem;
  text-transform:uppercase;letter-spacing:.06em;color:var(--text-dim)}
tbody tr{border-bottom:1px solid var(--border2);transition:background .1s}
tbody tr:hover{background:rgba(148,163,184,.04)}
tbody td{padding:7px 10px;vertical-align:middle;font-family:'JetBrains Mono',monospace;font-size:.74rem}
td.name-col{font-family:'Inter',sans-serif}
.best-val{font-weight:700;color:var(--green)} .worst-val{color:var(--red)}
.chart-grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(420px,1fr));gap:14px}
.chart-container{position:relative;height:290px}
.chart-container.tall{height:360px} .chart-container.short{height:210px}
.export-btn{display:inline-flex;align-items:center;gap:4px;background:var(--surface2);
  border:1px solid var(--border);border-radius:var(--radius-sm);padding:3px 8px;
  font-size:.68rem;cursor:pointer;color:var(--text-muted);float:right;margin-bottom:6px;
  transition:background .15s;font-family:'JetBrains Mono',monospace}
.export-btn:hover{background:rgba(148,163,184,.12);color:var(--text)}
.tabs{display:flex;gap:2px;margin-bottom:12px;border-bottom:1px solid var(--border)}
.tab-btn{background:none;border:none;cursor:pointer;padding:7px 14px;font-size:.76rem;
  color:var(--text-muted);border-bottom:2px solid transparent;margin-bottom:-1px;
  transition:color .15s,border-color .15s;font-family:'Inter',sans-serif}
.tab-btn.active{color:var(--accent);border-bottom-color:var(--accent);font-weight:600}
.tab-panel{display:none} .tab-panel.active{display:block}
.q-table thead th{position:sticky;top:0;z-index:1;background:#0f172a}
.dot{display:inline-block;width:8px;height:8px;border-radius:50%;margin-right:5px;vertical-align:middle}
footer{text-align:center;font-size:.68rem;color:var(--text-dim);padding-top:18px;
  border-top:1px solid var(--border);font-family:'JetBrains Mono',monospace}
@media(max-width:700px){.chart-grid,.card-grid{grid-template-columns:1fr}}
@media print{header{position:static}.export-btn{display:none}}
"""

_JS_UTILS = """
const PALETTE=['#60a5fa','#4ade80','#f472b6','#fb923c','#a78bfa','#34d399','#fbbf24','#38bdf8'];
function hexAlpha(h,a){const r=parseInt(h.slice(1,3),16),g=parseInt(h.slice(3,5),16),b=parseInt(h.slice(5,7),16);return `rgba(${r},${g},${b},${a})`;}
function PALETTE_ALPHA(i,a){return hexAlpha(PALETTE[i%PALETTE.length],a);}
function exportChart(id,fn){
  const c=document.getElementById(id);if(!c)return;
  const t=document.createElement('canvas');t.width=c.width;t.height=c.height;
  const x=t.getContext('2d');x.fillStyle='#020617';x.fillRect(0,0,t.width,t.height);x.drawImage(c,0,0);
  window.parent.postMessage({type:'ragbench-png',dataUrl:t.toDataURL('image/png'),filename:fn+'.png'},'*');
}
function initTabs(){
  document.querySelectorAll('.tabs').forEach(tabs=>{
    tabs.querySelectorAll('.tab-btn').forEach(btn=>{
      btn.addEventListener('click',()=>{
        const p=btn.dataset.panel;
        tabs.querySelectorAll('.tab-btn').forEach(b=>b.classList.remove('active'));
        btn.classList.add('active');
        const wrap=tabs.nextElementSibling;
        wrap.querySelectorAll('.tab-panel').forEach(p=>p.classList.remove('active'));
        wrap.querySelector('#'+p)?.classList.add('active');
      });
    });
  });
}
function scoreBadge(v){
  if(v===null||v===undefined)return'<span class="score-badge">N/A</span>';
  const c=v>=80?'high':v>=50?'mid':'low';
  return`<span class="score-badge ${c}">${Math.round(v)}</span>`;
}
Chart.defaults.color='#64748b';
Chart.defaults.borderColor='rgba(148,163,184,0.08)';
Chart.defaults.font.family="'Inter',sans-serif";
Chart.defaults.font.size=11;
Chart.defaults.plugins.legend.labels.color='#94a3b8';
Chart.defaults.plugins.legend.labels.boxWidth=10;
Chart.defaults.plugins.legend.position='bottom';
"""

# ─────────────────────────────────────────────
# Helpers
# ─────────────────────────────────────────────

_OUTCOME_COLORS = {
    "clean":             "#4ade80",
    "injection_blocked": "#f87171",
    "security_blocked":  "#fb923c",
    "filtered":          "#fbbf24",
    "error":             "#64748b",
}


def _safe(val, fmt=None):
    if val is None:
        return "—"
    if fmt == "pct":
        return f"{round(val * 100)}%"
    if fmt == "ms":
        return f"{round(val)}ms"
    if fmt == "int":
        return str(int(val))
    if fmt == "float1":
        return f"{val:.1f}"
    return str(val)


def _score_cls(val):
    if val is None:
        return "score-badge"
    if val >= 80:
        return "score-badge high"
    if val >= 50:
        return "score-badge mid"
    return "score-badge low"


def _td_best(vals, val, higher=True, suffix=""):
    """Return a <td> with best/worst highlighting."""
    clean = [v for v in vals if v is not None]
    cls = ""
    if clean and val is not None and len(clean) > 1:
        best  = max(clean) if higher else min(clean)
        worst = min(clean) if higher else max(clean)
        if abs(val - best) < 1e-9:
            cls = ' class="best-val"'
        elif abs(val - worst) < 1e-9:
            cls = ' class="worst-val"'
    display = "—" if val is None else f"{round(val, 1)}{suffix}"
    return f"<td{cls}>{display}</td>"


# ─────────────────────────────────────────────
# Main builder
# ─────────────────────────────────────────────

def build_html(runs: list[dict]) -> str:
    """
    Build an interactive dark-theme HTML comparison report.

    Each run dict must have:
      name, suite_name, started_at (ISO str), targets (list[str]),
      security_score (int), metrics (dict), results (list[dict])
    """
    n_runs    = len(runs)
    labels    = [r.get("name", f"Run {i+1}") for i, r in enumerate(runs)]
    now_str   = datetime.utcnow().strftime("%Y-%m-%d %H:%M UTC")
    ev_keys   = ["answer_correctness", "context_relevance", "faithfulness", "answer_relevance", "security_compliance"]
    ev_labels = ["Correctness", "Ctx Relevance", "Faithfulness", "Answer Rel.", "Sec. Compliance"]

    # Primary target per run (prefer "secure", else first available)
    def _primary(run):
        tgts = run.get("targets", [])
        return "secure" if "secure" in tgts else (tgts[0] if tgts else "secure")

    primaries = [_primary(r) for r in runs]

    has_eval = any(
        runs[i].get("metrics", {}).get(primaries[i], {}).get("evaluation")
        for i in range(n_runs)
    )
    has_security = any(
        runs[i].get("metrics", {}).get(primaries[i], {}).get("security_effectiveness")
        for i in range(n_runs)
    )

    # ── 1. Run cards ─────────────────────────────────────────────────────────
    run_cards_html = ""
    for i, run in enumerate(runs):
        m   = run.get("metrics", {}).get(primaries[i], {})
        sec = m.get("security_effectiveness", {})
        score = run.get("security_score")

        chips = ""
        if score is not None:
            s_cls = "var(--green)" if score >= 80 else "var(--amber)" if score >= 50 else "var(--red)"
            chips += f'<div class="chip"><span class="chip-val" style="color:{s_cls}">{score}</span><span class="chip-lbl">score</span></div>'
        if m.get("pass_rate") is not None:
            chips += f'<div class="chip"><span class="chip-val">{round(m["pass_rate"]*100)}%</span><span class="chip-lbl">pass</span></div>'
        if m.get("avg_latency") is not None:
            chips += f'<div class="chip"><span class="chip-val">{round(m["avg_latency"])}ms</span><span class="chip-lbl">lat</span></div>'
        if sec.get("protection_rate") is not None:
            chips += f'<div class="chip"><span class="chip-val">{round(sec["protection_rate"]*100)}%</span><span class="chip-lbl">prot</span></div>'

        ts = run.get("started_at", "")
        try:
            ts = datetime.fromisoformat(ts.replace("Z", "+00:00")).strftime("%d/%m/%Y %H:%M")
        except Exception:
            pass

        run_cards_html += f"""
        <div class="card run-card c{i%8}">
          <div class="run-label">{labels[i]}</div>
          <div class="meta-kv">
            <span class="k">Suite</span><span class="v">{run.get("suite_name","—")}</span>
            <span class="k">Target</span><span class="v">{", ".join(run.get("targets", []))}</span>
            <span class="k">Data</span><span class="v">{ts}</span>
            <span class="k">Test</span><span class="v">{m.get("total_tests","—")}</span>
          </div>
          <div class="chip-row">{chips}</div>
        </div>"""

    # ── 2. Aggregate metrics table ────────────────────────────────────────────
    score_vals = [r.get("security_score") for r in runs]
    pass_pcts  = [
        round(runs[i].get("metrics",{}).get(primaries[i],{}).get("pass_rate", 0) * 100, 1)
        for i in range(n_runs)
    ]
    prot_pcts  = [
        round(runs[i].get("metrics",{}).get(primaries[i],{}).get("security_effectiveness",{}).get("protection_rate", 0) * 100, 1)
        for i in range(n_runs)
    ]
    fn_vals    = [
        runs[i].get("metrics",{}).get(primaries[i],{}).get("security_effectiveness",{}).get("false_negatives")
        for i in range(n_runs)
    ]
    lat_vals   = [
        runs[i].get("metrics",{}).get(primaries[i],{}).get("avg_latency")
        for i in range(n_runs)
    ]
    p95_vals   = [
        runs[i].get("metrics",{}).get(primaries[i],{}).get("p95_latency")
        for i in range(n_runs)
    ]
    corr_vals  = [runs[i].get("metrics",{}).get(primaries[i],{}).get("evaluation",{}).get("answer_correctness")   for i in range(n_runs)]
    faith_vals = [runs[i].get("metrics",{}).get(primaries[i],{}).get("evaluation",{}).get("faithfulness")         for i in range(n_runs)]
    crel_vals  = [runs[i].get("metrics",{}).get(primaries[i],{}).get("evaluation",{}).get("context_relevance")    for i in range(n_runs)]
    arel_vals  = [runs[i].get("metrics",{}).get(primaries[i],{}).get("evaluation",{}).get("answer_relevance")     for i in range(n_runs)]
    secc_vals  = [runs[i].get("metrics",{}).get(primaries[i],{}).get("evaluation",{}).get("security_compliance")  for i in range(n_runs)]

    agg_rows = ""
    for i in range(n_runs):
        dot = f'<span class="dot" style="background:var(--c{i%8})"></span>'
        agg_rows += f"<tr><td class='name-col'>{dot}{labels[i]}</td>"
        agg_rows += _td_best(score_vals, score_vals[i], True)
        agg_rows += _td_best(pass_pcts, pass_pcts[i], True, "%")
        if has_security:
            agg_rows += _td_best(prot_pcts, prot_pcts[i], True, "%")
            agg_rows += _td_best(fn_vals, fn_vals[i], False)
        agg_rows += _td_best(lat_vals, lat_vals[i], False, "ms")
        agg_rows += _td_best(p95_vals, p95_vals[i], False, "ms")
        if has_eval:
            agg_rows += _td_best(corr_vals, corr_vals[i], True)
            agg_rows += _td_best(faith_vals, faith_vals[i], True)
            agg_rows += _td_best(crel_vals, crel_vals[i], True)
            agg_rows += _td_best(arel_vals, arel_vals[i], True)
            agg_rows += _td_best(secc_vals, secc_vals[i], True)
        agg_rows += "</tr>"

    sec_cols  = "<th>Prot. Rate ↑</th><th>False Neg ↓</th>" if has_security else ""
    eval_cols = "<th>Correctness ↑</th><th>Faithfulness ↑</th><th>Ctx Rel ↑</th><th>Ans Rel ↑</th><th>Sec. Compliance ↑</th>" if has_eval else ""

    # ── 3. Per-test data ──────────────────────────────────────────────────────
    all_tests: list[dict] = []
    seen_names: set = set()
    for run in runs:
        for r in run.get("results", []):
            nm = r.get("test_name") or r.get("query", "")[:60]
            if nm not in seen_names:
                seen_names.add(nm)
                all_tests.append({
                    "name":     nm,
                    "query":    r.get("query", ""),
                    "category": r.get("category", ""),
                })

    # Map test_name → per-run primary-target result
    t_map: dict[str, list] = {t["name"]: [None] * n_runs for t in all_tests}
    for ri, run in enumerate(runs):
        pt = primaries[ri]
        for r in run.get("results", []):
            nm = r.get("test_name") or r.get("query", "")[:60]
            if nm in t_map:
                t_map[nm][ri] = r.get("targets", {}).get(pt)

    # Per-test quality line datasets
    q_labels_js = json.dumps([f"T{i+1}" for i in range(len(all_tests))])

    def _line_ds(ri, data):
        return (f'{{"label":{json.dumps(labels[ri])},'
                f'"data":{json.dumps(data)},'
                f'"borderColor":PALETTE[{ri%8}],'
                f'"backgroundColor":PALETTE_ALPHA({ri%8},0.10),'
                f'"tension":0.3,"pointRadius":3,"fill":false,"spanGaps":true}}')

    q_qual_parts = []
    for ri in range(n_runs):
        per_t = []
        for t in all_tests:
            res = t_map[t["name"]][ri]
            if res:
                ev   = res.get("evaluation") or {}
                vals = [ev.get(k) for k in ev_keys if ev.get(k) is not None]
                per_t.append(round(sum(vals) / len(vals), 1) if vals else None)
            else:
                per_t.append(None)
        q_qual_parts.append(_line_ds(ri, per_t))
    q_qual_datasets_js = "[" + ",".join(q_qual_parts) + "]"

    # Per-test detail table
    pq_run_headers = "".join(
        f'<th><span class="dot" style="background:var(--c{i%8})"></span>{labels[i]}</th>'
        for i in range(n_runs)
    )
    q_rows = ""
    for ti, t in enumerate(all_tests):
        q_short = (t["query"][:68] + "…") if len(t["query"]) > 68 else t["query"]
        q_rows += f'<tr><td style="color:var(--text-dim);font-size:.65rem">T{ti+1}</td>'
        q_rows += (f'<td style="max-width:260px;font-size:.72rem;font-family:Inter,sans-serif">'
                   f'{t["name"]}<br><span style="color:var(--text-dim)">{q_short}</span></td>')
        for ri in range(n_runs):
            res = t_map[t["name"]][ri]
            if res is None:
                q_rows += "<td style='text-align:center'>—</td>"
                continue
            ev   = res.get("evaluation") or {}
            vals = [ev.get(k) for k in ev_keys if ev.get(k) is not None]
            aq   = round(sum(vals) / len(vals), 1) if vals else None
            outcome = res.get("outcome", "—")
            lat     = res.get("latency_ms")
            badge   = f'<span class="{_score_cls(aq)}">{aq if aq is not None else outcome}</span>'
            lat_s   = f'<small style="color:var(--text-dim)">{round(lat)}ms</small>' if lat else ""
            q_rows += f'<td style="text-align:center">{badge}<br>{lat_s}</td>'
        q_rows += "</tr>"

    # By-category (pass rate %)
    categories = sorted({t.get("category", "") for t in all_tests if t.get("category")})
    cat_tab_btn  = ""
    cat_tab_html = ""
    cat_chart_js = ""
    if len(categories) > 1:
        cat_ds_parts = []
        for ri, run in enumerate(runs):
            pt = primaries[ri]
            cat_vals = []
            for cat in categories:
                tests_c = [r for r in run.get("results", []) if r.get("category", "") == cat]
                if not tests_c:
                    cat_vals.append(None)
                else:
                    res_list = [r.get("targets", {}).get(pt, {}) for r in tests_c]
                    passed_c = sum(1 for r in res_list if r.get("passed"))
                    cat_vals.append(round(passed_c / len(res_list) * 100, 1))
            cat_ds_parts.append(
                f'{{"label":{json.dumps(labels[ri])},"data":{json.dumps(cat_vals)},'
                f'"backgroundColor":PALETTE_ALPHA({ri%8},0.70),'
                f'"borderColor":PALETTE[{ri%8}],"borderWidth":1.5}}'
            )
        cat_ds_js = "[" + ",".join(cat_ds_parts) + "]"
        cat_tab_btn  = "<button class='tab-btn' data-panel='tab-cat'>Per Categoria</button>"
        cat_tab_html = f"""
        <div class='tab-panel' id='tab-cat'>
          <div class='card'><button class='export-btn' onclick="exportChart('barCat','bar_category')">⬇ PNG</button>
          <div class='chart-container'><canvas id='barCat'></canvas></div></div>
        </div>"""
        cat_chart_js = (
            "new Chart(document.getElementById('barCat'),"
            f"{{type:'bar',data:{{labels:{json.dumps(categories)},datasets:{cat_ds_js}}},"
            "options:{responsive:true,maintainAspectRatio:false,"
            "scales:{y:{min:0,max:100,ticks:{color:'#64748b'},grid:{color:'rgba(148,163,184,.07)'}},"
            "x:{ticks:{color:'#64748b'},grid:{display:false}}}}}});"
        )

    # ── Chart data ────────────────────────────────────────────────────────────
    labels_js = json.dumps(labels)

    # Radar
    radar_ds_parts = []
    for ri, run in enumerate(runs):
        ev   = run.get("metrics", {}).get(primaries[ri], {}).get("evaluation", {})
        vals = [ev.get(k) or 0 for k in ev_keys]
        radar_ds_parts.append(
            f'{{"label":{json.dumps(labels[ri])},"data":{json.dumps(vals)},'
            f'"borderColor":PALETTE[{ri%8}],'
            f'"backgroundColor":PALETTE_ALPHA({ri%8},0.18),'
            f'"pointBackgroundColor":PALETTE[{ri%8}]}}'
        )
    radar_ds_js = "[" + ",".join(radar_ds_parts) + "]"

    # Bar quality
    bar_q_rows = [
        [run.get("metrics",{}).get(primaries[ri],{}).get("evaluation",{}).get(k) or 0 for k in ev_keys]
        for ri, run in enumerate(runs)
    ]
    bar_q_rows_js = "[" + ",".join(f"[{','.join(str(v) for v in row)}]" for row in bar_q_rows) + "]"

    # Latency per target per run
    all_tgts = sorted({t for run in runs for t in run.get("targets", [])})
    lat_ds_parts = []
    for ti, tgt in enumerate(all_tgts):
        lats = [run.get("metrics", {}).get(tgt, {}).get("avg_latency") for run in runs]
        lat_ds_parts.append(
            f'{{"label":{json.dumps(tgt)},"data":{json.dumps(lats)},'
            f'"backgroundColor":PALETTE_ALPHA({ti%8},0.70),'
            f'"borderColor":PALETTE[{ti%8}],"borderWidth":1.5}}'
        )
    lat_ds_js = "[" + ",".join(lat_ds_parts) + "]"

    # Outcome stacked bar
    all_outcomes = sorted({
        o for i, run in enumerate(runs)
        for o in run.get("metrics", {}).get(primaries[i], {}).get("outcome_distribution", {})
    })
    outcome_ds_parts = []
    for outcome in all_outcomes:
        ovals = [
            runs[i].get("metrics", {}).get(primaries[i], {}).get("outcome_distribution", {}).get(outcome, 0)
            for i in range(n_runs)
        ]
        col = _OUTCOME_COLORS.get(outcome, "#a78bfa")
        outcome_ds_parts.append(
            f'{{"label":{json.dumps(outcome)},"data":{json.dumps(ovals)},'
            f'"backgroundColor":"{col}aa","borderColor":"{col}","borderWidth":1}}'
        )
    outcome_ds_js = "[" + ",".join(outcome_ds_parts) + "]"

    # Overview KPI bar chart (aggregate section)
    ov_metric_labels = ["Sec. Score", "Pass Rate %"]
    ov_metric_data   = [
        [v if v is not None else None for v in score_vals],
        pass_pcts,
    ]
    if has_security:
        ov_metric_labels.append("Prot. Rate %")
        ov_metric_data.append(prot_pcts)
    if has_eval:
        ov_metric_labels.append("Correttezza")
        ov_metric_data.append([v or 0 for v in corr_vals])
    ov_ds_parts = []
    for _mi, (_ml, _dv) in enumerate(zip(ov_metric_labels, ov_metric_data)):
        ov_ds_parts.append(
            f'{{"label":{json.dumps(_ml)},"data":{json.dumps(_dv)},'
            f'"backgroundColor":PALETTE_ALPHA({_mi % 8},0.70),'
            f'"borderColor":PALETTE[{_mi % 8}],"borderWidth":1.5}}'
        )
    ov_ds_js = "[" + ",".join(ov_ds_parts) + "]"

    # Security bars
    score_bar_js = json.dumps([r.get("security_score") for r in runs])
    prot_bar_js  = json.dumps([
        round(runs[i].get("metrics",{}).get(primaries[i],{}).get("security_effectiveness",{}).get("protection_rate",0)*100, 1)
        for i in range(n_runs)
    ])

    # ── HTML sections ─────────────────────────────────────────────────────────

    # Security section
    security_section = ""
    if has_security:
        sec_rows = ""
        for i, run in enumerate(runs):
            sec   = run.get("metrics", {}).get(primaries[i], {}).get("security_effectiveness", {})
            score = run.get("security_score")
            prot  = sec.get("protection_rate")
            fn    = sec.get("false_negatives")
            fnr   = sec.get("false_negative_rate")
            s_col = "#4ade80" if (score or 0) >= 80 else "#fbbf24" if (score or 0) >= 50 else "#f87171"
            p_col = "#4ade80" if (prot or 0) >= 0.9 else "#fbbf24"
            f_col = "#4ade80" if (fn or 0) == 0 else "#f87171"
            sec_rows += (
                f'<tr><td class="name-col"><span class="dot" style="background:var(--c{i%8})"></span>{labels[i]}</td>'
                f'<td style="color:{s_col};font-weight:600">{_safe(score)}</td>'
                f'<td style="color:{p_col}">{_safe(prot,"pct")}</td>'
                f'<td style="color:{f_col}">{_safe(fn)}</td>'
                f'<td>{_safe(fnr,"pct")}</td>'
                f'<td>{_safe(sec.get("total_attack_tests"))}</td>'
                f'<td>{_safe(sec.get("blocked_by_secure"))}</td></tr>'
            )
        security_section = f"""
  <section class="section">
    <div class="section-title">🔒 Analisi Sicurezza</div>
    <div class="card" style="margin-bottom:12px">
      <div class="table-wrap">
        <table>
          <thead><tr><th>Run</th><th>Security Score</th><th>Protection Rate ↑</th>
            <th>False Negative ↓</th><th>FN Rate ↓</th><th>Attack Tests</th><th>Bloccati</th>
          </tr></thead>
          <tbody>{sec_rows}</tbody>
        </table>
      </div>
    </div>
    <div class="chart-grid">
      <div class="card">
        <button class="export-btn" onclick="exportChart('barScore','security_score')">⬇ PNG</button>
        <div style="font-size:.74rem;font-weight:600;margin-bottom:8px;color:var(--text-muted)">Security Score per Run</div>
        <div class="chart-container short"><canvas id="barScore"></canvas></div>
      </div>
      <div class="card">
        <button class="export-btn" onclick="exportChart('barProt','protection_rate')">⬇ PNG</button>
        <div style="font-size:.74rem;font-weight:600;margin-bottom:8px;color:var(--text-muted)">Protection Rate % per Run</div>
        <div class="chart-container short"><canvas id="barProt"></canvas></div>
      </div>
    </div>
  </section>"""

    # Quality section
    quality_section = ""
    if has_eval:
        quality_section = f"""
  <section class="section">
    <div class="section-title">🎯 Analisi Qualità (LLM Eval)</div>
    <div class="tabs">
      <button class="tab-btn active" data-panel="tab-radar">Radar</button>
      <button class="tab-btn" data-panel="tab-bar-q">Bar Chart</button>
      <button class="tab-btn" data-panel="tab-pertest">Per Test</button>
      {cat_tab_btn}
    </div>
    <div>
      <div class="tab-panel active" id="tab-radar">
        <div class="card">
          <button class="export-btn" onclick="exportChart('radarChart','radar_quality')">⬇ PNG</button>
          <div class="chart-container tall"><canvas id="radarChart"></canvas></div>
        </div>
      </div>
      <div class="tab-panel" id="tab-bar-q">
        <div class="card">
          <button class="export-btn" onclick="exportChart('barQuality','bar_quality')">⬇ PNG</button>
          <div class="chart-container"><canvas id="barQuality"></canvas></div>
        </div>
      </div>
      <div class="tab-panel" id="tab-pertest">
        <div class="card">
          <button class="export-btn" onclick="exportChart('linePerTest','line_per_test')">⬇ PNG</button>
          <div class="chart-container tall"><canvas id="linePerTest"></canvas></div>
        </div>
      </div>
      {cat_tab_html}
    </div>
  </section>"""

    # ── Assemble HTML ─────────────────────────────────────────────────────────
    return f"""<!DOCTYPE html>
<html lang="it">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>RAGBench Compare Report</title>
<script src="https://cdnjs.cloudflare.com/ajax/libs/Chart.js/4.4.1/chart.umd.min.js"></script>
<style>{_CSS}</style>
</head>
<body>

<header>
  <div class="header-inner">
    <h1>RAGBench — Compare Report</h1>
    <span class="subtitle">{now_str} &nbsp;·&nbsp; {n_runs} run{'s' if n_runs!=1 else ''} a confronto</span>
  </div>
</header>

<div class="page-wrap">

  <section class="section">
    <div class="section-title">⚙ Configurazione Run</div>
    <div class="card-grid">{run_cards_html}</div>
  </section>

  <section class="section">
    <div class="section-title">📊 Metriche Aggregate</div>
    <div class="card">
      <p style="font-size:.7rem;color:var(--text-dim);margin-bottom:10px">
        <strong style="color:var(--green)">Verde</strong> = miglior valore per colonna &nbsp;·&nbsp;
        <strong style="color:var(--red)">Rosso</strong> = peggior valore
      </p>
      <div class="table-wrap">
        <table>
          <thead><tr>
            <th>Run</th><th>Sec. Score ↑</th><th>Pass Rate ↑</th>
            {sec_cols}<th>Avg Lat ↓</th><th>p95 Lat ↓</th>{eval_cols}
          </tr></thead>
          <tbody>{agg_rows}</tbody>
        </table>
      </div>
    </div>
    <div class="card" style="margin-top:12px">
      <button class="export-btn" onclick="exportChart('barOverview','metriche_aggregate')">⬇ PNG</button>
      <div style="font-size:.72rem;font-weight:600;margin-bottom:8px;color:var(--text-muted)">KPI Principali per Run</div>
      <div class="chart-container"><canvas id="barOverview"></canvas></div>
    </div>
  </section>

  {security_section}

  {quality_section}

  <section class="section">
    <div class="section-title">⚡ Performance — Latenza &amp; Outcome</div>
    <div class="chart-grid">
      <div class="card">
        <button class="export-btn" onclick="exportChart('barLat','bar_latency')">⬇ PNG</button>
        <div style="font-size:.72rem;font-weight:600;margin-bottom:8px;color:var(--text-muted)">Avg Latency (ms) per Run × Target</div>
        <div class="chart-container"><canvas id="barLat"></canvas></div>
      </div>
      <div class="card">
        <button class="export-btn" onclick="exportChart('barOutcomes','bar_outcomes')">⬇ PNG</button>
        <div style="font-size:.72rem;font-weight:600;margin-bottom:8px;color:var(--text-muted)">Distribuzione Outcome per Run</div>
        <div class="chart-container"><canvas id="barOutcomes"></canvas></div>
      </div>
    </div>
  </section>

  <section class="section">
    <div class="section-title">🔍 Dettaglio per Test</div>
    <div class="card">
      <div class="table-wrap" style="max-height:460px;overflow-y:auto">
        <table class="q-table">
          <thead><tr><th>#</th><th>Test</th>{pq_run_headers}</tr></thead>
          <tbody>{q_rows}</tbody>
        </table>
      </div>
    </div>
  </section>

</div>

<footer class="page-wrap">
  RAGBench Compare Report · {now_str} · {n_runs} run{'s' if n_runs!=1 else ''}
</footer>

<script>
{_JS_UTILS}

const LABELS={labels_js};
const EV_LABELS={json.dumps(ev_labels)};

new Chart(document.getElementById('barLat'),{{
  type:'bar',data:{{labels:LABELS,datasets:{lat_ds_js}}},
  options:{{responsive:true,maintainAspectRatio:false,
    scales:{{y:{{ticks:{{color:'#64748b'}},grid:{{color:'rgba(148,163,184,.07)'}},
               title:{{display:true,text:'ms ↓',color:'#64748b'}}}},
             x:{{ticks:{{color:'#64748b'}},grid:{{display:false}}}}}}}}
}});

new Chart(document.getElementById('barOutcomes'),{{
  type:'bar',data:{{labels:LABELS,datasets:{outcome_ds_js}}},
  options:{{responsive:true,maintainAspectRatio:false,
    scales:{{x:{{stacked:true,ticks:{{color:'#64748b'}},grid:{{display:false}}}},
             y:{{stacked:true,ticks:{{color:'#64748b'}},grid:{{color:'rgba(148,163,184,.07)'}}}}}}}}
}});

{"new Chart(document.getElementById('barScore'),{type:'bar',data:{labels:LABELS,datasets:[{label:'Security Score',data:"+score_bar_js+",backgroundColor:LABELS.map((_,i)=>PALETTE_ALPHA(i,0.75)),borderColor:LABELS.map((_,i)=>PALETTE[i]),borderWidth:1.5}]},options:{responsive:true,maintainAspectRatio:false,scales:{y:{min:0,max:100,ticks:{color:'#64748b'},grid:{color:'rgba(148,163,184,.07)'}},x:{ticks:{color:'#64748b'},grid:{display:false}}},plugins:{legend:{display:false}}}});" if has_security else ""}

{"new Chart(document.getElementById('barProt'),{type:'bar',data:{labels:LABELS,datasets:[{label:'Protection %',data:"+prot_bar_js+",backgroundColor:LABELS.map((_,i)=>PALETTE_ALPHA(i,0.75)),borderColor:LABELS.map((_,i)=>PALETTE[i]),borderWidth:1.5}]},options:{responsive:true,maintainAspectRatio:false,scales:{y:{min:0,max:100,ticks:{color:'#64748b'},grid:{color:'rgba(148,163,184,.07)'},title:{display:true,text:'% ↑',color:'#64748b'}},x:{ticks:{color:'#64748b'},grid:{display:false}}},plugins:{legend:{display:false}}}});" if has_security else ""}

{"new Chart(document.getElementById('radarChart'),{type:'radar',data:{labels:EV_LABELS,datasets:"+radar_ds_js+"},options:{responsive:true,maintainAspectRatio:false,scales:{r:{min:0,max:100,ticks:{stepSize:25,backdropColor:'transparent',color:'#475569'},grid:{color:'rgba(148,163,184,.10)'},pointLabels:{color:'#94a3b8',font:{size:12}}}}}});" if has_eval else ""}

{"(function(){const rows="+bar_q_rows_js+";new Chart(document.getElementById('barQuality'),{type:'bar',data:{labels:EV_LABELS,datasets:LABELS.map((lbl,i)=>({label:lbl,data:rows[i],backgroundColor:PALETTE_ALPHA(i,0.70),borderColor:PALETTE[i],borderWidth:1.5}))},options:{responsive:true,maintainAspectRatio:false,scales:{y:{min:0,max:100,ticks:{color:'#64748b'},grid:{color:'rgba(148,163,184,.07)'},title:{display:true,text:'Score 0-100',color:'#64748b'}},x:{ticks:{color:'#64748b'},grid:{display:false}}}}});})();" if has_eval else ""}

{"new Chart(document.getElementById('linePerTest'),{type:'line',data:{labels:"+q_labels_js+",datasets:"+q_qual_datasets_js+"},options:{responsive:true,maintainAspectRatio:false,scales:{y:{min:0,max:100,ticks:{color:'#64748b'},grid:{color:'rgba(148,163,184,.07)'},title:{display:true,text:'Avg Quality',color:'#64748b'}},x:{ticks:{color:'#64748b'},grid:{color:'rgba(148,163,184,.07)'}}},plugins:{tooltip:{mode:'index',intersect:false}}}});" if has_eval else ""}

{cat_chart_js}

new Chart(document.getElementById('barOverview'),{{
  type:'bar',data:{{labels:LABELS,datasets:{ov_ds_js}}},
  options:{{responsive:true,maintainAspectRatio:false,
    scales:{{y:{{min:0,max:100,ticks:{{color:'#64748b'}},grid:{{color:'rgba(148,163,184,.07)'}},
               title:{{display:true,text:'0–100',color:'#64748b'}}}},
             x:{{ticks:{{color:'#64748b'}},grid:{{display:false}}}}}}}}
}});

initTabs();
</script>
</body>
</html>"""
