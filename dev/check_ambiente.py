"""Controllo e sincronizzazione delle versioni ambiente tra PC Casa e PC Ufficio.

Uso:
  python dev/check_ambiente.py --snapshot [--aggiorna-lock]
      Registra le versioni reali di questo PC in dev/ambiente_versioni.json
      (e opzionalmente rigenera requirements.lock.txt e dev/requirements-dev.lock.txt).

  python dev/check_ambiente.py --verifica [--interattivo]
      Confronta questo PC con dev/ambiente_versioni.json dell'ultima sessione chiusa.
      Verifica sempre anche la governance globale (%USERPROFILE%\\.gemini\\GEMINI.md),
      anche se il manifest manca o e' corrotto.

  python dev/check_ambiente.py --controllo-segreti
      Verifica che nella cartella codice non siano presenti segreti in chiaro
      (chiavi API Google/GitHub, chiavi private, credenziali URL) o file sensibili.

Codici di uscita (--verifica / --controllo-segreti):
  0  -> Tutto pulito / allineato
  1  -> Manifest dev/ambiente_versioni.json corrotto o illeggibile
  10 -> Almeno un software Windows da aggiornare (utente ha scelto N o non interattivo)
  15 -> Governance globale (%USERPROFILE%\\.gemini\\GEMINI.md) mancante, diversa,
        piu' recente del branch (anti-downgrade) o illeggibile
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
import tempfile
import time
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

try:
    import winreg  # type: ignore[import-not-found]
except ImportError:  # pragma: no cover - non-Windows fallback
    winreg = None

try:
    from packaging.requirements import InvalidRequirement, Requirement
except ImportError:  # pragma: no cover - fallback se packaging non installato
    InvalidRequirement = None  # type: ignore[assignment]
    Requirement = None  # type: ignore[assignment]

PROJECT_ROOT = Path(__file__).resolve().parent.parent
MANIFEST_PATH = PROJECT_ROOT / "dev" / "ambiente_versioni.json"
LOCK_PATH = PROJECT_ROOT / "requirements.lock.txt"
DEV_LOCK_PATH = PROJECT_ROOT / "dev" / "requirements-dev.lock.txt"
GLOBAL_GOVERNANCE_REF = PROJECT_ROOT / "docs" / "governance" / "GLOBAL_GEMINI.md"
GLOBAL_GOVERNANCE_LOCAL = Path.home() / ".gemini" / "GEMINI.md"
REQUIREMENTS_PATH = PROJECT_ROOT / "requirements.txt"
DEV_REQUIREMENTS_PATH = PROJECT_ROOT / "dev" / "requirements-dev.txt"
_FALLBACK_RUNTIME_ROOT_PACKAGES = ["fastapi", "uvicorn", "python-multipart", "google-genai", "pypdf", "pillow", "openpyxl", "pydantic", "cryptography"]
_FALLBACK_DEV_ROOT_PACKAGES = ["pytest", "ruff", "pip-licenses", "pip-audit"]
_PEP503_NORMALIZE_RE = re.compile(r"[-_.]+")
_GOV_VERSION_RE = re.compile(
    r"Governance-Version:\*{0,2}\s*`?([0-9]{4}-[0-9]{2}-[0-9]{2}(?:\.[0-9]+)*)`?(?![0-9A-Za-z._-])"
)
_PYTHON_WINGET_RE = re.compile(r"^Python\.Python\.\d+\.\d+$")


def normalize_pkg_name(name: str) -> str:
    """Normalizza nomi pacchetto Python secondo PEP 503."""
    return _PEP503_NORMALIZE_RE.sub("-", (name or "").strip().lower()).strip("-")


def _strip_inline_comment(raw_line: str) -> str:
    """Rimuove commenti inline (# preceduto da spazio) preservando fragment #egg=... negli URL."""
    stripped = raw_line.strip()
    if not stripped or stripped.startswith("#"):
        return ""
    return re.sub(r"\s+#.*$", "", stripped).strip()


def _parse_requirement_name(line: str) -> str:
    """Estrae il nome del pacchetto radice da una riga di requirements.txt (incluso PEP 508)."""
    if Requirement is not None:
        try:
            req = Requirement(line)
            return normalize_pkg_name(req.name)
        except InvalidRequirement:
            pass
    head = re.split(r"[\s;@(<>=!~\[]", line, maxsplit=1)[0].strip()
    return normalize_pkg_name(head)


def _load_root_packages_from(req_path: Path, fallback: List[str]) -> List[str]:
    """Legge i pacchetti radice direttamente da un file requirements (fallback sicuro se assente/illeggibile)."""
    try:
        if not req_path.exists():
            return list(fallback)
        raw_text = req_path.read_text(encoding="utf-8-sig")
    except OSError as exc:
        print(f"[AVVISO] Impossibile leggere {req_path.name} ({exc}): uso fallback interno.", file=sys.stderr)
        return list(fallback)

    pkgs: List[str] = []
    for raw_line in raw_text.splitlines():
        line = _strip_inline_comment(raw_line)
        if not line:
            continue
        if line.startswith("-"):
            if line.startswith(("-r ", "--requirement", "-c ", "--constraint")):
                print(f"[AVVISO] Direttiva requirements non espansa in {req_path.name}: {line}", file=sys.stderr)
            continue
        pkg = _parse_requirement_name(line)
        if pkg and pkg not in pkgs:
            pkgs.append(pkg)
    return pkgs or list(fallback)


def load_runtime_root_packages() -> List[str]:
    """Legge i pacchetti radice direttamente da requirements.txt (fallback sicuro se assente/illeggibile)."""
    return _load_root_packages_from(REQUIREMENTS_PATH, _FALLBACK_RUNTIME_ROOT_PACKAGES)


def load_dev_root_packages() -> List[str]:
    """Legge i pacchetti dev radice direttamente da dev/requirements-dev.txt."""
    return _load_root_packages_from(DEV_REQUIREMENTS_PATH, _FALLBACK_DEV_ROOT_PACKAGES)


RUNTIME_ROOT_PACKAGES = load_runtime_root_packages()
DEV_ROOT_PACKAGES = load_dev_root_packages()

# Software di sistema monitorati su entrambi i PC (facilmente ampliabile)
TRACKED_SYSTEM_SOFTWARE: List[Dict[str, Any]] = [
    {"key": "python", "label": "Python", "winget_id": "Python.Python.3.14", "registry_match": []},
    {"key": "git", "label": "Git", "winget_id": "Git.Git", "registry_match": ["git"]},
    {"key": "nodejs", "label": "Node.js LTS", "winget_id": "OpenJS.NodeJS.LTS", "registry_match": ["node.js"]},
    {"key": "inno_setup", "label": "Inno Setup 6", "winget_id": "JRSoftware.InnoSetup", "registry_match": ["inno setup"]},
    {"key": "vscode", "label": "VS Code", "winget_id": "Microsoft.VisualStudioCode", "registry_match": ["microsoft visual studio code"]},
    {"key": "dropbox", "label": "Dropbox", "winget_id": "Dropbox.Dropbox", "registry_match": ["dropbox"]},
    {"key": "roboform", "label": "RoboForm", "winget_id": "SiberSystems.RoboForm", "registry_match": ["roboform"]},
    {"key": "chrome", "label": "Google Chrome", "winget_id": "Google.Chrome", "registry_match": ["google chrome"]},
]
_ALLOWED_WINGET_IDS = {str(item["winget_id"]) for item in TRACKED_SYSTEM_SOFTWARE}


def _atomic_write_text(path: Path, text: str, encoding: str = "utf-8") -> None:
    """Scrive un file in modo atomico (file temporaneo nella stessa cartella + os.replace)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=str(path.parent))
    tmp_path = Path(tmp_name)
    fd_owned = True
    try:
        fh = os.fdopen(fd, "w", encoding=encoding, newline="\n")
        fd_owned = False
        with fh:
            fh.write(text)
            fh.flush()
            os.fsync(fh.fileno())
        last_exc: Optional[OSError] = None
        for attempt in range(5):
            try:
                os.replace(tmp_path, path)
                last_exc = None
                break
            except PermissionError as exc:
                last_exc = exc
                if attempt < 4:
                    time.sleep(0.05 * (2**attempt))
        if last_exc is not None:
            raise last_exc
    except Exception:
        if fd_owned:
            try:
                os.close(fd)
            except OSError:
                pass
        try:
            tmp_path.unlink(missing_ok=True)
        except OSError:
            pass
        raise


def parse_version_tuple(raw: str) -> Tuple[int, ...]:
    """Estrae una tupla numerica confrontabile da una stringa versione (es. '2.56.1.windows.2' -> (2, 56, 1))."""
    if not raw:
        return ()
    m = re.search(r"(\d+(?:\.\d+)*)", str(raw))
    if not m:
        return ()
    return tuple(int(part) for part in m.group(1).split("."))


def compare_versions(local_ver: str, ref_ver: str) -> Optional[int]:
    """Confronta local_ver contro ref_ver: -1 indietro, 0 uguali, +1 piu' recente, None se non parsabile."""
    lv = parse_version_tuple(local_ver)
    rv = parse_version_tuple(ref_ver)
    if not lv or not rv:
        return None
    max_len = max(len(lv), len(rv))
    lv_pad = lv + (0,) * (max_len - len(lv))
    rv_pad = rv + (0,) * (max_len - len(rv))
    if lv_pad < rv_pad:
        return -1
    if lv_pad > rv_pad:
        return 1
    return 0


def find_git_exe() -> Optional[str]:
    """Individua git nel PATH o nei percorsi standard Windows."""
    found = shutil.which("git")
    if found:
        return found
    candidates = [
        Path(r"C:\Program Files\Git\cmd\git.exe"),
        Path(r"C:\Program Files (x86)\Git\cmd\git.exe"),
    ]
    local_app = os.environ.get("LOCALAPPDATA", "").strip()
    if local_app:
        candidates.append(Path(local_app) / "Programs" / "Git" / "cmd" / "git.exe")
    for cand in candidates:
        if cand.exists():
            return str(cand)
    return None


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
        local_app = os.environ.get("LOCALAPPDATA", "").strip()
        if local_app:
            cand = Path(local_app) / "Programs" / "Microsoft VS Code" / "bin" / "code.cmd"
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


def detect_inno_setup_version() -> str:
    """Rileva la versione di Inno Setup 6 da cartelle locali se assente nel Registro Windows."""
    dirs: List[Path] = []
    which_iscc = shutil.which("ISCC")
    if which_iscc:
        dirs.append(Path(which_iscc).resolve().parent)
    for env_key, sub in (("PROGRAMFILES(X86)", "Inno Setup 6"), ("PROGRAMFILES", "Inno Setup 6"), ("LOCALAPPDATA", r"Programs\Inno Setup 6")):
        base = os.environ.get(env_key, "").strip()
        if base:
            dirs.append(Path(base) / sub)
    for folder in dirs:
        whatsnew = folder / "whatsnew.htm"
        if not ((folder / "ISCC.exe").is_file() and whatsnew.is_file()):
            continue
        try:
            head = whatsnew.read_text(encoding="utf-8", errors="replace")[:65536]
        except OSError:
            continue
        m = re.search(r'<span\s+class=["\']ver["\']>\s*(\d+\.\d+(?:\.\d+)*)', head, re.IGNORECASE)
        if m:
            return m.group(1)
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
    best_rank: Optional[int] = None
    best_ver = ""
    for disp_name, disp_ver in reg_entries:
        low = disp_name.lower().strip()
        is_helper = "update helper" in low or "updater" in low
        for kw in keywords:
            kw_low = kw.lower().strip()
            if not kw_low:
                continue
            rank: Optional[int] = None
            if low == kw_low:
                rank = 0
            elif low.startswith(kw_low + " ") and not is_helper:
                rank = 1
            elif re.search(rf"(?:^|[\s\-_(]){re.escape(kw_low)}(?:$|[\s\-_)])", low):
                rank = 3 if is_helper else 2
            if rank is not None and (best_rank is None or rank < best_rank):
                m = re.search(r"(\d+(?:\.\d+)+)", disp_ver)
                best_rank = rank
                best_ver = m.group(1) if m else disp_ver
                if best_rank == 0:
                    return best_ver
    return best_ver


def compute_file_sha256(path: Path) -> str:
    try:
        if not path.exists():
            return ""
        h = hashlib.sha256()
        h.update(path.read_bytes())
        return h.hexdigest()
    except OSError:
        return ""


def compute_file_sha256_lf(path: Path) -> str:
    """Calcola SHA-256 normalizzando BOM e fine riga (evita falsi drift CRLF/LF sui lockfile)."""
    try:
        if not path.exists():
            return ""
        raw = normalize_governance_bytes(path.read_bytes())
        return hashlib.sha256(raw).hexdigest()
    except OSError:
        return ""


def normalize_governance_bytes(raw: bytes) -> bytes:
    """Normalizza BOM UTF-8 e fine riga (CRLF/CR -> LF) per hash coerenti tra PC."""
    if raw.startswith(b"\xef\xbb\xbf"):
        raw = raw[3:]
    return raw.replace(b"\r\n", b"\n").replace(b"\r", b"\n")


def _extract_governance_version(text: str) -> str:
    """Estrae Governance-Version solo dall'intestazione (fuori da code block ``` o ~~~)."""
    fence_char = ""
    fence_len = 0
    scanned = 0
    for line in text.splitlines():
        stripped = line.strip()
        if fence_char:
            if re.match(rf"^{re.escape(fence_char)}{{{fence_len},}}\s*$", stripped):
                fence_char = ""
                fence_len = 0
            continue
        m_fence = re.match(r"^(`{3,}|~{3,})", stripped)
        if m_fence:
            fence_char = m_fence.group(1)[0]
            fence_len = len(m_fence.group(1))
            continue
        if stripped == "---" and scanned >= 5:
            break
        if stripped:
            scanned += 1
            m = _GOV_VERSION_RE.search(stripped)
            if m:
                return m.group(1)
        if scanned >= 25:
            break
    return ""


def _compare_governance_versions(local_ver: str, ref_ver: str) -> int:
    """Confronta Governance-Version (con padding zeri): -1 locale piu' vecchia, 0 uguali, +1 piu' recente."""
    if not local_ver or not ref_ver:
        return 0
    lv = tuple(int(p) for p in re.split(r"[-.]", local_ver) if p.isdigit())
    rv = tuple(int(p) for p in re.split(r"[-.]", ref_ver) if p.isdigit())
    max_len = max(len(lv), len(rv))
    lv_pad = lv + (0,) * (max_len - len(lv))
    rv_pad = rv + (0,) * (max_len - len(rv))
    if lv_pad < rv_pad:
        return -1
    if lv_pad > rv_pad:
        return 1
    return 0


def _check_global_governance_detail() -> Tuple[bool, str, bool]:
    """Ritorna (ok, messaggio, show_copy_hint) in modalita' fail-closed."""
    try:
        ref_exists = GLOBAL_GOVERNANCE_REF.exists()
    except OSError as exc:
        return False, f"[BLOCCO] Impossibile accedere a {GLOBAL_GOVERNANCE_REF} ({exc}).", False
    if not ref_exists:
        return (
            False,
            "[BLOCCO] File di riferimento docs/governance/GLOBAL_GEMINI.md mancante nel repository.",
            False,
        )

    try:
        local_exists = GLOBAL_GOVERNANCE_LOCAL.exists()
    except OSError as exc:
        return (
            False,
            f"[BLOCCO] Impossibile accedere a {GLOBAL_GOVERNANCE_LOCAL} per verifica governance ({exc}).",
            True,
        )
    if not local_exists:
        return (
            False,
            f"[DA RIALLINEARE] Governance globale mancante in {GLOBAL_GOVERNANCE_LOCAL} "
            f"(copiare da {GLOBAL_GOVERNANCE_REF.relative_to(PROJECT_ROOT)}).",
            True,
        )

    try:
        ref_norm = normalize_governance_bytes(GLOBAL_GOVERNANCE_REF.read_bytes())
        local_norm = normalize_governance_bytes(GLOBAL_GOVERNANCE_LOCAL.read_bytes())
    except OSError as exc:
        return (
            False,
            f"[BLOCCO] Impossibile leggere {GLOBAL_GOVERNANCE_LOCAL} per verifica governance ({exc}).",
            True,
        )

    try:
        ref_text = ref_norm.decode("utf-8")
        local_text = local_norm.decode("utf-8")
    except UnicodeDecodeError as exc:
        return (
            False,
            f"[BLOCCO] Encoding UTF-8 non valido nella governance globale ({exc}).",
            False,
        )

    ref_hash = hashlib.sha256(ref_norm).hexdigest()
    local_hash = hashlib.sha256(local_norm).hexdigest()
    ref_ver = _extract_governance_version(ref_text)
    local_ver = _extract_governance_version(local_text)

    if ref_hash == local_hash:
        if not ref_ver:
            return (
                False,
                "[BLOCCO] Governance-Version mancante o malformata nell'intestazione di GLOBAL_GEMINI.md.",
                False,
            )
        return True, f"[OK] Governance globale allineata (SHA-256 LF: {ref_hash[:12]}..., v{ref_ver}).", False

    if not ref_ver or not local_ver:
        return (
            False,
            f"[BLOCCO] Governance globale diversa e versione mancante/malformata "
            f"(Git={ref_ver or 'N/D'} vs Locale={local_ver or 'N/D'}). Verifica manualmente prima di copiare.",
            False,
        )

    cmp_ver = _compare_governance_versions(local_ver, ref_ver)
    if cmp_ver > 0:
        return (
            False,
            f"[ATTENZIONE ANTI-DOWNGRADE] La copia locale ({local_ver}) e' PIU' RECENTE di Git ({ref_ver})! "
            f"NON sovrascrivere {GLOBAL_GOVERNANCE_LOCAL} con questo branch vecchio.",
            False,
        )

    return (
        False,
        f"[DA RIALLINEARE] Governance globale diversa (Git={ref_ver} vs Locale={local_ver})! "
        f"Git={ref_hash[:12]}... vs Locale={local_hash[:12]}... ({GLOBAL_GOVERNANCE_LOCAL}).",
        True,
    )


def check_global_governance() -> Tuple[bool, str]:
    """Confronta SHA-256 normalizzato LF e Governance-Version tra Git e ~/.gemini/GEMINI.md."""
    ok, msg, _ = _check_global_governance_detail()
    return ok, msg


def detect_dev_tool_version(package_name: str) -> str:
    try:
        return importlib_metadata.version(package_name)
    except importlib_metadata.PackageNotFoundError:
        return ""


def _parse_dist_requirement(req_str: str) -> Optional[str]:
    """Ritorna il nome normalizzato della dipendenza se soddisfa i marker correnti (zero extra)."""
    if Requirement is not None:
        try:
            req = Requirement(req_str)
            if req.marker is not None and not req.marker.evaluate():
                return None
            return normalize_pkg_name(req.name)
        except InvalidRequirement:
            pass
    if re.search(r"\bextra\s*==|==\s*extra\b", req_str, flags=re.IGNORECASE):
        return None
    dep = re.split(r"[\s;@(<>=!~\[]", req_str, maxsplit=1)[0].strip()
    return normalize_pkg_name(dep) or None


def _collect_pinned_tree(root_packages: List[str]) -> List[str]:
    root_set = {normalize_pkg_name(p) for p in root_packages if p}
    seen = set()
    stack = sorted(root_set)
    while stack:
        pkg = stack.pop()
        if not pkg or pkg in seen:
            continue
        seen.add(pkg)
        try:
            dist = importlib_metadata.distribution(pkg)
        except importlib_metadata.PackageNotFoundError as exc:
            if pkg in root_set:
                raise RuntimeError(f"Pacchetto radice mancante in .venv: {pkg}") from exc
            print(f"[AVVISO] Dipendenza transitiva non trovata in .venv: {pkg}", file=sys.stderr)
            continue
        for req in dist.requires or []:
            dep = _parse_dist_requirement(req)
            if dep and dep not in seen:
                stack.append(dep)

    pinned: List[str] = []
    for dist in sorted(importlib_metadata.distributions(), key=lambda d: str(d.metadata["Name"]).lower()):
        name = str(dist.metadata["Name"])
        if normalize_pkg_name(name) in seen:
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
    _atomic_write_text(LOCK_PATH, "\n".join(header + pinned) + "\n")
    return len(pinned)


def regenerate_dev_lockfile() -> int:
    """Rigenera dev/requirements-dev.lock.txt con versioni esatte degli strumenti dev (ripetibilita 100%)."""
    pinned = _collect_pinned_tree(DEV_ROOT_PACKAGES)
    header = [
        f"# Versioni esatte degli strumenti di sviluppo/audit (generato su Python {platform.python_version()}).",
        "# Mai incluso nell'installer distribuito ai clienti; usato per ripetibilita 100% della postazione.",
    ]
    _atomic_write_text(DEV_LOCK_PATH, "\n".join(header + pinned) + "\n")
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
        elif key == "inno_setup":
            ver = _match_registry_version(reg_entries, item["registry_match"]) or detect_inno_setup_version()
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
        "requirements_lock_sha256": compute_file_sha256_lf(LOCK_PATH),
        "dev_lock_sha256": compute_file_sha256_lf(DEV_LOCK_PATH),
        "software": software,
        "dev_tools": {pkg: detect_dev_tool_version(pkg) for pkg in DEV_ROOT_PACKAGES},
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
    _atomic_write_text(MANIFEST_PATH, json.dumps(env_data, ensure_ascii=False, indent=2) + "\n")
    print(
        f"[OK] Fotografia ambiente salvata in dev/ambiente_versioni.json "
        f"(PC: {env_data['updated_by']} | Python {env_data['python_version']} | Git {env_data['software']['git']['version'] or 'N/D'})."
    )
    return 0


def _is_allowed_winget_id(wid: str) -> bool:
    return wid in _ALLOWED_WINGET_IDS or bool(_PYTHON_WINGET_RE.match(wid))


def _run_winget_upgrade(item: Dict[str, str]) -> bool:
    winget = shutil.which("winget")
    if not winget:
        print("[ERRORE] winget non trovato su questo PC: aggiorna manualmente il programma.")
        return False
    wid = str(item.get("winget_id") or "").strip()
    if not _is_allowed_winget_id(wid):
        print(f"[BLOCCO] winget ID non in allowlist rifiutato: {wid!r}")
        return False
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
    try:
        res = subprocess.run(cmd, timeout=300, check=False)
    except (subprocess.TimeoutExpired, OSError) as exc:
        print(f"[AVVISO] Errore/timeout winget per {item['label']}: {exc}")
        return False
    if res.returncode == 0:
        print(f"[OK] {item['label']} aggiornato correttamente.")
        return True
    print(f"[AVVISO] winget ha restituito codice {res.returncode} per {item['label']}.")
    return False


def verifica_controllo_commit(root: Path = PROJECT_ROOT) -> Tuple[bool, str]:
    """Verifica che .githooks/pre-commit esista (LF, #!/bin/sh) e core.hooksPath sia .githooks."""
    hook = root / ".githooks" / "pre-commit"
    if not hook.is_file():
        return False, "[DA RIALLINEARE] File .githooks/pre-commit mancante nel repository."
    try:
        raw = hook.read_bytes()
    except OSError as exc:
        return False, f"[DA RIALLINEARE] Impossibile leggere .githooks/pre-commit ({exc})."
    if b"\r\n" in raw or not raw.startswith(b"#!/bin/sh"):
        return False, "[DA RIALLINEARE] .githooks/pre-commit non valido (richiesti '#!/bin/sh' e fine riga LF)."
    git_exe = find_git_exe()
    if not git_exe:
        return False, "[DA RIALLINEARE] Git non trovato: impossibile verificare core.hooksPath."
    try:
        proc = subprocess.run(
            [git_exe, "config", "--get", "core.hooksPath"],
            cwd=str(root), capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=5, check=False,
        )
    except (subprocess.TimeoutExpired, OSError) as exc:
        return False, f"[DA RIALLINEARE] Errore verifica core.hooksPath ({exc})."
    val = proc.stdout.strip().replace("\\", "/").rstrip("/")
    if proc.returncode != 0 or val != ".githooks":
        return (
            False,
            f"[DA RIALLINEARE] Controllo pre-commit non attivo (core.hooksPath={val or 'vuoto'}). "
            "Lancia: python dev/controllo_commit.py --installa --write",
        )
    return True, "[OK] Controllo automatico pre-commit attivo (.githooks/pre-commit)."


def _print_governance_result() -> bool:
    gov_ok, gov_msg, show_copy_hint = _check_global_governance_detail()
    print(gov_msg)
    if not gov_ok and show_copy_hint:
        print(
            "   -> Procedura sicura (dopo backup .bak e AUTORIZZO): copia "
            "docs\\governance\\GLOBAL_GEMINI.md in %USERPROFILE%\\.gemini\\GEMINI.md"
        )
    return gov_ok


def _print_commit_guard_result() -> bool:
    ok, msg = verifica_controllo_commit(PROJECT_ROOT)
    print(msg)
    return ok


def cmd_verify(interactive: bool) -> int:
    manifest_corrupt = False
    ref: Optional[Dict[str, Any]] = None
    try:
        manifest_exists = MANIFEST_PATH.exists()
    except OSError as exc:
        print(f"[ERRORE] Impossibile accedere a dev/ambiente_versioni.json: {exc}")
        manifest_exists = False
        manifest_corrupt = True

    if not manifest_exists and not manifest_corrupt:
        print("[INFO] File dev/ambiente_versioni.json non ancora presente: salto confronto software.")
        gov_ok = _print_governance_result()
        commit_ok = _print_commit_guard_result()
        if not gov_ok:
            print("[ATTENZIONE] Governance globale non allineata o non verificabile (exit code 15).")
            return 15
        return 0 if commit_ok else 25

    if not manifest_corrupt:
        try:
            loaded = json.loads(MANIFEST_PATH.read_text(encoding="utf-8-sig"))
            if not isinstance(loaded, dict):
                raise ValueError("atteso oggetto JSON radice")
            ref = loaded
        except (OSError, ValueError, json.JSONDecodeError) as exc:
            print(f"[ERRORE] Impossibile leggere dev/ambiente_versioni.json: {exc}")
            manifest_corrupt = True

    if manifest_corrupt or ref is None:
        gov_ok = _print_governance_result()
        _print_commit_guard_result()
        if not gov_ok:
            print("[ATTENZIONE] Governance globale non allineata o non verificabile (exit code 15).")
            return 15
        return 1

    local = collect_local_environment()
    ref_host = ref.get("updated_by", "altro PC")
    ref_at = ref.get("updated_at", "")
    print(f"\n[CONTROLLO AMBIENTE] Confronto con ultima sessione chiusa su {ref_host} ({ref_at})")
    print("-" * 78)
    print(f"{'Componente':<16} | {'Ultima sessione':<18} | {'Questo PC':<18} | Stato")
    print("-" * 78)

    outdated: List[Dict[str, str]] = []
    ref_sw: Dict[str, Dict[str, str]] = ref.get("software", {}) if isinstance(ref.get("software"), dict) else {}
    local_sw: Dict[str, Dict[str, str]] = local.get("software", {})

    for key, ref_item in ref_sw.items():
        if not isinstance(ref_item, dict):
            continue
        label = str(ref_item.get("label", key))
        r_ver = str(ref_item.get("version") or "").strip()
        l_item = local_sw.get(key, {})
        l_ver = str(l_item.get("version") or "").strip()

        if not r_ver:
            status = "[OK] (non vincolato)"
        elif not l_ver:
            status = "[NON RILEVATO]"
            outdated.append({"key": key, "label": label, "winget_id": str(ref_item.get("winget_id", ""))})
        else:
            cmp_val = compare_versions(l_ver, r_ver)
            if cmp_val is None:
                status = "[DA VERIFICARE]"
            elif cmp_val < 0:
                status = "[DA AGGIORNARE]"
                outdated.append({"key": key, "label": label, "winget_id": str(ref_item.get("winget_id", ""))})
            elif cmp_val > 0:
                status = "[PIU' RECENTE]"
            else:
                status = "[OK]"

        print(f"{label:<16} | {r_ver or 'N/D':<18} | {l_ver or 'N/D':<18} | {status}")

    print("-" * 78)

    # Controlli informativi su Python minimo, hash lockfile e tool dev
    min_py = str(ref.get("python_min_supported") or "").strip()
    if min_py:
        cmp_py = compare_versions(local["python_version"], min_py)
        if cmp_py is not None and cmp_py < 0:
            print(f"[AVVISO] Python locale ({local['python_version']}) sotto la soglia minima {min_py}.")

    ref_lock_sha = str(ref.get("requirements_lock_sha256") or "")
    if ref_lock_sha and local["requirements_lock_sha256"] and ref_lock_sha != local["requirements_lock_sha256"]:
        print("[INFO] requirements.lock.txt variato rispetto all'ultimo snapshot (allinea con pip install).")
    ref_dev_sha = str(ref.get("dev_lock_sha256") or "")
    if ref_dev_sha and local["dev_lock_sha256"] and ref_dev_sha != local["dev_lock_sha256"]:
        print("[INFO] dev/requirements-dev.lock.txt variato rispetto all'ultimo snapshot.")

    ref_dev_tools = ref.get("dev_tools") if isinstance(ref.get("dev_tools"), dict) else {}
    for tool_name in DEV_ROOT_PACKAGES:
        local_tv = local["dev_tools"].get(tool_name, "")
        ref_tv = str(ref_dev_tools.get(tool_name) or "")
        if not local_tv:
            print(f"[AVVISO] Tool dev '{tool_name}' non installato in questo .venv.")
        elif ref_tv:
            cmp_tv = compare_versions(local_tv, ref_tv)
            if cmp_tv is None:
                print(f"[INFO] Tool dev '{tool_name}': versione da verificare (locale={local_tv}, snapshot={ref_tv}).")
            elif cmp_tv < 0:
                print(f"[INFO] Tool dev '{tool_name}': locale={local_tv} < snapshot={ref_tv}.")

    gov_ok = _print_governance_result()
    commit_ok = _print_commit_guard_result()

    if not outdated:
        if not gov_ok:
            print("[ATTENZIONE] Governance globale non allineata o non verificabile (exit code 15).")
            return 15
        if not commit_ok:
            print("[ATTENZIONE] Controllo automatico pre-commit non attivo (exit code 25).")
            return 25
        print("[OK] Tutti i programmi principali di questo PC sono allineati o piu' recenti.")
        return 0

    print("\n[ATTENZIONE] Su questo PC risultano indietro questi programmi:")
    for item in outdated:
        print(f"   - {item['label']} (winget ID: {item['winget_id']})")

    if not interactive:
        if not gov_ok:
            return 15
        if not commit_ok:
            print("[ATTENZIONE] Controllo automatico pre-commit non attivo (exit code 25).")
            return 25
        return 10

    try:
        answer = input("\nVuoi aggiornare adesso i programmi segnalati tramite winget? (S/N): ").strip().lower()
    except EOFError:
        answer = "n"

    if answer not in ("s", "si", "y", "yes"):
        print("[INFO] Aggiornamento rimandato. Puoi comunque proseguire il lavoro.")
        if not gov_ok:
            return 15
        if not commit_ok:
            print("[ATTENZIONE] Controllo automatico pre-commit non attivo (exit code 25).")
            return 25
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
        if not gov_ok:
            print("[ATTENZIONE] Governance globale NON allineata: mantengo exit code 15 (blocco).")
            return 15
        return 20

    print("\n[OK] Aggiornamento programmi completato. Se Git e' cambiato, riapri la finestra al termine.")
    if not gov_ok:
        return 15
    return 0 if commit_ok else 25


SECRET_PATTERNS: List[Tuple[str, re.Pattern[str]]] = [
    ("Chiave API Google (AIza...)", re.compile(r"AIza[0-9A-Za-z\-_]{35}")),
    (
        "Token GitHub (ghp/gho/ghu/ghs/ghr/github_pat)",
        re.compile(r"\b(?:gh[pousr]_[0-9A-Za-z]{30,}|github_pat_[0-9A-Za-z_]{30,})\b"),
    ),
    ("Chiave privata PEM/PGP", re.compile(r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY(?: BLOCK)?-----")),
    (
        "Credenziali incorporate in URL",
        re.compile(
            r"\b(?:https?|ftps?|sftp|postgres(?:ql)?|mysql|redis|mongodb(?:\+srv)?|imaps?|smtps?|amqps?)://"
            r"(?!(?:user|username|utente):(?:pass|password|pwd|secret)@|<[^>]+>:<[^>]+>@|"
            r"YOUR_[A-Z0-9_]+:(?:YOUR_[A-Z0-9_]+|<[^>]+>|pass|password|pwd|secret)@)"
            r"[^/\s:@]+:[^/\s@]+@",
            re.IGNORECASE,
        ),
    ),
]
FORBIDDEN_EXTENSIONS = {
    ".db", ".db-wal", ".db-shm", ".sqlite", ".sqlite3", ".sqlite-wal", ".sqlite-shm",
    ".pfx", ".p12", ".key", ".pem", ".kdbx", ".ppk", ".enc", ".pdf", ".p7m", ".bundle",
}
SCAN_SKIP_DIRS_ANYWHERE = {".git", ".venv", "__pycache__", ".ruff_cache"}
SCAN_SKIP_DIRS_ROOT = {"dist", "backups"}
TEXT_SCAN_EXTS = {
    ".py", ".js", ".html", ".css", ".md", ".txt", ".json", ".toml", ".bat", ".cmd",
    ".ps1", ".yml", ".yaml", ".env", ".ini", ".cfg", ".conf", ".xml", ".sql", ".log", ".iss",
}
MAX_SECRET_SCAN_BYTES = 2 * 1024 * 1024


def _decode_text_for_secret_scan(raw: bytes) -> str:
    """Decodifica UTF-8 o UTF-16LE/BE (tipico output PowerShell) per la scansione anti-segreti."""
    if raw.startswith((b"\xff\xfe", b"\xfe\xff")):
        return raw.decode("utf-16", errors="replace")
    if raw.startswith(b"\xef\xbb\xbf"):
        return raw[3:].decode("utf-8", errors="replace")
    if len(raw) >= 4 and b"\x00" in raw[:200]:
        even_zeros = raw[0:200:2].count(0)
        odd_zeros = raw[1:200:2].count(0)
        if odd_zeros > even_zeros * 3:
            return raw.decode("utf-16-le", errors="replace")
        if even_zeros > odd_zeros * 3:
            return raw.decode("utf-16-be", errors="replace")
    return raw.decode("utf-8", errors="replace")


def cmd_scan_secrets() -> int:
    """Controllo rapido anti-fuga segreti/dati aziendali prima del commit su GitHub."""
    findings: List[str] = []
    skipped_large: List[str] = []
    for root, dirs, files in os.walk(PROJECT_ROOT):
        root_path = Path(root)
        dirs[:] = [
            d
            for d in dirs
            if d not in SCAN_SKIP_DIRS_ANYWHERE
            and not (root_path == PROJECT_ROOT and d in SCAN_SKIP_DIRS_ROOT)
        ]
        for fname in files:
            fpath = root_path / fname
            rel = fpath.relative_to(PROJECT_ROOT).as_posix()
            low = fname.lower()
            ext = fpath.suffix.lower()

            if low == ".env" or low.startswith(".env.") or low.endswith(".env") or ext in FORBIDDEN_EXTENSIONS:
                findings.append(f"[FILE SENSIBILE] {rel}")
                continue

            if ext not in TEXT_SCAN_EXTS:
                continue
            try:
                fsize = fpath.stat().st_size
                if fsize > MAX_SECRET_SCAN_BYTES:
                    skipped_large.append(f"{rel} ({fsize // (1024 * 1024)} MB)")
                    continue
                content = _decode_text_for_secret_scan(fpath.read_bytes())
            except OSError:
                continue
            for label, pattern in SECRET_PATTERNS:
                if pattern.search(content):
                    findings.append(f"[SEGRETO: {label}] {rel}")

    if skipped_large:
        print(f"[AVVISO] File testuali > 2 MB saltati dalla scansione segreti: {', '.join(skipped_large)}")

    if findings:
        print("\n[ALLERTA SICUREZZA] Trovati potenziali segreti o file aziendali nella cartella codice!")
        for item in findings:
            print(f"   - {item}")
        print("   NON fare commit/push prima di averli rimossi o spostati fuori dalla cartella del repository!")
        return 30

    print("[OK] Controllo anti-segreti: nessun segreto o file aziendale sensibile rilevato.")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Controllo e sincronizzazione versioni ambiente Casa <-> Ufficio.")
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--snapshot", action="store_true", help="Salva fotografia versioni in dev/ambiente_versioni.json")
    group.add_argument("--verifica", action="store_true", help="Confronta questo PC con dev/ambiente_versioni.json")
    group.add_argument("--controllo-segreti", action="store_true", help="Scansiona la cartella codice contro fuga segreti")
    parser.add_argument("--aggiorna-lock", action="store_true", help="Con --snapshot rigenera requirements.lock.txt e dev lock")
    parser.add_argument("--interattivo", action="store_true", help="Con --verifica propone upgrade S/N via winget")
    args = parser.parse_args()

    if args.snapshot:
        return cmd_snapshot(update_lock=args.aggiorna_lock)
    if args.controllo_segreti:
        return cmd_scan_secrets()
    return cmd_verify(interactive=args.interattivo)


if __name__ == "__main__":
    raise SystemExit(main())
