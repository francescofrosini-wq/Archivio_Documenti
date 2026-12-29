"""Orchestrazione Sync cifrato Zero-Knowledge: export/import staging, anti-rollback, GC sicura e rotazione chiave."""

from __future__ import annotations

import tempfile
import threading
import uuid
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple

from backend.config import APP_ID, ensure_data_dirs, get_env
from backend.domain.rules_engine import export_rules_snapshot_file, list_rules
from backend.storage.database import add_log, create_db_backup, list_templates
from backend.storage.file_archive import compute_bytes_sha256, compute_file_sha256
from backend.storage.sync.bundle import (
    BUNDLE_DB_NAME,
    collect_referenced_files,
    commit_staged_db_and_merge,
    create_sanitized_db_and_hash,
    pack_snapshot_bundle,
    prepare_staged_db,
    snapshot_local_only_settings,
    unpack_snapshot_bundle,
)
from backend.storage.sync.crypto import (
    IntegrityError,
    SyncCryptoError,
    VaultValidationError,
    compute_blob_id,
    compute_manifest_mac,
    decrypt_bytes,
    encrypt_bytes,
    rewrap_vault_key,
    validate_vault_dict,
    verify_manifest_mac,
)
from backend.storage.sync.state import (
    STATE_ALIGNED,
    STATE_CONFLICT,
    STATE_INCOMPATIBLE,
    STATE_PULL_AVAILABLE,
    STATE_PUSH_AVAILABLE,
    LocalSyncState,
    compute_db_content_hash,
    evaluate_alignment,
    load_local_sync_state,
    normalize_archive_rel_path,
    save_local_sync_state,
    utc_now_iso,
)
from backend.storage.sync.transport import (
    SyncTransport,
    TransportError,
    format_history_id,
    history_object_id,
    write_bytes_atomic,
)
from backend.version import APP_VERSION, SCHEMA_VERSION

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


def check_encrypted_sync_status(
    transport: SyncTransport,
    vault_key: bytes,
    *,
    device_id: str = "",
    app_id: str = APP_ID,
    env: Optional[str] = None,
    deep: bool = True,
) -> Dict[str, Any]:
    """Valuta lo stato Sync cifrato (5 stati). Con deep=False evita la copia completa dello snapshot per il polling."""
    paths = ensure_data_dirs()
    active_env = env or get_env(paths)
    try:
        raw_vault = transport.read_vault()
        if raw_vault is None:
            return {
                "configured": True,
                "vault_present": False,
                "state": STATE_INCOMPATIBLE,
                "message": "Vault cifrato non ancora inizializzato nella cartella Sync.",
            }
        vault = validate_vault_dict(raw_vault, expected_app_id=app_id, expected_env=active_env)
        vault_id = vault["vault_id"]
    except (VaultValidationError, TransportError, ValueError) as exc:
        return {"configured": True, "vault_present": False, "state": STATE_INCOMPATIBLE, "message": str(exc)}

    local_state = load_local_sync_state()
    local_hash = compute_db_content_hash(paths.db_path) if paths.db_path.exists() else ""

    try:
        manifest = transport.read_manifest()
    except Exception as exc:
        return {
            "configured": True,
            "vault_present": True,
            "state": STATE_INCOMPATIBLE,
            "message": f"Manifest ancora in trasferimento o illeggibile: {exc}",
        }

    snap_exists = transport.snapshot_exists()
    if manifest is None and not snap_exists:
        res = evaluate_alignment(
            local_state=local_state,
            local_content_hash=local_hash,
            local_schema_version=SCHEMA_VERSION,
            local_env=active_env,
            remote_manifest=None,
        )
        return {
            "configured": True, "vault_present": True, "vault_id": vault_id, "env": active_env,
            "state": res.state, "can_push": res.can_push, "can_pull": res.can_pull,
            "conflict": res.conflict, "incompatible": res.incompatible, "message": res.message,
        }
    if manifest is None or not snap_exists:
        return {
            "configured": True, "vault_present": True, "vault_id": vault_id, "env": active_env,
            "state": STATE_INCOMPATIBLE, "incompatible": True,
            "message": "Trasferimento cloud in corso o incompleto (manifest/snapshot mancante). Attendi e riprova.",
        }

    err = _validate_manifest_basics(manifest, vault_id=vault_id, env=active_env, app_id=app_id, vault_key=vault_key)
    if err:
        return {
            "configured": True, "vault_present": True, "vault_id": vault_id, "env": active_env,
            "state": STATE_INCOMPATIBLE, "incompatible": True, "message": err,
        }

    if deep:
        with tempfile.TemporaryDirectory(prefix="enc_sync_chk_", dir=str(paths.backup_dir)) as tmp_dir:
            tmp_snap = Path(tmp_dir) / "remote.enc"
            try:
                transport.read_snapshot(tmp_snap)
                actual_sha = compute_file_sha256(tmp_snap).lower()
            except TransportError as exc:
                return {"configured": True, "vault_present": True, "state": STATE_INCOMPATIBLE, "incompatible": True, "message": str(exc)}

        expected_sha = str(manifest.get("snapshot_sha256") or "").strip().lower()
        if not expected_sha or actual_sha != expected_sha:
            return {
                "configured": True, "vault_present": True, "vault_id": vault_id, "env": active_env,
                "state": STATE_INCOMPATIBLE, "incompatible": True,
                "message": "Trasferimento cloud in corso o snapshot modificato (checksum diverso dal manifest). Attendi fine sincronizzazione.",
            }

    res = evaluate_alignment(
        local_state=local_state,
        local_content_hash=local_hash,
        local_schema_version=SCHEMA_VERSION,
        local_env=active_env,
        remote_manifest=manifest,
    )
    return {
        "configured": True, "vault_present": True, "vault_id": vault_id, "env": active_env,
        "state": res.state, "can_push": res.can_push, "can_pull": res.can_pull,
        "conflict": res.conflict, "incompatible": res.incompatible,
        "deep_checked": deep,
        "remote_revision": manifest.get("revision"), "remote_snapshot_id": manifest.get("snapshot_id"),
        "remote_created_at_utc": manifest.get("created_at_utc"), "remote_device_id": manifest.get("device_id"),
        "local_device_id": device_id, "message": res.message,
    }


