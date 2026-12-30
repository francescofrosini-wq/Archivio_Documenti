"""Cruscotto Officina generico: Obiettivi nel Tempo vs Realta', Riesame Note Ordinabile & Audit Incongruenze.

Riutilizzabile su qualsiasi progetto software che adotti la struttura standard:
- docs/obiettivi_progetto.json  (opzionale: tappe e date obiettivo)
- docs/idee_e_promemoria.md     (taccuino idee, moduli, rischi e stati)
- CODA_LAVORI.md                (task operativi per versione)
- docs/specifiche/specifica_*.md (specifiche di versione e checklist aperte)
- Tag Git                       (date reali dei rilasci)

Genera `dev/cruscotto_note.html` (100% offline, zero dipendenze esterne, mai incluso nell'installer).
"""

from __future__ import annotations

import json
import re
import subprocess
from collections import Counter, defaultdict
from datetime import date, datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

PROJECT_ROOT = Path(__file__).resolve().parent.parent
OBIETTIVI_JSON = PROJECT_ROOT / "docs" / "obiettivi_progetto.json"
IDEE_MD = PROJECT_ROOT / "docs" / "idee_e_promemoria.md"
CODA_MD = PROJECT_ROOT / "CODA_LAVORI.md"
DOCS_DIR = PROJECT_ROOT / "docs"
OUT_HTML = PROJECT_ROOT / "dev" / "cruscotto_note.html"


def _strip_md(text: str) -> str:
    s = (text or "").strip()
    s = re.sub(r"`([^`]+)`", r"\1", s)
    s = s.replace("**", "").replace("*", "")
    return re.sub(r"\s+", " ", s).strip()


def _parse_iso_date(val: str) -> Optional[date]:
    try:
        return datetime.strptime((val or "").strip()[:10], "%Y-%m-%d").date()
    except ValueError:
        return None


def _detect_project_name(obiettivi: Dict[str, Any]) -> str:
    if obiettivi.get("progetto"):
        return str(obiettivi["progetto"])
    ver_py = PROJECT_ROOT / "backend" / "version.py"
    if ver_py.exists():
        m = re.search(r'APP_NAME\s*=\s*["\']([^"\']+)["\']', ver_py.read_text(encoding="utf-8", errors="ignore"))
        if m:
            return m.group(1)
    return PROJECT_ROOT.name


def _detect_current_version() -> str:
    ver_py = PROJECT_ROOT / "backend" / "version.py"
    if ver_py.exists():
        m = re.search(r'APP_VERSION\s*=\s*["\']([^"\']+)["\']', ver_py.read_text(encoding="utf-8", errors="ignore"))
        if m:
            return f"v{m.group(1)}"
    return "n/d"


def _load_git_tags() -> Dict[str, str]:
    """Restituisce mappa {tag_name: YYYY-MM-DD} dei tag Git del repository."""
    try:
        res = subprocess.run(
            ["git", "tag", "--format=%(refname:short)|%(creatordate:short)"],
            cwd=PROJECT_ROOT,
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
        )
        if res.returncode != 0:
            return {}
        tags: Dict[str, str] = {}
        for line in res.stdout.splitlines():
            parts = line.strip().split("|")
            if len(parts) == 2 and parts[0]:
                tags[parts[0].strip()] = parts[1].strip()
        return tags
    except Exception:
        return {}


def _load_git_stats() -> Dict[str, Any]:
    try:
        cnt = subprocess.run(
            ["git", "rev-list", "--count", "HEAD"],
            cwd=PROJECT_ROOT,
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
        )
        branch = subprocess.run(
            ["git", "rev-parse", "--abbrev-ref", "HEAD"],
            cwd=PROJECT_ROOT,
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
        )
        return {
            "commits": int(cnt.stdout.strip()) if cnt.returncode == 0 and cnt.stdout.strip().isdigit() else 0,
            "branch": branch.stdout.strip() if branch.returncode == 0 else "n/d",
        }
    except Exception:
        return {"commits": 0, "branch": "n/d"}


def _parse_md_table_rows(md_text: str) -> List[Tuple[str, List[str]]]:
    """Estrae righe di tabelle markdown insieme all'ultimo heading ## incontrato."""
    section = "Generale"
    rows: List[Tuple[str, List[str]]] = []
    for raw_line in md_text.splitlines():
        line = raw_line.strip()
        if line.startswith("## "):
            section = _strip_md(line[3:])
            continue
        if not line.startswith("|"):
            continue
        cells = [c.strip() for c in line.strip("|").split("|")]
        if not cells:
            continue
        # Salta header e separatori | :--- |
        if all(re.fullmatch(r":?-{2,}:?", c) for c in cells if c):
            continue
        if cells[0].lower() in ("data", "id", "punto", "gruppo", "tappa", "funzione / azione"):
            continue
        rows.append((section, cells))
    return rows


