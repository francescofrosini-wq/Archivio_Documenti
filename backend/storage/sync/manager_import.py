"""Logica di importazione cifrata in staging (verifica integrità, anti-rollback, allegati e merge locale)."""

from __future__ import annotations

import sqlite3
import tempfile
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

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
    validate_vault_dict,
)
from backend.storage.sync.manager_helpers import (
    _SYNC_META_MATCH_FIELDS,
    ENC_OVERHEAD_BYTES,
    _apply_staged_files_with_rollback,
    _is_valid_hex64,
    _resolve_safe_archive_target,
    _rollback_applied_files,
    _validate_manifest_basics,
    _validate_strict_archive_rel_path,
)
from backend.storage.sync.state import (
    STATE_ALIGNED,
    STATE_CONFLICT,
    STATE_INCOMPATIBLE,
    STATE_PUSH_AVAILABLE,
    LocalSyncState,
    compute_db_content_hash,
    evaluate_alignment,
    load_local_sync_state,
    save_local_sync_state,
)
from backend.storage.sync.transport import (
    MAX_BLOB_ENC_BYTES,
    MAX_SNAPSHOT_ENC_BYTES,
    SyncTransport,
    TransportError,
    validate_blob_id,
)
from backend.version import SCHEMA_VERSION


def _import_encrypted_snapshot_locked(
    transport: SyncTransport,
    vault_key: bytes,
    *,
    device_id: str,
    app_id: str = APP_ID,
    env: Optional[str] = None,
    force_on_conflict: bool = False,
    allow_rollback: bool = False,
    prepare_staged_db_fn: Optional[Callable[[Path, Dict[str, str]], str]] = None,
) -> Dict[str, Any]:
    paths = ensure_data_dirs()
    active_env = env or get_env(paths)
    try:
        vault = validate_vault_dict(transport.read_vault(), expected_app_id=app_id, expected_env=active_env)
        vault_id = vault["vault_id"]
        manifest = transport.read_manifest()
        snap_exists = transport.snapshot_exists()
    except (VaultValidationError, TransportError, ValueError, OSError) as exc:
        return {"ok": False, "state": STATE_INCOMPATIBLE, "message": str(exc)}
    if manifest is None or not snap_exists:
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
    try:
        local_hash = compute_db_content_hash(paths.db_path) if paths.db_path.exists() else ""
    except (sqlite3.Error, OSError, ValueError) as exc:
        return {"ok": False, "state": STATE_INCOMPATIBLE, "message": f"Errore lettura database locale: {exc}"}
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
            snap_size = tmp_snap.stat().st_size
            if snap_size > MAX_SNAPSHOT_ENC_BYTES:
                return {"ok": False, "state": STATE_INCOMPATIBLE, "message": "Snapshot cifrato remoto supera il limite massimo consentito."}
            actual_snap_sha = compute_file_sha256(tmp_snap).lower()
        except (TransportError, OSError) as exc:
            return {"ok": False, "state": STATE_INCOMPATIBLE, "message": f"Errore lettura snapshot remoto: {exc}"}
        if actual_snap_sha != str(manifest.get("snapshot_sha256") or "").lower():
            return {"ok": False, "state": STATE_INCOMPATIBLE, "message": "Checksum snapshot cifrato non corrispondente al manifest."}

        try:
            bundle = decrypt_bytes(
                tmp_snap.read_bytes(), vault_key,
                app_id=app_id, env=active_env, vault_id=vault_id, kind="snapshot", object_id=snapshot_id,
            )
            sync_meta, db_bytes = unpack_snapshot_bundle(bundle)
        except (IntegrityError, SyncCryptoError, OSError, ValueError) as exc:
            return {"ok": False, "state": STATE_INCOMPATIBLE, "message": str(exc)}

        for field in _SYNC_META_MATCH_FIELDS:
            if sync_meta.get(field) != manifest.get(field):
                return {"ok": False, "state": STATE_INCOMPATIBLE, "message": f"Incoerenza sicurezza tra manifest e sync_meta cifrato sul campo '{field}'."}
        if not allow_rollback and local_state.last_revision > 0 and int(sync_meta["revision"]) < local_state.last_revision:
            return {"ok": False, "state": STATE_INCOMPATIBLE, "message": "Rollback non autorizzato rilevato in sync_meta."}

        staged_db = tmp_root / BUNDLE_DB_NAME
        staged_db.write_bytes(db_bytes)
        if int(sync_meta.get("schema_version") or 0) == SCHEMA_VERSION:
            try:
                actual_db_hash = compute_db_content_hash(staged_db).lower()
            except (sqlite3.Error, OSError, ValueError) as exc:
                return {"ok": False, "state": STATE_INCOMPATIBLE, "message": f"Database nello snapshot non valido: {exc}"}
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

        for entry in files_list:
            if not isinstance(entry, dict):
                return {"ok": False, "state": STATE_INCOMPATIBLE, "message": "Voce allegato non valida in sync_meta."}
            rel = _validate_strict_archive_rel_path(entry.get("rel_path"))
            exp_sha = str(entry.get("plaintext_sha256") or "").strip().lower()
            exp_size = entry.get("size_bytes")
            if exp_size is not None and (isinstance(exp_size, bool) or not isinstance(exp_size, int) or exp_size < 0):
                return {"ok": False, "state": STATE_INCOMPATIBLE, "message": f"Dimensione allegato non valida in sync_meta: {rel or '?'}."}
            if not rel or not _is_valid_hex64(exp_sha):
                return {"ok": False, "state": STATE_INCOMPATIBLE, "message": "Voce allegato o percorso non sicuro in sync_meta."}
            try:
                blob_id = validate_blob_id(str(entry.get("blob_id") or ""))
                expected_blob_id = compute_blob_id(vault_key, exp_sha)
            except (TransportError, SyncCryptoError, ValueError):
                return {"ok": False, "state": STATE_INCOMPATIBLE, "message": f"blob_id non valido in sync_meta: {rel}."}
            if blob_id != expected_blob_id:
                return {"ok": False, "state": STATE_INCOMPATIBLE, "message": f"blob_id incoerente con HMAC del file: {rel}."}
            target_check = _resolve_safe_archive_target(paths.archive_dir, rel)
            if target_check is None:
                return {"ok": False, "state": STATE_INCOMPATIBLE, "message": f"Percorso allegato non sicuro: {rel}."}
            if target_check.exists():
                if not target_check.is_file():
                    return {"ok": False, "state": STATE_INCOMPATIBLE, "message": f"Percorso allegato in conflitto con una cartella: {rel}."}
                try:
                    if compute_file_sha256(target_check).lower() == exp_sha:
                        continue
                except OSError as exc:
                    return {"ok": False, "state": STATE_INCOMPATIBLE, "message": f"Errore verifica allegato locale '{rel}': {exc}"}
            tmp_enc = tmp_root / f"{blob_id}.enc"
            try:
                transport.read_blob(blob_id, tmp_enc)
                enc_size = tmp_enc.stat().st_size
                if enc_size > MAX_BLOB_ENC_BYTES:
                    return {"ok": False, "state": STATE_INCOMPATIBLE, "message": f"Allegato cifrato troppo grande: {rel}."}
                if exp_size is not None and enc_size != exp_size + ENC_OVERHEAD_BYTES:
                    return {"ok": False, "state": STATE_INCOMPATIBLE, "message": f"Dimensione allegato cifrato incoerente prima della decrittazione: {rel}."}
                plain = decrypt_bytes(
                    tmp_enc.read_bytes(), vault_key,
                    app_id=app_id, env=active_env, vault_id=vault_id, kind="blob", object_id=blob_id,
                )
            except (TransportError, IntegrityError, SyncCryptoError, OSError) as exc:
                return {"ok": False, "state": STATE_INCOMPATIBLE, "message": f"Errore lettura/decrittazione allegato '{rel}': {exc}"}
            if exp_size is not None and len(plain) != exp_size:
                return {"ok": False, "state": STATE_INCOMPATIBLE, "message": f"Dimensione allegato incoerente dopo decrittazione: {rel}."}
            if compute_bytes_sha256(plain).lower() != exp_sha:
                return {"ok": False, "state": STATE_INCOMPATIBLE, "message": f"Integrità allegato fallita dopo decrittazione: {rel}."}
            tmp_plain = tmp_root / f"plain_{blob_id[:16]}"
            try:
                tmp_plain.write_bytes(plain)
            except OSError as exc:
                return {"ok": False, "state": STATE_INCOMPATIBLE, "message": f"Errore scrittura temporanea allegato '{rel}': {exc}"}
            staged_files.append((rel, tmp_plain))

        # Ordine sicuro: prima valida/migra e controlla integrity_check del DB in staging (zero tocchi su file live)
        local_rules = list_rules(only_active=False) if paths.db_path.exists() else []
        local_templates = list_templates(only_approved=False) if paths.db_path.exists() else []
        local_settings = snapshot_local_only_settings() if paths.db_path.exists() else {}
        do_prepare = prepare_staged_db_fn or prepare_staged_db
        try:
            post_migration_hash = do_prepare(staged_db, local_settings)
        except Exception as exc:
            return {
                "ok": False,
                "state": STATE_INCOMPATIBLE,
                "message": f"Snapshot decrittato non valido o migrazione fallita in staging: {exc}",
            }

        # Solo dopo che il DB staging ha passato migrazione e integrity_check si creano backup e si scrivono i file live
        try:
            backup = create_db_backup(keep=15, reason="pre_enc_sync_import")
            if paths.db_path.exists():
                export_rules_snapshot_file(reason="pre_enc_sync_import", keep=30)
        except (sqlite3.Error, OSError, RuntimeError, ValueError) as exc:
            return {
                "ok": False,
                "state": STATE_INCOMPATIBLE,
                "message": f"Backup preventivo pre-import fallito (nessun file live modificato): {exc}",
            }

        applied_files: List[Tuple[Path, Optional[Path]]] = []
        try:
            restored_files, applied_files = _apply_staged_files_with_rollback(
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
                "message": f"Applicazione snapshot fallita ({rb_note}): {exc}",
            }
        except (TransportError, OSError, sqlite3.Error, RuntimeError, ValueError) as exc:
            files_ok = _rollback_applied_files(applied_files)
            files_note = (
                "file live ripristinati"
                if files_ok
                else "ATTENZIONE: alcuni allegati PDF non sono stati ripristinati (possibile file aperto)"
            )
            return {
                "ok": False,
                "state": STATE_INCOMPATIBLE,
                "message": f"Applicazione snapshot fallita (DB live non modificato, {files_note}): {exc}",
            }

    try:
        save_local_sync_state(LocalSyncState(
            vault_id=vault_id, env=active_env, last_snapshot_id=snapshot_id,
            last_parent_snapshot_id=str(sync_meta.get("parent_snapshot_id") or ""),
            last_revision=int(sync_meta["revision"]), last_db_content_hash=post_migration_hash.lower(),
            last_utc=str(sync_meta["created_at_utc"]),
        ))
        post_hash = compute_db_content_hash(paths.db_path)
    except (sqlite3.Error, OSError, ValueError) as exc:
        bak_name = backup.name if backup else "N/D"
        return {
            "ok": False,
            "state": STATE_INCOMPATIBLE,
            "message": f"Snapshot applicato, ma aggiornamento stato locale fallito (backup disponibile: {bak_name}): {exc}",
        }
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
