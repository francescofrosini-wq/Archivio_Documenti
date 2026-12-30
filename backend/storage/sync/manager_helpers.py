"""Helper condivisi e validazioni di sicurezza per il Sync cifrato Zero-Knowledge."""

from __future__ import annotations

import threading
from pathlib import Path
from typing import Any, Dict, Optional, Set

from backend.storage.sync.bundle import unpack_snapshot_bundle
from backend.storage.sync.crypto import SyncCryptoError, decrypt_bytes, verify_manifest_mac
from backend.storage.sync.state import normalize_archive_rel_path

MANIFEST_VERSION = 1
SYNC_OP_LOCK = threading.Lock()
_BUSY_MESSAGE = "Un'altra operazione Sync è già in corso. Attendi il completamento e riprova."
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


def _validate_strict_archive_rel_path(raw_rel: Any) -> Optional[str]:
    """Rifiuta rel_path assoluti, con '..', drive Windows, byte nulli, nomi riservati o punti/spazi finali."""
    if not isinstance(raw_rel, str):
        return None
    raw = raw_rel.strip()
    if not raw or "\x00" in raw or raw.startswith(("/", "\\")):
        return None
    norm = raw.replace("\\", "/")
    if len(norm) >= 2 and norm[1] == ":" and norm[0].isalpha():
        return None
    parts = norm.split("/")
    for seg in parts:
        if seg in ("", ".", "..") or seg.endswith((".", " ")):
            return None
        base = seg.split(".", 1)[0].upper()
        if base in _WIN_RESERVED_NAMES:
            return None
    return normalize_archive_rel_path("/".join(parts))


def _is_positive_int(val: Any) -> bool:
    return not isinstance(val, bool) and isinstance(val, int) and val >= 1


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
    if manifest.get("manifest_version") != MANIFEST_VERSION:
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
    return {str(e.get("blob_id") or "").lower() for e in files if isinstance(e, dict) and e.get("blob_id")}
