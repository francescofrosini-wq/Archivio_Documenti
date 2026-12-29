"""Registro automatico tempi di sviluppo, risorse Gemini, crescita software e costi (Casa <-> Ufficio).

Scansiona i transcript locali di Antigravity (inclusi subagent) legati ad Archivio Documenti Pro,
calcola automaticamente Tempo Utente, Tempo AI e Pause escluse (>20 min), misura la crescita reale
del codice/test da Git, unisce i dati in `docs/registro_tempi_dati.json` (senza duplicati tra PC)
e genera `docs/registro_tempi_sviluppo.md` + la dashboard visuale `dev/dashboard_tempi.html`.
"""

from __future__ import annotations

import argparse
import html
import json
import os
import re
import socket
import subprocess
from collections import Counter
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATA_JSON_PATH = PROJECT_ROOT / "docs" / "registro_tempi_dati.json"
REPORT_MD_PATH = PROJECT_ROOT / "docs" / "registro_tempi_sviluppo.md"
DASHBOARD_HTML_PATH = PROJECT_ROOT / "dev" / "dashboard_tempi.html"
DEFAULT_BRAIN_ROOT = Path.home() / ".gemini" / "antigravity" / "brain"

DEFAULT_CONFIG: Dict[str, Any] = {
    "soglia_pausa_min": 20,
    "tariffa_oraria_utente_eur": 40.0,
    "tariffa_mercato_esterno_eur": 65.0,
    "moltiplicatore_sviluppo_esterno": 3.0,
    "abbonamento_ai_mensile_eur": 22.0,
    "api_gemini_app_eur": 0.0,
    "spese_vive": [],
    "roadmap_futura": [
        {"versione": "v0.2.0", "titolo": "FatturaPA XML/P7M, Watch Folder & Email/PEC", "peso_relativo": 1.2},
        {"versione": "v0.3.0", "titolo": "Riconciliazione Avanzata, Articoli & Bobine", "peso_relativo": 1.3},
        {"versione": "v0.4.0", "titolo": "Cantieri/Commesse & Offerte/Listini", "peso_relativo": 1.4},
        {"versione": "v0.5.0", "titolo": "Esportazioni Avanzate & Scalabilita DB", "peso_relativo": 1.1},
        {"versione": "v1.0.0", "titolo": "Blindatura, Licenze, Pagamenti & Rilascio Commerciale", "peso_relativo": 1.6},
    ],
}

MODEL_FRIENDLY_MAP = {
    "neon": "Gemini Neon",
    "helium": "Gemini Helium",
    "carbon": "Gemini Carbon",
    "hydrogen": "Gemini Hydrogen",
    "argon": "Gemini Argon",
}

CAT_LABELS = [
    ("FUNZIONI", "Nuove Funzioni"),
    ("BUGFIX", "Risoluzione Problemi"),
    ("TEST_QA", "Test & Collaudo QA"),
    ("INFRA", "Infrastruttura & Build"),
    ("ANALISI_DOCS", "Analisi, Strategia & Docs"),
]


def _human_model_name(raw: str) -> str:
    low = str(raw or "").lower()
    if not low:
        return "Gemini"
    base = "Gemini"
    for key, label in MODEL_FRIENDLY_MAP.items():
        if key in low:
            base = label
            break
    for tier, lbl in (("xhigh", "XHigh"), ("high", "High"), ("medium", "Medium"), ("low", "Low")):
        if tier in low:
            return f"{base} ({lbl})"
    return base


def _parse_iso_ts(val: str) -> Optional[float]:
    if not val:
        return None
    try:
        return datetime.fromisoformat(str(val).replace("Z", "+00:00")).timestamp()
    except ValueError:
        return None


def _load_store() -> Dict[str, Any]:
    if DATA_JSON_PATH.exists():
        try:
            data = json.loads(DATA_JSON_PATH.read_text(encoding="utf-8"))
            cfg = dict(DEFAULT_CONFIG)
            cfg.update(data.get("config") or {})
            data["config"] = cfg
            data.setdefault("sessions", {})
            return data
        except Exception:
            pass
    return {"schema": 1, "config": dict(DEFAULT_CONFIG), "sessions": {}, "git_summary": {}}


def _classify_commit_category(subject: str, files: List[str]) -> str:
    s = (subject or "").lower()
    if any(k in s for k in ("fix(", "fix ", "fix:", "bugfix", "hotfix")):
        return "BUGFIX"
    if any(k in s for k in ("qa", "collaudo", "test")):
        return "TEST_QA"
    if any(k in s for k in ("build:", "installer", "dev setup", "kit emergenza", "sicurezza officina", "sync automatico")):
        return "INFRA"
    if any(k in s for k in ("feat", "v0.1.0", "v0.1.1", "livello ", "rilascio")):
        return "FUNZIONI"
    if any(k in s for k in ("docs", "specifica", "taccuino", "promemoria", "studio di mercato", "fase 0", "governance")):
        return "ANALISI_DOCS"
    if any(f.startswith(("backend/", "frontend/")) for f in files):
        return "FUNZIONI"
    if any(f.startswith("tests/") for f in files):
        return "TEST_QA"
    if any(f.startswith(("dev/", "installer/")) for f in files):
        return "INFRA"
    return "ANALISI_DOCS"


def _detect_version_tag(subject: str) -> str:
    m = re.search(r"\b(v\d+\.\d+\.\d+)\b", subject or "", flags=re.IGNORECASE)
    return m.group(1).lower() if m else ""


