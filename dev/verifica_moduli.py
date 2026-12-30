"""Verificatore automatico di moduli, dipendenze reali, compatibilita e vulnerabilita (officina interna).

Legge `dev/moduli_manifest.json` e `backend/version.py`, ispeziona gli `import` reali del codice
Python tramite AST, rileva dipendenze nascoste o circolari, verifica retrocompatibilita e
compatibilita col modulo in sviluppo, incrocia eventuali CVE da `pip-audit` sui singoli moduli
e genera automaticamente `docs/mappa_moduli.md`.

Uso:
  python dev/verifica_moduli.py
  python dev/verifica_moduli.py --with-audit
"""

from __future__ import annotations

import argparse
import ast
import json
import re
import shutil
import subprocess
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Set, Tuple

PROJECT_ROOT = Path(__file__).resolve().parent.parent
MANIFEST_PATH = PROJECT_ROOT / "dev" / "moduli_manifest.json"
VERSION_FILE = PROJECT_ROOT / "backend" / "version.py"
LOCK_FILE = PROJECT_ROOT / "requirements.lock.txt"
OUTPUT_MD = PROJECT_ROOT / "docs" / "mappa_moduli.md"


def parse_semver(raw: str) -> Tuple[int, int, int]:
    m = re.search(r"(\d+)\.(\d+)(?:\.(\d+))?", str(raw or ""))
    if not m:
        return (0, 0, 0)
    return (int(m.group(1)), int(m.group(2)), int(m.group(3) or 0))


def satisfies_constraint(actual_ver: str, constraint: str) -> bool:
    c = str(constraint or "").strip()
    if not c:
        return True
    m = re.match(r"^(>=|<=|>|<|==)?\s*(.+)$", c)
    if not m:
        return True
    op = m.group(1) or ">="
    a_t = parse_semver(actual_ver)
    req_t = parse_semver(m.group(2))
    if op == ">=":
        return a_t >= req_t
    if op == "<=":
        return a_t <= req_t
    if op == ">":
        return a_t > req_t
    if op == "<":
        return a_t < req_t
    return a_t == req_t


def read_app_version() -> Tuple[str, int]:
    text = VERSION_FILE.read_text(encoding="utf-8")
    vm = re.search(r'APP_VERSION\s*=\s*["\']([^"\']+)["\']', text)
    sm = re.search(r"SCHEMA_VERSION\s*=\s*(\d+)", text)
    return (vm.group(1) if vm else "0.0.0", int(sm.group(1)) if sm else 0)


def collect_pip_audit_vulns() -> Tuple[Dict[str, List[str]], str]:
    """Esegue pip-audit in formato JSON (se richiesto) e mappa package -> [CVE...]."""
    audit_exe = PROJECT_ROOT / ".venv" / "Scripts" / "pip-audit.exe"
    exe = str(audit_exe) if audit_exe.exists() else (shutil.which("pip-audit") or "")
    if not exe or not LOCK_FILE.exists():
        return {}, "pip-audit non disponibile"
    try:
        proc = subprocess.run(
            [exe, "-r", str(LOCK_FILE), "-f", "json", "--progress-spinner", "off"],
            cwd=str(PROJECT_ROOT),
            capture_output=True,
            text=True,
            timeout=45,
        )
        raw = proc.stdout.strip()
        if not raw:
            return {}, "pip-audit offline o nessun output JSON"
        data = json.loads(raw)
        deps = data.get("dependencies") if isinstance(data, dict) else data
        vulns_map: Dict[str, List[str]] = {}
        for item in deps or []:
            pkg = str(item.get("name") or "").strip().lower().replace("_", "-")
            vlist = item.get("vulns") or []
            if pkg and vlist:
                ids = []
                for v in vlist:
                    vid = str(v.get("id") or "CVE")
                    fix = ", ".join(v.get("fix_versions") or []) or "nessun fix rilasciato"
                    ids.append(f"{vid} ({fix})")
                vulns_map[pkg] = ids
        return vulns_map, "eseguito online"
    except Exception as exc:
        return {}, f"non eseguibile ({type(exc).__name__})"


def extract_backend_imports(py_file: Path) -> Set[str]:
    """Estrae tutti i moduli `backend.*` importati da un file Python tramite AST."""
    found: Set[str] = set()
    try:
        tree = ast.parse(py_file.read_text(encoding="utf-8", errors="ignore"))
    except SyntaxError:
        return found
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                if alias.name.startswith("backend."):
                    found.add(alias.name)
        elif isinstance(node, ast.ImportFrom) and node.module and node.module.startswith("backend"):
            found.add(node.module)
            for alias in node.names:
                if alias.name != "*":
                    found.add(f"{node.module}.{alias.name}")
    return found


