"""Controllo e sincronizzazione delle versioni ambiente tra PC Casa e PC Ufficio.

Uso:
  python dev/check_ambiente.py --snapshot [--aggiorna-lock]
      Registra le versioni reali di questo PC in dev/ambiente_versioni.json
      (e opzionalmente rigenera requirements.lock.txt delle sole librerie app).

  python dev/check_ambiente.py --verifica [--interattivo]
      Confronta questo PC con dev/ambiente_versioni.json dell'ultima sessione chiusa.
      Mostra una tabella chiara e, con --interattivo, propone l'aggiornamento via winget
      per i soli programmi Windows rimasti indietro.

  python dev/check_ambiente.py --controllo-segreti
      Verifica che nella cartella codice non siano presenti segreti in chiaro
      (chiavi API Google/GitHub, chiavi private) o file sensibili (.env, .db, .pdf).

Codici di uscita (--verifica / --controllo-segreti):
  0  -> Tutto pulito / allineato
  10 -> Almeno un software Windows da aggiornare (utente ha scelto N o non interattivo)
  20 -> Python e' stato aggiornato: necessario riaprire la finestra e ricreare .venv
  30 -> Rilevato potenziale segreto o file sensibile nella cartella codice!
"""

from __future__ import annotations

import argparse
import hashlib
import importlib.metadata as importlib_metadata
import json
import os
import platform
import re
import shutil
import socket
import subprocess
import sys
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

try:
    import winreg  # type: ignore[import-not-found]
except ImportError:  # pragma: no cover - non-Windows fallback
    winreg = None

PROJECT_ROOT = Path(__file__).resolve().parent.parent
MANIFEST_PATH = PROJECT_ROOT / "dev" / "ambiente_versioni.json"
LOCK_PATH = PROJECT_ROOT / "requirements.lock.txt"
DEV_LOCK_PATH = PROJECT_ROOT / "dev" / "requirements-dev.lock.txt"
GLOBAL_GOVERNANCE_REF = PROJECT_ROOT / "docs" / "governance" / "GLOBAL_GEMINI.md"
GLOBAL_GOVERNANCE_LOCAL = Path.home() / ".gemini" / "GEMINI.md"
RUNTIME_ROOT_PACKAGES = [
    "fastapi",
    "uvicorn",
    "python-multipart",
    "google-genai",
    "pypdf",
    "pillow",
    "openpyxl",
    "pydantic",
]
DEV_ROOT_PACKAGES = [
    "ruff",
    "pip-licenses",
    "pip-audit",
]

# Software di sistema monitorati su entrambi i PC (facilmente ampliabile)
TRACKED_SYSTEM_SOFTWARE: List[Dict[str, Any]] = [
    {
        "key": "python",
        "label": "Python",
        "winget_id": "Python.Python.3.14",
        "registry_match": [],
    },
    {
        "key": "git",
        "label": "Git",
        "winget_id": "Git.Git",
        "registry_match": ["git"],
    },
    {
        "key": "nodejs",
        "label": "Node.js LTS",
        "winget_id": "OpenJS.NodeJS.LTS",
        "registry_match": ["node.js"],
    },
    {
        "key": "inno_setup",
        "label": "Inno Setup 6",
        "winget_id": "JRSoftware.InnoSetup",
        "registry_match": ["inno setup"],
    },
    {
        "key": "vscode",
        "label": "VS Code",
        "winget_id": "Microsoft.VisualStudioCode",
        "registry_match": ["microsoft visual studio code"],
    },
    {
        "key": "dropbox",
        "label": "Dropbox",
        "winget_id": "Dropbox.Dropbox",
        "registry_match": ["dropbox"],
    },
    {
        "key": "roboform",
        "label": "RoboForm",
        "winget_id": "SiberSystems.RoboForm",
        "registry_match": ["roboform"],
    },
    {
        "key": "chrome",
        "label": "Google Chrome",
        "winget_id": "Google.Chrome",
        "registry_match": ["google chrome"],
    },
]


def parse_version_tuple(raw: str) -> Tuple[int, ...]:
    """Estrae una tupla numerica confrontabile da una stringa versione (es. '2.56.1.windows.2' -> (2, 56, 1))."""
    if not raw:
        return ()
    m = re.search(r"(\d+(?:\.\d+)*)", str(raw))
    if not m:
        return ()
    return tuple(int(part) for part in m.group(1).split("."))