def _read_codebase_snapshot() -> Dict[str, int]:
    """Conta righe e file applicativi correnti (backend, frontend, tests, installer)."""
    counts = {"backend_lines": 0, "frontend_lines": 0, "tests_lines": 0, "installer_lines": 0, "app_files": 0, "test_methods": 0}
    code_exts = {".py", ".js", ".html", ".css", ".bat", ".ps1", ".iss"}
    for folder, key in (("backend", "backend_lines"), ("frontend", "frontend_lines"), ("tests", "tests_lines"), ("installer", "installer_lines")):
        root = PROJECT_ROOT / folder
        if not root.exists():
            continue
        for fp in root.rglob("*"):
            if not fp.is_file() or "__pycache__" in fp.parts or fp.suffix.lower() not in code_exts:
                continue
            try:
                text = fp.read_text(encoding="utf-8", errors="ignore")
            except OSError:
                continue
            lines = len(text.splitlines())
            counts[key] += lines
            counts["app_files"] += 1
            if folder == "tests" and fp.suffix == ".py":
                counts["test_methods"] += len(re.findall(r"^\s*def test_", text, flags=re.MULTILINE))
    counts["total_code_lines"] = counts["backend_lines"] + counts["frontend_lines"] + counts["tests_lines"] + counts["installer_lines"]
    return counts


def collect_git_metrics() -> Dict[str, Any]:
    """Estrae la storia reale dei commit e la crescita del software da Git."""
    try:
        out = subprocess.check_output(
            ["git", "log", "--reverse", "--format=@@@%h|%ai|%s", "--numstat"],
            cwd=str(PROJECT_ROOT),
            text=True,
            encoding="utf-8",
            errors="ignore",
            timeout=15,
        )
    except Exception:
        return {"commits": [], "by_category": {}, "by_day": [], "snapshot": _read_codebase_snapshot()}

    commits: List[Dict[str, Any]] = []
    cur: Optional[Dict[str, Any]] = None
    for line in out.splitlines():
        if line.startswith("@@@"):
            if cur is not None:
                cur["category"] = _classify_commit_category(cur["subject"], cur["files"])
                commits.append(cur)
            parts = line[3:].split("|", 2)
            if len(parts) < 3:
                cur = None
                continue
            cur = {
                "hash": parts[0],
                "date": parts[1][:10],
                "datetime": parts[1][:19],
                "subject": parts[2].strip(),
                "version": _detect_version_tag(parts[2]),
                "added": 0,
                "deleted": 0,
                "code_added": 0,
                "files": [],
            }
        elif cur is not None and "\t" in line:
            p = line.split("\t", 2)
            if len(p) == 3:
                add_s, del_s, fpath = p
                add_i = int(add_s) if add_s.isdigit() else 0
                del_i = int(del_s) if del_s.isdigit() else 0
                cur["added"] += add_i
                cur["deleted"] += del_i
                cur["files"].append(fpath)
                if fpath.startswith(("backend/", "frontend/", "tests/", "installer/")):
                    cur["code_added"] += add_i
    if cur is not None:
        cur["category"] = _classify_commit_category(cur["subject"], cur["files"])
        commits.append(cur)

    by_cat: Dict[str, Dict[str, int]] = {k: {"commits": 0, "lines_added": 0} for k, _ in CAT_LABELS}
    by_day_map: Dict[str, Dict[str, Any]] = {}
    cum_code = 0
    for c in commits:
        cat = c["category"]
        by_cat[cat]["commits"] += 1
        by_cat[cat]["lines_added"] += c["added"]
        d = c["date"]
        cum_code += max(0, c["code_added"] - (c["deleted"] if any(f.startswith(("backend/", "frontend/", "tests/", "installer/")) for f in c["files"]) else 0))
        entry = by_day_map.setdefault(d, {"date": d, "commits": 0, "code_added": 0, "cum_code_est": 0})
        entry["commits"] += 1
        entry["code_added"] += c["code_added"]
        entry["cum_code_est"] = cum_code

    return {
        "total_commits": len(commits),
        "by_category": by_cat,
        "by_day": list(by_day_map.values()),
        "snapshot": _read_codebase_snapshot(),
    }


def _parse_transcript_tokens(transcript_path: Path) -> Tuple[int, int, int, int, Counter]:
    """Estrae chiamate AI, token (input, cache, output) e modelli da un transcript.jsonl."""
    calls = in_tok = cache_tok = out_tok = 0
    models: Counter = Counter()
    try:
        lines = transcript_path.read_text(encoding="utf-8", errors="ignore").splitlines()
    except OSError:
        return 0, 0, 0, 0, models
    for line in lines:
        if not line.strip():
            continue
        try:
            ev = json.loads(line)
        except json.JSONDecodeError:
            continue
        if ev.get("type") == "PLANNER_RESPONSE":
            calls += 1
            in_tok += int(ev.get("input_tokens") or 0)
            cache_tok += int(ev.get("cache_read_tokens") or 0)
            out_tok += int(ev.get("output_tokens") or 0)
            models[_human_model_name(str(ev.get("model") or ""))] += 1
    return calls, in_tok, cache_tok, out_tok, models


def _find_subagent_ids(raw_text: str) -> List[str]:
    found = re.findall(r'\\?"conversationId\\?"\s*:\s*\\?"([0-9a-f\-]{36})\\?"', raw_text)
    found += re.findall(r"brain[/\\]+([0-9a-f\-]{36})[/\\]+\.system_generated", raw_text)
    seen = set()
    uniq: List[str] = []
    for cid in found:
        if cid not in seen:
            seen.add(cid)
            uniq.append(cid)
    return uniq