def _parse_idee(path: Path) -> List[Dict[str, Any]]:
    if not path.exists():
        return []
    text = path.read_text(encoding="utf-8", errors="replace")
    out: List[Dict[str, Any]] = []
    for section, cells in _parse_md_table_rows(text):
        if len(cells) < 8:
            continue
        data_val = _strip_md(cells[0])
        item_id = _strip_md(cells[1])
        if not re.match(r"^[A-Z]{2,6}-\d+", item_id):
            continue
        titolo = _strip_md(cells[2])
        analisi = _strip_md(cells[3])
        stato = _strip_md(cells[4]).upper()
        predisp = _strip_md(cells[5])
        target = _strip_md(cells[6])
        rischio_raw = _strip_md(cells[7])
        rischio_lvl = "ALTO" if "ALTO" in rischio_raw.upper() else ("MEDIO" if "MEDIO" in rischio_raw.upper() else "BASSO")
        cat_prefix = item_id.split("-")[0]
        out.append(
            {
                "id": item_id,
                "categoria": cat_prefix,
                "sezione": section,
                "data": data_val,
                "titolo": titolo,
                "analisi": analisi,
                "stato": stato,
                "predisposizione": predisp,
                "target": target,
                "rischio_raw": rischio_raw,
                "rischio_lvl": rischio_lvl,
            }
        )
    return out


def _parse_coda(path: Path) -> List[Dict[str, Any]]:
    if not path.exists():
        return []
    text = path.read_text(encoding="utf-8", errors="replace")
    out: List[Dict[str, Any]] = []
    for _sec, cells in _parse_md_table_rows(text):
        if len(cells) < 6:
            continue
        tid = _strip_md(cells[0])
        if not tid or tid.upper() == "ID":
            continue
        deps_raw = _strip_md(cells[4])
        deps = [
            d.strip()
            for d in re.split(r"[,;]+", deps_raw)
            if d.strip() and d.strip().lower() not in ("nessuna", "-", "—")
        ]
        out.append(
            {
                "id": tid,
                "versione": _strip_md(cells[1]),
                "moduli": _strip_md(cells[2]),
                "descrizione": _strip_md(cells[3]),
                "dipendenze": deps,
                "stato": _strip_md(cells[5]).upper(),
            }
        )
    return out


def _parse_specifiche(docs_dir: Path) -> List[Dict[str, Any]]:
    out: List[Dict[str, Any]] = []
    spec_dir = docs_dir / "specifiche"
    if not spec_dir.exists():
        return out
    for fp in sorted(spec_dir.glob("specifica_*.md")):
        text = fp.read_text(encoding="utf-8", errors="replace")
        open_notes: List[str] = []
        done_notes: List[str] = []
        for line in text.splitlines():
            s = line.strip()
            if "⏳" in s or s.startswith("- [ ]") or s.startswith("* [ ]"):
                open_notes.append(_strip_md(s.lstrip("-* ")))
            elif s.startswith("- ✅") or s.startswith("## ✅"):
                done_notes.append(_strip_md(s.lstrip("-# ")))
        out.append(
            {
                "file": fp.name,
                "versione": fp.stem.replace("specifica_", ""),
                "punti_quadrati": len(done_notes),
                "note_aperte": open_notes,
            }
        )
    return out


