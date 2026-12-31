"""Helper condivisi e validazioni di sicurezza per il Sync cifrato Zero-Knowledge."""

from __future__ import annotations

import re
import shutil
import threading
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple

from backend.storage.sync.bundle import unpack_snapshot_bundle
from backend.storage.sync.crypto import _HEADER_LEN, SyncCryptoError, decrypt_bytes, verify_manifest_mac
from backend.storage.sync.state import normalize_archive_rel_path
from backend.storage.sync.transport import (
    MAX_SNAPSHOT_ENC_BYTES,
    TransportError,
    validate_blob_id,
    validate_snapshot_id,
    write_bytes_atomic,
)

MANIFEST_VERSION = 1
ENC_OVERHEAD_BYTES = _HEADER_LEN + 16  # magic(4) + ver(1) + file_salt(16) + nonce(12) + gcm_tag(16)
SYNC_OP_LOCK = threading.Lock()
_BUSY_MESSAGE = "Un'altra operazione Sync è già in corso. Attendi il completamento e riprova."
_HEX64_RE = re.compile(r"^[a-f0-9]{64}$")
_WIN_INVALID_CHARS = frozenset(':<>"|?*')
_SYNC_META_MATCH_FIELDS = (
    "app_id",
    "app_version",
    "schema_version",
    "env",
    "vault_id",
    "snapshot_id",
    "parent_snapshot_id",
    "revision",
    "db_content_hash",
    "created_at_utc",
)

_WIN_RESERVED_NAMES = {
    "CON", "PRN", "AUX", "NUL",
    "COM1", "COM2", "COM3", "COM4", "COM5", "COM6", "COM7", "COM8", "COM9",
    "LPT1", "LPT2", "LPT3", "LPT4", "LPT5", "LPT6", "LPT7", "LPT8", "LPT9",
}


def _is_valid_hex64(val: Any) -> bool:
    return isinstance(val, str) and bool(_HEX64_RE.fullmatch(val.strip().lower()))


def _is_link_or_junction(path: Path) -> bool:
    try:
        return path.is_symlink() or (hasattr(path, "is_junction") and path.is_junction())
    except OSError:
        return True


def _resolve_safe_archive_target(archive_dir: Path, rel: str) -> Optional[Path]:
    """Risolve archive_dir/rel verificando contenimento e assenza di symlink/junction intermedi."""
    archive_root = archive_dir.resolve()
    candidate = archive_dir / rel
    cur = candidate
    while cur != archive_dir and cur != cur.parent:
        if _is_link_or_junction(cur):
            return None
        cur = cur.parent
    try:
        resolved = candidate.resolve()
    except OSError:
        return None
    if not resolved.is_relative_to(archive_root):
        return None
    return resolved


def _apply_staged_files_with_rollback(
    archive_dir: Path,
    staged_files: List[Tuple[str, Path]],
    tmp_root: Path,
    device_id: str,
) -> Tuple[int, List[Tuple[Path, Optional[Path]]]]:
    """Scrive i file staged in archive_dir tracciando backup rollback per ogni sovrascrittura/nuovo file."""
    rollback_dir = tmp_root / "rollback_live_files"
    rollback_dir.mkdir(parents=True, exist_ok=True)
    applied: List[Tuple[Path, Optional[Path]]] = []
    try:
        for idx, (rel, tmp_plain) in enumerate(staged_files):
            target = _resolve_safe_archive_target(archive_dir, rel)
            if target is None:
                raise TransportError(f"Percorso allegato non sicuro durante scrittura: {rel}.")
            backup_copy: Optional[Path] = None
            if target.exists():
                backup_copy = rollback_dir / f"orig_{idx}.bak"
                shutil.copy2(str(target), str(backup_copy))
            write_bytes_atomic(target, tmp_plain.read_bytes(), device_tag=device_id)
            applied.append((target, backup_copy))
        return len(applied), applied
    except Exception:
        _rollback_applied_files(applied)
        raise


def _rollback_applied_files(applied: List[Tuple[Path, Optional[Path]]]) -> bool:
    """Ripristina i file live sovrascritti o rimuove quelli appena creati; ritorna False se un file resta bloccato."""
    all_ok = True
    for target, backup_copy in reversed(applied):
        try:
            if backup_copy is not None and backup_copy.exists():
                write_bytes_atomic(target, backup_copy.read_bytes(), device_tag="rollback")
            elif target.exists():
                target.unlink(missing_ok=True)
        except Exception:
            all_ok = False
    return all_ok