def scan_local_sessions(brain_root: Path, pause_threshold_min: int) -> Dict[str, Dict[str, Any]]:
    """Scansiona i transcript locali di Antigravity e calcola tempi e token (inclusi subagent)."""
    if not brain_root.exists():
        return {}

    all_transcripts: Dict[str, Path] = {}
    try:
        dirs = list(brain_root.iterdir())
    except OSError:
        return {}

    for d in dirs:
        try:
            tr = d / ".system_generated" / "logs" / "transcript.jsonl"
            if d.is_dir() and tr.exists():
                all_transcripts[d.name] = tr
        except OSError:
            continue

    subagent_owner: Dict[str, str] = {}
    raw_cache: Dict[str, str] = {}
    for cid, tr in all_transcripts.items():
        try:
            txt = tr.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        raw_cache[cid] = txt
        for sub_id in _find_subagent_ids(txt):
            if sub_id != cid:
                subagent_owner[sub_id] = cid

    pause_sec_limit = max(1, int(pause_threshold_min)) * 60.0
    pc_name = os.environ.get("COMPUTERNAME") or socket.gethostname() or "PC"
    sessions: Dict[str, Dict[str, Any]] = {}

    for cid, txt in raw_cache.items():
        if cid in subagent_owner:
            continue
        if "Archivio_Documenti" not in txt and "ArchivioDocumentiPro" not in txt:
            continue

        events: List[Dict[str, Any]] = []
        for line in txt.splitlines():
            if not line.strip():
                continue
            try:
                events.append(json.loads(line))
            except json.JSONDecodeError:
                continue
        if not events:
            continue

        user_sec = ai_sec = pause_sec = 0.0
        user_msgs = ai_calls = in_tok = cache_tok = out_tok = 0
        models: Counter = Counter()
        last_ts: Optional[float] = None
        first_dt = ""
        last_dt = ""

        for ev in events:
            ts_val = _parse_iso_ts(ev.get("created_at") or "")
            if ts_val is None:
                continue
            if not first_dt:
                first_dt = datetime.fromtimestamp(ts_val).strftime("%Y-%m-%d %H:%M")
            last_dt = datetime.fromtimestamp(ts_val).strftime("%Y-%m-%d %H:%M")
            typ = ev.get("type")
            if last_ts is not None:
                dt = max(0.0, ts_val - last_ts)
                if dt > pause_sec_limit:
                    pause_sec += dt
                elif typ == "USER_INPUT":
                    user_sec += dt
                else:
                    ai_sec += dt
            if typ == "USER_INPUT":
                user_msgs += 1
            elif typ == "PLANNER_RESPONSE":
                ai_calls += 1
                in_tok += int(ev.get("input_tokens") or 0)
                cache_tok += int(ev.get("cache_read_tokens") or 0)
                out_tok += int(ev.get("output_tokens") or 0)
                models[_human_model_name(str(ev.get("model") or ""))] += 1
            last_ts = ts_val

        # Somma risorse dei subagent invocati in questa conversazione (esclusa se stessa)
        sub_ids = [sid for sid in _find_subagent_ids(txt) if sid != cid]
        sub_calls = 0
        for sid in sub_ids:
            if sid in all_transcripts:
                sc, si, sca, so, sm = _parse_transcript_tokens(all_transcripts[sid])
                sub_calls += sc
                in_tok += si
                cache_tok += sca
                out_tok += so
                models.update(sm)

        top_model = models.most_common(1)[0][0] if models else "Gemini"
        sessions[cid] = {
            "session_id": cid,
            "short_id": cid[:8],
            "date": first_dt[:10] if first_dt else datetime.now().strftime("%Y-%m-%d"),
            "start_local": first_dt,
            "end_local": last_dt,
            "pc": pc_name,
            "model": top_model,
            "user_messages": user_msgs,
            "user_min": round(user_sec / 60.0, 1),
            "ai_min": round(ai_sec / 60.0, 1),
            "pause_min": round(pause_sec / 60.0, 1),
            "ai_calls_main": ai_calls,
            "ai_calls_subagents": sub_calls,
            "input_tokens": in_tok,
            "cache_read_tokens": cache_tok,
            "output_tokens": out_tok,
            "manual_exclude_min": 0.0,
            "note": "",
        }
    return sessions