def export_encrypted_snapshot(
    transport: SyncTransport,
    vault_key: bytes,
    *,
    device_id: str,
    app_id: str = APP_ID,
    env: Optional[str] = None,
    keep_history: int = 10,
    force_on_conflict: bool = False,
) -> Dict[str, Any]:
    """Esporta snapshot point-in-time: DB staging -> blob cifrati -> snapshot -> history -> manifest HMAC -> prune."""
    if not SYNC_OP_LOCK.acquire(blocking=False):
        return {"ok": False, "state": STATE_INCOMPATIBLE, "busy": True, "message": _BUSY_MESSAGE}
    try:
        return _export_encrypted_snapshot_locked(
            transport,
            vault_key,
            device_id=device_id,
            app_id=app_id,
            env=env,
            keep_history=keep_history,
            force_on_conflict=force_on_conflict,
        )
    finally:
        SYNC_OP_LOCK.release()


def _export_encrypted_snapshot_locked(
    transport: SyncTransport,
    vault_key: bytes,
    *,
    device_id: str,
    app_id: str = APP_ID,
    env: Optional[str] = None,
    keep_history: int = 10,
    force_on_conflict: bool = False,
) -> Dict[str, Any]:
    paths = ensure_data_dirs()
    active_env = env or get_env(paths)
    try:
        vault = validate_vault_dict(transport.read_vault(), expected_app_id=app_id, expected_env=active_env)
    except (VaultValidationError, TransportError, ValueError) as exc:
        return {"ok": False, "state": STATE_INCOMPATIBLE, "message": str(exc)}
    vault_id = vault["vault_id"]

    status = check_encrypted_sync_status(transport, vault_key, device_id=device_id, app_id=app_id, env=active_env)
    if status["state"] == STATE_INCOMPATIBLE:
        return {"ok": False, "state": STATE_INCOMPATIBLE, "message": status["message"]}
    if status["state"] in (STATE_CONFLICT, STATE_PULL_AVAILABLE) and not force_on_conflict:
        return {
            "ok": False,
            "state": status["state"],
            "conflict": status["state"] == STATE_CONFLICT,
            "message": "Export bloccato: il remoto ha modifiche non ancora ricevute. Esegui prima 'Ricevi aggiornamenti' oppure conferma sovrascrittura.",
        }

    backup = create_db_backup(keep=15, reason="pre_enc_sync_export")
    export_rules_snapshot_file(reason="enc_sync_export", keep=30)

    local_state = load_local_sync_state()
    parent_id = status.get("remote_snapshot_id") or (local_state.last_snapshot_id or None)
    remote_rev = int(status.get("remote_revision") or 0)
    revision = max(remote_rev, local_state.last_revision) + 1

    meta_files: List[Dict[str, Any]] = []
    uploaded_blobs = 0
    try:
        with tempfile.TemporaryDirectory(prefix="enc_sync_exp_", dir=str(paths.backup_dir)) as tmp_dir:
            tmp_root = Path(tmp_dir)
            # Coerenza point-in-time: fotografa prima il DB sanificato, poi legge i riferimenti file da quello
            db_bytes, db_content_hash = create_sanitized_db_and_hash(paths.db_path)
            staged_exp_db = tmp_root / "export_point_in_time.db"
            staged_exp_db.write_bytes(db_bytes)
            ref_files, missing_files = collect_referenced_files(db_path=staged_exp_db)
            existing_blobs = transport.list_blobs()

            for item in ref_files:
                blob_id = compute_blob_id(vault_key, item["plaintext_sha256"])
                if blob_id not in existing_blobs:
                    enc_bytes = encrypt_bytes(
                        item["src_path"].read_bytes(), vault_key,
                        app_id=app_id, env=active_env, vault_id=vault_id, kind="blob", object_id=blob_id,
                    )
                    tmp_blob = tmp_root / f"{blob_id}.enc"
                    tmp_blob.write_bytes(enc_bytes)
                    transport.write_blob(blob_id, tmp_blob)
                    existing_blobs.add(blob_id)
                    uploaded_blobs += 1
                meta_files.append({
                    "rel_path": item["rel_path"], "plaintext_sha256": item["plaintext_sha256"],
                    "blob_id": blob_id, "size_bytes": item["size_bytes"],
                })

            snapshot_id = str(uuid.uuid4())
            created_utc = utc_now_iso()
            sync_meta = {
                "app_id": app_id, "app_version": APP_VERSION, "schema_version": SCHEMA_VERSION,
                "env": active_env, "vault_id": vault_id, "snapshot_id": snapshot_id,
                "parent_snapshot_id": parent_id, "revision": revision,
                "db_content_hash": db_content_hash, "created_at_utc": created_utc, "files": meta_files,
            }
            bundle_bytes = pack_snapshot_bundle(sync_meta, db_bytes)
            enc_snapshot = encrypt_bytes(
                bundle_bytes, vault_key,
                app_id=app_id, env=active_env, vault_id=vault_id, kind="snapshot", object_id=snapshot_id,
            )
            tmp_snap = tmp_root / "sync_snapshot.enc"
            tmp_snap.write_bytes(enc_snapshot)
            snap_sha = compute_bytes_sha256(enc_snapshot).lower()

            transport.write_snapshot(tmp_snap)
            transport.archive_snapshot_history(format_history_id(revision, snapshot_id), tmp_snap)

        manifest_body: Dict[str, Any] = {
            "manifest_version": MANIFEST_VERSION, "app_id": app_id, "app_version": APP_VERSION,
            "schema_version": SCHEMA_VERSION, "env": active_env, "vault_id": vault_id,
            "device_id": device_id, "snapshot_id": snapshot_id, "parent_snapshot_id": parent_id,
            "revision": revision, "created_at_utc": created_utc, "snapshot_sha256": snap_sha,
            "db_content_hash": db_content_hash, "blobs_count": len(meta_files),
        }
        manifest_body["manifest_mac"] = compute_manifest_mac(manifest_body, vault_key)
        transport.write_manifest(manifest_body)
    except (TransportError, VaultValidationError, SyncCryptoError, RuntimeError, OSError) as exc:
        return {"ok": False, "state": STATE_INCOMPATIBLE, "message": f"Export cifrato fallito: {exc}"}

    try:
        transport.prune_history(keep=keep_history)
    except TransportError as exc:
        add_log("WARN", "SYNC_ENC", f"Pulizia storico history/ saltata dopo export rev #{revision}: {exc}")

    save_local_sync_state(LocalSyncState(
        vault_id=vault_id, env=active_env, last_snapshot_id=snapshot_id,
        last_parent_snapshot_id=parent_id or "", last_revision=revision,
        last_db_content_hash=db_content_hash, last_utc=created_utc,
    ))
    msg = f"Sync cifrato esportato (revisione #{revision}, {uploaded_blobs} nuovi blob, {len(meta_files)} allegati)."
    if missing_files:
        msg += f" ATTENZIONE: {len(missing_files)} allegati referenziati nel DB mancano su disco."
        add_log("WARN", "SYNC_ENC", f"Allegati mancanti in export rev #{revision}: {', '.join(missing_files[:5])}")
    add_log("INFO", "SYNC_ENC", msg)
    return {
        "ok": True, "state": STATE_ALIGNED, "backup": backup.name if backup else None,
        "snapshot_id": snapshot_id, "revision": revision, "uploaded_blobs": uploaded_blobs,
        "missing_files": missing_files, "message": msg,
    }


