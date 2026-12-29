"""Sync sicuro tra 2 PC su reti diverse via cartella cloud (Dropbox/OneDrive/Drive) con controllo versione e segreti esclusi."""

import json
import os
import shutil
import socket
import sqlite3
import tempfile
import uuid
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List

from backend.config import (
    SYNC_DB_FILENAME,
    SYNC_MANIFEST_FILENAME,
    SYNC_SETTINGS_FILENAME,
    ensure_data_dirs,
    get_paths,
)
from backend.domain.rules_engine import export_rules_snapshot_file, import_rules_merge, list_rules
from backend.storage.database import (
    add_log,
    create_db_backup,
    get_conn,
    get_setting,
    init_db,
    list_templates,
    set_setting,
    upsert_template,
)
from backend.storage.file_archive import compute_file_sha256
from backend.storage.secrets_dpapi import LOCAL_ONLY_SETTING_KEYS
from backend.version import APP_VERSION, SCHEMA_VERSION

SYNC_ALLOWED_COMPANY_SETTINGS = ("azienda_nome", "azienda_piva", "azienda_alias")
SYNC_ARCHIVE_EXTENSIONS = ("*.pdf", "*.xml", "*.p7m")


def get_sync_folder() -> str:
    """Restituisce il percorso locale della cartella Sync condivisa configurata su questo PC."""
    return get_setting("sync_folder").strip()


def set_sync_folder(folder: str) -> str:
    """Salva il percorso locale della cartella Sync condivisa su questo PC."""
    clean = str(folder or "").strip()
    set_setting("sync_folder", clean)
    return clean


def get_device_id() -> str:
    """Restituisce un identificativo stabile di questo PC (creato la prima volta e mai sincronizzato)."""
    dev_id = get_setting("device_id").strip()
    if not dev_id:
        host = os.environ.get("COMPUTERNAME") or socket.gethostname() or "PC"
        dev_id = f"{host}-{uuid.uuid4().hex[:8]}"
        set_setting("device_id", dev_id)
    return dev_id


def _get_hostname() -> str:
    return os.environ.get("COMPUTERNAME") or socket.gethostname() or "PC"


def _read_last_sync_epoch() -> float:
    raw = get_setting("last_sync_epoch").strip()
    try:
        return float(raw) if raw else 0.0
    except ValueError:
        return 0.0


def _write_json_atomic(path: Path, payload: Dict[str, Any]) -> None:
    tmp = path.parent / f".{path.name}.tmp"
    tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(str(tmp), str(path))


def _get_local_db_mtime(db_path: Path) -> float:
    ts = db_path.stat().st_mtime if db_path.exists() else 0.0
    wal_path = db_path.parent / f"{db_path.name}-wal"
    if wal_path.exists():
        try:
            ts = max(ts, wal_path.stat().st_mtime)
        except OSError:
            pass
    return ts