def detect_cycles(graph: Dict[str, List[str]]) -> List[List[str]]:
    visited: Set[str] = set()
    stack: List[str] = []
    in_stack: Set[str] = set()
    cycles: List[List[str]] = []

    def dfs(node: str) -> None:
        visited.add(node)
        stack.append(node)
        in_stack.add(node)
        for nxt in graph.get(node, []):
            if nxt not in graph:
                continue
            if nxt in in_stack:
                idx = stack.index(nxt)
                cycles.append(stack[idx:] + [nxt])
            elif nxt not in visited:
                dfs(nxt)
        stack.pop()
        in_stack.remove(node)

    for n in graph:
        if n not in visited:
            dfs(n)
    return cycles


def analyze_modules(run_audit: bool) -> Dict[str, Any]:
    app_ver, schema_ver = read_app_version()
    manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    modules: List[Dict[str, Any]] = manifest.get("moduli") or []
    by_id: Dict[str, Dict[str, Any]] = {m["id"]: m for m in modules}

    # Mappa percorso python module (`backend.domain.accounting`) -> module_id
    pymod_to_id: Dict[str, str] = {}
    tracked_files: Set[str] = set()
    for m in modules:
        for rel in m.get("file") or []:
            norm = rel.replace("\\", "/")
            tracked_files.add(norm)
            if norm.endswith(".py"):
                dotted = norm[:-3].replace("/", ".")
                pymod_to_id[dotted] = m["id"]

    # Trova file di codice in backend/ e frontend/ non ancora assegnati a nessun modulo
    unassigned_files: List[str] = []
    for root_name in ("backend", "frontend"):
        root_dir = PROJECT_ROOT / root_name
        if not root_dir.exists():
            continue
        for fp in sorted(root_dir.rglob("*")):
            if not fp.is_file() or "__pycache__" in fp.parts or fp.name == "__init__.py":
                continue
            if fp.suffix.lower() not in {".py", ".js", ".html", ".css"}:
                continue
            rel = fp.relative_to(PROJECT_ROOT).as_posix()
            if rel not in tracked_files:
                unassigned_files.append(rel)

    vulns_map, audit_note = collect_pip_audit_vulns() if run_audit else ({}, "non richiesto (usa --with-audit)")

    dep_graph: Dict[str, List[str]] = {m["id"]: list((m.get("dipendenze") or {}).keys()) for m in modules}
    cycles = detect_cycles(dep_graph)

    results: List[Dict[str, Any]] = []
    warnings: List[str] = []
    errors: List[str] = []

    for m in modules:
        mid = m["id"]
        stato_dich = str(m.get("stato") or "BOZZA").upper()
        is_active = stato_dich != "PIANIFICATO"
        missing_files: List[str] = []
        missing_tests: List[str] = []
        actual_imports_mods: Set[str] = set()

        for rel in m.get("file") or []:
            fp = PROJECT_ROOT / rel
            if not fp.exists():
                missing_files.append(rel)
            elif fp.suffix == ".py":
                for imp in extract_backend_imports(fp):
                    owner = pymod_to_id.get(imp)
                    if owner and owner != mid:
                        actual_imports_mods.add(owner)

        for rel in m.get("test") or []:
            if not (PROJECT_ROOT / rel).exists():
                missing_tests.append(rel)

        declared_deps = set((m.get("dipendenze") or {}).keys())
        undeclared_deps = sorted(actual_imports_mods - declared_deps)

        # Verifica vincoli versione delle dipendenze (solo per moduli attivi)
        dep_issues: List[str] = []
        for dep_id, constraint in (m.get("dipendenze") or {}).items():
            if dep_id not in by_id:
                dep_issues.append(f"dipendenza sconosciuta `{dep_id}`")
                continue
            dep_mod = by_id[dep_id]
            if is_active:
                if dep_mod.get("stato") == "PIANIFICATO":
                    dep_issues.append(f"dipende da `{dep_id}` non ancora implementato")
                elif not satisfies_constraint(dep_mod.get("versione", "0.0.0"), constraint):
                    dep_issues.append(f"`{dep_id}` e' v{dep_mod.get('versione')} (richiesto {constraint})")

        # Verifica vulnerabilita librerie usate dal modulo
        mod_vulns: List[str] = []
        for lib in m.get("librerie") or []:
            lk = lib.strip().lower().replace("_", "-")
            if lk in vulns_map:
                for v in vulns_map[lk]:
                    mod_vulns.append(f"{lib}: {v}")

        stato_eff = stato_dich
        if is_active and mod_vulns:
            stato_eff = "CON_VULNERABILITA"

        # Verifica compatibilita con schema/versione corrente
        min_schema = int(m.get("min_schema_version") or 1)
        retro_from = str(m.get("compatibile_retroattiva_da") or "0.1.0")
        compat_dev = bool(m.get("compatibile_con_in_sviluppo", True))
        if is_active and (schema_ver < min_schema or not satisfies_constraint(app_ver, f">={retro_from}")):
            compat_dev = False

        if missing_files:
            errors.append(f"[{mid}] File mancanti: {', '.join(missing_files)}")
        if missing_tests:
            warnings.append(f"[{mid}] Test mancanti: {', '.join(missing_tests)}")
        if undeclared_deps:
            errors.append(f"[{mid}] Dipendenze nascoste rilevate via AST ma non dichiarate: {', '.join(undeclared_deps)}")
        if dep_issues:
            errors.append(f"[{mid}] Problemi dipendenze: {'; '.join(dep_issues)}")
        if mod_vulns:
            warnings.append(f"[{mid}] Vulnerabilita rilevate ({'; '.join(mod_vulns)})")

        results.append(
            {
                **m,
                "stato_effettivo": stato_eff,
                "is_active": is_active,
                "actual_imports_mods": sorted(actual_imports_mods),
                "undeclared_deps": undeclared_deps,
                "dep_issues": dep_issues,
                "mod_vulns": mod_vulns,
                "compat_dev_ok": compat_dev,
                "missing_files": missing_files,
                "missing_tests": missing_tests,
            }
        )

    if unassigned_files:
        warnings.append(f"File codice non ancora assegnati ad alcun modulo: {', '.join(unassigned_files)}")
    if cycles:
        for cyc in cycles:
            errors.append(f"Dipendenza circolare rilevata: {' -> '.join(cyc)}")

    return {
        "app_version": app_ver,
        "schema_version": schema_ver,
        "modulo_in_sviluppo": manifest.get("modulo_in_sviluppo", ""),
        "target_sviluppo_prossimo": manifest.get("target_sviluppo_prossimo", ""),
        "audit_note": audit_note,
        "results": results,
        "unassigned_files": unassigned_files,
        "cycles": cycles,
        "warnings": warnings,
        "errors": errors,
    }


