"""Controllo automatico pre-commit (test, ruff, segreti, ricevute) e installazione hook Git.

Uso:
  python dev/controllo_commit.py
      Esegue tutti i controlli obbligatori prima del commit (fail-closed).

  python dev/controllo_commit.py --installa [--write]
      In simulazione (--dry-run) di default; con --write imposta core.hooksPath=.githooks.
"""

from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
CONTROLLI: tuple[str, ...] = ("test", "ruff", "segreti", "ricevute")


def _python_eseguibile(root: Path = PROJECT_ROOT) -> str:
    """Seleziona il Python della .venv di progetto se presente, altrimenti sys.executable."""
    for rel in (".venv/Scripts/python.exe", ".venv/bin/python"):
        cand = root / rel
        if cand.is_file():
            return str(cand)
    return sys.executable


def comando_per(nome: str) -> list[str]:
    """Restituisce il comando reale da eseguire per ciascun controllo pre-commit."""
    py = _python_eseguibile(PROJECT_ROOT)
    if nome == "test":
        return [py, "-m", "pytest", "-q"]
    if nome == "ruff":
        return [py, "-m", "ruff", "check", "."]
    if nome == "segreti":
        check_amb = PROJECT_ROOT / "dev" / "check_ambiente.py"
        if check_amb.is_file():
            return [py, str(check_amb), "--controllo-segreti"]
        check_seg = PROJECT_ROOT / "dev" / "controllo_segreti.py"
        if check_seg.is_file():
            return [py, str(check_seg)]
        raise FileNotFoundError(
            "Nessuno script anti-segreti trovato (dev/check_ambiente.py o dev/controllo_segreti.py)."
        )
    if nome == "ricevute":
        ver_ric = PROJECT_ROOT / "dev" / "verifica_ricevuta.py"
        if not ver_ric.is_file():
            raise FileNotFoundError(f"Script verifica ricevute mancante: {ver_ric}")
        return [py, str(ver_ric), "--staged"]
    raise ValueError(f"Controllo pre-commit sconosciuto: {nome!r}")


def _esegui_comando(nome: str) -> int:
    cmd = comando_per(nome)
    proc = subprocess.run(cmd, cwd=str(PROJECT_ROOT), check=False)
    return int(proc.returncode)


def esegui_controlli(esecutore: Callable[[str], int] | None = None) -> tuple[int, list[str]]:
    """Esegue i controlli obbligatori; qualsiasi errore o codice != 0 rifiuta il commit."""
    runner = esecutore if esecutore is not None else _esegui_comando
    messaggi: list[str] = []
    rossi: list[str] = []
    for nome in CONTROLLI:
        try:
            codice = int(runner(nome))
        except Exception as exc:  # noqa: BLE001 - fail-closed su errore imprevisto
            rossi.append(nome)
            messaggi.append(f"[RIFIUTATO] Controllo '{nome}' interrotto per errore imprevisto: {exc}")
            continue
        if codice != 0:
            rossi.append(nome)
            messaggi.append(f"[RIFIUTATO] Controllo '{nome}' rosso (codice uscita {codice}).")
        else:
            messaggi.append(f"[OK] Controllo '{nome}' verde.")
    if rossi:
        elenco = ", ".join(rossi)
        messaggi.append(f"COMMIT RIFIUTATO: correggere i controlli rossi ({elenco}) e riprovare.")
        return 1, messaggi
    messaggi.append("[OK] Tutti i controlli pre-commit sono verdi: commit consentito.")
    return 0, messaggi


def installa(root: Path = PROJECT_ROOT, write: bool = False) -> int:
    """Imposta core.hooksPath=.githooks nel repository (simulazione se write=False)."""
    hook = root / ".githooks" / "pre-commit"
    if not hook.is_file():
        print(f"[ERRORE] Hook mancante: {hook}", file=sys.stderr)
        return 1
    raw = hook.read_bytes()
    if b"\r\n" in raw or not raw.startswith(b"#!/bin/sh"):
        print(f"[ERRORE] Hook non valido (richiesti '#!/bin/sh' e fine riga LF): {hook}", file=sys.stderr)
        return 1
    git_exe = shutil.which("git")
    if not git_exe:
        print("[ERRORE] git non trovato nel PATH.", file=sys.stderr)
        return 1
    if not write:
        print(
            f"[SIMULAZIONE] Imposterei core.hooksPath=.githooks in {root} "
            "(nessuna modifica applicata; usa --write per attivare)."
        )
        return 0
    proc = subprocess.run(
        [git_exe, "config", "--local", "core.hooksPath", ".githooks"],
        cwd=str(root),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )
    if proc.returncode != 0:
        err = (proc.stderr or proc.stdout or "").strip()
        print(f"[ERRORE] Impossibile impostare core.hooksPath: {err}", file=sys.stderr)
        return 1
    print(f"[OK] Controllo pre-commit attivato in {root} (core.hooksPath=.githooks).")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Controllo automatico pre-commit (test, ruff, segreti, ricevute).")
    parser.add_argument("--installa", action="store_true", help="Attiva core.hooksPath=.githooks nel repository.")
    parser.add_argument("--write", action="store_true", help="Con --installa applica la configurazione Git.")
    parser.add_argument("--dry-run", action="store_true", help="Con --installa simula senza scrivere (default).")
    args = parser.parse_args(argv)
    if args.write and not args.installa:
        print("[ERRORE] --write e' ammesso solo insieme a --installa.", file=sys.stderr)
        return 2
    if args.installa:
        return installa(PROJECT_ROOT, write=bool(args.write))
    codice, messaggi = esegui_controlli()
    stream = sys.stderr if codice != 0 else sys.stdout
    for msg in messaggi:
        print(msg, file=stream)
    return codice


if __name__ == "__main__":
    raise SystemExit(main())