def check_sync_status() -> Dict[str, Any]:
    """Analizza il manifest remoto verificando novità, compatibilità schema, checksum e potenziali conflitti."""
    folder = get_sync_folder()
    if not folder:
        return {
            "configured": False,
            "remote_newer": False,
            "remote_schema_newer": False,
            "checksum_valid": True,
            "conflict_risk": False,
            "manifest_present": False,
            "message": "Nessuna cartella Sync configurata.",
        }

    sync_dir = Path(folder)
    manifest_file = sync_dir / SYNC_MANIFEST_FILENAME
    db_remote = sync_dir / SYNC_DB_FILENAME
    if not db_remote.exists() and not manifest_file.exists():
        return {
            "configured": True,
            "remote_newer": False,
            "remote_schema_newer": False,
            "checksum_valid": True,
            "conflict_risk": False,
            "manifest_present": False,
            "message": "Nessuno snapshot remoto trovato nella cartella Sync.",
        }
    if db_remote.exists() and not manifest_file.exists():
        return {
            "configured": True,
            "remote_newer": False,
            "remote_schema_newer": False,
            "checksum_valid": False,
            "conflict_risk": False,
            "manifest_present": False,
            "message": "Manifest di sincronizzazione assente o ancora in trasferimento cloud. Attendi la fine della sincronizzazione.",
        }
    if not db_remote.exists():
        return {
            "configured": True,
            "remote_newer": False,
            "remote_schema_newer": False,
            "checksum_valid": False,
            "conflict_risk": False,
            "manifest_present": True,
            "message": "Archivio remoto mancante o ancora in trasferimento cloud.",
        }

    try:
        manifest = json.loads(manifest_file.read_text(encoding="utf-8"))
        remote_ts = float(manifest.get("timestamp_epoch") or 0.0)
        remote_schema = int(manifest.get("schema_version") or 0)
        remote_app = str(manifest.get("app_version") or "")
        remote_dev = str(manifest.get("device_id") or "")
        expected_sha = str(manifest.get("db_sha256") or "").strip().lower()
        actual_sha = compute_file_sha256(db_remote).lower()
        checksum_valid = bool(expected_sha) and (expected_sha == actual_sha)

        paths = get_paths()
        local_ts = _get_local_db_mtime(paths.db_path)
        last_sync_ts = _read_last_sync_epoch()
        local_dev = get_device_id()

        remote_schema_newer = remote_schema > SCHEMA_VERSION
        remote_newer = remote_ts > max(last_sync_ts, local_ts) + 2.0 or (
            remote_dev != local_dev and remote_ts > (last_sync_ts + 2.0)
        )
        local_modified_since_sync = last_sync_ts > 0 and local_ts > (last_sync_ts + 2.0)
        conflict_risk = bool(remote_newer and local_modified_since_sync and remote_dev and remote_dev != local_dev)

        if not checksum_valid:
            msg = "Snapshot remoto incompleto o ancora in sincronizzazione cloud (verifica integrità non superata)."
        elif remote_schema_newer:
            msg = (
                f"Il PC remoto usa una versione più recente (app {remote_app}, schema {remote_schema} > locale {SCHEMA_VERSION}). "
                f"Aggiorna prima questo PC con il file di installazione {remote_app}."
            )
        elif conflict_risk:
            msg = "Attenzione: rilevate modifiche sia su questo PC sia sul PC remoto dall'ultimo sync."
        elif remote_newer:
            msg = f"Disponibile uno snapshot più recente da {manifest.get('host') or 'PC remoto'} ({manifest.get('created_at')})."
        else:
            msg = "Archivio locale allineato con la cartella Sync."

        return {
            "configured": True,
            "remote_newer": remote_newer,
            "remote_schema_newer": remote_schema_newer,
            "checksum_valid": checksum_valid,
            "conflict_risk": conflict_risk,
            "manifest_present": True,
            "remote_app_version": remote_app,
            "remote_schema_version": remote_schema,
            "remote_host": manifest.get("host"),
            "remote_device_id": remote_dev,
            "remote_created_at": manifest.get("created_at"),
            "message": msg,
        }
    except Exception as exc:
        return {
            "configured": True,
            "remote_newer": False,
            "remote_schema_newer": False,
            "checksum_valid": False,
            "conflict_risk": False,
            "manifest_present": False,
            "message": f"Errore lettura manifest Sync: {exc}",
        }


