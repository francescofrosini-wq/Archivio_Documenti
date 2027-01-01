"""Copia guidata e sicura di GLOBAL_GEMINI.md verso ~/.gemini/GEMINI.md.

Uso:
  python dev/sincronizza_regole.py [--sorgente PATH] [--dest PATH] [--dry-run | --write]

Garanzie di sicurezza:
  - --dry-run (default): verifica tutto senza scrivere file ne' creare .bak o cartelle.
  - --write: crea prima un backup .bak byte-esatto (se dest esiste e differisce),
    poi scrive in modo atomico in LF (senza BOM) e verifica lo SHA-256 LF finale.
  - Anti-downgrade: rifiuta di sovrascrivere una destinazione con Governance-Version
    piu' recente della sorgente.
  - Fail-closed su sorgente/destinazione mancante/illeggibile, UTF-8 invalido,
    Governance-Version assente o malformata, e destinazione symlink.
"""

from __future__ import annotations

import argparse
import hashlib
import os
import re
import sys
import tempfile
import time
from datetime import datetime
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_SRC = PROJECT_ROOT / "docs" / "governance" / "GLOBAL_GEMINI.md"
DEFAULT_DEST = Path.home() / ".gemini" / "GEMINI.md"

_GOV_VERSION_RE = re.compile(
    r"Governance-Version:\*{0,2}\s*`?([0-9]{4}-[0-9]{2}-[0-9]{2}(?:\.[0-9]+)*)`?(?![0-9A-Za-z._-])"
)


def normalize_lf(raw: bytes) -> bytes:
    """Rimuove eventuale BOM UTF-8 e normalizza i fine riga a LF."""
    if raw.startswith(b"\xef\xbb\xbf"):
        raw = raw[3:]
    return raw.replace(b"\r\n", b"\n").replace(b"\r", b"\n")


def sha256_hex(data: bytes) -> str:
    """Restituisce l'impronta SHA-256 esadecimale minuscola."""
    return hashlib.sha256(data).hexdigest()


def extract_governance_version(text: str) -> str:
    """Estrae Governance-Version dall'intestazione del documento (stringa vuota se assente)."""
    match = _GOV_VERSION_RE.search(text)
    return match.group(1) if match else ""


def parse_governance_version(version: str) -> tuple[int, ...]:
    """Converte una Governance-Version (YYYY-MM-DD[.N...]) in tupla numerica confrontabile."""
    return tuple(int(part) for part in re.split(r"[.-]", version.strip()))


def compare_governance_versions(ver_a: str, ver_b: str) -> int:
    """Ritorna -1 se ver_a < ver_b, 0 se uguali, +1 se ver_a > ver_b."""
    ta = parse_governance_version(ver_a)
    tb = parse_governance_version(ver_b)
    max_len = max(len(ta), len(tb))
    ta_pad = ta + (0,) * (max_len - len(ta))
    tb_pad = tb + (0,) * (max_len - len(tb))
    if ta_pad < tb_pad:
        return -1
    if ta_pad > tb_pad:
        return 1
    return 0


def _read_and_validate(path: Path, ruolo: str) -> tuple[bytes, bytes, str, str]:
    """Legge e valida un file di governance: (byte_grezzi, byte_lf, sha256_lf, versione)."""
    if path.is_symlink():
        raise ValueError(f"{ruolo} non puo' essere un link simbolico (symlink): {path}")
    if not path.exists():
        raise FileNotFoundError(f"{ruolo} mancante: {path}")
    if not path.is_file():
        raise ValueError(f"{ruolo} non e' un file regolare: {path}")
    raw = path.read_bytes()
    norm = normalize_lf(raw)
    try:
        text = norm.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise ValueError(f"{ruolo} ha encoding UTF-8 non valido ({path}): {exc}") from exc
    version = extract_governance_version(text)
    if not version:
        raise ValueError(f"{ruolo} privo di Governance-Version valida: {path}")
    return raw, norm, sha256_hex(norm), version


def _next_backup_path(dest: Path) -> Path:
    """Genera un percorso .bak univoco nella stessa cartella della destinazione."""
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    candidate = dest.with_name(f"{dest.name}.{stamp}.bak")
    counter = 1
    while candidate.exists() or candidate.is_symlink():
        candidate = dest.with_name(f"{dest.name}.{stamp}_{counter}.bak")
        counter += 1
    return candidate