def import_encrypted_snapshot(
    transport: SyncTransport,
    vault_key: bytes,
    *,
    device_id: str,
    app_id: str = APP_ID,
    env: Optional[str] = None,
    force_on_conflict: bool = False,
    allow_rollback: bool = False,
) -> Dict[str, Any]:
    """Importa e verifica in staging DB + sync_meta anti-rollback + tutti i blob cifrati."""
    if not SYNC_OP_LOCK.acquire(blocking=False):
        return {"ok": False, "state": STATE_INCOMPATIBLE, "busy": True, "message": _BUSY_MESSAGE}
    try:
        return _import_encrypted_snapshot_locked(
            transport,
            vault_key,
            device_id=device_id,
            app_id=app_id,
            env=env,
            force_on_conflict=force_on_conflict,
            allow_rollback=allow_rollback,
        )
    finally:
        SYNC_OP_LOCK.release()


def _import_encrypted_snapshot_locked(
    transport: SyncTransport,
    vault_key: bytes,
    *,
    device_id: str,
    app_id: str = APP_ID,
    env: Optional[str] = None,
    force_on_conflict: bool = False,
    allow_rollback: bool = False,
) -> Dict[str, Any]:
    paths = ensure_data_dirs()
    active_env = env or get_env(paths)
    try:
        vault = validate_vault_dict(transport.read_vault(), expected_app_id=app_id, expected_env=active_env)
        vault_id = vault["vault_id"]
        manifest = transport.read_manifest()
    except (VaultValidationError, TransportError, ValueError) as exc:
        return {"ok": False, "state": STATE_INCOMPATIBLE, "message": str(exc)}
    if manifest is None or not transport.snapshot_exists():
        return {"ok": False, "state": STATE_INCOMPATIBLE, "message": "Snapshot o manifest remoto mancante."}
    err = _validate_manifest_basics(manifest, vault_id=vault_id, env=active_env, app_id=app_id, vault_key=vault_key)
    if err:
        return {"ok": False, "state": STATE_INCOMPATIBLE, "message": err}

    if int(manifest.get("schema_version") or 0) > SCHEMA_VERSION:
        return {
            "ok": False,
            "state": STATE_INCOMPATIBLE,
            "message": (
                f"Il PC remoto usa uno schema più recente ({manifest.get('schema_version')} > {SCHEMA_VERSION}). "
                "Aggiorna prima questa installazione."
            ),
        }
    if str(manifest.get("env") or "") != active_env:
        return {
            "ok": False,
            "state": STATE_INCOMPATIBLE,
            "message": f"Ambiente remoto incoerente ({manifest.get('env')} != {active_env}). Operazione bloccata.",
        }

    local_state = load_local_sync_state()
    local_hash = compute_db_content_hash(paths.db_path) if paths.db_path.exists() else ""
    align = evaluate_alignment(
        local_state=local_state, local_content_hash=local_hash,
        local_schema_version=SCHEMA_VERSION, local_env=active_env, remote_manifest=manifest,
    )
    if align.incompatible:
        remote_rev = int(manifest.get("revision") or 0)
        is_rollback = local_state.last_revision > 0 and remote_rev < local_state.last_revision
        if not (is_rollback and allow_rollback):
            return {"ok": False, "state": STATE_INCOMPATIBLE, "message": align.message}
    if align.conflict and not force_on_conflict:
        return {"ok": False, "state": STATE_CONFLICT, "conflict": True, "message": align.message}

    snapshot_id = str(manifest["snapshot_id"])
    with tempfile.TemporaryDirectory(prefix="enc_sync_imp_", dir=str(paths.backup_dir)) as tmp_dir:
        tmp_root = Path(tmp_dir)
        tmp_snap = tmp_root / "sync_snapshot.enc"
        try:
            transport.read_snapshot(tmp_snap)
        except TransportError as exc:
            return {"ok": False, "state": STATE_INCOMPATIBLE, "message": f"Errore lettura snapshot remoto: {exc}"}
        if compute_file_sha256(tmp_snap).lower() != str(manifest.get("snapshot_sha256") or "").lower():
            return {"ok": False, "state": STATE_INCOMPATIBLE, "message": "Checksum snapshot cifrato non corrispondente al manifest."}

        try:
            bundle = decrypt_bytes(
                tmp_snap.read_bytes(), vault_key,
                app_id=app_id, env=active_env, vault_id=vault_id, kind="snapshot", object_id=snapshot_id,
            )
            sync_meta, db_bytes = unpack_snapshot_bundle(bundle)
        except IntegrityError as exc:
            return {"ok": False, "state": STATE_INCOMPATIBLE, "message": str(exc)}

        for field in _SYNC_META_MATCH_FIELDS:
            if sync_meta.get(field) != manifest.get(field):
                return {"ok": False, "state": STATE_INCOMPATIBLE, "message": f"Incoerenza sicurezza tra manifest e sync_meta cifrato sul campo '{field}'."}
        if not allow_rollback and local_state.last_revision > 0 and int(sync_meta["revision"]) < local_state.last_revision:
            return {"ok": False, "state": STATE_INCOMPATIBLE, "message": "Rollback non autorizzato rilevato in sync_meta."}

        staged_db = tmp_root / BUNDLE_DB_NAME
        staged_db.write_bytes(db_bytes)
        if int(sync_meta.get("schema_version") or 0) == SCHEMA_VERSION:
            actual_db_hash = compute_db_content_hash(staged_db).lower()
            if actual_db_hash != str(sync_meta.get("db_content_hash") or "").lower():
                return {
                    "ok": False,
                    "state": STATE_INCOMPATIBLE,
                    "message": "Hash contenuto del DB decrittato non corrisponde a sync_meta.",
                }

        staged_files: List[Tuple[str, Path]] = []
        files_list = sync_meta.get("files")
        if not isinstance(files_list, list):
            return {"ok": False, "state": STATE_INCOMPATIBLE, "message": "Campo 'files' non valido in sync_meta."}
        manifest_blobs_count = manifest.get("blobs_count")
        if isinstance(manifest_blobs_count, bool) or not isinstance(manifest_blobs_count, int) or manifest_blobs_count != len(files_list):
            return {
                "ok": False,
                "state": STATE_INCOMPATIBLE,
                "message": "Numero allegati (blobs_count) incoerente tra manifest e sync_meta cifrato.",
            }

        archive_root = paths.archive_dir.resolve()
        for entry in files_list:
            if not isinstance(entry, dict):
                return {"ok": False, "state": STATE_INCOMPATIBLE, "message": "Voce allegato non valida in sync_meta."}
            rel = _validate_strict_archive_rel_path(entry.get("rel_path"))
            blob_id = str(entry.get("blob_id") or "").lower()
            exp_sha = str(entry.get("plaintext_sha256") or "").lower()
            exp_size = entry.get("size_bytes")
            if exp_size is not None and (isinstance(exp_size, bool) or not isinstance(exp_size, int) or exp_size < 0):
                return {"ok": False, "state": STATE_INCOMPATIBLE, "message": f"Dimensione allegato non valida in sync_meta: {rel or '?'}."}
            if not rel or not blob_id or not exp_sha:
                return {"ok": False, "state": STATE_INCOMPATIBLE, "message": "Voce allegato o percorso non sicuro in sync_meta."}
            if blob_id != compute_blob_id(vault_key, exp_sha):
                return {"ok": False, "state": STATE_INCOMPATIBLE, "message": f"blob_id incoerente con HMAC del file: {rel}."}
            target_check = (paths.archive_dir / rel).resolve()
            if not target_check.is_relative_to(archive_root):
                return {"ok": False, "state": STATE_INCOMPATIBLE, "message": f"Percorso allegato non sicuro: {rel}."}
            if target_check.exists():
                if not target_check.is_file():
                    return {"ok": False, "state": STATE_INCOMPATIBLE, "message": f"Percorso allegato in conflitto con una cartella: {rel}."}
                if compute_file_sha256(target_check).lower() == exp_sha:
                    continue
            tmp_enc = tmp_root / f"{blob_id}.enc"
            try:
                transport.read_blob(blob_id, tmp_enc)
                plain = decrypt_bytes(
                    tmp_enc.read_bytes(), vault_key,
                    app_id=app_id, env=active_env, vault_id=vault_id, kind="blob", object_id=blob_id,
                )
            except (TransportError, IntegrityError) as exc:
                return {"ok": False, "state": STATE_INCOMPATIBLE, "message": f"Errore lettura/decrittazione allegato '{rel}': {exc}"}
            if exp_size is not None and len(plain) != exp_size:
                return {"ok": False, "state": STATE_INCOMPATIBLE, "message": f"Dimensione allegato incoerente dopo decrittazione: {rel}."}
            if compute_bytes_sha256(plain).lower() != exp_sha:
                return {"ok": False, "state": STATE_INCOMPATIBLE, "message": f"Integrità allegato fallita dopo decrittazione: {rel}."}
            tmp_plain = tmp_root / f"plain_{blob_id[:16]}"
            tmp_plain.write_bytes(plain)
            staged_files.append((rel, tmp_plain))

        # Ordine sicuro: prima valida/migra e controlla integrity_check del DB in staging (zero tocchi su file live)
        local_rules = list_rules(only_active=False) if paths.db_path.exists() else []
        local_templates = list_templates(only_approved=False) if paths.db_path.exists() else []
        local_settings = snapshot_local_only_settings() if paths.db_path.exists() else {}
        try:
            post_migration_hash = prepare_staged_db(staged_db, local_settings)
        except Exception as exc:
            return {
                "ok": False,
                "state": STATE_INCOMPATIBLE,
                "message": f"Snapshot decrittato non valido o migrazione fallita in staging: {exc}",
            }

        # Solo dopo che il DB staging ha passato migrazione e integrity_check si creano backup e si scrivono i file live
        backup = create_db_backup(keep=15, reason="pre_enc_sync_import")
        if paths.db_path.exists():
            export_rules_snapshot_file(reason="pre_enc_sync_import", keep=30)

        restored_files = 0
        for rel, tmp_plain in staged_files:
            write_bytes_atomic((paths.archive_dir / rel).resolve(), tmp_plain.read_bytes(), device_tag=device_id)
            restored_files += 1

        merge_res = commit_staged_db_and_merge(staged_db, local_rules, local_templates, local_settings)

    save_local_sync_state(LocalSyncState(
        vault_id=vault_id, env=active_env, last_snapshot_id=snapshot_id,
        last_parent_snapshot_id=str(sync_meta.get("parent_snapshot_id") or ""),
        last_revision=int(sync_meta["revision"]), last_db_content_hash=post_migration_hash.lower(),
        last_utc=str(sync_meta["created_at_utc"]),
    ))
    post_hash = compute_db_content_hash(paths.db_path)
    has_local_merged_changes = post_hash != post_migration_hash.lower()
    final_state = STATE_PUSH_AVAILABLE if has_local_merged_changes else STATE_ALIGNED
    msg = (
        f"Sync cifrato importato (revisione #{sync_meta['revision']}, {restored_files} file ripristinati, "
        f"{merge_res['rules_preserved']} regole e {merge_res['templates_preserved']} template locali preservati)."
    )
    if has_local_merged_changes:
        msg += " Hai modifiche locali preservate pronte da inviare all'altro PC."
    add_log("INFO", "SYNC_ENC", msg)
    return {
        "ok": True, "state": final_state, "backup": backup.name if backup else None,
        "revision": int(sync_meta["revision"]), "restored_files": restored_files,
        "rules_preserved": merge_res["rules_preserved"], "templates_preserved": merge_res["templates_preserved"],
        "message": msg,
    }


