"""Controllo rapido di sintassi su tutti i file JavaScript del frontend tramite Node.js.

Verifica ogni file `.js` in `frontend/js/` in meno di 1 secondo, supportando sia moduli ES
(`import`/`export`) sia script classici, senza dipendenze npm o Node nel software distribuito.

Uso:
  python dev/check_frontend_js.py
"""

from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
FRONTEND_JS_DIR = PROJECT_ROOT / "frontend" / "js"


def find_node_exe() -> str:
    found = shutil.which("node")
    if found:
        return found
    for cand in (
        Path(r"C:\Program Files\nodejs\node.exe"),
        Path(r"C:\Program Files (x86)\nodejs\node.exe"),
    ):
        if cand.exists():
            return str(cand)
    return ""


def check_js_file(node_exe: str, path: Path) -> tuple[bool, str]:
    """Verifica la sintassi di un singolo file JS (supporto nativo ES Module)."""
    proc = subprocess.run(
        [node_exe, "--check", str(path)],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=10,
    )
    if proc.returncode == 0:
        return True, ""
    err_txt = (proc.stderr or proc.stdout or "").strip()
    if "outside a module" in err_txt.lower() or "module_typeless_package_json" in err_txt.lower():
        content = path.read_text(encoding="utf-8", errors="replace")
        proc2 = subprocess.run(
            [node_exe, "--input-type=module", "--check"],
            input=content,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=10,
        )
        if proc2.returncode == 0:
            return True, ""
        return False, (proc2.stderr or proc2.stdout or "").strip()
    return False, err_txt


def main() -> int:
    node_exe = find_node_exe()
    if not node_exe:
        print("[AVVISO] Node.js non trovato: controllo sintassi Frontend JS saltato.")
        return 0

    js_files = sorted(FRONTEND_JS_DIR.rglob("*.js")) if FRONTEND_JS_DIR.exists() else []
    if not js_files:
        print("[INFO] Nessun file .js trovato in frontend/js.")
        return 0

    errors: list[tuple[str, str]] = []
    for js_file in js_files:
        ok, msg = check_js_file(node_exe, js_file)
        if not ok:
            rel = js_file.relative_to(PROJECT_ROOT).as_posix()
            errors.append((rel, msg))

    if errors:
        print(f"[ERRORE] Rilevati {len(errors)} errori di sintassi nel Frontend JS:")
        for rel, msg in errors:
            print(f"  - {rel}:\n{msg}")
        return 1

    print(f"[OK] Frontend JS: {len(js_files)}/{len(js_files)} file superati (sintassi valida, 0 errori).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