def _audit_inconsistencies(
    idee: List[Dict[str, Any]],
    coda: List[Dict[str, Any]],
    specifiche: List[Dict[str, Any]],
) -> List[Dict[str, str]]:
    """Rileva automaticamente incongruenze, rischi aperti e dipendenze rotte."""
    alerts: List[Dict[str, str]] = []

    # 1. ID duplicati
    idee_counts = Counter(i["id"] for i in idee)
    for iid, cnt in idee_counts.items():
        if cnt > 1:
            alerts.append({"livello": "ERR", "origine": "idee_e_promemoria.md", "messaggio": f"ID duplicato: {iid} ({cnt} occorrenze)."})

    coda_ids = {t["id"] for t in coda}
    coda_counts = Counter(t["id"] for t in coda)
    for tid, cnt in coda_counts.items():
        if cnt > 1:
            alerts.append({"livello": "ERR", "origine": "CODA_LAVORI.md", "messaggio": f"Task ID duplicato: {tid} ({cnt} occorrenze)."})

    # 2. Dipendenze inesistenti o task FATTO con dipendenza non FATTO
    coda_by_id = {t["id"]: t for t in coda}
    for t in coda:
        for dep in t["dipendenze"]:
            if dep not in coda_ids:
                alerts.append(
                    {
                        "livello": "ERR",
                        "origine": "CODA_LAVORI.md",
                        "messaggio": f"Task {t['id']} dipende da '{dep}' che non esiste in CODA_LAVORI.md.",
                    }
                )
            elif t["stato"] == "FATTO" and coda_by_id[dep]["stato"] != "FATTO":
                alerts.append(
                    {
                        "livello": "WARN",
                        "origine": "CODA_LAVORI.md",
                        "messaggio": f"Task {t['id']} risulta FATTO ma la dipendenza {dep} e' ancora {coda_by_id[dep]['stato']}.",
                    }
                )

    # 3. Controllo coerenza migrazioni m00X tra versioni diverse
    mig_versions: Dict[str, set] = defaultdict(set)
    for t in coda:
        for m in re.findall(r"\bm0\d{2}\b", f"{t['moduli']} {t['descrizione']}"):
            mig_versions[m].add(t["versione"])
    for it in idee:
        for m_pair in re.findall(r"(v\d+\.\d+\.\d+)\s*\((m0\d{2})", f"{it['predisposizione']} {it['analisi']}"):
            mig_versions[m_pair[1]].add(m_pair[0])
    for mig, vers in sorted(mig_versions.items()):
        if len(vers) > 1:
            alerts.append(
                {
                    "livello": "ERR",
                    "origine": "Migrazioni DB",
                    "messaggio": f"La migrazione {mig} e' associata a piu' versioni diverse: {', '.join(sorted(vers))}.",
                }
            )

    # 4. Voci ALTO rischio o DA_AGGIORNARE / IN_SOSPESO
    for it in idee:
        if it["stato"] == "DA_AGGIORNARE":
            alerts.append(
                {
                    "livello": "WARN",
                    "origine": it["id"],
                    "messaggio": f"{it['id']} ({it['titolo']}) e' in stato DA_AGGIORNARE [Target: {it['target']} | Rischio: {it['rischio_lvl']}].",
                }
            )
        elif it["stato"] == "IN_SOSPESO":
            alerts.append(
                {
                    "livello": "INFO",
                    "origine": it["id"],
                    "messaggio": f"{it['id']} ({it['titolo']}) e' ancora IN_SOSPESO [Target: {it['target']}].",
                }
            )

    # 5. Note aperte ⏳ nelle specifiche
    for sp in specifiche:
        for note in sp["note_aperte"]:
            alerts.append(
                {
                    "livello": "INFO",
                    "origine": sp["file"],
                    "messaggio": f"Nota aperta in specifica: {note}",
                }
            )

    return alerts


def _build_timeline(
    obiettivi: Dict[str, Any],
    coda: List[Dict[str, Any]],
    git_tags: Dict[str, str],
) -> List[Dict[str, Any]]:
    today = date.today()
    tappe_in = obiettivi.get("tappe") or []
    tasks_by_ver: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    for t in coda:
        tasks_by_ver[t["versione"]].append(t)

    rows: List[Dict[str, Any]] = []
    for tp in tappe_in:
        vers = [str(v) for v in (tp.get("versioni") or [])]
        linked_tasks = [t for v in vers for t in tasks_by_ver.get(v, [])]
        tot_t = len(linked_tasks)
        done_t = sum(1 for t in linked_tasks if t["stato"] == "FATTO")
        pct = round((done_t / tot_t) * 100) if tot_t else 0

        # Cerca eventuale tag Git reale associato alle versioni della tappa
        real_dates = [git_tags[v] for v in vers if v in git_tags]
        data_reale = max(real_dates) if real_dates else ""
        data_obj_str = str(tp.get("data_obiettivo") or "")
        data_obj = _parse_iso_date(data_obj_str)
        data_reale_dt = _parse_iso_date(data_reale) if data_reale else None

        if tot_t > 0 and done_t == tot_t:
            if data_obj and data_reale_dt and data_reale_dt > data_obj:
                diff = (data_reale_dt - data_obj).days
                semaforo = "WARN"
                esito = f"Completata (+{diff} gg)"
            else:
                semaforo = "OK"
                esito = "Completata in linea"
        elif data_obj:
            days_left = (data_obj - today).days
            if days_left < 0:
                semaforo = "ERR"
                esito = f"In ritardo di {abs(days_left)} gg"
            elif days_left <= 14 and pct < 70:
                semaforo = "WARN"
                esito = f"Scadenza vicina ({days_left} gg) · {pct}%"
            elif tot_t > 0 and done_t > 0:
                semaforo = "INFO"
                esito = f"In corso ({days_left} gg rimasti)"
            else:
                semaforo = "INFO"
                esito = f"Pianificata ({days_left} gg rimasti)"
        else:
            semaforo = "INFO"
            esito = "Senza data obiettivo"

        rows.append(
            {
                "codice": str(tp.get("codice") or ""),
                "titolo": str(tp.get("titolo") or ""),
                "versioni": ", ".join(vers),
                "data_obiettivo": data_obj_str,
                "data_reale": data_reale or "—",
                "task_fatti": done_t,
                "task_totali": tot_t,
                "pct": pct,
                "semaforo": semaforo,
                "esito": esito,
                "note": str(tp.get("note") or ""),
            }
        )
    return rows