def _extract_blob_ids_from_snapshot(
    enc_path: Path, vault_key: bytes, *, app_id: str, env: str, vault_id: str, snapshot_id: str,
) -> Set[str]:
    bundle = decrypt_bytes(
        enc_path.read_bytes(), vault_key,
        app_id=app_id, env=env, vault_id=vault_id, kind="snapshot", object_id=snapshot_id,
    )
    sync_meta, _ = unpack_snapshot_bundle(bundle)
    if str(sync_meta.get("snapshot_id") or "") != snapshot_id:
        raise SyncCryptoError(f"GC bloccata: snapshot_id incoerente in sync_meta per '{snapshot_id}'.")
    files = sync_meta.get("files")
    if not isinstance(files, list):
        raise SyncCryptoError(f"GC bloccata: campo 'files' non valido nello snapshot '{snapshot_id}'.")
    return {str(e.get("blob_id") or "").lower() for e in files if isinstance(e, dict) and e.get("blob_id")}


def restore_history_snapshot(
    transport: SyncTransport,
    vault_key: bytes,
    history_id: str,
    *,
    device_id: str,
    app_id: str = APP_ID,
    env: Optional[str] = None,
) -> Dict[str, Any]:
    """Ripristina uno snapshot esplicito da history/ in staging con backup preventivo e verifica integrità completa."""
    if not SYNC_OP_LOCK.acquire(blocking=False):
        return {"ok": False, "state": STATE_INCOMPATIBLE, "busy": True, "message": _BUSY_MESSAGE}
    try:
        paths = ensure_data_dirs()
        active_env = env or get_env(paths)
        vault = validate_vault_dict(transport.read_vault(), expected_app_id=app_id, expected_env=active_env)
        vault_id = vault["vault_id"]
        obj_id = history_object_id(history_id)

        with tempfile.TemporaryDirectory(prefix="enc_sync_hist_", dir=str(paths.backup_dir)) as tmp_dir:
            tmp_root = Path(tmp_dir)
            tmp_snap = tmp_root / "history.enc"
            transport.read_history_snapshot(history_id, tmp_snap)
            bundle = decrypt_bytes(
                tmp_snap.read_bytes(), vault_key,
                app_id=app_id, env=active_env, vault_id=vault_id, kind="snapshot", object_id=obj_id,
            )
            sync_meta, db_bytes = unpack_snapshot_bundle(bundle)
            if sync_meta.get("app_id") != app_id or sync_meta.get("env") != active_env or sync_meta.get("vault_id") != vault_id:
                return {"ok": False, "state": STATE_INCOMPATIBLE, "message": "Snapshot storico incoerente con app/ambiente/vault."}
            if str(sync_meta.get("snapshot_id") or "") != obj_id:
                return {"ok": False, "state": STATE_INCOMPATIBLE, "message": "snapshot_id storico non corrisponde al nome file."}
            if not _is_positive_int(sync_meta.get("schema_version")) or int(sync_meta["schema_version"]) > SCHEMA_VERSION:
                return {"ok": False, "state": STATE_INCOMPATIBLE, "message": "Schema storico più recente o non valido."}
            if not _is_positive_int(sync_meta.get("revision")):
                return {"ok": False, "state": STATE_INCOMPATIBLE, "message": "Revisione storica non valida."}
            files_list = sync_meta.get("files")
            if not isinstance(files_list, list):
                return {"ok": False, "state": STATE_INCOMPATIBLE, "message": "Elenco allegati storico non valido."}

            staged_db = tmp_root / BUNDLE_DB_NAME
            staged_db.write_bytes(db_bytes)
            if int(sync_meta["schema_version"]) == SCHEMA_VERSION:
                if compute_db_content_hash(staged_db).lower() != str(sync_meta.get("db_content_hash") or "").lower():
                    return {"ok": False, "state": STATE_INCOMPATIBLE, "message": "Hash contenuto storico non valido."}

            staged_files: List[Tuple[str, Path]] = []
            archive_root = paths.archive_dir.resolve()
            for entry in files_list:
                if not isinstance(entry, dict):
                    return {"ok": False, "state": STATE_INCOMPATIBLE, "message": "Voce allegato storica non valida."}
                rel = _validate_strict_archive_rel_path(entry.get("rel_path"))
                blob_id = str(entry.get("blob_id") or "").lower()
                exp_sha = str(entry.get("plaintext_sha256") or "").lower()
                exp_size = entry.get("size_bytes")
                if exp_size is not None and (isinstance(exp_size, bool) or not isinstance(exp_size, int) or exp_size < 0):
                    return {"ok": False, "state": STATE_INCOMPATIBLE, "message": f"Dimensione allegato storico non valida: {rel or '?'}."}
                if not rel or not blob_id or not exp_sha or blob_id != compute_blob_id(vault_key, exp_sha):
                    return {"ok": False, "state": STATE_INCOMPATIBLE, "message": f"Allegato storico non valido: {rel or '?'}."}
                target = (paths.archive_dir / rel).resolve()
                if not target.is_relative_to(archive_root) or (target.exists() and not target.is_file()):
                    return {"ok": False, "state": STATE_INCOMPATIBLE, "message": f"Percorso allegato storico non sicuro: {rel}."}
                if target.exists() and compute_file_sha256(target).lower() == exp_sha:
                    continue
                tmp_enc = tmp_root / f"{blob_id}.enc"
                transport.read_blob(blob_id, tmp_enc)
                plain = decrypt_bytes(
                    tmp_enc.read_bytes(), vault_key,
                    app_id=app_id, env=active_env, vault_id=vault_id, kind="blob", object_id=blob_id,
                )
                if exp_size is not None and len(plain) != exp_size:
                    return {"ok": False, "state": STATE_INCOMPATIBLE, "message": f"Dimensione allegato storico incoerente: {rel}."}
                if compute_bytes_sha256(plain).lower() != exp_sha:
                    return {"ok": False, "state": STATE_INCOMPATIBLE, "message": f"Integrità allegato storico fallita: {rel}."}
                tmp_plain = tmp_root / f"plain_{blob_id[:16]}"
                tmp_plain.write_bytes(plain)
                staged_files.append((rel, tmp_plain))

            local_rules = list_rules(only_active=False) if paths.db_path.exists() else []
            local_templates = list_templates(only_approved=False) if paths.db_path.exists() else []
            local_settings = snapshot_local_only_settings() if paths.db_path.exists() else {}
            post_migration_hash = prepare_staged_db(staged_db, local_settings)
            backup = create_db_backup(keep=15, reason="pre_enc_sync_history_restore")
            if paths.db_path.exists():
                export_rules_snapshot_file(reason="pre_enc_sync_history_restore", keep=30)
            for rel, tmp_plain in staged_files:
                write_bytes_atomic((paths.archive_dir / rel).resolve(), tmp_plain.read_bytes(), device_tag=device_id)
            merge_res = commit_staged_db_and_merge(staged_db, local_rules, local_templates, local_settings)

        new_local_state = LocalSyncState(
            vault_id=vault_id, env=active_env, last_snapshot_id=obj_id,
            last_parent_snapshot_id=str(sync_meta.get("parent_snapshot_id") or ""),
            last_revision=int(sync_meta["revision"]), last_db_content_hash=post_migration_hash.lower(),
            last_utc=str(sync_meta["created_at_utc"]),
        )
        save_local_sync_state(new_local_state)
        post_state = STATE_PULL_AVAILABLE
        try:
            remote_manifest = transport.read_manifest()
            if remote_manifest and _validate_manifest_basics(
                remote_manifest, vault_id=vault_id, env=active_env, app_id=app_id, vault_key=vault_key
            ) is None:
                post_hash = compute_db_content_hash(paths.db_path)
                post_state = evaluate_alignment(
                    local_state=new_local_state,
                    local_content_hash=post_hash,
                    local_schema_version=SCHEMA_VERSION,
                    local_env=active_env,
                    remote_manifest=remote_manifest,
                ).state
        except (TransportError, ValueError):
            post_state = STATE_PULL_AVAILABLE
        msg = (
            f"Rollback locale completato allo snapshot storico rev #{sync_meta['revision']} "
            f"({len(staged_files)} file ripristinati, backup: {backup.name if backup else 'N/D'})."
        )
        add_log("WARN", "SYNC_ENC", msg)
        return {
            "ok": True, "state": post_state, "backup": backup.name if backup else None,
            "revision": int(sync_meta["revision"]), "history_id": history_id,
            "restored_files": len(staged_files), "rules_preserved": merge_res["rules_preserved"],
            "templates_preserved": merge_res["templates_preserved"], "message": msg,
        }
    except (VaultValidationError, TransportError, IntegrityError, SyncCryptoError, RuntimeError, ValueError) as exc:
        return {"ok": False, "state": STATE_INCOMPATIBLE, "message": f"Rollback storico fallito: {exc}"}
    finally:
        SYNC_OP_LOCK.release()