def _compute_analytics(store: Dict[str, Any]) -> Dict[str, Any]:
    cfg = store["config"]
    sessions = sorted(store["sessions"].values(), key=lambda s: (s.get("start_local") or s.get("date") or ""))
    tot_user_min = tot_ai_min = tot_pause_min = tot_excl_min = 0.0
    tot_calls = tot_sub_calls = tot_in = tot_cache = tot_out = 0
    months_seen = set()

    for s in sessions:
        excl = float(s.get("manual_exclude_min") or 0.0)
        u_m = max(0.0, float(s.get("user_min") or 0.0) - excl)
        a_m = float(s.get("ai_min") or 0.0)
        s["active_min"] = round(u_m + a_m, 1)
        tot_user_min += u_m
        tot_ai_min += a_m
        tot_pause_min += float(s.get("pause_min") or 0.0)
        tot_excl_min += excl
        tot_calls += int(s.get("ai_calls_main") or 0)
        tot_sub_calls += int(s.get("ai_calls_subagents") or 0)
        tot_in += int(s.get("input_tokens") or 0)
        tot_cache += int(s.get("cache_read_tokens") or 0)
        tot_out += int(s.get("output_tokens") or 0)
        if s.get("date"):
            months_seen.add(str(s["date"])[:7])

    tot_active_h = (tot_user_min + tot_ai_min) / 60.0
    rate_user = float(cfg.get("tariffa_oraria_utente_eur", 40.0))
    rate_ext = float(cfg.get("tariffa_mercato_esterno_eur", 65.0))
    mult_ext = float(cfg.get("moltiplicatore_sviluppo_esterno", 3.0))
    ai_monthly = float(cfg.get("abbonamento_ai_mensile_eur", 22.0))
    api_app_eur = float(cfg.get("api_gemini_app_eur", 0.0))
    extra_eur = sum(float(x.get("importo_eur") or 0.0) for x in (cfg.get("spese_vive") or []))

    active_months = max(1, len(months_seen))
    cost_user_time = round(tot_active_h * rate_user, 2)
    cost_ai_sub = round(active_months * ai_monthly, 2)
    cost_total_real = round(cost_user_time + cost_ai_sub + api_app_eur + extra_eur, 2)
    cost_ext_equiv = round(tot_active_h * mult_ext * rate_ext, 2)

    git_sum = store.get("git_summary") or {}
    snap = git_sum.get("snapshot") or {}
    total_lines = max(1, int(snap.get("total_code_lines") or 1))
    by_cat = git_sum.get("by_category") or {}
    tot_commits = max(1, sum(int((by_cat.get(k) or {}).get("commits") or 0) for k, _ in CAT_LABELS))
    phase_shares = {
        k: round(100.0 * int((by_cat.get(k) or {}).get("commits") or 0) / tot_commits, 1)
        for k, _ in CAT_LABELS
    }

    # Base oraria storica per 1 release standard (cresce in precisione accumulando sessioni Casa+Ufficio)
    base_hours_per_release = max(6.0, round(max(tot_active_h, 8.0), 1))
    forecasts = []
    for item in cfg.get("roadmap_futura") or []:
        peso = float(item.get("peso_relativo") or 1.0)
        est_h = round(base_hours_per_release * peso, 1)
        est_tu_eur = round(est_h * rate_user + ai_monthly * max(0.5, peso * 0.5), 2)
        est_ext_eur = round(est_h * mult_ext * rate_ext, 2)
        forecasts.append(
            {
                "versione": item["versione"],
                "titolo": item["titolo"],
                "ore_stimate": est_h,
                "ore_funzioni": round(est_h * (phase_shares.get("FUNZIONI", 40.0) / 100.0), 1),
                "ore_fix_test": round(est_h * ((phase_shares.get("BUGFIX", 15.0) + phase_shares.get("TEST_QA", 15.0)) / 100.0), 1),
                "costo_tuo_eur": est_tu_eur,
                "costo_esterno_eur": est_ext_eur,
            }
        )

    # Serie storica giornaliera (Tempo sviluppo + Costo stimato + Crescita software)
    sess_by_day: Dict[str, float] = {}
    for s in sessions:
        d = str(s.get("date") or "")[:10]
        if not d:
            continue
        sess_by_day[d] = sess_by_day.get(d, 0.0) + (float(s.get("active_min") or 0.0) / 60.0)

    git_by_day: Dict[str, Dict[str, Any]] = {
        str(x.get("date") or ""): x for x in (git_sum.get("by_day") or []) if x.get("date")
    }
    all_days = sorted(set(sess_by_day.keys()) | set(git_by_day.keys()))
    timeline = []
    cum_h = 0.0
    cum_commits = 0
    last_code_est = 0
    seen_months_tl = set()
    for d in all_days:
        h_day = round(sess_by_day.get(d, 0.0), 2)
        cum_h = round(cum_h + h_day, 2)
        g = git_by_day.get(d)
        c_day = int(g.get("commits") or 0) if g else 0
        cum_commits += c_day
        if g and int(g.get("cum_code_est") or 0) > 0:
            last_code_est = int(g["cum_code_est"])
        seen_months_tl.add(d[:7])
        timeline.append(
            {
                "date": d,
                "active_h_day": h_day,
                "cum_active_h": cum_h,
                "commits_day": c_day,
                "cum_commits": cum_commits,
                "cum_code_est": last_code_est,
                "months_cum": len(seen_months_tl),
            }
        )

    return {
        "sessions": sessions,
        "timeline": timeline,
        "tot_user_min": round(tot_user_min, 1),
        "tot_ai_min": round(tot_ai_min, 1),
        "tot_pause_min": round(tot_pause_min, 1),
        "tot_excl_min": round(tot_excl_min, 1),
        "tot_active_min": round(tot_user_min + tot_ai_min, 1),
        "tot_active_h": round(tot_active_h, 2),
        "tot_calls": tot_calls,
        "tot_sub_calls": tot_sub_calls,
        "tot_in": tot_in,
        "tot_cache": tot_cache,
        "tot_out": tot_out,
        "active_months": active_months,
        "cost_user_time": cost_user_time,
        "cost_ai_sub": cost_ai_sub,
        "api_app_eur": round(api_app_eur, 2),
        "extra_eur": round(extra_eur, 2),
        "cost_total_real": cost_total_real,
        "cost_ext_equiv": cost_ext_equiv,
        "cost_per_1k_lines": round(cost_total_real / (total_lines / 1000.0), 2),
        "phase_shares": phase_shares,
        "forecasts": forecasts,
        "snapshot": snap,
        "by_cat": by_cat,
    }