def _create_sanitized_export_db(src_db: Path, target_db: Path) -> str:
    """Crea una copia SQLite verificata rimuovendo TUTTI i segreti DPAPI e impostazioni specifiche del PC."""
    with tempfile.TemporaryDirectory(prefix="sync_export_stage_", dir=str(get_paths().backup_dir)) as tmp_dir:
        staged = Path(tmp_dir) / "export_clean.db"
        src = sqlite3.connect(str(src_db), timeout=10.0)
        dst = sqlite3.connect(str(staged), timeout=10.0)
        try:
            src.backup(dst)
        finally:
            dst.close()
            src.close()

        clean_conn = sqlite3.connect(str(staged), timeout=10.0, isolation_level=None)
        try:
            clean_conn.execute("PRAGMA secure_delete = ON;")
            clean_conn.execute("BEGIN IMMEDIATE;")
            placeholders = ",".join("?" for _ in LOCAL_ONLY_SETTING_KEYS)
            clean_conn.execute(
                f"DELETE FROM impostazioni WHERE chiave IN ({placeholders})",
                tuple(LOCAL_ONLY_SETTING_KEYS),
            )
            clean_conn.execute("COMMIT;")
            # VACUUM rimuove fisicamente eventuali byte residui nella freelist prima dell'export cloud
            clean_conn.execute("VACUUM;")
            ic = clean_conn.execute("PRAGMA integrity_check;").fetchall()
            if ic != [("ok",)]:
                raise RuntimeError(f"Snapshot export corrotto in staging: {ic}")
        finally:
            clean_conn.close()

        tmp_dest = target_db.parent / f".{target_db.name}.tmp"
        shutil.copy2(str(staged), str(tmp_dest))
        os.replace(str(tmp_dest), str(target_db))
        return compute_file_sha256(target_db)


def export_sync_snapshot(include_settings: bool = False) -> Dict[str, Any]:
    """Esporta snapshot DB sanificato (zero segreti DPAPI), file archiviati e manifest verificato nella cartella Sync."""
    paths = ensure_data_dirs()
    folder = get_sync_folder()
    if not folder:
        return {
            "ok": False,
            "skipped": True,
            "backup": None,
            "message": "Nessuna cartella Sync configurata.",
        }
    backup = create_db_backup(keep=15, reason="pre_sync_export")

    sync_dir = Path(folder)
    sync_dir.mkdir(parents=True, exist_ok=True)
    export_rules_snapshot_file(reason="sync_export", keep=30)

    db_remote = sync_dir / SYNC_DB_FILENAME
    db_sha = _create_sanitized_export_db(paths.db_path, db_remote)

    settings_exported = False
    if include_settings:
        with get_conn() as conn:
            placeholders = ",".join("?" for _ in SYNC_ALLOWED_COMPANY_SETTINGS)
            rows = conn.execute(
                f"SELECT chiave, valore FROM impostazioni WHERE chiave IN ({placeholders})",
                tuple(SYNC_ALLOWED_COMPANY_SETTINGS),
            ).fetchall()
            cfg = {str(r["chiave"]): str(r["valore"] or "") for r in rows}
        _write_json_atomic(sync_dir / SYNC_SETTINGS_FILENAME, cfg)
        settings_exported = True

    remote_archive = sync_dir / "archivio_documenti"
    copied_files = 0
    if paths.archive_dir.exists():
        for pattern in SYNC_ARCHIVE_EXTENSIONS:
            for f in paths.archive_dir.rglob(pattern):
                if f.is_file():
                    rel = f.relative_to(paths.archive_dir)
                    dst_f = remote_archive / rel
                    if not dst_f.exists() or f.stat().st_size != dst_f.stat().st_size:
                        dst_f.parent.mkdir(parents=True, exist_ok=True)
                        tmp_f = dst_f.parent / f".{dst_f.name}.tmp"
                        shutil.copy2(str(f), str(tmp_f))
                        os.replace(str(tmp_f), str(dst_f))
                        copied_files += 1

    with get_conn() as conn:
        docs_count = int(
            conn.execute("SELECT COUNT(*) FROM documenti WHERE COALESCE(deleted_at, '') = ''").fetchone()[0]
        )

    now = datetime.now()
    manifest = {
        "app_version": APP_VERSION,
        "schema_version": SCHEMA_VERSION,
        "device_id": get_device_id(),
        "host": _get_hostname(),
        "created_at": now.isoformat(timespec="seconds"),
        "timestamp_epoch": now.timestamp(),
        "db_sha256": db_sha,
        "documents_count": docs_count,
        "copied_files": copied_files,
        "settings_exported": settings_exported,
    }
    _write_json_atomic(sync_dir / SYNC_MANIFEST_FILENAME, manifest)

    msg = f"Sync esportato ({copied_files} file aggiornati, {docs_count} documenti, integrità verificata)."
    add_log("INFO", "SYNC", msg)
    set_setting("last_sync_epoch", str(datetime.now().timestamp()))
    return {
        "ok": True,
        "backup": backup.name if backup else None,
        "copied_files": copied_files,
        "documents_count": docs_count,
        "db_sha256": db_sha,
        "settings_exported": settings_exported,
        "message": msg,
    }