def _status_badge(stato: str) -> str:
    m = {
        "RILASCIATO": "🟢 `RILASCIATO`",
        "BETA": "🔵 `BETA`",
        "IN_SVILUPPO": "🟡 `IN_SVILUPPO`",
        "BOZZA": "⚪ `BOZZA`",
        "PIANIFICATO": "📋 `PIANIFICATO`",
        "CON_VULNERABILITA": "🔴 `CON_VULNERABILITA`",
        "DEPRECATO": "⛔ `DEPRECATO`",
    }
    return m.get(stato, f"`{stato}`")


def render_markdown(report: Dict[str, Any]) -> str:
    active = [r for r in report["results"] if r["is_active"]]
    planned = [r for r in report["results"] if not r["is_active"]]
    vuln_cnt = sum(1 for r in active if r["mod_vulns"])

    lines = [
        "# Mappa Moduli, Dipendenze, Compatibilità & Salute — Archivio Documenti Pro",
        "",
        f"> **Aggiornato il:** `{datetime.now().strftime('%Y-%m-%d %H:%M')}` · **App:** `v{report['app_version']}` · **Schema DB:** `v{report['schema_version']}` · **Stadio attivo:** `{report['modulo_in_sviluppo']}`",
        f"> **Audit vulnerabilità (`pip-audit`):** `{report['audit_note']}` · **Moduli attivi:** `{len(active)}` · **Pianificati:** `{len(planned)}` · **Errori architetturali:** `{len(report['errors'])}` · **Moduli con vulnerabilità:** `{vuln_cnt}`",
        "> *(Generato automaticamente da `dev/verifica_moduli.py` — strumento interno di officina, mai incluso nell'installer distribuito ai clienti.)*",
        "",
        "---",
        "",
        "## 1. Moduli Attivi nel Codice (`v" + report["app_version"] + "`)",
        "",
        "| Modulo | Versione | Stato Effettivo | Autonomo | Dipendenze | Retrocompatibile da | Compat. Sviluppo | Fascia | Vulnerabilità / Note |",
        "| :--- | :---: | :---: | :---: | :--- | :---: | :---: | :---: | :--- |",
    ]

    for r in active:
        deps_str = ", ".join(f"`{k} {v}`" for k, v in (r.get("dipendenze") or {}).items()) or "Nessuna"
        auto_str = "✅ SÌ" if r.get("autonomo") else "🔗 NO"
        compat_str = "✅ SÌ" if r["compat_dev_ok"] else "❌ NO"
        retro_str = f"`v{r['compatibile_retroattiva_da']}` (DB≥`v{r['min_schema_version']}`)"
        v_str = "⚠️ " + "; ".join(r["mod_vulns"]) if r["mod_vulns"] else "Nessuna nota"
        lines.append(
            f"| **`{r['id']}`**<br>{r['nome']} | `v{r['versione']}` | {_status_badge(r['stato_effettivo'])} | "
            f"{auto_str} | {deps_str} | {retro_str} | {compat_str} | `{r['fascia_commerciale']}` | {v_str} |"
        )

    lines.extend([
        "",
        "---",
        "",
        "## 2. Moduli Pianificati in Roadmap (`v0.2.0` → `v1.0.0`)",
        "",
        "| Modulo | Target | Stato | Autonomo | Dipendenze Richieste | Schema DB Min. | Fascia | Note Architetturali |",
        "| :--- | :---: | :---: | :---: | :--- | :---: | :---: | :--- |",
    ])

    for r in planned:
        deps_str = ", ".join(f"`{k} {v}`" for k, v in (r.get("dipendenze") or {}).items()) or "Nessuna"
        auto_str = "✅ SÌ" if r.get("autonomo") else "🔗 NO"
        lines.append(
            f"| **`{r['id']}`**<br>{r['nome']} | `{r['versione']}` | {_status_badge(r['stato_effettivo'])} | "
            f"{auto_str} | {deps_str} | `v{r['min_schema_version']}` | `{r['fascia_commerciale']}` | {r.get('note', '')} |"
        )

    lines.extend([
        "",
        "---",
        "",
        "## 3. Grafo delle Dipendenze tra Moduli",
        "",
        "```mermaid",
        "flowchart LR",
    ])
    for r in report["results"]:
        nid = r["id"].replace("-", "_")
        tag = f"v{r['versione']}" if r["is_active"] else r["versione"]
        lines.append(f'    {nid}["{r["id"]} ({tag})"]')
    for r in report["results"]:
        src = r["id"].replace("-", "_")
        for dep_id in (r.get("dipendenze") or {}).keys():
            dst = dep_id.replace("-", "_")
            lines.append(f"    {src} --> {dst}")
    lines.extend(["```", "", "---", "", "## 4. Esito Verifiche Automatiche (AST Import, Cicli & CVE)", ""])

    if not report["errors"] and not report["warnings"]:
        lines.append("- ✅ **Tutto pulito:** zero dipendenze nascoste, zero dipendenze circolari, zero file non mappati e zero vulnerabilità rilevate.")
    else:
        for err in report["errors"]:
            lines.append(f"- ❌ **ERRORE:** {err}")
        for warn in report["warnings"]:
            lines.append(f"- ⚠️ **AVVISO:** {warn}")
    lines.append("")
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description="Verifica architetturale moduli, dipendenze, compatibilita e CVE.")
    parser.add_argument("--with-audit", action="store_true", help="Incrocia pip-audit sui singoli moduli (richiede rete)")
    parser.add_argument("--json-out", default="", help="Esporta anche il report strutturato in JSON (solo con --write)")
    parser.add_argument("--write", action="store_true", help="Scrive davvero docs/mappa_moduli.md (e --json-out); default: prova a secco")
    parser.add_argument("--quiet", action="store_true", help="Output compatto")
    args = parser.parse_args()

    report = analyze_modules(run_audit=args.with_audit)
    if args.write:
        OUTPUT_MD.write_text(render_markdown(report), encoding="utf-8")
        if args.json_out:
            out_path = Path(args.json_out)
            out_path.parent.mkdir(parents=True, exist_ok=True)
            out_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    active_cnt = sum(1 for r in report["results"] if r["is_active"])
    planned_cnt = len(report["results"]) - active_cnt
    if not args.quiet:
        mode_msg = (
            "Mappa moduli aggiornata in docs/mappa_moduli.md"
            if args.write
            else "[DRY-RUN] Nessun file scritto (usa --write per aggiornare docs/mappa_moduli.md)"
        )
        print(
            f"[{'OK' if not report['errors'] else 'ATTENZIONE'}] {mode_msg} "
            f"({active_cnt} attivi, {planned_cnt} pianificati, {len(report['errors'])} errori, {len(report['warnings'])} avvisi)."
        )
        for err in report["errors"]:
            print(f"   [ERRORE] {err}")
        for warn in report["warnings"]:
            print(f"   [AVVISO] {warn}")
    return 1 if report["errors"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