def _write_backup_exact(dest: Path, raw_bytes: bytes) -> Path:
    """Salva i byte originali esatti in un nuovo file .bak con fsync."""
    bak_path = _next_backup_path(dest)
    fd = os.open(str(bak_path), os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        with os.fdopen(fd, "wb") as fh:
            fh.write(raw_bytes)
            fh.flush()
            os.fsync(fh.fileno())
    except Exception:
        bak_path.unlink(missing_ok=True)
        raise
    return bak_path


def _atomic_write_bytes(dest: Path, data: bytes) -> None:
    """Scrive in modo atomico i byte LF tramite file temporaneo nella stessa cartella + os.replace."""
    fd, tmp_name = tempfile.mkstemp(prefix=f".{dest.name}.", suffix=".tmp", dir=str(dest.parent))
    tmp_path = Path(tmp_name)
    fd_owned = True
    try:
        fh = os.fdopen(fd, "wb")
        fd_owned = False
        with fh:
            fh.write(data)
            fh.flush()
            os.fsync(fh.fileno())
        last_exc: OSError | None = None
        for attempt in range(5):
            try:
                os.replace(tmp_path, dest)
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


def sincronizza_regole(sorgente: Path, dest: Path, write: bool = False) -> tuple[int, str]:
    """Esegue il controllo (e in --write la copia atomica con .bak) tra sorgente e destinazione."""
    try:
        _, src_norm, src_hash, src_ver = _read_and_validate(sorgente, "Sorgente")
    except (OSError, ValueError) as exc:
        return 1, f"[BLOCCO] {exc}"

    if dest.is_symlink():
        return 1, f"[BLOCCO] Destinazione rifiutata: link simbolico (symlink) non ammesso ({dest})."

    dest_exists = dest.exists()
    old_raw: bytes | None = None
    if dest_exists:
        try:
            old_raw, _, dst_hash, dst_ver = _read_and_validate(dest, "Destinazione")
        except (OSError, ValueError) as exc:
            return 1, f"[BLOCCO] {exc}"

        if dst_hash == src_hash:
            return 0, f"[OK] Regole globali gia' allineate (v{src_ver}, SHA-256 LF: {src_hash[:12]}...)."

        if compare_governance_versions(dst_ver, src_ver) > 0:
            return (
                1,
                (
                    f"[BLOCCO ANTI-DOWNGRADE] Destinazione ({dst_ver}) piu' recente della sorgente ({src_ver}): "
                    f"nessuna modifica eseguita su {dest}."
                ),
            )

        if not write:
            return (
                0,
                (
                    f"[SIMULAZIONE] Aggiornerei {dest} (v{dst_ver} -> v{src_ver}, "
                    f"SHA-256 LF {dst_hash[:12]}... -> {src_hash[:12]}...) con backup .bak byte-esatto."
                ),
            )
    else:
        if not write:
            return (
                0,
                (
                    f"[SIMULAZIONE] Creerei {dest} (v{src_ver}, SHA-256 LF: {src_hash[:12]}...). "
                    "Nessun file o cartella creato."
                ),
            )

    try:
        dest.parent.mkdir(parents=True, exist_ok=True)
        bak_note = ""
        if old_raw is not None:
            bak_path = _write_backup_exact(dest, old_raw)
            bak_note = f" Backup byte-esatto: {bak_path.name}."
        _atomic_write_bytes(dest, src_norm)
        final_hash = sha256_hex(normalize_lf(dest.read_bytes()))
        if final_hash != src_hash:
            return (
                1,
                (
                    f"[BLOCCO] Verifica SHA-256 LF finale fallita su {dest}: "
                    f"atteso {src_hash[:12]}..., trovato {final_hash[:12]}...{bak_note}"
                ),
            )
    except OSError as exc:
        return 1, f"[BLOCCO] Errore di scrittura su {dest}: {exc}"

    azione = "Aggiornato" if old_raw is not None else "Creato"
    return (
        0,
        f"[OK] {azione} {dest} (v{src_ver}, SHA-256 LF verificato: {final_hash[:12]}...).{bak_note}",
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Copia guidata e atomica di GLOBAL_GEMINI.md con anti-downgrade e backup .bak."
    )
    parser.add_argument("--sorgente", type=Path, default=DEFAULT_SRC, help="File GLOBAL_GEMINI.md sorgente.")
    parser.add_argument("--dest", type=Path, default=DEFAULT_DEST, help="File GEMINI.md di destinazione.")
    parser.add_argument("--dry-run", action="store_true", help="Simula senza scrivere (default).")
    parser.add_argument("--write", action="store_true", help="Applica la scrittura con backup .bak.")
    args = parser.parse_args(argv)

    if args.dry_run and args.write:
        print("[ERRORE] Non usare insieme --dry-run e --write.", file=sys.stderr)
        return 2

    code, message = sincronizza_regole(args.sorgente, args.dest, write=bool(args.write))
    print(message, file=sys.stderr if code != 0 else sys.stdout)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