def _snapshot_local_only_settings() -> Dict[str, str]:
    saved: Dict[str, str] = {}
    for key in LOCAL_ONLY_SETTING_KEYS:
        val = get_setting(key)
        if val:
            saved[key] = val
    return saved


def _restore_local_only_settings(saved: Dict[str, str]) -> None:
    for key, val in saved.items():
        set_setting(key, val)


def _apply_sync_db_with_staging(
    source_db_path: Path,
    local_rules: List[Dict[str, Any]],
    local_templates: List[Dict[str, Any]],
    local_settings: Dict[str, str],
) -> Dict[str, int]:
    paths = ensure_data_dirs()
    with tempfile.TemporaryDirectory(prefix="sync_import_stage_", dir=str(paths.backup_dir)) as tmp_dir:
        staged_db = Path(tmp_dir) / "staged_sync.db"
        src = sqlite3.connect(str(source_db_path), timeout=10.0)
        dst = sqlite3.connect(str(staged_db), timeout=10.0)
        try:
            src.backup(dst)
        finally:
            dst.close()
            src.close()

        # Esegue migrazioni e ripristina i segreti locali direttamente in staging prima di toccare il DB live
        from backend.storage.migrations.runner import run_migrations
        run_migrations(staged_db)

        stage_conn = sqlite3.connect(str(staged_db), timeout=10.0)
        try:
            for key, val in local_settings.items():
                stage_conn.execute(
                    "INSERT INTO impostazioni (chiave, valore) VALUES (?, ?) "
                    "ON CONFLICT(chiave) DO UPDATE SET valore = excluded.valore",
                    (key, str(val)),
                )
            stage_conn.commit()
            ic = stage_conn.execute("PRAGMA integrity_check;").fetchall()
            if ic != [("ok",)]:
                raise RuntimeError(f"Snapshot remoto non integro dopo migrazione in staging: {ic}")
        finally:
            stage_conn.close()

        src_staged = sqlite3.connect(str(staged_db), timeout=10.0)
        dst_live = sqlite3.connect(str(paths.db_path), timeout=10.0)
        try:
            src_staged.backup(dst_live)
        finally:
            dst_live.close()
            src_staged.close()

    init_db()
    _restore_local_only_settings(local_settings)
    rules_merge = import_rules_merge(local_rules, motivo="Merge regole locali post-sync")

    preserved_templates = 0
    existing_tpl_keys = {
        (
            str(t.get("fornitore_key") or "").upper(),
            str(t.get("tipo_documento") or "").upper(),
            str(t.get("variante") or "DEFAULT").upper(),
        )
        for t in list_templates(only_approved=False)
    }
    for tpl in local_templates:
        k = (
            str(tpl.get("fornitore_key") or "").upper(),
            str(tpl.get("tipo_documento") or "").upper(),
            str(tpl.get("variante") or "DEFAULT").upper(),
        )
        if k not in existing_tpl_keys:
            upsert_template(tpl)
            existing_tpl_keys.add(k)
            preserved_templates += 1

    return {
        "rules_preserved": rules_merge["imported"],
        "templates_preserved": preserved_templates,
    }