def compare_versions(local_ver: str, ref_ver: str) -> int:
    """Confronta local_ver contro ref_ver: -1 se indietro, 0 se uguali, +1 se piu' recente."""
    lv = parse_version_tuple(local_ver)
    rv = parse_version_tuple(ref_ver)
    if not lv or not rv:
        return 0
    max_len = max(len(lv), len(rv))
    lv_pad = lv + (0,) * (max_len - len(lv))
    rv_pad = rv + (0,) * (max_len - len(rv))
    if lv_pad < rv_pad:
        return -1
    if lv_pad > rv_pad:
        return 1
    return 0


def find_git_exe() -> Optional[str]:
    """Individua git nel PATH o nel percorso standard Windows."""
    found = shutil.which("git")
    if found:
        return found
    std = Path(r"C:\Program Files\Git\cmd\git.exe")
    return str(std) if std.exists() else None


def detect_git_version() -> str:
    git_exe = find_git_exe()
    if not git_exe:
        return ""
    try:
        out = subprocess.check_output([git_exe, "--version"], text=True, stderr=subprocess.DEVNULL, timeout=5)
        m = re.search(r"(\d+\.\d+\.\d+)", out)
        return m.group(1) if m else out.strip()
    except Exception:
        return ""


def detect_node_version() -> str:
    node_exe = shutil.which("node") or (
        r"C:\Program Files\nodejs\node.exe" if Path(r"C:\Program Files\nodejs\node.exe").exists() else ""
    )
    if not node_exe:
        return ""
    try:
        out = subprocess.check_output([node_exe, "--version"], text=True, stderr=subprocess.DEVNULL, timeout=5)
        m = re.search(r"(\d+\.\d+\.\d+)", out)
        return m.group(1) if m else out.strip().lstrip("v")
    except Exception:
        return ""


def detect_vscode_version() -> str:
    code_exe = shutil.which("code")
    if not code_exe:
        cand = Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "Microsoft VS Code" / "bin" / "code.cmd"
        if cand.exists():
            code_exe = str(cand)
    if not code_exe:
        return ""
    try:
        out = subprocess.check_output([code_exe, "--version"], text=True, stderr=subprocess.DEVNULL, timeout=6)
        first = out.splitlines()[0].strip() if out.splitlines() else ""
        m = re.search(r"(\d+\.\d+\.\d+)", first)
        return m.group(1) if m else first
    except Exception:
        return ""