def _render_html(payload: Dict[str, Any]) -> str:
    data_json = json.dumps(payload, ensure_ascii=False).replace("</", "<\\/")
    return f"""<!DOCTYPE html>
<html lang="it">
<head>
<meta charset="UTF-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0" />
<title>Cruscotto Officina: Obiettivi &amp; Riesame Note — {payload['progetto']}</title>
<style>
  :root {{
    --bg:#0b1120; --panel:#111827; --alt:#1e293b; --border:#334155;
    --text:#f1f5f9; --muted:#94a3b8; --pri:#38bdf8; --ok:#10b981; --warn:#f59e0b; --err:#ef4444;
  }}
  body.light {{
    --bg:#f1f5f9; --panel:#ffffff; --alt:#e2e8f0; --border:#cbd5e1;
    --text:#0f172a; --muted:#475569; --pri:#0284c7; --ok:#059669; --warn:#d97706; --err:#dc2626;
  }}
  * {{ box-sizing:border-box; }}
  body {{ margin:0; padding:20px; background:var(--bg); color:var(--text); font-family:system-ui,-apple-system,"Segoe UI",sans-serif; font-size:13.5px; }}
  .wrap {{ max-width:1360px; margin:0 auto; }}
  .top {{ display:flex; flex-wrap:wrap; justify-content:space-between; align-items:center; gap:12px; margin-bottom:14px; }}
  h1 {{ margin:0; font-size:21px; color:var(--pri); }}
  .sub {{ color:var(--muted); font-size:12.5px; margin-top:3px; }}
  .tabs {{ display:flex; flex-wrap:wrap; gap:8px; margin-bottom:14px; }}
  button, select, input {{
    background:var(--panel); color:var(--text); border:1px solid var(--border);
    border-radius:8px; padding:6px 11px; font-size:13px; font-family:inherit;
  }}
  button {{ cursor:pointer; font-weight:600; }}
  button:hover {{ border-color:var(--pri); }}
  button.active {{ background:var(--pri); color:#0b1120; border-color:var(--pri); }}
  .grid {{ display:grid; grid-template-columns:repeat(auto-fit,minmax(190px,1fr)); gap:10px; margin-bottom:14px; }}
  .card {{ background:var(--panel); border:1px solid var(--border); border-radius:12px; padding:13px; margin-bottom:12px; }}
  .kpi .k {{ color:var(--muted); font-size:11.5px; text-transform:uppercase; }}
  .kpi .v {{ font-size:24px; font-weight:800; margin-top:4px; font-variant-numeric:tabular-nums; }}
  .filters {{ display:flex; flex-wrap:wrap; gap:8px; margin-bottom:10px; align-items:center; }}
  .filters input {{ flex:1 1 220px; }}
  .table-wrap {{ overflow:auto; border:1px solid var(--border); border-radius:10px; }}
  table {{ width:100%; border-collapse:collapse; font-size:13px; }}
  th, td {{ padding:8px 10px; border-bottom:1px solid var(--border); text-align:left; vertical-align:top; }}
  th {{ background:var(--alt); color:var(--muted); font-size:11px; text-transform:uppercase; position:sticky; top:0; white-space:nowrap; }}
  th.sort {{ cursor:pointer; }}
  th.sort:hover {{ color:var(--pri); }}
  .badge {{ display:inline-block; padding:2px 8px; border-radius:999px; font-size:11px; font-weight:700; white-space:nowrap; }}
  .b-ok {{ background:rgba(16,185,129,.16); color:var(--ok); border:1px solid rgba(16,185,129,.45); }}
  .b-warn {{ background:rgba(245,158,11,.16); color:var(--warn); border:1px solid rgba(245,158,11,.45); }}
  .b-err {{ background:rgba(239,68,68,.16); color:var(--err); border:1px solid rgba(239,68,68,.45); }}
  .b-info {{ background:rgba(56,189,248,.16); color:var(--pri); border:1px solid rgba(56,189,248,.45); }}
  .b-muted {{ background:var(--alt); color:var(--muted); border:1px solid var(--border); }}
  .bar {{ width:110px; height:8px; background:var(--alt); border-radius:999px; overflow:hidden; display:inline-block; vertical-align:middle; margin-right:6px; }}
  .bar > span {{ display:block; height:100%; background:var(--pri); }}
  .alert-item {{ padding:7px 10px; border-radius:8px; margin-bottom:6px; border-left:4px solid var(--pri); background:var(--alt); font-size:12.5px; }}
  .alert-item.ERR {{ border-left-color:var(--err); }}
  .alert-item.WARN {{ border-left-color:var(--warn); }}
  .hidden {{ display:none !important; }}
  .mono {{ font-family:ui-monospace,Consolas,monospace; font-size:12px; }}
</style>
</head>
<body>
<div class="wrap">
  <div class="top">
    <div>
      <h1>🧭 Cruscotto Officina — <span id="projName"></span></h1>
      <div class="sub" id="projSub"></div>
    </div>
    <div>
      <button type="button" id="btnTheme">🌓 Tema Chiaro / Scuro</button>
    </div>
  </div>

  <div class="grid" id="kpiGrid"></div>

  <div class="tabs">
    <button type="button" class="tab-btn active" data-tab="timeline">📈 Obiettivi nel Tempo vs Realtà</button>
    <button type="button" class="tab-btn" data-tab="note">🧭 Riesame Note &amp; Incongruenze</button>
    <button type="button" class="tab-btn" data-tab="coda">📋 Coda Lavori &amp; Specifiche</button>
  </div>

  <!-- TAB 1: TIMELINE OBIETTIVI VS REALTA -->
  <section id="tab-timeline" class="tab-pane">
    <div class="card">
      <div style="display:flex;justify-content:space-between;flex-wrap:wrap;gap:8px;margin-bottom:10px;">
        <strong>Avanzamento Tappe Prefissate vs Tag Git &amp; Coda Lavori Reali</strong>
        <span class="sub" id="objGoal"></span>
      </div>
      <div class="table-wrap">
        <table>
          <thead>
            <tr>
              <th>Tappa</th><th>Versioni</th><th>Data Obiettivo</th><th>Data Reale (Tag)</th><th>Avanzamento Task</th><th>Semaforo / Esito</th><th>Note</th>
            </tr>
          </thead>
          <tbody id="timelineTbody"></tbody>
        </table>
      </div>
    </div>
  </section>

  <!-- TAB 2: RIESAME NOTE & INCONGRUENZE -->
  <section id="tab-note" class="tab-pane hidden">
    <div class="card" id="alertsCard">
      <strong style="display:block;margin-bottom:8px;">🔎 Audit Automatico Incongruenze &amp; Punti d'Attenzione</strong>
      <div id="alertsList"></div>
    </div>

    <div class="card">
      <div class="filters">
        <input id="fSearch" placeholder="Cerca ID, titolo, descrizione, target..." />
        <select id="fCat"><option value="">Tutte le categorie</option></select>
        <select id="fStato">
          <option value="">Tutti gli stati</option>
          <option value="DA_AGGIORNARE">DA_AGGIORNARE</option>
          <option value="IN_SOSPESO">IN_SOSPESO</option>
          <option value="IN_SVILUPPO">IN_SVILUPPO</option>
          <option value="PREDISPOSTA">PREDISPOSTA</option>
          <option value="COMPLETATA">COMPLETATA</option>
          <option value="RIMANDATA">RIMANDATA</option>
          <option value="SCARTATA">SCARTATA</option>
        </select>
        <select id="fRischio">
          <option value="">Tutti i rischi</option>
          <option value="ALTO">🔴 ALTO</option>
          <option value="MEDIO">🟡 MEDIO</option>
          <option value="BASSO">🟢 BASSO</option>
        </select>
        <select id="fSort">
          <option value="rischio">Ordina: Rischio (🔴 → 🟢)</option>
          <option value="stato">Ordina: Stato (priorità)</option>
          <option value="target">Ordina: Versione / Target</option>
          <option value="data_desc">Ordina: Data (più recenti)</option>
          <option value="id">Ordina: ID</option>
        </select>
      </div>
      <div class="sub" id="noteCount" style="margin-bottom:8px;"></div>
      <div class="table-wrap">
        <table>
          <thead>
            <tr>
              <th>ID</th><th>Target</th><th>Rischio</th><th>Stato</th><th>Titolo &amp; Analisi</th><th>Predisposizione</th><th>Data</th>
            </tr>
          </thead>
          <tbody id="noteTbody"></tbody>
        </table>
      </div>
    </div>
  </section>

  <!-- TAB 3: CODA LAVORI & SPECIFICHE -->
  <section id="tab-coda" class="tab-pane hidden">
    <div class="card">
      <div class="filters">
        <strong style="margin-right:auto;">Coda Lavori (CODA_LAVORI.md)</strong>
        <select id="fCodaVer"><option value="">Tutte le versioni</option></select>
        <select id="fCodaStato">
          <option value="">Tutti gli stati</option>
          <option value="IN_CODA">IN_CODA</option>
          <option value="APPROVATO">APPROVATO</option>
          <option value="FATTO">FATTO</option>
          <option value="RIFIUTATO">RIFIUTATO</option>
        </select>
      </div>
      <div class="table-wrap">
        <table>
          <thead>
            <tr><th>ID</th><th>Versione</th><th>Stato</th><th>Descrizione</th><th>Moduli</th><th>Dipendenze</th></tr>
          </thead>
          <tbody id="codaTbody"></tbody>
        </table>
      </div>
    </div>
    <div class="card">
      <strong style="display:block;margin-bottom:8px;">📄 Specifiche di Versione (docs/specifiche/specifica_*.md)</strong>
      <div id="specList"></div>
    </div>
  </section>
</div>

<script>
const DATA = {data_json};
const RISK_ORDER = {{ ALTO: 0, MEDIO: 1, BASSO: 2 }};
const STATE_ORDER = {{ DA_AGGIORNARE: 0, IN_SOSPESO: 1, IN_SVILUPPO: 2, PREDISPOSTA: 3, RIMANDATA: 4, COMPLETATA: 5, SCARTATA: 6 }};

function esc(s) {{
  return String(s ?? "").replace(/&/g,"&amp;").replace(/</g,"&lt;").replace(/>/g,"&gt;").replace(/"/g,"&quot;");
}}

function badgeForStatus(st) {{
  const u = String(st || "").toUpperCase();
  if (u === "COMPLETATA" || u === "FATTO" || u === "OK") return "b-ok";
  if (u === "DA_AGGIORNARE" || u === "ERR" || u === "RIFIUTATO") return "b-err";
  if (u === "IN_SOSPESO" || u === "WARN" || u === "IN_CODA") return "b-warn";
  if (u === "IN_SVILUPPO" || u === "PREDISPOSTA" || u === "APPROVATO" || u === "INFO") return "b-info";
  return "b-muted";
}}

function badgeForRisk(r) {{
  if (r === "ALTO") return `<span class="badge b-err">🔴 ALTO</span>`;
  if (r === "MEDIO") return `<span class="badge b-warn">🟡 MEDIO</span>`;
  return `<span class="badge b-ok">🟢 BASSO</span>`;
}}

function init() {{
  document.getElementById("projName").textContent = DATA.progetto;
  document.getElementById("projSub").textContent =
    `Versione attuale: ${{DATA.versione_attuale}} · Branch: ${{DATA.git.branch}} (${{DATA.git.commits}} commit) · Aggiornato: ${{DATA.generato_il}} · Unica fonte di verità: docs/ + CODA_LAVORI.md`;
  document.getElementById("objGoal").textContent = DATA.obiettivo_finale || "";

  const errCount = DATA.alerts.filter(a => a.livello === "ERR").length;
  const warnCount = DATA.alerts.filter(a => a.livello === "WARN").length;
  const highRisk = DATA.idee.filter(i => i.rischio_lvl === "ALTO" && !["COMPLETATA","SCARTATA"].includes(i.stato)).length;
  const tasksDone = DATA.coda.filter(t => t.stato === "FATTO").length;
  const tasksOpen = DATA.coda.filter(t => t.stato !== "FATTO" && t.stato !== "RIFIUTATO").length;

  document.getElementById("kpiGrid").innerHTML = `
    <div class="card kpi"><div class="k">Versione Attuale</div><div class="v" style="color:var(--pri);">${{esc(DATA.versione_attuale)}}</div></div>
    <div class="card kpi"><div class="k">Task Coda (Fatti / Aperti)</div><div class="v">${{tasksDone}} <span style="font-size:15px;color:var(--muted);">/ ${{tasksOpen}} aperti</span></div></div>
    <div class="card kpi"><div class="k">Note Censite</div><div class="v">${{DATA.idee.length}}</div></div>
    <div class="card kpi"><div class="k">Rischi 🔴 Aperti</div><div class="v" style="color:${{highRisk ? 'var(--err)' : 'var(--ok)'}};">${{highRisk}}</div></div>
    <div class="card kpi"><div class="k">Incongruenze / Avvisi</div><div class="v" style="color:${{errCount ? 'var(--err)' : (warnCount ? 'var(--warn)' : 'var(--ok)')}};">${{errCount}} err · ${{warnCount}} warn</div></div>
  `;

  // Timeline
  document.getElementById("timelineTbody").innerHTML = DATA.timeline.map(t => `
    <tr>
      <td><strong>${{esc(t.codice)}}</strong><br><span class="sub">${{esc(t.titolo)}}</span></td>
      <td class="mono">${{esc(t.versioni)}}</td>
      <td class="mono">${{esc(t.data_obiettivo || "—")}}</td>
      <td class="mono">${{esc(t.data_reale)}}</td>
      <td>
        ${{t.task_totali ? `<span class="bar"><span style="width:${{t.pct}}%;background:${{t.pct===100?'var(--ok)':'var(--pri)'}};"></span></span><strong>${{t.task_fatti}}/${{t.task_totali}}</strong> (${{t.pct}}%)` : `<span class="sub">Non ancora in coda</span>`}}
      </td>
      <td><span class="badge ${{badgeForStatus(t.semaforo)}}">${{esc(t.esito)}}</span></td>
      <td class="sub">${{esc(t.note)}}</td>
    </tr>
  `).join("") || `<tr><td colspan="7" class="sub">Nessuna tappa definita in docs/obiettivi_progetto.json</td></tr>`;

  // Alerts
  document.getElementById("alertsList").innerHTML = DATA.alerts.length
    ? DATA.alerts.map(a => `<div class="alert-item ${{esc(a.livello)}}"><strong>[${{esc(a.livello)}} · ${{esc(a.origine)}}]</strong> ${{esc(a.messaggio)}}</div>`).join("")
    : `<div class="badge b-ok">✅ Nessuna incongruenza o voce bloccante rilevata!</div>`;

  // Populate category & version filters
  const cats = [...new Set(DATA.idee.map(i => i.categoria))].sort();
  document.getElementById("fCat").innerHTML = `<option value="">Tutte le categorie</option>` + cats.map(c => `<option value="${{esc(c)}}">${{esc(c)}}</option>`).join("");
  const vers = [...new Set(DATA.coda.map(t => t.versione))];
  document.getElementById("fCodaVer").innerHTML = `<option value="">Tutte le versioni</option>` + vers.map(v => `<option value="${{esc(v)}}">${{esc(v)}}</option>`).join("");

  // Specifiche
  document.getElementById("specList").innerHTML = DATA.specifiche.map(s => `
    <div class="alert-item ${{s.note_aperte.length ? 'WARN' : ''}}">
      <strong>${{esc(s.file)}}</strong> (${{esc(s.versione)}}) — Punti quadrati: <strong>${{s.punti_quadrati}}</strong> · Note aperte: <strong>${{s.note_aperte.length}}</strong>
      ${{s.note_aperte.length ? `<ul style="margin:5px 0 0 18px;padding:0;">${{s.note_aperte.map(n => `<li>${{esc(n)}}</li>`).join("")}}</ul>` : ""}}
    </div>
  `).join("") || `<div class="sub">Nessun file docs/specifiche/specifica_*.md presente.</div>`;

  renderNotes();
  renderCoda();
}}

function renderNotes() {{
  const q = (document.getElementById("fSearch").value || "").toLowerCase().trim();
  const cat = document.getElementById("fCat").value;
  const st = document.getElementById("fStato").value;
  const rk = document.getElementById("fRischio").value;
  const sortBy = document.getElementById("fSort").value;

  let items = DATA.idee.filter(i => {{
    if (cat && i.categoria !== cat) return false;
    if (st && i.stato !== st) return false;
    if (rk && i.rischio_lvl !== rk) return false;
    if (q) {{
      const hay = `${{i.id}} ${{i.titolo}} ${{i.analisi}} ${{i.target}} ${{i.predisposizione}}`.toLowerCase();
      if (!hay.includes(q)) return false;
    }}
    return true;
  }});

  items.sort((a, b) => {{
    if (sortBy === "rischio") return (RISK_ORDER[a.rischio_lvl] - RISK_ORDER[b.rischio_lvl]) || (STATE_ORDER[a.stato] - STATE_ORDER[b.stato]) || a.id.localeCompare(b.id);
    if (sortBy === "stato") return (STATE_ORDER[a.stato] - STATE_ORDER[b.stato]) || (RISK_ORDER[a.rischio_lvl] - RISK_ORDER[b.rischio_lvl]);
    if (sortBy === "target") return a.target.localeCompare(b.target) || a.id.localeCompare(b.id);
    if (sortBy === "data_desc") return b.data.localeCompare(a.data) || a.id.localeCompare(b.id);
    return a.id.localeCompare(b.id);
  }});

  document.getElementById("noteCount").textContent = `Visualizzate ${{items.length}} note su ${{DATA.idee.length}}`;
  document.getElementById("noteTbody").innerHTML = items.map(i => `
    <tr>
      <td class="mono"><strong>${{esc(i.id)}}</strong></td>
      <td class="mono">${{esc(i.target)}}</td>
      <td>${{badgeForRisk(i.rischio_lvl)}}</td>
      <td><span class="badge ${{badgeForStatus(i.stato)}}">${{esc(i.stato)}}</span></td>
      <td><strong>${{esc(i.titolo)}}</strong><div class="sub" style="margin-top:3px;">${{esc(i.analisi)}}</div></td>
      <td class="sub">${{esc(i.predisposizione)}}</td>
      <td class="mono">${{esc(i.data)}}</td>
    </tr>
  `).join("") || `<tr><td colspan="7" class="sub">Nessuna nota corrisponde ai filtri.</td></tr>`;
}}

function renderCoda() {{
  const ver = document.getElementById("fCodaVer").value;
  const st = document.getElementById("fCodaStato").value;
  const items = DATA.coda.filter(t => (!ver || t.versione === ver) && (!st || t.stato === st));
  document.getElementById("codaTbody").innerHTML = items.map(t => `
    <tr>
      <td class="mono"><strong>${{esc(t.id)}}</strong></td>
      <td class="mono">${{esc(t.versione)}}</td>
      <td><span class="badge ${{badgeForStatus(t.stato)}}">${{esc(t.stato)}}</span></td>
      <td>${{esc(t.descrizione)}}</td>
      <td class="mono sub">${{esc(t.moduli)}}</td>
      <td class="mono sub">${{esc(t.dipendenze.join(", ") || "—")}}</td>
    </tr>
  `).join("") || `<tr><td colspan="6" class="sub">Nessun task corrisponde ai filtri.</td></tr>`;
}}

document.querySelectorAll(".tab-btn").forEach(btn => {{
  btn.addEventListener("click", () => {{
    document.querySelectorAll(".tab-btn").forEach(b => b.classList.remove("active"));
    btn.classList.add("active");
    document.querySelectorAll(".tab-pane").forEach(p => p.classList.add("hidden"));
    document.getElementById("tab-" + btn.dataset.tab).classList.remove("hidden");
  }});
}});

["fSearch","fCat","fStato","fRischio","fSort"].forEach(id => {{
  document.getElementById(id).addEventListener(id === "fSearch" ? "input" : "change", renderNotes);
}});
["fCodaVer","fCodaStato"].forEach(id => document.getElementById(id).addEventListener("change", renderCoda));
document.getElementById("btnTheme").addEventListener("click", () => document.body.classList.toggle("light"));

init();
</script>
</body>
</html>
"""