def _validate_strict_archive_rel_path(raw_rel: Any) -> Optional[str]:
    """Rifiuta rel_path assoluti, con '..', drive/ADS Windows, char vietati, nomi riservati o punti/spazi finali."""
    if not isinstance(raw_rel, str):
        return None
    raw = raw_rel.strip()
    if not raw or any(ord(ch) < 0x20 or ch in _WIN_INVALID_CHARS for ch in raw):
        return None
    if raw.startswith(("/", "\\")):
        return None
    norm = raw.replace("\\", "/")
    parts = norm.split("/")
    for seg in parts:
        if seg in ("", ".", "..") or seg.endswith((".", " ")):
            return None
        base = seg.split(".", 1)[0].rstrip(" ").upper()
        if base in _WIN_RESERVED_NAMES:
            return None
    return normalize_archive_rel_path("/".join(parts))


def _is_positive_int(val: Any) -> bool:
    return not isinstance(val, bool) and isinstance(val, int) and val >= 1


def _is_nonneg_int(val: Any) -> bool:
    return not isinstance(val, bool) and isinstance(val, int) and val >= 0


def _validate_manifest_basics(
    manifest: Dict[str, Any],
    *,
    vault_id: str,
    env: str,
    app_id: str,
    vault_key: bytes,
) -> Optional[str]:
    if not isinstance(manifest, dict):
        return "Manifest remoto non valido."
    raw_ver = manifest.get("manifest_version")
    if isinstance(raw_ver, bool) or raw_ver != MANIFEST_VERSION:
        return "Versione manifest remoto non supportata."
    if manifest.get("app_id") != app_id:
        return f"Manifest appartenente a un'altra app ({manifest.get('app_id')})."
    if manifest.get("env") != env:
        return f"Incrocio ambiente bloccato: manifest {manifest.get('env')} su istanza {env}."
    if manifest.get("vault_id") != vault_id:
        return "Manifest appartenente a un altro vault."
    if not _is_positive_int(manifest.get("schema_version")):
        return "schema_version remoto mancante o non valido."
    if not _is_positive_int(manifest.get("revision")):
        return "Numero revisione remoto mancante o non valido."
    try:
        validate_snapshot_id(str(manifest.get("snapshot_id") or ""))
    except TransportError:
        return "snapshot_id remoto mancante o non valido."
    parent_id = manifest.get("parent_snapshot_id")
    if parent_id is not None:
        if not isinstance(parent_id, str):
            return "parent_snapshot_id remoto non valido."
        if parent_id:
            try:
                validate_snapshot_id(parent_id)
            except TransportError:
                return "parent_snapshot_id remoto non valido."
    if not _is_valid_hex64(manifest.get("snapshot_sha256")):
        return "snapshot_sha256 remoto mancante o non valido."
    if not _is_nonneg_int(manifest.get("blobs_count")):
        return "blobs_count remoto mancante o non valido."
    if not verify_manifest_mac(manifest, vault_key):
        return "Firma MAC del manifest non valida (possibile manomissione o trasferimento cloud incompleto)."
    return None


def _extract_blob_ids_from_snapshot(
    enc_path: Path,
    vault_key: bytes,
    *,
    app_id: str,
    env: str,
    vault_id: str,
    snapshot_id: str,
) -> Set[str]:
    try:
        size = enc_path.stat().st_size
    except OSError as exc:
        raise SyncCryptoError(f"GC bloccata: impossibile verificare dimensione snapshot '{snapshot_id}': {exc}") from exc
    if size > MAX_SNAPSHOT_ENC_BYTES:
        raise SyncCryptoError(f"GC bloccata: snapshot '{snapshot_id}' supera la dimensione massima consentita.")
    bundle = decrypt_bytes(
        enc_path.read_bytes(),
        vault_key,
        app_id=app_id,
        env=env,
        vault_id=vault_id,
        kind="snapshot",
        object_id=snapshot_id,
    )
    sync_meta, _ = unpack_snapshot_bundle(bundle)
    if str(sync_meta.get("snapshot_id") or "") != snapshot_id:
        raise SyncCryptoError(f"GC bloccata: snapshot_id incoerente in sync_meta per '{snapshot_id}'.")
    files = sync_meta.get("files")
    if not isinstance(files, list):
        raise SyncCryptoError(f"GC bloccata: campo 'files' non valido nello snapshot '{snapshot_id}'.")
    blob_ids: Set[str] = set()
    for entry in files:
        if not isinstance(entry, dict):
            raise SyncCryptoError(f"GC bloccata: voce allegato malformata nello snapshot '{snapshot_id}'.")
        raw_bid = entry.get("blob_id")
        try:
            blob_ids.add(validate_blob_id(str(raw_bid or "")))
        except TransportError as exc:
            raise SyncCryptoError(f"GC bloccata: blob_id non valido nello snapshot '{snapshot_id}'.") from exc
    return blob_ids
