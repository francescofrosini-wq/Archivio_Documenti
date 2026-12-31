"""Operazioni di manutenzione Sync cifrato: rollback storico, GC blob orfani e rotazione chiave vault."""

from __future__ import annotations

import json
import sqlite3
import tempfile
import uuid
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple

from backend.config import APP_ID, ensure_data_dirs, get_env
from backend.domain.rules_engine import export_rules_snapshot_file, list_rules
from backend.storage.database import add_log, create_db_backup, list_templates
from backend.storage.file_archive import compute_bytes_sha256, compute_file_sha256
from backend.storage.sync.bundle import (
    BUNDLE_DB_NAME,
    CommitMergeError,
    commit_staged_db_and_merge,
    prepare_staged_db,
    snapshot_local_only_settings,
    unpack_snapshot_bundle,
)
from backend.storage.sync.crypto import (
    IntegrityError,
    SyncCryptoError,
    VaultValidationError,
    compute_blob_id,
    decrypt_bytes,
    rewrap_vault_key,
    validate_vault_dict,
)
from backend.storage.sync.manager_helpers import (
    _BUSY_MESSAGE,
    ENC_OVERHEAD_BYTES,
    SYNC_OP_LOCK,
    _apply_staged_files_with_rollback,
    _extract_blob_ids_from_snapshot,
    _is_positive_int,
    _is_valid_hex64,
    _resolve_safe_archive_target,
    _rollback_applied_files,
    _validate_manifest_basics,
    _validate_strict_archive_rel_path,
)
from backend.storage.sync.state import (
    STATE_INCOMPATIBLE,
    STATE_PULL_AVAILABLE,
    LocalSyncState,
    compute_db_content_hash,
    evaluate_alignment,
    save_local_sync_state,
)
from backend.storage.sync.transport import (
    MAX_BLOB_ENC_BYTES,
    MAX_SNAPSHOT_ENC_BYTES,
    SyncTransport,
    TransportError,
    history_object_id,
    validate_blob_id,
    write_bytes_atomic,
)
from backend.version import SCHEMA_VERSION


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
            if tmp_snap.stat().st_size > MAX_SNAPSHOT_ENC_BYTES:
                return {"ok": False, "state": STATE_INCOMPATIBLE, "message": "Snapshot storico supera la dimensione massima consentita."}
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
            for entry in files_list:
                if not isinstance(entry, dict):
                    return {"ok": False, "state": STATE_INCOMPATIBLE, "message": "Voce allegato storica non valida."}
                rel = _validate_strict_archive_rel_path(entry.get("rel_path"))
                exp_sha = str(entry.get("plaintext_sha256") or "").strip().lower()
                exp_size = entry.get("size_bytes")
                if exp_size is not None and (isinstance(exp_size, bool) or not isinstance(exp_size, int) or exp_size < 0):
                    return {"ok": False, "state": STATE_INCOMPATIBLE, "message": f"Dimensione allegato storico non valida: {rel or '?'}."}
                if not rel or not _is_valid_hex64(exp_sha):
                    return {"ok": False, "state": STATE_INCOMPATIBLE, "message": f"Allegato storico non valido: {rel or '?'}."}
                blob_id = validate_blob_id(str(entry.get("blob_id") or ""))
                if blob_id != compute_blob_id(vault_key, exp_sha):
                    return {"ok": False, "state": STATE_INCOMPATIBLE, "message": f"Allegato storico non valido: {rel}."}
                target = _resolve_safe_archive_target(paths.archive_dir, rel)
                if target is None or (target.exists() and not target.is_file()):
                    return {"ok": False, "state": STATE_INCOMPATIBLE, "message": f"Percorso allegato storico non sicuro: {rel}."}
                if target.exists() and compute_file_sha256(target).lower() == exp_sha:
                    continue
                tmp_enc = tmp_root / f"{blob_id}.enc"
                transport.read_blob(blob_id, tmp_enc)
                enc_size = tmp_enc.stat().st_size
                if enc_size > MAX_BLOB_ENC_BYTES:
                    return {"ok": False, "state": STATE_INCOMPATIBLE, "message": f"Allegato storico cifrato troppo grande: {rel}."}
                if exp_size is not None and enc_size != exp_size + ENC_OVERHEAD_BYTES:
                    return {"ok": False, "state": STATE_INCOMPATIBLE, "message": f"Dimensione allegato storico cifrato incoerente: {rel}."}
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
            applied_files: List[Tuple[Path, Optional[Path]]] = []
            try:
                _cnt, applied_files = _apply_staged_files_with_rollback(
                    paths.archive_dir, staged_files, tmp_root, device_id
                )
                merge_res = commit_staged_db_and_merge(
                    staged_db,
                    local_rules,
                    local_templates,
                    local_settings,
                    rollback_backup_path=backup,
                )
            except CommitMergeError as exc:
                files_ok = _rollback_applied_files(applied_files)
                files_note = (
                    "file live ripristinati"
                    if files_ok
                    else "ATTENZIONE: alcuni allegati PDF non sono stati ripristinati (possibile file aperto)"
                )
                if exc.db_restored:
                    rb_note = (
                        "file e DB live ripristinati dal backup preventivo"
                        if files_ok
                        else f"DB live ripristinato dal backup preventivo, ma {files_note}"
                    )
                elif exc.db_swapped:
                    bak_name = backup.name if backup else "N/D"
                    rb_note = f"{files_note}, ma rollback automatico del DB non riuscito: recupera dal backup '{bak_name}'"
                else:
                    rb_note = f"DB live non modificato, {files_note}"
                return {
                    "ok": False,
                    "state": STATE_INCOMPATIBLE,
                    "message": f"Rollback storico fallito ({rb_note}): {exc}",
                }
            except Exception:
                _rollback_applied_files(applied_files)
                raise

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
        except (TransportError, ValueError, sqlite3.Error, OSError):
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
    except (VaultValidationError, TransportError, IntegrityError, SyncCryptoError, RuntimeError, ValueError, OSError, sqlite3.Error) as exc:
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
    lock_already_held: bool = False,
) -> Dict[str, Any]:
    """Individua (e rimuove solo con dry_run=False) blob orfani non usati né da snapshot né da history/."""
    acquired = False
    if not lock_already_held:
        if not SYNC_OP_LOCK.acquire(blocking=False):
            raise SyncCryptoError(_BUSY_MESSAGE)
        acquired = True
    try:
        paths = ensure_data_dirs()
        active_env = env or get_env(paths)
        vault = validate_vault_dict(transport.read_vault(), expected_app_id=app_id, expected_env=active_env)
        vault_id = vault["vault_id"]
        manifest = transport.read_manifest()
        snap_exists = transport.snapshot_exists()
        if bool(manifest is not None) != snap_exists:
            raise SyncCryptoError(
                "GC bloccata: stato remoto incoerente (manifest e sync_snapshot.enc disallineati). "
                "Attendi la fine della sincronizzazione cloud."
            )
        referenced: Set[str] = set()

        with tempfile.TemporaryDirectory(prefix="enc_sync_gc_", dir=str(paths.backup_dir)) as tmp_dir:
            tmp_root = Path(tmp_dir)
            try:
                if manifest is not None and snap_exists:
                    manifest_err = _validate_manifest_basics(
                        manifest, vault_id=vault_id, env=active_env, app_id=app_id, vault_key=vault_key
                    )
                    if manifest_err:
                        raise SyncCryptoError(f"GC bloccata: {manifest_err}")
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
            except (IntegrityError, TransportError, OSError) as exc:
                raise SyncCryptoError(f"GC bloccata per errore integrità/trasporto: {exc}") from exc

        safe_min_age = max(0, int(min_age_seconds))
        all_blobs = transport.list_blobs()
        orphans: List[str] = []
        skipped_recent: List[str] = []
        for blob_id in sorted(all_blobs - referenced):
            age = transport.get_blob_age_seconds(blob_id)
            if age is not None and age < safe_min_age:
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
    finally:
        if acquired:
            SYNC_OP_LOCK.release()


