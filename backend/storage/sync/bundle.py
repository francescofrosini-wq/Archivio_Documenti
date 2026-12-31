"""Preparazione e applicazione sicura dei bundle snapshot cifrati (DB sanificato, ZIP anti-slip, staging)."""

from __future__ import annotations

import io
import json
import sqlite3
import tempfile
import zipfile
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from backend.config import ensure_data_dirs, get_paths
from backend.domain.rules_engine import import_rules_merge
from backend.storage.database import (
    get_conn,
    get_setting,
    init_db,
    list_templates,
    set_setting,
    upsert_template,
)
from backend.storage.file_archive import compute_file_sha256, resolve_archived_path
from backend.storage.secrets_dpapi import LOCAL_ONLY_SETTING_KEYS
from backend.storage.sync.crypto import IntegrityError
from backend.storage.sync.state import (
    SYNC_ALLOWED_COMPANY_SETTINGS,
    compute_db_content_hash,
    normalize_archive_rel_path,
)

BUNDLE_META_NAME = "sync_meta.json"
BUNDLE_DB_NAME = "snapshot.db"
_MAX_META_BYTES = 32 * 1024 * 1024
_MAX_DB_BYTES = 256 * 1024 * 1024  # 256 MiB anti-ZIP-bomb / anti-amplificazione RAM
_ZIP_READ_CHUNK_BYTES = 1024 * 1024
_LOCAL_ONLY_TABLES = ("logs", "job_queue")


def _read_zip_member_limited(zf: zipfile.ZipFile, name: str, max_bytes: int) -> bytes:
    """Decomprime un membro ZIP controllando i byte reali letti (non solo l'header dichiarato)."""
    buf = bytearray()
    with zf.open(name, mode="r") as stream:
        while True:
            chunk = stream.read(_ZIP_READ_CHUNK_BYTES)
            if not chunk:
                return bytes(buf)
            if len(buf) + len(chunk) > max_bytes:
                raise IntegrityError(f"{name} supera la dimensione massima consentita durante la decompressione.")
            buf.extend(chunk)


def _table_exists(conn: sqlite3.Connection, table_name: str) -> bool:
    row = conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?",
        (table_name,),
    ).fetchone()
    return row is not None


def _preserve_local_tables(live_db: Path, staged_db: Path) -> None:
    """Copia le tabelle strettamente locali (logs, job_queue) dal DB live nello staging prima del backup()."""
    if not live_db.exists():
        return
    src = sqlite3.connect(str(live_db), timeout=10.0)
    dst = sqlite3.connect(str(staged_db), timeout=10.0)
    try:
        has_seq = _table_exists(dst, "sqlite_sequence")
        for tbl in _LOCAL_ONLY_TABLES:
            if not _table_exists(dst, tbl):
                continue
            dst.execute(f"DELETE FROM {tbl}")
            if has_seq:
                dst.execute("DELETE FROM sqlite_sequence WHERE name = ?", (tbl,))
            if not _table_exists(src, tbl):
                continue
            src_cols = [r[1] for r in src.execute(f"PRAGMA table_info({tbl})").fetchall()]
            dst_cols = {r[1] for r in dst.execute(f"PRAGMA table_info({tbl})").fetchall()}
            common_cols = [c for c in src_cols if c in dst_cols]
            if not common_cols:
                continue
            col_list = ", ".join(f'"{c}"' for c in common_cols)
            ph = ", ".join("?" for _ in common_cols)
            rows = src.execute(f"SELECT {col_list} FROM {tbl}").fetchall()
            if rows:
                dst.executemany(f"INSERT INTO {tbl} ({col_list}) VALUES ({ph})", rows)
        dst.commit()
    finally:
        dst.close()
        src.close()


def snapshot_local_only_settings() -> Dict[str, str]:
    """Legge tutte le chiavi locali (DPAPI, metadati Sync e ogni chiave fuori allowlist aziendale)."""
    saved: Dict[str, str] = {}
    for key in LOCAL_ONLY_SETTING_KEYS:
        val = get_setting(key)
        if val:
            saved[key] = val
    paths = get_paths()
    if paths.db_path.exists():
        allow_set = set(SYNC_ALLOWED_COMPANY_SETTINGS)
        with get_conn() as conn:
            if _table_exists(conn, "impostazioni"):
                for row in conn.execute("SELECT chiave, valore FROM impostazioni").fetchall():
                    k = str(row["chiave"] or "")
                    v = "" if row["valore"] is None else str(row["valore"])
                    if k and k not in allow_set and v:
                        saved[k] = v
    return saved


def restore_local_only_settings(saved: Dict[str, str]) -> None:
    """Ripristina le chiavi locali dopo l'applicazione del DB remoto."""
    for key, val in saved.items():
        set_setting(key, val)