def garbage_collect_blobs(
    transport: SyncTransport,
    vault_key: bytes,
    *,
    app_id: str = APP_ID,
    env: Optional[str] = None,
    dry_run: bool = True,
    min_age_seconds: int = 86400,
) -> Dict[str, Any]:
    """Individua (e rimuove solo con dry_run=False) blob orfani non usati né da snapshot né da history/."""
    paths = ensure_data_dirs()
    active_env = env or get_env(paths)
    vault = validate_vault_dict(transport.read_vault(), expected_app_id=app_id, expected_env=active_env)
    vault_id = vault["vault_id"]
    manifest = transport.read_manifest()
    referenced: Set[str] = set()

    with tempfile.TemporaryDirectory(prefix="enc_sync_gc_", dir=str(paths.backup_dir)) as tmp_dir:
        tmp_root = Path(tmp_dir)
        try:
            if manifest and transport.snapshot_exists():
                if not verify_manifest_mac(manifest, vault_key):
                    raise SyncCryptoError("GC bloccata: manifest corrente non autentico.")
                cur_snap = tmp_root / "current.enc"
                transport.read_snapshot(cur_snap)
                exp_sha = str(manifest.get("snapshot_sha256") or "").strip().lower()
                if not exp_sha or compute_file_sha256(cur_snap).lower() != exp_sha:
                    raise SyncCryptoError("GC bloccata: checksum snapshot corrente diverso dal manifest.")
                referenced.update(_extract_blob_ids_from_snapshot(
                    cur_snap, vault_key, app_id=app_id, env=active_env, vault_id=vault_id,
                    snapshot_id=str(manifest["snapshot_id"]),
                ))
            for hist_id in transport.list_history():
                hist_path = tmp_root / f"hist_{hist_id}.enc"
                transport.read_history_snapshot(hist_id, hist_path)
                referenced.update(_extract_blob_ids_from_snapshot(
                    hist_path, vault_key, app_id=app_id, env=active_env, vault_id=vault_id,
                    snapshot_id=history_object_id(hist_id),
                ))
        except (IntegrityError, TransportError) as exc:
            raise SyncCryptoError(f"GC bloccata per errore integrità/trasporto: {exc}") from exc

    all_blobs = transport.list_blobs()
    orphans: List[str] = []
    skipped_recent: List[str] = []
    for blob_id in sorted(all_blobs - referenced):
        age = transport.get_blob_age_seconds(blob_id)
        if age is not None and age < min_age_seconds:
            skipped_recent.append(blob_id)
            continue
        orphans.append(blob_id)

    deleted: List[str] = []
    if not dry_run:
        for blob_id in orphans:
            transport.delete_blob(blob_id)
            deleted.append(blob_id)

    return {
        "dry_run": dry_run, "total_blobs": len(all_blobs), "referenced_blobs": len(referenced),
        "orphans": orphans, "skipped_recent": skipped_recent, "deleted": deleted,
    }


def rotate_vault_secret(
    transport: SyncTransport,
    current_vault_key: bytes,
    *,
    new_kdf_mode: str,
    new_secret_value: Optional[str] = None,
    new_kdf_params: Optional[Dict[str, Any]] = None,
    app_id: str = APP_ID,
    env: Optional[str] = None,
) -> Tuple[Dict[str, Any], Optional[str]]:
    """Ruota passphrase/Recovery Key ricifrando solo sync_vault.json (zero ricifratura blob)."""
    active_env = env or get_env(ensure_data_dirs())
    vault = validate_vault_dict(transport.read_vault(), expected_app_id=app_id, expected_env=active_env)
    updated, new_rk = rewrap_vault_key(
        vault, current_vault_key,
        new_kdf_mode=new_kdf_mode, new_secret_value=new_secret_value, new_kdf_params=new_kdf_params,
    )
    transport.write_vault(updated)
    return updated, new_rk