def rotate_vault_secret(
    transport: SyncTransport,
    current_vault_key: bytes,
    *,
    new_kdf_mode: str,
    new_secret_value: Optional[str] = None,
    new_kdf_params: Optional[Dict[str, Any]] = None,
    app_id: str = APP_ID,
    env: Optional[str] = None,
    lock_already_held: bool = False,
) -> Tuple[Dict[str, Any], Optional[str]]:
    """Ruota passphrase/Recovery Key ricifrando solo sync_vault.json (backup locale + lock + verifica key_check)."""
    acquired = False
    if not lock_already_held:
        if not SYNC_OP_LOCK.acquire(blocking=False):
            raise SyncCryptoError(_BUSY_MESSAGE)
        acquired = True
    try:
        paths = ensure_data_dirs()
        active_env = env or get_env(paths)
        vault = validate_vault_dict(transport.read_vault(), expected_app_id=app_id, expected_env=active_env)
        updated, new_rk = rewrap_vault_key(
            vault, current_vault_key,
            new_kdf_mode=new_kdf_mode, new_secret_value=new_secret_value, new_kdf_params=new_kdf_params,
        )
        backup_path = paths.backup_dir / f"sync_vault_pre_rotate_{uuid.uuid4().hex[:8]}.json"
        write_bytes_atomic(
            backup_path,
            json.dumps(vault, ensure_ascii=False, indent=2).encode("utf-8"),
            device_tag="rotate",
        )
        transport.write_vault(updated)
        add_log(
            "INFO",
            "SYNC_ENC",
            f"Chiave vault ruotata ({new_kdf_mode}, backup locale: {backup_path.name}).",
        )
        return updated, new_rk
    finally:
        if acquired:
            SYNC_OP_LOCK.release()
