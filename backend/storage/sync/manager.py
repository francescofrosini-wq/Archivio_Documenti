"""Orchestrazione Sync cifrato Zero-Knowledge: stato 5 stati, export e import in staging."""

from __future__ import annotations

import sqlite3
import tempfile
import uuid
from pathlib import Path
from typing import Any, Dict, List, Optional

from backend.config import APP_ID, ensure_data_dirs, get_env
from backend.domain.rules_engine import export_rules_snapshot_file
from backend.storage.database import add_log, create_db_backup
from backend.storage.file_archive import compute_bytes_sha256, compute_file_sha256
from backend.storage.sync.bundle import (
    collect_referenced_files,
    create_sanitized_db_and_hash,
    pack_snapshot_bundle,
    prepare_staged_db,
)
from backend.storage.sync.crypto import (
    SyncCryptoError,
    VaultValidationError,
    compute_blob_id,
    compute_manifest_mac,
    encrypt_bytes,
    validate_vault_dict,
)
from backend.storage.sync.manager_helpers import (  # noqa: F401
    _BUSY_MESSAGE,
    _SYNC_META_MATCH_FIELDS,
    ENC_OVERHEAD_BYTES,
    MANIFEST_VERSION,
    SYNC_OP_LOCK,
    _extract_blob_ids_from_snapshot,
    _is_positive_int,
    _validate_manifest_basics,
    _validate_strict_archive_rel_path,
)
from backend.storage.sync.manager_import import _import_encrypted_snapshot_locked
from backend.storage.sync.manager_maintenance import (  # noqa: F401
    garbage_collect_blobs,
    restore_history_snapshot,
    rotate_vault_secret,
)
from backend.storage.sync.state import (
    STATE_ALIGNED,
    STATE_CONFLICT,
    STATE_INCOMPATIBLE,
    STATE_PULL_AVAILABLE,
    LocalSyncState,
    compute_db_content_hash,
    evaluate_alignment,
    load_local_sync_state,
    save_local_sync_state,
    utc_now_iso,
)
from backend.storage.sync.transport import (
    MAX_BLOB_ENC_BYTES,
    MAX_SNAPSHOT_ENC_BYTES,
    SyncTransport,
    TransportError,
    format_history_id,
)
from backend.version import APP_VERSION, SCHEMA_VERSION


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
    try:
        local_hash = compute_db_content_hash(paths.db_path) if paths.db_path.exists() else ""
    except (sqlite3.Error, OSError, ValueError) as exc:
        return {
            "configured": True,
            "vault_present": True,
            "state": STATE_INCOMPATIBLE,
            "incompatible": True,
            "message": f"Impossibile leggere il database locale per verificare lo stato Sync: {exc}",
        }

    try:
        manifest = transport.read_manifest()
    except Exception as exc:
        return {
            "configured": True,
            "vault_present": True,
            "state": STATE_INCOMPATIBLE,
            "message": f"Manifest ancora in trasferimento o illeggibile: {exc}",
        }

    try:
        snap_exists = transport.snapshot_exists()
    except (TransportError, OSError) as exc:
        return {
            "configured": True,
            "vault_present": True,
            "vault_id": vault_id,
            "env": active_env,
            "state": STATE_INCOMPATIBLE,
            "incompatible": True,
            "message": f"Impossibile verificare lo snapshot remoto: {exc}",
        }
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
            except (TransportError, OSError) as exc:
                return {"configured": True, "vault_present": True, "state": STATE_INCOMPATIBLE, "incompatible": True, "message": str(exc)}

        expected_sha = str(manifest.get("snapshot_sha256") or "").strip().lower()
        if not expected_sha or actual_sha != expected_sha:
            rem_rev = int(manifest.get("revision") or 0)
            rem_schema = int(manifest.get("schema_version") or 0)
            recoverable = (
                rem_schema <= SCHEMA_VERSION
                and local_state.last_revision > 0
                and rem_rev <= local_state.last_revision
            )
            return {
                "configured": True, "vault_present": True, "vault_id": vault_id, "env": active_env,
                "state": STATE_INCOMPATIBLE, "incompatible": True,
                "snapshot_mismatch_recoverable": recoverable,
                "remote_revision": manifest.get("revision"),
                "remote_snapshot_id": manifest.get("snapshot_id"),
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
    recovering_mismatch = bool(status.get("snapshot_mismatch_recoverable") and force_on_conflict)
    if status["state"] == STATE_INCOMPATIBLE and not recovering_mismatch:
        return {"ok": False, "state": STATE_INCOMPATIBLE, "message": status["message"]}
    if status["state"] in (STATE_CONFLICT, STATE_PULL_AVAILABLE) and not force_on_conflict:
        return {
            "ok": False,
            "state": status["state"],
            "conflict": status["state"] == STATE_CONFLICT,
            "message": "Export bloccato: il remoto ha modifiche non ancora ricevute. Esegui prima 'Ricevi aggiornamenti' oppure conferma sovrascrittura.",
        }

    try:
        backup = create_db_backup(keep=15, reason="pre_enc_sync_export")
        export_rules_snapshot_file(reason="enc_sync_export", keep=30)
    except (sqlite3.Error, OSError, RuntimeError, ValueError) as exc:
        return {"ok": False, "state": STATE_INCOMPATIBLE, "message": f"Backup preventivo pre-export fallito: {exc}"}

    local_state = load_local_sync_state()
    initial_remote_snap_id = status.get("remote_snapshot_id")
    parent_id = initial_remote_snap_id or (local_state.last_snapshot_id or None)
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
            max_plain_blob_bytes = max(0, MAX_BLOB_ENC_BYTES - ENC_OVERHEAD_BYTES)

            for item in ref_files:
                blob_id = compute_blob_id(vault_key, item["plaintext_sha256"])
                if blob_id not in existing_blobs:
                    src_size = item["src_path"].stat().st_size
                    if src_size > max_plain_blob_bytes:
                        raise RuntimeError(f"Allegato troppo grande per export cifrato: {item['rel_path']} ({src_size} B).")
                    plain_bytes = item["src_path"].read_bytes()
                    if compute_bytes_sha256(plain_bytes).lower() != item["plaintext_sha256"]:
                        raise RuntimeError(f"Allegato modificato durante l'export (TOCTOU): {item['rel_path']}. Riprova.")
                    enc_bytes = encrypt_bytes(
                        plain_bytes, vault_key,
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

            # Ricontrollo anti-race multi-PC prima di sovrascrivere snapshot e manifest
            latest_manifest = transport.read_manifest()
            latest_snap_id = latest_manifest.get("snapshot_id") if isinstance(latest_manifest, dict) else None
            if latest_snap_id != initial_remote_snap_id:
                return {
                    "ok": False,
                    "state": STATE_CONFLICT,
                    "conflict": True,
                    "message": "Export annullato: l'altro PC ha pubblicato un nuovo aggiornamento durante il caricamento. Esegui prima 'Verifica ora' / 'Ricevi aggiornamenti'.",
                }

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
            if len(enc_snapshot) > MAX_SNAPSHOT_ENC_BYTES:
                raise RuntimeError("Snapshot cifrato supera la dimensione massima consentita.")
            tmp_snap = tmp_root / "sync_snapshot.enc"
            tmp_snap.write_bytes(enc_snapshot)
            snap_sha = compute_bytes_sha256(enc_snapshot).lower()

            prev_snap_backup: Optional[Path] = None
            had_remote_snap = True
            try:
                had_remote_snap = transport.snapshot_exists()
            except (TransportError, OSError):
                had_remote_snap = True
            if not recovering_mismatch and had_remote_snap:
                candidate_prev = tmp_root / "prev_remote_snapshot.enc"
                try:
                    transport.read_snapshot(candidate_prev)
                    prev_snap_backup = candidate_prev
                except (TransportError, OSError):
                    prev_snap_backup = None

            manifest_body: Dict[str, Any] = {
                "manifest_version": MANIFEST_VERSION, "app_id": app_id, "app_version": APP_VERSION,
                "schema_version": SCHEMA_VERSION, "env": active_env, "vault_id": vault_id,
                "device_id": device_id, "snapshot_id": snapshot_id, "parent_snapshot_id": parent_id,
                "revision": revision, "created_at_utc": created_utc, "snapshot_sha256": snap_sha,
                "db_content_hash": db_content_hash, "blobs_count": len(meta_files),
            }
            manifest_body["manifest_mac"] = compute_manifest_mac(manifest_body, vault_key)

            transport.write_snapshot(tmp_snap)
            try:
                transport.archive_snapshot_history(format_history_id(revision, snapshot_id), tmp_snap)
                transport.write_manifest(manifest_body)
            except Exception:
                # Rollback best-effort del vecchio snapshot remoto (o rimozione se era il primo export) per evitare deadlock
                if prev_snap_backup is not None and prev_snap_backup.exists():
                    try:
                        transport.write_snapshot(prev_snap_backup)
                    except (TransportError, OSError):
                        pass
                elif not had_remote_snap:
                    try:
                        transport.delete_snapshot()
                    except (TransportError, OSError):
                        pass
                raise
    except (TransportError, VaultValidationError, SyncCryptoError, sqlite3.Error, RuntimeError, ValueError, OSError) as exc:
        return {"ok": False, "state": STATE_INCOMPATIBLE, "message": f"Export cifrato fallito: {exc}"}

    try:
        transport.prune_history(keep=keep_history)
    except TransportError as exc:
        add_log("WARN", "SYNC_ENC", f"Pulizia storico history/ saltata dopo export rev #{revision}: {exc}")

    try:
        save_local_sync_state(LocalSyncState(
            vault_id=vault_id, env=active_env, last_snapshot_id=snapshot_id,
            last_parent_snapshot_id=parent_id or "", last_revision=revision,
            last_db_content_hash=db_content_hash, last_utc=created_utc,
        ))
    except (sqlite3.Error, OSError, ValueError) as exc:
        bak_name = backup.name if backup else "N/D"
        err_msg = (
            f"Revisione #{revision} già pubblicata nella cartella Sync, ma aggiornamento stato locale "
            f"fallito (backup: {bak_name}): {exc}. Esegui 'Verifica ora' prima di un nuovo invio."
        )
        add_log("WARN", "SYNC_ENC", err_msg)
        return {
            "ok": False,
            "state": STATE_INCOMPATIBLE,
            "published": True,
            "snapshot_id": snapshot_id,
            "revision": revision,
            "backup": backup.name if backup else None,
            "message": err_msg,
        }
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
            prepare_staged_db_fn=prepare_staged_db,
        )
    finally:
        SYNC_OP_LOCK.release()