def render_markdown(store: Dict[str, Any], an: Dict[str, Any]) -> str:
    cfg = store["config"]
    snap = an["snapshot"]
    tot_h = an["tot_active_h"]
    pct_u = round(100.0 * an["tot_user_min"] / max(1.0, an["tot_active_min"]), 1)
    pct_a = round(100.0 - pct_u, 1) if an["tot_active_min"] > 0 else 0.0

    cat_names = ", ".join(f'"{lbl}"' for _, lbl in CAT_LABELS)
    cat_vals = ", ".join(str(int((an["by_cat"].get(k) or {}).get("commits") or 0)) for k, _ in CAT_LABELS)
    max_cat = max([int((an["by_cat"].get(k) or {}).get("commits") or 0) for k, _ in CAT_LABELS] + [5]) + 2

    lines = [
        "# Registro Automatico Tempi, Risorse Gemini, Crescita & Costi — Archivio Documenti Pro",
        "",
        f"> **Aggiornato il:** `{datetime.now().strftime('%Y-%m-%d %H:%M')}` · **Soglia pausa automatica:** `{cfg['soglia_pausa_min']} min` · **Cruscotto grafico locale:** `dev/dashboard_tempi.html`",
        "> *(Generato automaticamente da `dev/report_tempi_risorse.py` — file di officina, mai incluso nell'installer distribuito ai clienti.)*",
        "",
        "---",
        "",
        "## 1. Cruscotto Sintetico (Dati Reali Cumulati Casa + Ufficio)",
        "",
        "| Indicatore | Valore reale | Dettaglio |",
        "| :--- | :---: | :--- |",
        f"| **Tempo Attivo Totale** | **`{tot_h:.2f} h`** (`{an['tot_active_min']:.1f} min`) | **Tuo:** `{an['tot_user_min']:.1f} min` ({pct_u}%) · **AI + Subagent:** `{an['tot_ai_min']:.1f} min` ({pct_a}%) |",
        f"| **Pause / Assenze escluse (`>{cfg['soglia_pausa_min']} min`)** | **`{an['tot_pause_min']:.1f} min`** | Escluse in automatico (+ `{an['tot_excl_min']:.1f} min` rettifiche manuali) |",
        f"| **Risorse Gemini (Chat + Subagent)** | **`{an['tot_calls'] + an['tot_sub_calls']}` chiamate** | Nuovi: `{an['tot_in']:,}` · Cache: `{an['tot_cache']:,}` · Generati: `{an['tot_out']:,}` token |",
        f"| **Crescita Software Reale** | **`{snap.get('total_code_lines', 0):,}` righe** | `{snap.get('app_files', 0)}` file (`backend`: {snap.get('backend_lines', 0):,}, `frontend`: {snap.get('frontend_lines', 0):,}, `tests`: {snap.get('tests_lines', 0):,}, `{snap.get('test_methods', 0)}` test) |",
        f"| **Costo Sostenuto Stimato (Tu + AI)** | **`€ {an['cost_total_real']:,.2f}`** | Tempo (`€ {cfg['tariffa_oraria_utente_eur']:.0f}/h`): `€ {an['cost_user_time']:,.2f}` · AI (`€ {cfg['abbonamento_ai_mensile_eur']:.0f}/m`): `€ {an['cost_ai_sub']:,.2f}` · API/Extra: `€ {an['api_app_eur'] + an['extra_eur']:,.2f}` |",
        f"| **Confronto Sviluppo Esterno (`€ {cfg['tariffa_mercato_esterno_eur']:.0f}/h`)** | **`€ {an['cost_ext_equiv']:,.2f}`** | Stima equivalente affidando a tecnico esterno ({cfg['moltiplicatore_sviluppo_esterno']}x ore) |",
        f"| **Costo Medio per 1.000 righe di codice** | **`€ {an['cost_per_1k_lines']:,.2f}`** | Indicatore storico di efficienza (migliora con tutte le sessioni Casa+Ufficio) |",
        "",
        "---",
        "",
        "## 2. Distribuzione del Lavoro per Fase (Crescita Software da Git)",
        "",
        "```mermaid",
        "xychart-beta",
        '    title "Commit reali per categoria di lavoro"',
        f"    x-axis [{cat_names}]",
        f'    y-axis "Commit" 0 --> {max_cat}',
        f"    bar [{cat_vals}]",
        "```",
        "",
        "| Categoria | Commit reali | Peso % | Righe aggiunte |",
        "| :--- | :---: | :---: | :---: |",
    ]

    for key, label in CAT_LABELS:
        info = an["by_cat"].get(key) or {}
        lines.append(f"| **{label}** | `{info.get('commits', 0)}` | `{an['phase_shares'].get(key, 0.0)}%` | `{info.get('lines_added', 0):,}` |")

    lines.extend([
        "",
        "---",
        "",
        "## 3. Stima Costi Futuri (Basata sulla Storicità Reale — Tutte le Fasi Incluse)",
        "",
        f"> *Stima calcolata automaticamente sulla base storica corrente (funzioni + correzioni/bugfix + test + analisi) con tariffa tua `€ {cfg['tariffa_oraria_utente_eur']:.0f}/h` e confronto esterno `€ {cfg['tariffa_mercato_esterno_eur']:.0f}/h`. Appena lanci `chiudi_sessione.bat` anche in Ufficio, la media si affina automaticamente con lo storico completo!*",
        "",
        "| Release futura | Contenuto principale | Ore stimate | di cui Funzioni | di cui Fix + Test | Costo Tu + AI | Equivalente Esterno |",
        "| :--- | :--- | :---: | :---: | :---: | :---: | :---: |",
    ])
    for fc in an["forecasts"]:
        lines.append(
            f"| **`{fc['versione']}`** | {fc['titolo']} | `{fc['ore_stimate']} h` | `{fc['ore_funzioni']} h` | `{fc['ore_fix_test']} h` | **`€ {fc['costo_tuo_eur']:,.2f}`** | `€ {fc['costo_esterno_eur']:,.2f}` |"
        )

    lines.extend([
        "",
        "---",
        "",
        "## 4. Registro Sessioni Reali (Casa + Ufficio — Zero Doppioni)",
        "",
        "| Data | PC | Chat | Modello | Tuo (min) | AI (min) | Attivo (min) | Pause escl. | Chiamate (Main+Sub) | Token (Nuovi / Cache / Gen.) |",
        "| :--- | :---: | :---: | :--- | :---: | :---: | :---: | :---: | :---: | :--- |",
    ])
    if an["sessions"]:
        for s in an["sessions"]:
            lines.append(
                f"| {s['date']} | `{s['pc']}` | `{s['short_id']}` | {s['model']} | "
                f"`{s['user_min']}` | `{s['ai_min']}` | **`{s['active_min']}`** | `{s['pause_min']}` | "
                f"`{s['ai_calls_main']}+{s['ai_calls_subagents']}` | "
                f"`{s['input_tokens']:,}` / `{s['cache_read_tokens']:,}` / `{s['output_tokens']:,}` |"
            )
    else:
        lines.append("| — | — | — | — | 0 | 0 | 0 | 0 | 0 | Nessuna sessione locale rilevata finora |")

    lines.append("")
    return "\n".join(lines)