def create_sanitized_db_and_hash(src_db: Path) -> Tuple[bytes, str]:
    """Crea copia SQLite sanificata (secure_delete + VACUUM) e calcola db_content_hash sullo stesso file."""
    if not src_db.exists() or src_db.stat().st_size == 0:
        raise RuntimeError("Database locale non ancora inizializzato.")
    with tempfile.TemporaryDirectory(prefix="enc_sync_db_", dir=str(get_paths().backup_dir)) as tmp_dir:
        staged = Path(tmp_dir) / BUNDLE_DB_NAME
        src = sqlite3.connect(str(src_db), timeout=10.0)
        dst = sqlite3.connect(str(staged), timeout=10.0)
        try:
            src.backup(dst)
        finally:
            dst.close()
            src.close()

        conn = sqlite3.connect(str(staged), timeout=10.0, isolation_level=None)
        try:
            conn.execute("PRAGMA secure_delete = ON;")
            conn.execute("BEGIN IMMEDIATE;")
            if _table_exists(conn, "impostazioni"):
                allow_ph = ",".join("?" for _ in SYNC_ALLOWED_COMPANY_SETTINGS)
                conn.execute(
                    f"DELETE FROM impostazioni WHERE chiave NOT IN ({allow_ph})",
                    tuple(SYNC_ALLOWED_COMPANY_SETTINGS),
                )
            has_seq = _table_exists(conn, "sqlite_sequence")
            for tbl in _LOCAL_ONLY_TABLES:
                if _table_exists(conn, tbl):
                    conn.execute(f"DELETE FROM {tbl}")
                    if has_seq:
                        conn.execute("DELETE FROM sqlite_sequence WHERE name = ?", (tbl,))
            conn.execute("COMMIT;")
            conn.execute("VACUUM;")
            ic = conn.execute("PRAGMA integrity_check;").fetchall()
            if ic != [("ok",)]:
                raise RuntimeError(f"Snapshot export non integro in staging: {ic}")
        finally:
            conn.close()
        if staged.stat().st_size > _MAX_DB_BYTES:
            raise RuntimeError("Snapshot DB supera la dimensione massima consentita per l'export cifrato.")
        content_hash = compute_db_content_hash(staged)
        return staged.read_bytes(), content_hash


def create_sanitized_db_bytes(src_db: Path) -> bytes:
    """Restituisce i soli byte della copia SQLite sanificata."""
    db_bytes, _ = create_sanitized_db_and_hash(src_db)
    return db_bytes


def pack_snapshot_bundle(sync_meta: Dict[str, Any], db_bytes: bytes) -> bytes:
    """Impacchetta sync_meta.json e snapshot.db in un archivio ZIP pronto per la cifratura."""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, mode="w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
        zf.writestr(BUNDLE_META_NAME, json.dumps(sync_meta, sort_keys=True, ensure_ascii=False))
        zf.writestr(BUNDLE_DB_NAME, db_bytes)
    return buf.getvalue()


def unpack_snapshot_bundle(bundle_bytes: bytes) -> Tuple[Dict[str, Any], bytes]:
    """Estrae solo sync_meta.json e snapshot.db con controlli anti-zip-slip."""
    try:
        with zipfile.ZipFile(io.BytesIO(bundle_bytes), mode="r") as zf:
            names = zf.namelist()
            if len(names) != 2 or set(names) != {BUNDLE_META_NAME, BUNDLE_DB_NAME}:
                raise IntegrityError(f"Contenuto snapshot cifrato inatteso: {sorted(names)}.")
            meta_info = zf.getinfo(BUNDLE_META_NAME)
            if meta_info.file_size > _MAX_META_BYTES:
                raise IntegrityError("sync_meta.json supera la dimensione massima consentita.")
            db_info = zf.getinfo(BUNDLE_DB_NAME)
            if db_info.file_size > _MAX_DB_BYTES:
                raise IntegrityError("snapshot.db supera la dimensione massima consentita.")
            meta_raw = _read_zip_member_limited(zf, BUNDLE_META_NAME, _MAX_META_BYTES)
            sync_meta = json.loads(meta_raw.decode("utf-8"))
            if not isinstance(sync_meta, dict):
                raise IntegrityError("sync_meta.json non valido.")
            db_bytes = _read_zip_member_limited(zf, BUNDLE_DB_NAME, _MAX_DB_BYTES)
            return sync_meta, db_bytes
    except IntegrityError:
        raise
    except Exception as exc:
        raise IntegrityError(f"Bundle snapshot cifrato corrotto: {exc}") from exc


def collect_referenced_files(db_path: Optional[Path] = None) -> Tuple[List[Dict[str, Any]], List[str]]:
    """Elenca tutti i file referenziati da documenti.pdf_path (preferibilmente da uno snapshot DB point-in-time)."""
    found: Dict[str, Dict[str, Any]] = {}
    missing: List[str] = []
    if db_path is not None:
        conn = sqlite3.connect(f"{db_path.resolve().as_uri()}?mode=ro", uri=True, timeout=10.0)
        conn.row_factory = sqlite3.Row
        try:
            rows = conn.execute("SELECT id, pdf_path FROM documenti WHERE COALESCE(pdf_path, '') != ''").fetchall()
        finally:
            conn.close()
    else:
        with get_conn() as conn:
            rows = conn.execute("SELECT id, pdf_path FROM documenti WHERE COALESCE(pdf_path, '') != ''").fetchall()
    for r in rows:
        raw = str(r["pdf_path"] or "").strip()
        resolved = resolve_archived_path(raw)
        if not resolved:
            missing.append(f"Doc #{r['id']}: {raw}")
            continue
        rel = normalize_archive_rel_path(str(resolved))
        if not rel or rel in found:
            continue
        sha = compute_file_sha256(resolved).lower()
        found[rel] = {
            "rel_path": rel,
            "src_path": resolved,
            "plaintext_sha256": sha,
            "size_bytes": resolved.stat().st_size,
        }
    return [found[k] for k in sorted(found.keys())], missing


