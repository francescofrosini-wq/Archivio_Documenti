"""Controllo rapido anti-fuga segreti e file aziendali sensibili nei repository locali.

Uso:
  python dev/controllo_segreti.py [--root CARTELLA]

Codici di uscita:
  0  -> Nessun segreto o file sensibile rilevato
  1  -> Cartella radice mancante o non valida (fail-closed)
  30 -> Rilevato potenziale segreto o file aziendale sensibile
"""

from __future__ import annotations

import argparse
import os
import re
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent

SECRET_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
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
FORBIDDEN_EXTENSIONS = frozenset({
    ".db", ".db-wal", ".db-shm", ".sqlite", ".sqlite3", ".sqlite-wal", ".sqlite-shm",
    ".pfx", ".p12", ".key", ".pem", ".kdbx", ".ppk", ".enc", ".pdf", ".p7m", ".bundle",
})
EXCLUDE_DIRS_ANYWHERE = frozenset({".git", ".venv", "__pycache__", ".ruff_cache", ".pytest_cache"})
EXCLUDE_DIRS_ROOT = frozenset({"dist", "backups"})
TEXT_SCAN_EXTS = frozenset({
    ".py", ".js", ".html", ".css", ".md", ".txt", ".json", ".toml", ".bat", ".cmd",
    ".ps1", ".yml", ".yaml", ".env", ".ini", ".cfg", ".conf", ".xml", ".sql", ".log", ".iss",
})
MAX_SECRET_SCAN_BYTES = 2 * 1024 * 1024


def decode_text_for_secret_scan(raw: bytes) -> str:
    """Decodifica UTF-8 o UTF-16LE/BE (tipico output PowerShell) per la scansione."""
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


def scan_secrets(target_root: Path = PROJECT_ROOT) -> int:
    """Scansiona target_root alla ricerca di file sensibili o segreti in chiaro."""
    if not target_root.exists() or not target_root.is_dir():
        print(f"[BLOCCO] Cartella da scansionare non trovata o non directory: {target_root}", file=sys.stderr)
        return 1

    resolved_root = target_root.resolve()
    findings: list[str] = []
    omitted_large: list[str] = []
    for root, dirs, files in os.walk(resolved_root):
        root_path = Path(root)
        dirs[:] = [
            d
            for d in dirs
            if d not in EXCLUDE_DIRS_ANYWHERE
            and not (root_path == resolved_root and d in EXCLUDE_DIRS_ROOT)
        ]
        for fname in files:
            fpath = root_path / fname
            rel = fpath.relative_to(resolved_root).as_posix()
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
                    omitted_large.append(f"{rel} ({fsize // (1024 * 1024)} MB)")
                    continue
                content = decode_text_for_secret_scan(fpath.read_bytes())
            except OSError as exc:
                findings.append(f"[FILE ILLEGGIBILE] {rel}: {exc}")
                continue
            for label, pattern in SECRET_PATTERNS:
                if pattern.search(content):
                    findings.append(f"[SEGRETO: {label}] {rel}")

    if omitted_large:
        print(f"[AVVISO] File testuali > 2 MB non scansionati: {', '.join(omitted_large)}")

    if findings:
        print("\n[ALLERTA SICUREZZA] Trovati potenziali segreti o file aziendali nella cartella codice!")
        for item in findings:
            print(f"   - {item}")
        print("   NON fare commit/push prima di averli rimossi o spostati fuori dalla cartella del repository!")
        return 30

    print("[OK] Controllo anti-segreti: nessun segreto o file aziendale sensibile rilevato.")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Controllo rapido anti-fuga segreti e file sensibili.")
    parser.add_argument("--root", type=Path, default=PROJECT_ROOT, help="Cartella radice del repository.")
    args = parser.parse_args(argv)
    return scan_secrets(args.root)


if __name__ == "__main__":
    raise SystemExit(main())