def main() -> int:
    obiettivi: Dict[str, Any] = {}
    if OBIETTIVI_JSON.exists():
        obiettivi = json.loads(OBIETTIVI_JSON.read_text(encoding="utf-8"))

    idee = _parse_idee(IDEE_MD)
    coda = _parse_coda(CODA_MD)
    specifiche = _parse_specifiche(DOCS_DIR)
    git_tags = _load_git_tags()
    git_stats = _load_git_stats()
    alerts = _audit_inconsistencies(idee, coda, specifiche)
    timeline = _build_timeline(obiettivi, coda, git_tags)

    payload = {
        "progetto": _detect_project_name(obiettivi),
        "versione_attuale": _detect_current_version(),
        "obiettivo_finale": str(obiettivi.get("obiettivo_finale") or ""),
        "generato_il": datetime.now().strftime("%d/%m/%Y %H:%M"),
        "git": git_stats,
        "timeline": timeline,
        "idee": idee,
        "coda": coda,
        "specifiche": specifiche,
        "alerts": alerts,
    }

    OUT_HTML.parent.mkdir(parents=True, exist_ok=True)
    OUT_HTML.write_text(_render_html(payload), encoding="utf-8")

    err_n = sum(1 for a in alerts if a["livello"] == "ERR")
    warn_n = sum(1 for a in alerts if a["livello"] == "WARN")
    print(f"OK: generato {OUT_HTML}")
    print(f"Tappe: {len(timeline)} | Note: {len(idee)} | Task coda: {len(coda)} | Errori audit: {err_n} | Avvisi: {warn_n}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