def render_dashboard_html(store: Dict[str, Any], an: Dict[str, Any]) -> str:
    """Genera una dashboard HTML locale 100% offline con grafici e simulatore tariffa oraria."""
    payload_json = json.dumps({"config": store["config"], "analytics": an, "cats": CAT_LABELS}, ensure_ascii=False)
    gen_at = html.escape(datetime.now().strftime("%Y-%m-%d %H:%M"))
    return f"""<!DOCTYPE html>
<html lang="it">
<head>
<meta charset="UTF-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0" />
<title>Cruscotto Tempi, Risorse &amp; Costi — Archivio Documenti Pro</title>
<style>
  :root {{ --bg:#0b1120; --panel:#111827; --alt:#1e293b; --border:#334155; --text:#f1f5f9; --muted:#94a3b8; --pri:#38bdf8; --ok:#10b981; --warn:#f59e0b; --err:#ef4444; --vio:#a78bfa; }}
  * {{ box-sizing:border-box; }}
  body {{ margin:0; padding:22px; background:var(--bg); color:var(--text); font-family:system-ui,-apple-system,"Segoe UI",sans-serif; font-size:14px; }}
  .wrap {{ max-width:1240px; margin:0 auto; }}
  h1 {{ margin:0 0 4px; color:var(--pri); font-size:22px; }}
  .sub {{ color:var(--muted); margin-bottom:18px; }}
  .grid {{ display:grid; grid-template-columns:repeat(auto-fit,minmax(210px,1fr)); gap:12px; margin-bottom:16px; }}
  .card {{ background:var(--panel); border:1px solid var(--border); border-radius:12px; padding:14px; }}
  .card .k {{ color:var(--muted); font-size:12px; text-transform:uppercase; }}
  .card .v {{ font-size:24px; font-weight:800; margin:4px 0; }}
  .two {{ display:grid; grid-template-columns:repeat(auto-fit,minmax(360px,1fr)); gap:14px; margin-bottom:16px; }}
  .bar-row {{ display:flex; align-items:center; gap:10px; margin:9px 0; }}
  .bar-lbl {{ width:175px; font-size:13px; }}
  .bar-track {{ flex:1; background:var(--alt); height:16px; border-radius:999px; overflow:hidden; }}
  .bar-fill {{ height:100%; border-radius:999px; }}
  .bar-num {{ width:86px; text-align:right; font-variant-numeric:tabular-nums; color:var(--muted); font-size:12px; }}
  table {{ width:100%; border-collapse:collapse; font-size:13px; }}
  th, td {{ padding:8px 10px; border-bottom:1px solid var(--border); text-align:left; }}
  th {{ color:var(--muted); font-size:11px; text-transform:uppercase; }}
  .num {{ text-align:right; font-variant-numeric:tabular-nums; }}
  .sim {{ display:flex; flex-wrap:wrap; align-items:center; gap:14px; background:var(--alt); padding:12px 14px; border-radius:10px; margin-bottom:14px; }}
  .legend {{ display:flex; flex-wrap:wrap; gap:16px; font-size:12.5px; color:var(--muted); margin-bottom:8px; }}
  .legend-item {{ display:inline-flex; align-items:center; gap:6px; }}
  .legend-dot {{ width:11px; height:11px; border-radius:999px; display:inline-block; }}
  .chart-svg {{ width:100%; height:260px; display:block; background:var(--bg); border:1px solid var(--border); border-radius:10px; }}
  input[type="range"] {{ width:180px; accent-color:var(--pri); }}
</style>
</head>
<body>
<div class="wrap">
  <h1>📊 Cruscotto Tempi, Risorse Gemini, Crescita &amp; Costi</h1>
  <div class="sub">Archivio Documenti Pro · Aggiornato il {gen_at} · Soglia pausa automatica: {int(store["config"]["soglia_pausa_min"])} min</div>
  <div class="sim">
    <strong>Simulatore Tariffa Tua:</strong>
    <input id="rngRate" type="range" min="20" max="80" step="5" value="{float(store["config"]["tariffa_oraria_utente_eur"]):.0f}" />
    <span id="lblRate" style="font-weight:700;color:var(--pri);"></span>
    <span style="color:var(--muted);">| Abbonamento AI: <strong>€ {float(store["config"]["abbonamento_ai_mensile_eur"]):.2f}/mese</strong> | Esterno: <strong>€ {float(store["config"]["tariffa_mercato_esterno_eur"]):.0f}/h</strong></span>
  </div>
  <div id="kpiGrid" class="grid"></div>
  <div class="two">
    <div class="card"><h3 style="margin-top:0;">⏱️ Ripartizione Tempo (Tuo vs AI vs Pause)</h3><div id="timeChart"></div></div>
    <div class="card"><h3 style="margin-top:0;">🧩 Crescita Software per Fase (Commit Git)</h3><div id="catChart"></div></div>
  </div>
  <div class="card" style="margin-bottom:16px;">
    <h3 style="margin-top:0;">📈 Andamento nel Tempo: Sviluppo, Costi &amp; Crescita Software</h3>
    <div class="legend">
      <span class="legend-item"><span class="legend-dot" style="background:var(--pri);"></span>Tempo attivo cumulato (ore)</span>
      <span class="legend-item"><span class="legend-dot" style="background:var(--warn);"></span>Costo reale cumulato (€)</span>
      <span class="legend-item"><span class="legend-dot" style="background:var(--ok);"></span>Crescita codice stimata (righe nette)</span>
      <span style="margin-left:auto;font-size:12px;">Scale normalizzate 0–100% per confrontare i trend · passa sui pallini per i valori esatti</span>
    </div>
    <div id="timelineChart"></div>
    <table style="margin-top:10px;">
      <thead><tr><th>Data</th><th class="num">Ore giorno</th><th class="num">Ore cum.</th><th class="num">Costo € cum.</th><th class="num">Commit cum.</th><th class="num">Righe stimate</th></tr></thead>
      <tbody id="tlBody"></tbody>
    </table>
  </div>
  <div class="card" style="margin-bottom:16px;">
    <h3 style="margin-top:0;">🔮 Previsione Costi Futuri (Tutte le Fasi: Funzioni + Correzioni + Test)</h3>
    <table><thead><tr><th>Release</th><th>Obiettivo</th><th class="num">Ore Stimate</th><th class="num">Funzioni</th><th class="num">Fix + Test</th><th class="num">Costo Tu + AI</th><th class="num">Equiv. Esterno</th></tr></thead><tbody id="fcBody"></tbody></table>
  </div>
  <div class="card">
    <h3 style="margin-top:0;">📅 Sessioni Registrate (Casa + Ufficio)</h3>
    <table><thead><tr><th>Data</th><th>PC</th><th>Chat</th><th>Modello</th><th class="num">Tuo (min)</th><th class="num">AI (min)</th><th class="num">Attivo</th><th class="num">Pause</th><th class="num">Chiamate</th><th class="num">Token Tot.</th></tr></thead><tbody id="sessBody"></tbody></table>
  </div>
</div>
<script>
const DATA = {payload_json};
const an = DATA.analytics, cfg = DATA.config;
const fmtEur = (n) => "€ " + Number(n || 0).toLocaleString("it-IT", {{minimumFractionDigits:2, maximumFractionDigits:2}});
const fmtNum = (n) => Number(n || 0).toLocaleString("it-IT");

function render(rate) {{
  document.getElementById("lblRate").textContent = fmtEur(rate) + " / ora";
  const costTime = an.tot_active_h * rate;
  const costTot = costTime + an.cost_ai_sub + an.api_app_eur + an.extra_eur;
  document.getElementById("kpiGrid").innerHTML = [
    ["Tempo Attivo", an.tot_active_h.toFixed(2) + " h", `Tuo ${{an.tot_user_min}}m · AI ${{an.tot_ai_min}}m`],
    ["Pause Escluse", an.tot_pause_min.toFixed(1) + " min", `Soglia >${{cfg.soglia_pausa_min}} min`],
    ["Risorse Gemini", fmtNum(an.tot_calls + an.tot_sub_calls) + " chiam.", `Nuovi ${{fmtNum(an.tot_in)}} · Gen. ${{fmtNum(an.tot_out)}}`],
    ["Codice & Test", fmtNum(an.snapshot.total_code_lines) + " righe", `${{an.snapshot.app_files}} file · ${{an.snapshot.test_methods}} test`],
    ["Costo Sostenuto", fmtEur(costTot), `Tempo ${{fmtEur(costTime)}} + AI ${{fmtEur(an.cost_ai_sub)}}`],
    ["Confronto Esterno", fmtEur(an.cost_ext_equiv), `${{cfg.moltiplicatore_sviluppo_esterno}}x ore @ €${{cfg.tariffa_mercato_esterno_eur}}/h`],
  ].map(([k,v,s]) => `<div class="card"><div class="k">${{k}}</div><div class="v">${{v}}</div><div style="color:var(--muted);font-size:12px;">${{s}}</div></div>`).join("");

  const maxT = Math.max(an.tot_user_min, an.tot_ai_min, an.tot_pause_min, 1);
  document.getElementById("timeChart").innerHTML = [
    ["Tempo TUO", an.tot_user_min, "var(--pri)"],
    ["Tempo AI + Subagent", an.tot_ai_min, "var(--ok)"],
    ["Pause escluse", an.tot_pause_min, "var(--warn)"],
  ].map(([l,v,c]) => `<div class="bar-row"><div class="bar-lbl">${{l}}</div><div class="bar-track"><div class="bar-fill" style="width:${{(100*v/maxT).toFixed(1)}}%;background:${{c}}"></div></div><div class="bar-num">${{v.toFixed(1)}} min</div></div>`).join("");

  const colors = ["var(--pri)", "var(--err)", "var(--ok)", "var(--warn)", "var(--vio)"];
  const maxC = Math.max(...DATA.cats.map(([k]) => (an.by_cat[k]?.commits || 0)), 1);
  document.getElementById("catChart").innerHTML = DATA.cats.map(([k, lbl], i) => {{
    const cnt = an.by_cat[k]?.commits || 0;
    const pct = an.phase_shares[k] || 0;
    return `<div class="bar-row"><div class="bar-lbl">${{lbl}}</div><div class="bar-track"><div class="bar-fill" style="width:${{(100*cnt/maxC).toFixed(1)}}%;background:${{colors[i%colors.length]}}"></div></div><div class="bar-num">${{cnt}} (${{pct}}%)</div></div>`;
  }}).join("");

  document.getElementById("fcBody").innerHTML = an.forecasts.map((f) => {{
    const estCost = f.ore_stimate * rate + cfg.abbonamento_ai_mensile_eur * Math.max(0.5, (f.ore_stimate / Math.max(1, an.tot_active_h || 8)) * 0.5);
    return `<tr><td><strong>${{f.versione}}</strong></td><td>${{f.titolo}}</td><td class="num">${{f.ore_stimate}} h</td><td class="num">${{f.ore_funzioni}} h</td><td class="num">${{f.ore_fix_test}} h</td><td class="num"><strong>${{fmtEur(estCost)}}</strong></td><td class="num">${{fmtEur(f.costo_esterno_eur)}}</td></tr>`;
  }}).join("");

  document.getElementById("sessBody").innerHTML = an.sessions.map((s) => `
    <tr><td>${{s.date}}</td><td>${{s.pc}}</td><td><code>${{s.short_id}}</code></td><td>${{s.model}}</td><td class="num">${{s.user_min}}</td><td class="num">${{s.ai_min}}</td><td class="num"><strong>${{s.active_min}}</strong></td><td class="num">${{s.pause_min}}</td><td class="num">${{s.ai_calls_main}}+${{s.ai_calls_subagents}}</td><td class="num">${{fmtNum(s.input_tokens + s.cache_read_tokens + s.output_tokens)}}</td></tr>
  `).join("") || `<tr><td colspan="10" style="color:var(--muted);">Nessuna sessione registrata.</td></tr>`;

  const tl = (an.timeline || []).map((pt) => ({{
    ...pt,
    cum_cost: pt.cum_active_h * rate + pt.months_cum * cfg.abbonamento_ai_mensile_eur + an.api_app_eur + an.extra_eur,
  }}));
  const tlBox = document.getElementById("timelineChart");
  const tlBody = document.getElementById("tlBody");
  if (!tl.length) {{
    tlBox.innerHTML = `<div style="color:var(--muted);padding:16px;">Dati temporali non ancora disponibili.</div>`;
    tlBody.innerHTML = "";
    return;
  }}
  const W = 960, H = 260, PL = 46, PR = 24, PT = 20, PB = 34;
  const maxH = Math.max(...tl.map((x) => x.cum_active_h), 1);
  const maxCost = Math.max(...tl.map((x) => x.cum_cost), 1);
  const maxCode = Math.max(...tl.map((x) => x.cum_code_est), 1);
  const xPos = (i) => tl.length === 1 ? (W - PL - PR) / 2 + PL : PL + (i / (tl.length - 1)) * (W - PL - PR);
  const yPos = (val, maxV) => PT + (1 - val / maxV) * (H - PT - PB);
  const mkPath = (fn, maxV) => tl.map((pt, i) => `${{i === 0 ? "M" : "L"}}${{xPos(i).toFixed(1)}},${{yPos(fn(pt), maxV).toFixed(1)}}`).join(" ");
  const gridLines = [0, 0.25, 0.5, 0.75, 1].map((f) => {{
    const y = PT + (1 - f) * (H - PT - PB);
    return `<line x1="${{PL}}" y1="${{y.toFixed(1)}}" x2="${{W - PR}}" y2="${{y.toFixed(1)}}" stroke="var(--border)" stroke-dasharray="3,4" stroke-width="1" />` +
           `<text x="${{PL - 8}}" y="${{(y + 4).toFixed(1)}}" fill="var(--muted)" font-size="10" text-anchor="end">${{Math.round(f * 100)}}%</text>`;
  }}).join("");
  const xLabels = tl.map((pt, i) => {{
    const show = tl.length <= 10 || i === 0 || i === tl.length - 1 || i % Math.ceil(tl.length / 8) === 0;
    return show ? `<text x="${{xPos(i).toFixed(1)}}" y="${{H - 10}}" fill="var(--muted)" font-size="10" text-anchor="middle">${{pt.date.slice(5)}}</text>` : "";
  }}).join("");
  const dots = tl.map((pt, i) => {{
    const x = xPos(i).toFixed(1);
    return `<circle cx="${{x}}" cy="${{yPos(pt.cum_active_h, maxH).toFixed(1)}}" r="3.6" fill="var(--pri)"><title>${{pt.date}} — Ore cum.: ${{pt.cum_active_h.toFixed(2)}} h</title></circle>` +
           `<circle cx="${{x}}" cy="${{yPos(pt.cum_cost, maxCost).toFixed(1)}}" r="3.6" fill="var(--warn)"><title>${{pt.date}} — Costo cum.: ${{fmtEur(pt.cum_cost)}}</title></circle>` +
           `<circle cx="${{x}}" cy="${{yPos(pt.cum_code_est, maxCode).toFixed(1)}}" r="3.6" fill="var(--ok)"><title>${{pt.date}} — Righe stimate: ${{fmtNum(pt.cum_code_est)}} (${{pt.cum_commits}} commit)</title></circle>`;
  }}).join("");
  tlBox.innerHTML = `<svg class="chart-svg" viewBox="0 0 ${{W}} ${{H}}" preserveAspectRatio="xMidYMid meet">
    ${{gridLines}}
    <path d="${{mkPath((p) => p.cum_active_h, maxH)}}" fill="none" stroke="var(--pri)" stroke-width="2.5" stroke-linejoin="round" />
    <path d="${{mkPath((p) => p.cum_cost, maxCost)}}" fill="none" stroke="var(--warn)" stroke-width="2.5" stroke-linejoin="round" />
    <path d="${{mkPath((p) => p.cum_code_est, maxCode)}}" fill="none" stroke="var(--ok)" stroke-width="2.5" stroke-linejoin="round" />
    ${{dots}}
    ${{xLabels}}
  </svg>`;
  tlBody.innerHTML = tl.map((pt) => `
    <tr><td>${{pt.date}}</td><td class="num">${{pt.active_h_day.toFixed(2)}} h</td><td class="num"><strong>${{pt.cum_active_h.toFixed(2)}} h</strong></td><td class="num" style="color:var(--warn);"><strong>${{fmtEur(pt.cum_cost)}}</strong></td><td class="num">${{pt.cum_commits}}</td><td class="num">${{fmtNum(pt.cum_code_est)}}</td></tr>
  `).join("");
}}

const rng = document.getElementById("rngRate");
rng.addEventListener("input", () => render(Number(rng.value)));
render(Number(rng.value));
</script>
</body>
</html>
"""