def prepare_staged_db(staged_db: Path, local_settings: Dict[str, str]) -> str:
    """Migra e verifica il DB decrittato in staging senza toccare il DB live, restituendo l'hash canonico post-migrazione."""
    from backend.storage.migrations.runner import run_migrations

    run_migrations(staged_db)
    conn = sqlite3.connect(str(staged_db), timeout=10.0)
    try:
        for key, val in local_settings.items():
            conn.execute(
                "INSERT INTO impostazioni (chiave, valore) VALUES (?, ?) "
                "ON CONFLICT(chiave) DO UPDATE SET valore = excluded.valore",
                (key, str(val)),
            )
        conn.commit()
        ic = conn.execute("PRAGMA integrity_check;").fetchall()
        if ic != [("ok",)]:
            raise RuntimeError(f"Snapshot decrittato non integro dopo migrazione: {ic}")
    finally:
        conn.close()
    return compute_db_content_hash(staged_db)


def _restore_db_from_backup(backup_path: Optional[Path], live_db: Path) -> bool:
    """Ripristina il DB live da un backup preventivo SQLite consistente (ritorna True se riuscito)."""
    if backup_path is None or not backup_path.exists():
        return False
    src: Optional[sqlite3.Connection] = None
    dst: Optional[sqlite3.Connection] = None
    try:
        src = sqlite3.connect(str(backup_path), timeout=10.0)
        dst = sqlite3.connect(str(live_db), timeout=10.0)
        src.backup(dst)
        return True
    except (sqlite3.Error, OSError):
        return False
    finally:
        if dst is not None:
            dst.close()
        if src is not None:
            src.close()


class CommitMergeError(RuntimeError):
    """Errore durante applicazione/merge dello snapshot sul DB live con stato reale del rollback DB."""

    def __init__(self, message: str, *, db_swapped: bool, db_restored: bool) -> None:
        super().__init__(message)
        self.db_swapped = db_swapped
        self.db_restored = db_restored


def commit_staged_db_and_merge(
    staged_db: Path,
    local_rules: List[Dict[str, Any]],
    local_templates: List[Dict[str, Any]],
    local_settings: Dict[str, str],
    *,
    rollback_backup_path: Optional[Path] = None,
) -> Dict[str, int]:
    """Applica sul DB live uno snapshot già validato in staging preservando segreti/tabelle locali/regole/template."""
    paths = ensure_data_dirs()
    _preserve_local_tables(paths.db_path, staged_db)
    db_swapped = False
    src_staged = sqlite3.connect(str(staged_db), timeout=10.0)
    dst_live = sqlite3.connect(str(paths.db_path), timeout=10.0)
    try:
        src_staged.backup(dst_live)
        db_swapped = True
    finally:
        dst_live.close()
        src_staged.close()

    try:
        init_db()
        restore_local_only_settings(local_settings)
        rules_merge = import_rules_merge(local_rules, motivo="Merge regole locali post-sync cifrato")
        preserved_templates = 0
        existing_tpl = {
            (
                str(t.get("fornitore_key") or "").upper(),
                str(t.get("tipo_documento") or "").upper(),
                str(t.get("variante") or "DEFAULT").upper(),
            )
            for t in list_templates(only_approved=False)
        }
        for tpl in local_templates:
            key = (
                str(tpl.get("fornitore_key") or "").upper(),
                str(tpl.get("tipo_documento") or "").upper(),
                str(tpl.get("variante") or "DEFAULT").upper(),
            )
            if key not in existing_tpl:
                upsert_template(tpl)
                existing_tpl.add(key)
                preserved_templates += 1
        return {"rules_preserved": rules_merge["imported"], "templates_preserved": preserved_templates}
    except Exception as exc:
        db_restored = _restore_db_from_backup(rollback_backup_path, paths.db_path) if db_swapped else False
        raise CommitMergeError(str(exc), db_swapped=db_swapped, db_restored=db_restored) from exc


def apply_staged_db_and_merge(
    staged_db: Path,
    local_rules: List[Dict[str, Any]],
    local_templates: List[Dict[str, Any]],
    local_settings: Dict[str, str],
) -> Dict[str, int]:
    """Migra e verifica il DB decrittato in staging, poi lo applica preservando segreti/regole/template locali."""
    prepare_staged_db(staged_db, local_settings)
    return commit_staged_db_and_merge(staged_db, local_rules, local_templates, local_settings)