def import_sync_snapshot(include_settings: bool = False, force_on_conflict: bool = False) -> Dict[str, Any]:
    """Importa lo snapshot remoto verificando schema, checksum SHA-256, conflitti e preservando i segreti locali."""
    paths = ensure_data_dirs()
    status = check_sync_status()
    if not status["configured"]:
        return {"ok": False, "message": status["message"]}

    sync_dir = Path(get_sync_folder())
    db_remote = sync_dir / SYNC_DB_FILENAME
    manifest_file = sync_dir / SYNC_MANIFEST_FILENAME
    if not db_remote.exists():
        return {"ok": False, "message": "File snapshot remoto non trovato nella cartella Sync."}
    if not manifest_file.exists() or not status.get("manifest_present"):
        return {"ok": False, "checksum_error": True, "message": status["message"]}
    if not status["checksum_valid"]:
        return {"ok": False, "checksum_error": True, "message": status["message"]}
    if status["remote_schema_newer"]:
        return {"ok": False, "schema_mismatch": True, "message": status["message"]}
    if status["conflict_risk"] and not force_on_conflict:
        return {
            "ok": False,
            "conflict": True,
            "message": (
                "Conflitto potenziale rilevato: sia questo PC sia il PC remoto hanno modifiche dall'ultimo sync. "
                "Conferma l'import forzato se vuoi sovrascrivere (verrà comunque creato un backup locale)."
            ),
        }

    backup = create_db_backup(keep=15, reason="pre_sync_import")
    local_rules = list_rules(only_active=False)
    local_templates = list_templates(only_approved=False)
    local_settings = _snapshot_local_only_settings()
    export_rules_snapshot_file(reason="pre_sync_import", keep=30)

    merge_res = _apply_sync_db_with_staging(db_remote, local_rules, local_templates, local_settings)

    settings_imported = False
    settings_file = sync_dir / SYNC_SETTINGS_FILENAME
    if include_settings and settings_file.exists():
        try:
            cfg = json.loads(settings_file.read_text(encoding="utf-8"))
            if isinstance(cfg, dict):
                for key in SYNC_ALLOWED_COMPANY_SETTINGS:
                    if key in cfg and str(cfg[key] or "").strip():
                        set_setting(key, str(cfg[key]))
                settings_imported = True
        except Exception:
            pass

    remote_archive = sync_dir / "archivio_documenti"
    archive_root = paths.archive_dir.resolve()
    copied_files = 0
    if remote_archive.exists():
        for pattern in SYNC_ARCHIVE_EXTENSIONS:
            for f in remote_archive.rglob(pattern):
                if f.is_file() and not f.is_symlink():
                    rel = f.relative_to(remote_archive)
                    dst_f = (paths.archive_dir / rel).resolve()
                    if not dst_f.is_relative_to(archive_root):
                        continue
                    if not dst_f.exists() or f.stat().st_size != dst_f.stat().st_size:
                        dst_f.parent.mkdir(parents=True, exist_ok=True)
                        tmp_f = dst_f.parent / f".{dst_f.name}.tmp"
                        shutil.copy2(str(f), str(tmp_f))
                        os.replace(str(tmp_f), str(dst_f))
                        copied_files += 1

    msg = (
        f"Sync importato ({copied_files} file aggiornati, {merge_res['rules_preserved']} regole e "
        f"{merge_res['templates_preserved']} template locali preservati, segreti PC intatti). "
        f"Backup: {backup.name if backup else 'N/D'}."
    )
    add_log("INFO", "SYNC", msg)
    set_setting("last_sync_epoch", str(datetime.now().timestamp()))
    return {
        "ok": True,
        "backup": backup.name if backup else None,
        "copied_files": copied_files,
        "rules_preserved": merge_res["rules_preserved"],
        "templates_preserved": merge_res["templates_preserved"],
        "settings_imported": settings_imported,
        "message": msg,
    }