def main() -> int:
    parser = argparse.ArgumentParser(description="Aggiorna registro tempi, risorse Gemini, crescita e costi.")
    parser.add_argument("--brain-root", type=Path, default=DEFAULT_BRAIN_ROOT, help="Cartella brain Antigravity")
    parser.add_argument("--quiet", action="store_true", help="Output compatto per chiudi_sessione.bat")
    args = parser.parse_args()

    store = _load_store()
    pause_min = int(store["config"].get("soglia_pausa_min", 20))
    local_sessions = scan_local_sessions(args.brain_root, pause_threshold_min=pause_min)

    for cid, fresh in local_sessions.items():
        prev = store["sessions"].get(cid)
        if prev:
            # Preserva sempre eventuali rettifiche manuali e note dell'utente
            fresh["manual_exclude_min"] = float(prev.get("manual_exclude_min") or 0.0)
            fresh["note"] = str(prev.get("note") or "")
        store["sessions"][cid] = fresh

    store["git_summary"] = collect_git_metrics()
    store["updated_at"] = datetime.now().isoformat(timespec="seconds")
    an = _compute_analytics(store)

    DATA_JSON_PATH.write_text(json.dumps(store, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    REPORT_MD_PATH.write_text(render_markdown(store, an), encoding="utf-8")
    DASHBOARD_HTML_PATH.write_text(render_dashboard_html(store, an), encoding="utf-8")

    if not args.quiet:
        print(
            f"[OK] Registro tempi aggiornato: {len(an['sessions'])} sessioni | "
            f"Attivo {an['tot_active_h']:.2f}h (Tuo {an['tot_user_min']}m / AI {an['tot_ai_min']}m) | "
            f"Pause escluse {an['tot_pause_min']}m | Costo stimato EUR {an['cost_total_real']:.2f}"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