def detect_registry_versions() -> List[Tuple[str, str]]:
    """Legge velocemente (pochi ms) nome e versione dei programmi installati dal Registro Windows."""
    if winreg is None:
        return []
    results: List[Tuple[str, str]] = []
    roots = [
        (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall"),
        (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall"),
        (winreg.HKEY_CURRENT_USER, r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall"),
    ]
    for root, subkey in roots:
        try:
            key = winreg.OpenKey(root, subkey)
        except OSError:
            continue
        try:
            idx = 0
            while True:
                try:
                    child_name = winreg.EnumKey(key, idx)
                    idx += 1
                except OSError:
                    break
                try:
                    child = winreg.OpenKey(key, child_name)
                    try:
                        name, _ = winreg.QueryValueEx(child, "DisplayName")
                        try:
                            ver, _ = winreg.QueryValueEx(child, "DisplayVersion")
                        except OSError:
                            ver = ""
                        if name and ver:
                            results.append((str(name).strip(), str(ver).strip()))
                    except OSError:
                        pass
                    finally:
                        winreg.CloseKey(child)
                except OSError:
                    continue
        finally:
            winreg.CloseKey(key)
    return results


def _match_registry_version(reg_entries: List[Tuple[str, str]], keywords: List[str]) -> str:
    if not keywords:
        return ""
    for disp_name, disp_ver in reg_entries:
        low = disp_name.lower()
        for kw in keywords:
            if kw in low:
                m = re.search(r"(\d+(?:\.\d+)+)", disp_ver)
                return m.group(1) if m else disp_ver
    return ""


def compute_file_sha256(path: Path) -> str:
    if not path.exists():
        return ""
    h = hashlib.sha256()
    h.update(path.read_bytes())
    return h.hexdigest()


def check_global_governance() -> Tuple[bool, str]:
    """Confronta SHA-256 tra GLOBAL_GEMINI.md (in Git) e %USERPROFILE%\\.gemini\\GEMINI.md (locale)."""
    if not GLOBAL_GOVERNANCE_REF.exists():
        return True, "[INFO] Governance globale: file di riferimento docs/governance/GLOBAL_GEMINI.md non presente."
    if not GLOBAL_GOVERNANCE_LOCAL.exists():
        return (
            False,
            f"[DA RIALLINEARE] Governance globale mancante in {GLOBAL_GOVERNANCE_LOCAL} "
            f"(copiare da {GLOBAL_GOVERNANCE_REF.relative_to(PROJECT_ROOT)}).",
        )
    try:
        ref_hash = compute_file_sha256(GLOBAL_GOVERNANCE_REF)
        local_hash = compute_file_sha256(GLOBAL_GOVERNANCE_LOCAL)
    except OSError as exc:
        return (
            False,
            f"[AVVISO] Impossibile leggere {GLOBAL_GOVERNANCE_LOCAL} per verifica governance ({exc}).",
        )
    if ref_hash == local_hash:
        return True, f"[OK] Governance globale allineata (SHA-256: {ref_hash[:12]}...)."
    return (
        False,
        f"[DA RIALLINEARE] Governance globale diversa! "
        f"Git={ref_hash[:12]}... vs Locale={local_hash[:12]}... ({GLOBAL_GOVERNANCE_LOCAL}).",
    )


def detect_dev_tool_version(package_name: str) -> str:
    try:
        return importlib_metadata.version(package_name)
    except importlib_metadata.PackageNotFoundError:
        return ""


def _collect_pinned_tree(root_packages: List[str]) -> List[str]:
    seen = set()
    stack = list(root_packages)
    while stack:
        pkg = stack.pop().lower().replace("_", "-")
        if pkg in seen:
            continue
        seen.add(pkg)
        try:
            dist = importlib_metadata.distribution(pkg)
        except importlib_metadata.PackageNotFoundError:
            continue
        for req in dist.requires or []:
            if "extra ==" in req:
                continue
            dep = re.split(r"[;(<>=!~\[]", req, maxsplit=1)[0].strip().lower().replace("_", "-")
            if dep:
                stack.append(dep)

    pinned: List[str] = []
    for dist in sorted(importlib_metadata.distributions(), key=lambda d: str(d.metadata["Name"]).lower()):
        name = str(dist.metadata["Name"])
        if name.lower().replace("_", "-") in seen:
            pinned.append(f"{name}=={dist.version}")
    return pinned


def regenerate_runtime_lockfile() -> int:
    """Rigenera requirements.lock.txt contenente SOLO le librerie runtime applicative esatte."""
    pinned = _collect_pinned_tree(RUNTIME_ROOT_PACKAGES)
    header = [
        f"# Versioni esatte delle sole librerie applicative (generato su Python {platform.python_version()}).",
        "# Usato da dev/prepara_postazione.bat e dev/inizia_sessione.bat per ambiente identico al 100%.",
        "# Rigenerato automaticamente a test verdi da dev/chiudi_sessione.bat.",
    ]
    LOCK_PATH.write_text("\n".join(header + pinned) + "\n", encoding="utf-8")
    return len(pinned)


def regenerate_dev_lockfile() -> int:
    """Rigenera dev/requirements-dev.lock.txt con versioni esatte degli strumenti dev (ripetibilita 100%)."""
    pinned = _collect_pinned_tree(DEV_ROOT_PACKAGES)
    header = [
        f"# Versioni esatte degli strumenti di sviluppo/audit (generato su Python {platform.python_version()}).",
        "# Mai incluso nell'installer distribuito ai clienti; usato per ripetibilita 100% della postazione.",
    ]
    DEV_LOCK_PATH.write_text("\n".join(header + pinned) + "\n", encoding="utf-8")
    return len(pinned)


def collect_local_environment() -> Dict[str, Any]:
    """Raccoglie tutte le versioni reali rilevate sul PC corrente."""
    reg_entries = detect_registry_versions()
    py_ver = platform.python_version()
    py_minor = f"{sys.version_info.major}.{sys.version_info.minor}"

    software: Dict[str, Dict[str, str]] = {}
    for item in TRACKED_SYSTEM_SOFTWARE:
        key = item["key"]
        if key == "python":
            ver = py_ver
            winget_id = f"Python.Python.{py_minor}"
        elif key == "git":
            ver = detect_git_version()
            winget_id = item["winget_id"]
        elif key == "nodejs":
            ver = detect_node_version() or _match_registry_version(reg_entries, item["registry_match"])
            winget_id = item["winget_id"]
        elif key == "vscode":
            ver = detect_vscode_version() or _match_registry_version(reg_entries, item["registry_match"])
            winget_id = item["winget_id"]
        else:
            ver = _match_registry_version(reg_entries, item["registry_match"])
            winget_id = item["winget_id"]
        software[key] = {
            "label": item["label"],
            "version": ver,
            "winget_id": winget_id,
        }

    return {
        "schema": 2,
        "updated_by": os.environ.get("COMPUTERNAME") or socket.gethostname() or "PC",
        "updated_at": datetime.now().isoformat(timespec="seconds"),
        "python_version": py_ver,
        "python_min_supported": "3.12",
        "requirements_lock_sha256": compute_file_sha256(LOCK_PATH),
        "dev_lock_sha256": compute_file_sha256(DEV_LOCK_PATH),
        "software": software,
        "dev_tools": {
            "ruff": detect_dev_tool_version("ruff"),
            "pip-licenses": detect_dev_tool_version("pip-licenses"),
            "pip-audit": detect_dev_tool_version("pip-audit"),
        },
    }


def cmd_snapshot(update_lock: bool) -> int:
    if update_lock:
        count = regenerate_runtime_lockfile()
        dev_count = regenerate_dev_lockfile()
        print(
            f"[OK] Lockfile aggiornati: requirements.lock.txt ({count} app) + "
            f"dev/requirements-dev.lock.txt ({dev_count} dev, Python {platform.python_version()})."
        )
    env_data = collect_local_environment()
    MANIFEST_PATH.write_text(json.dumps(env_data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(
        f"[OK] Fotografia ambiente salvata in dev/ambiente_versioni.json "
        f"(PC: {env_data['updated_by']} | Python {env_data['python_version']} | Git {env_data['software']['git']['version'] or 'N/D'})."
    )
    return 0


def _run_winget_upgrade(item: Dict[str, str]) -> bool:
    winget = shutil.which("winget")
    if not winget:
        print("[ERRORE] winget non trovato su questo PC: aggiorna manualmente il programma.")
        return False
    wid = item["winget_id"]
    print(f"\n[INFO] Aggiornamento {item['label']} ({wid}) tramite winget...")
    cmd = [
        winget,
        "install",
        "--id",
        wid,
        "--exact",
        "--accept-package-agreements",
        "--accept-source-agreements",
    ]
    res = subprocess.run(cmd)
    if res.returncode == 0:
        print(f"[OK] {item['label']} aggiornato correttamente.")
        return True
    print(f"[AVVISO] winget ha restituito codice {res.returncode} per {item['label']}.")
    return False


def cmd_verify(interactive: bool) -> int:
    if not MANIFEST_PATH.exists():
        print("[INFO] File dev/ambiente_versioni.json non ancora presente: salto confronto versioni.")
        return 0

    try:
        ref = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    except Exception as exc:
        print(f"[AVVISO] Impossibile leggere dev/ambiente_versioni.json: {exc}")
        return 0

    local = collect_local_environment()
    ref_host = ref.get("updated_by", "altro PC")
    ref_at = ref.get("updated_at", "")
    print(f"\n[CONTROLLO AMBIENTE] Confronto con ultima sessione chiusa su {ref_host} ({ref_at})")
    print("-" * 78)
    print(f"{'Componente':<16} | {'Ultima sessione':<18} | {'Questo PC':<18} | Stato")
    print("-" * 78)

    outdated: List[Dict[str, str]] = []
    ref_sw: Dict[str, Dict[str, str]] = ref.get("software", {})
    local_sw: Dict[str, Dict[str, str]] = local.get("software", {})

    for key, ref_item in ref_sw.items():
        label = ref_item.get("label", key)
        r_ver = str(ref_item.get("version") or "").strip()
        l_item = local_sw.get(key, {})
        l_ver = str(l_item.get("version") or "").strip()

        if not r_ver:
            status = "[OK] (non vincolato)"
        elif not l_ver:
            status = "[NON RILEVATO]"
            if key in ("python", "git"):
                outdated.append({"key": key, "label": label, "winget_id": ref_item.get("winget_id", "")})
        else:
            cmp_val = compare_versions(l_ver, r_ver)
            if cmp_val < 0:
                status = "[DA AGGIORNARE]"
                outdated.append({"key": key, "label": label, "winget_id": ref_item.get("winget_id", "")})
            elif cmp_val > 0:
                status = "[PIU' RECENTE]"
            else:
                status = "[OK]"

        print(f"{label:<16} | {r_ver or 'N/D':<18} | {l_ver or 'N/D':<18} | {status}")

    print("-" * 78)

    gov_ok, gov_msg = check_global_governance()
    print(gov_msg)
    if not gov_ok:
        print(
            "   -> Esegui solo dopo verifica/AUTORIZZO: copia "
            "docs\\governance\\GLOBAL_GEMINI.md in %USERPROFILE%\\.gemini\\GEMINI.md"
        )

    if not outdated:
        print("[OK] Tutti i programmi principali di questo PC sono allineati o piu' recenti.")
        return 0

    print("\n[ATTENZIONE] Su questo PC risultano indietro questi programmi:")
    for item in outdated:
        print(f"   - {item['label']} (winget ID: {item['winget_id']})")

    if not interactive:
        return 10

    try:
        answer = input("\nVuoi aggiornare adesso i programmi segnalati tramite winget? (S/N): ").strip().lower()
    except EOFError:
        answer = "n"

    if answer not in ("s", "si", "y", "yes"):
        print("[INFO] Aggiornamento rimandato. Puoi comunque proseguire il lavoro.")
        return 10

    python_upgraded = False
    for item in outdated:
        ok = _run_winget_upgrade(item)
        if ok and item["key"] == "python":
            python_upgraded = True

    if python_upgraded:
        print(
            "\n[IMPORTANTE] Python e' stato aggiornato! Chiudi questa finestra, riaprila e lancia\n"
            "             dev\\prepara_postazione.bat per ricreare .venv con il nuovo Python."
        )
        return 20

    print("\n[OK] Aggiornamento programmi completato. Se Git e' cambiato, riapri la finestra al termine.")
    return 0


SECRET_PATTERNS: List[Tuple[str, re.Pattern[str]]] = [
    ("Chiave API Google (AIza...)", re.compile(r"AIza[0-9A-Za-z\-_]{35}")),
    ("Token GitHub (ghp_/github_pat_)", re.compile(r"\b(?:ghp_[0-9A-Za-z]{30,}|github_pat_[0-9A-Za-z_]{30,})\b")),
    ("Chiave privata PEM", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----")),
]
FORBIDDEN_EXTENSIONS = {".db", ".sqlite", ".sqlite3", ".pfx", ".p12", ".key", ".pem", ".pdf", ".p7m", ".bundle"}
SCAN_SKIP_DIRS = {".git", ".venv", "__pycache__", ".ruff_cache", "dist", "backups"}
TEXT_SCAN_EXTS = {".py", ".js", ".html", ".css", ".md", ".txt", ".json", ".toml", ".bat", ".ps1", ".yml", ".yaml", ".env"}


def cmd_scan_secrets() -> int:
    """Controllo rapido anti-fuga segreti/dati aziendali prima del commit su GitHub."""
    findings: List[str] = []
    for root, dirs, files in os.walk(PROJECT_ROOT):
        dirs[:] = [d for d in dirs if d not in SCAN_SKIP_DIRS]
        root_path = Path(root)
        for fname in files:
            fpath = root_path / fname
            rel = fpath.relative_to(PROJECT_ROOT).as_posix()
            low = fname.lower()
            ext = fpath.suffix.lower()

            if low == ".env" or low.startswith(".env.") or ext in FORBIDDEN_EXTENSIONS:
                findings.append(f"[FILE SENSIBILE] {rel}")
                continue

            if ext in TEXT_SCAN_EXTS and fpath.stat().st_size <= 2 * 1024 * 1024:
                try:
                    content = fpath.read_text(encoding="utf-8", errors="ignore")
                except OSError:
                    continue
                for label, pattern in SECRET_PATTERNS:
                    if pattern.search(content):
                        findings.append(f"[SEGRETO: {label}] {rel}")

    if findings:
        print("\n[ALLERTA SICUREZZA] Trovati potenziali segreti o file aziendali nella cartella codice!")
        for item in findings:
            print(f"   - {item}")
        print("   NON fare commit/push prima di averli rimossi o spostati fuori da C:\\Sviluppo!")
        return 30

    print("[OK] Controllo anti-segreti: nessun segreto o file aziendale sensibile rilevato.")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Controllo e sincronizzazione versioni ambiente Casa <-> Ufficio.")
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--snapshot", action="store_true", help="Salva fotografia versioni in dev/ambiente_versioni.json")
    group.add_argument("--verifica", action="store_true", help="Confronta questo PC con dev/ambiente_versioni.json")
    group.add_argument("--controllo-segreti", action="store_true", help="Scansiona la cartella codice contro fuga segreti")
    parser.add_argument("--aggiorna-lock", action="store_true", help="Con --snapshot rigenera requirements.lock.txt")
    parser.add_argument("--interattivo", action="store_true", help="Con --verifica propone upgrade S/N via winget")
    args = parser.parse_args()

    if args.snapshot:
        return cmd_snapshot(update_lock=args.aggiorna_lock)
    if args.controllo_segreti:
        return cmd_scan_secrets()
    return cmd_verify(interactive=args.interattivo)


if __name__ == "__main__":
    raise SystemExit(main())
