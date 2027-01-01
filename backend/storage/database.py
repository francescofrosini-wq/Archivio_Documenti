"""Database SQLite in modalità WAL: connessioni, backup automatici, impostazioni, log, documenti e template."""

import json
import re
import sqlite3
import uuid
from contextlib import contextmanager
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Dict, Iterator, List, Optional

from backend.config import ensure_data_dirs, get_paths
from backend.storage.migrations.runner import run_migrations


@contextmanager
def get_conn() -> Iterator[sqlite3.Connection]:
    """Restituisce una connessione SQLite configurata con WAL, foreign keys e commit/rollback sicuri."""
    paths = ensure_data_dirs()
    conn = sqlite3.connect(str(paths.db_path), timeout=15.0)
    conn.row_factory = sqlite3.Row
    try:
        conn.execute("PRAGMA foreign_keys = ON;")
        conn.execute("PRAGMA busy_timeout = 10000;")
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def _run_vacuum() -> None:
    """Esegue VACUUM fuori da qualsiasi transazione attiva."""
    paths = get_paths()
    conn = sqlite3.connect(str(paths.db_path), timeout=15.0, isolation_level=None)
    try:
        conn.execute("PRAGMA busy_timeout = 10000;")
        conn.execute("VACUUM;")
    finally:
        conn.close()


def create_db_backup(keep: int = 10, reason: str = "auto") -> Optional[Path]:
    """Crea un backup consistente del database SQLite in staging, lo verifica e lo pubblica atomicamente."""
    paths = ensure_data_dirs()
    if not paths.db_path.exists() or paths.db_path.stat().st_size == 0:
        return None
    safe_reason = re.sub(r"[^a-zA-Z0-9_\-]+", "_", str(reason or "auto")).strip("_") or "auto"
    ts = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
    bak_path = paths.backup_dir / f"archivio_documenti_{safe_reason}_{ts}.db"
    tmp_path = paths.backup_dir / f".archivio_documenti_{safe_reason}_{ts}.tmp"
    src = sqlite3.connect(str(paths.db_path), timeout=10.0)
    dst = sqlite3.connect(str(tmp_path), timeout=10.0)
    try:
        src.backup(dst)
        ic = dst.execute("PRAGMA integrity_check;").fetchall()
        if ic != [("ok",)]:
            raise RuntimeError(f"Backup non integro: {ic}")
    except Exception:
        dst.close()
        src.close()
        tmp_path.unlink(missing_ok=True)
        raise
    else:
        dst.close()
        src.close()
        tmp_path.replace(bak_path)

    backups = sorted(
        paths.backup_dir.glob("archivio_documenti_*.db"),
        key=lambda p: p.stat().st_mtime,
        reverse=True,
    )
    for old in backups[max(1, int(keep)):]:
        try:
            old.unlink(missing_ok=True)
        except Exception:
            pass
    return bak_path


def init_db() -> List[str]:
    """Inizializza il database SQLite WAL ed esegue tutte le migrazioni numerate pendenti."""
    paths = ensure_data_dirs()
    return run_migrations(
        paths.db_path,
        backup_callback=lambda: create_db_backup(keep=15, reason="pre_migration"),
    )


def get_setting(chiave: str, default: str = "") -> str:
    """Legge una chiave dalla tabella impostazioni."""
    try:
        with get_conn() as conn:
            row = conn.execute("SELECT valore FROM impostazioni WHERE chiave = ?", (chiave,)).fetchone()
            return str(row["valore"] or "") if row else default
    except Exception:
        return default


def set_setting(chiave: str, valore: str) -> None:
    """Salva o aggiorna una chiave nella tabella impostazioni."""
    with get_conn() as conn:
        conn.execute(
            "INSERT INTO impostazioni (chiave, valore) VALUES (?, ?) "
            "ON CONFLICT(chiave) DO UPDATE SET valore = excluded.valore",
            (chiave, str(valore)),
        )


def get_company_profile() -> Dict[str, str]:
    """Restituisce ragione sociale, partita IVA e alias dell'azienda intestataria."""
    return {
        "nome": get_setting("azienda_nome").strip(),
        "piva": get_setting("azienda_piva").strip(),
        "alias": get_setting("azienda_alias").strip(),
    }


def set_company_profile(nome: str, piva: str, alias: str) -> None:
    """Salva il profilo dell'azienda destinataria."""
    set_setting("azienda_nome", (nome or "").strip())
    set_setting("azienda_piva", (piva or "").strip())
    set_setting("azienda_alias", (alias or "").strip())


def add_log(livello: str, modulo: str, messaggio: str, documento_id: Optional[int] = None) -> None:
    """Registra una voce nel log applicativo locale."""
    try:
        with get_conn() as conn:
            conn.execute(
                "INSERT INTO logs (livello, modulo, messaggio, documento_id) VALUES (?, ?, ?, ?)",
                (
                    str(livello or "INFO").upper(),
                    str(modulo or "APP").upper(),
                    str(messaggio or "")[:2000],
                    documento_id,
                ),
            )
    except Exception:
        pass


def list_logs(
    livello: Optional[str] = None,
    q: Optional[str] = None,
    limit: int = 200,
    modulo: Optional[str] = None,
) -> List[Dict[str, Any]]:
    """Elenca i log più recenti filtrati per livello, modulo o parola chiave."""
    clauses: List[str] = []
    params: List[Any] = []
    if livello:
        clauses.append("UPPER(livello) = ?")
        params.append(livello.strip().upper())
    if modulo:
        clauses.append("UPPER(modulo) = ?")
        params.append(modulo.strip().upper())
    if q:
        clauses.append("(messaggio LIKE ? OR modulo LIKE ?)")
        like_q = f"%{q.strip()}%"
        params.extend([like_q, like_q])
    where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    params.append(max(1, min(int(limit or 200), 1000)))
    with get_conn() as conn:
        rows = conn.execute(
            f"SELECT id, livello, modulo, messaggio, documento_id, created_at "
            f"FROM logs {where} ORDER BY id DESC LIMIT ?",
            tuple(params),
        ).fetchall()
    return [dict(r) for r in rows]


def clear_logs() -> None:
    """Svuota la tabella dei log applicativi."""
    with get_conn() as conn:
        conn.execute("DELETE FROM logs")


def run_db_maintenance(retention_days: int = 90) -> Dict[str, Any]:
    """Elimina i log più vecchi della soglia e compatta il database con VACUUM."""
    cutoff = (datetime.now() - timedelta(days=retention_days)).strftime("%Y-%m-%d %H:%M:%S")
    with get_conn() as conn:
        cur = conn.execute("DELETE FROM logs WHERE created_at < ?", (cutoff,))
        pruned_logs = cur.rowcount
    _run_vacuum()
    add_log("INFO", "DB", f"Manutenzione completata (VACUUM, log rimossi: {pruned_logs}).")
    return {"ok": True, "pruned_logs": pruned_logs}


def reset_database(include_rules: bool = False, include_settings: bool = False) -> Dict[str, Any]:
    """Azzera documenti, snapshot, coda e log in sicurezza dopo un backup (PDF su disco e Sync restano intatti)."""
    backup = create_db_backup(keep=15, reason="pre_reset")
    with get_conn() as conn:
        conn.execute("DELETE FROM righe")
        conn.execute("DELETE FROM document_snapshots")
        conn.execute("DELETE FROM documenti")
        conn.execute("DELETE FROM job_queue")
        conn.execute("DELETE FROM logs")
        if include_rules:
            conn.execute("DELETE FROM regole_versioni")
            conn.execute("DELETE FROM regole")
        if include_settings:
            conn.execute("DELETE FROM impostazioni WHERE chiave NOT IN ('schema_version', 'app_version')")
    _run_vacuum()
    msg = (
        f"Database azzerato (regole={'SÌ' if include_rules else 'NO'}, "
        f"impostazioni={'SÌ' if include_settings else 'NO'}). "
        f"I PDF su disco e la cartella Sync restano intatti. "
        f"Backup: {backup.name if backup else 'N/D'}."
    )
    add_log("WARN", "DB", msg)
    return {
        "ok": True,
        "backup": backup.name if backup else None,
        "include_rules": include_rules,
        "include_settings": include_settings,
        "message": msg,
    }


def find_document_by_sha256(sha256_hex: str, include_deleted: bool = False) -> Optional[Dict[str, Any]]:
    """Cerca un documento archiviato tramite hash SHA-256 (di default esclude il Cestino)."""
    if not sha256_hex:
        return None
    sha_norm = sha256_hex.strip().lower()
    with get_conn() as conn:
        if include_deleted:
            row = conn.execute(
                "SELECT id, stato, fornitore, numero_ddt, tipo_documento, pdf_path, deleted_at "
                "FROM documenti WHERE pdf_sha256 = ? "
                "ORDER BY CASE WHEN COALESCE(deleted_at, '') = '' THEN 0 ELSE 1 END, id DESC LIMIT 1",
                (sha_norm,),
            ).fetchone()
        else:
            row = conn.execute(
                "SELECT id, stato, fornitore, numero_ddt, tipo_documento, pdf_path "
                "FROM documenti WHERE pdf_sha256 = ? AND COALESCE(deleted_at, '') = '' LIMIT 1",
                (sha_norm,),
            ).fetchone()
    return dict(row) if row else None


def _enrich_doc_extra(doc: Dict[str, Any]) -> Dict[str, Any]:
    """Espone in modo leggibile auto_corrections, destinatario_originale, batch_id e flag lucchetto/cestino."""
    corrs: List[str] = []
    dest_orig = ""
    batch_id = ""
    raw_extra = doc.get("extra_json")
    if raw_extra:
        try:
            obj = json.loads(raw_extra)
            if isinstance(obj, dict):
                if isinstance(obj.get("auto_corrections"), list):
                    corrs = [str(x) for x in obj["auto_corrections"] if str(x).strip()]
                dest_orig = str(obj.get("destinatario_originale") or "")
                batch_id = str(obj.get("batch_id") or "").strip()
        except Exception:
            corrs = []
    doc["auto_corrections"] = corrs
    doc["auto_corrections_count"] = len(corrs)
    if dest_orig:
        doc["destinatario_originale"] = dest_orig
    if batch_id:
        doc["batch_id"] = batch_id
    doc["is_locked"] = bool(str(doc.get("locked_at") or "").strip())
    doc["is_deleted"] = bool(str(doc.get("deleted_at") or "").strip())
    return doc


def list_documents(
    anno: Optional[int] = None,
    mese: Optional[int] = None,
    tipo_documento: Optional[str] = None,
    fornitore: Optional[str] = None,
    stato: Optional[str] = None,
    q: Optional[str] = None,
    include_deleted: bool = False,
    only_deleted: bool = False,
) -> List[Dict[str, Any]]:
    """Restituisce l'elenco documenti filtrato (di default esclude quelli nel Cestino soft-delete)."""
    clauses: List[str] = []
    params: List[Any] = []
    if only_deleted:
        clauses.append("COALESCE(deleted_at, '') <> ''")
    elif not include_deleted:
        clauses.append("COALESCE(deleted_at, '') = ''")
    if anno is not None:
        clauses.append("anno = ?")
        params.append(int(anno))
    if mese is not None:
        clauses.append("mese = ?")
        params.append(int(mese))
    if tipo_documento:
        clauses.append("UPPER(tipo_documento) = ?")
        params.append(tipo_documento.strip().upper())
    if fornitore:
        clauses.append("fornitore LIKE ?")
        params.append(f"%{fornitore.strip()}%")
    if stato:
        clauses.append("UPPER(stato) = ?")
        params.append(stato.strip().upper())
    if q:
        like_q = f"%{q.strip()}%"
        clauses.append(
            "(fornitore LIKE ? OR numero_ddt LIKE ? OR destinatario_nome LIKE ? "
            "OR destinatario_piva LIKE ? OR data_ddt LIKE ?)"
        )
        params.extend([like_q, like_q, like_q, like_q, like_q])
    where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    with get_conn() as conn:
        rows = conn.execute(f"SELECT * FROM documenti {where} ORDER BY id DESC", tuple(params)).fetchall()
    return [_enrich_doc_extra(dict(r)) for r in rows]


def get_document_detail(doc_id: int) -> Optional[Dict[str, Any]]:
    """Carica un documento completo di tutte le sue righe articolo."""
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM documenti WHERE id = ?", (int(doc_id),)).fetchone()
        if not row:
            return None
        doc = _enrich_doc_extra(dict(row))
        righe_rows = conn.execute(
            "SELECT * FROM righe WHERE documento_id = ? ORDER BY id ASC", (int(doc_id),)
        ).fetchall()
        doc["righe"] = [dict(r) for r in righe_rows]
        return doc


def _remove_unreferenced_archive_files(conn: sqlite3.Connection, candidate_paths: List[str]) -> tuple[int, int]:
    """Elimina i file fisici (PDF/XML/P7M) nell'archivio locale solo se nessun'altra riga DB li usa."""
    from backend.storage.file_archive import resolve_archived_path

    unique_candidates = {str(p or "").strip() for p in candidate_paths if str(p or "").strip()}
    if not unique_candidates:
        return 0, 0
    still_used_raw = [
        str(r[0] or "").strip()
        for r in conn.execute("SELECT DISTINCT pdf_path FROM documenti WHERE COALESCE(pdf_path, '') <> ''").fetchall()
    ]
    still_used_resolved = set()
    for raw in still_used_raw:
        resolved = resolve_archived_path(raw)
        if resolved:
            still_used_resolved.add(resolved.resolve())
        still_used_resolved.add(raw.lower())

    removed_files = 0
    freed_bytes = 0
    seen_targets = set()
    for raw in unique_candidates:
        if raw.lower() in still_used_resolved:
            continue
        resolved = resolve_archived_path(raw)
        if not resolved:
            continue
        target = resolved.resolve()
        if target in seen_targets or target in still_used_resolved:
            continue
        seen_targets.add(target)
        try:
            if target.exists() and target.is_file():
                sz = int(target.stat().st_size or 0)
                target.unlink()
                removed_files += 1
                freed_bytes += sz
        except OSError:
            continue
    return removed_files, freed_bytes


def delete_document_with_stats(doc_id: int) -> tuple[bool, int, int]:
    """Elimina definitivamente un documento e rimuove il file fisico se non più referenziato."""
    with get_conn() as conn:
        row = conn.execute("SELECT pdf_path FROM documenti WHERE id = ?", (int(doc_id),)).fetchone()
        if not row:
            return False, 0, 0
        pdf_path = str(row["pdf_path"] or "").strip()
        cur = conn.execute("DELETE FROM documenti WHERE id = ?", (int(doc_id),))
        if cur.rowcount <= 0:
            return False, 0, 0
        removed_files, freed_bytes = _remove_unreferenced_archive_files(conn, [pdf_path])
        return True, removed_files, freed_bytes


def delete_document(doc_id: int) -> bool:
    """Elimina definitivamente un documento e le sue righe (ON DELETE CASCADE)."""
    deleted, _files, _bytes = delete_document_with_stats(doc_id)
    return deleted


def soft_delete_document(doc_id: int) -> bool:
    """Sposta un documento nel Cestino recuperabile (soft-delete Undo Livello 3)."""
    with get_conn() as conn:
        cur = conn.execute(
            "UPDATE documenti SET deleted_at = datetime('now', 'localtime'), "
            "updated_at = datetime('now', 'localtime') "
            "WHERE id = ? AND COALESCE(deleted_at, '') = ''",
            (int(doc_id),),
        )
        return cur.rowcount > 0


def restore_deleted_document_checked(doc_id: int, force_duplicate: bool = False) -> Dict[str, Any]:
    """Ripristina un documento dal Cestino bloccando duplicati attivi salvo conferma esplicita."""
    with get_conn() as conn:
        row = conn.execute(
            "SELECT ddt_key, pdf_sha256 FROM documenti WHERE id = ? AND COALESCE(deleted_at, '') <> ''",
            (int(doc_id),),
        ).fetchone()
        if not row:
            return {"ok": False, "reason": "not_found"}
        ddt_key_val = str(row["ddt_key"] or "").strip()
        sha_val = str(row["pdf_sha256"] or "").strip().lower()

        conflict_row = None
        conflict_type = ""
        if ddt_key_val:
            conflict_row = conn.execute(
                "SELECT id FROM documenti WHERE ddt_key = ? AND id <> ? AND COALESCE(deleted_at, '') = '' LIMIT 1",
                (ddt_key_val, int(doc_id)),
            ).fetchone()
            if conflict_row:
                conflict_type = "ddt_key"
        if not conflict_row and sha_val:
            conflict_row = conn.execute(
                "SELECT id FROM documenti WHERE pdf_sha256 = ? AND id <> ? AND COALESCE(deleted_at, '') = '' LIMIT 1",
                (sha_val, int(doc_id)),
            ).fetchone()
            if conflict_row:
                conflict_type = "sha256"

        if conflict_row and not force_duplicate:
            return {
                "ok": False,
                "reason": "conflict",
                "conflict_type": conflict_type,
                "conflict_doc_id": int(conflict_row["id"]),
            }

        if conflict_row and conflict_type == "ddt_key":
            conn.execute(
                "UPDATE documenti SET ddt_key = NULL, deleted_at = '', "
                "updated_at = datetime('now', 'localtime') WHERE id = ?",
                (int(doc_id),),
            )
            return {"ok": True, "restored_id": int(doc_id), "forced_duplicate": True}

        cur = conn.execute(
            "UPDATE documenti SET deleted_at = '', updated_at = datetime('now', 'localtime') "
            "WHERE id = ? AND COALESCE(deleted_at, '') <> ''",
            (int(doc_id),),
        )
        return {"ok": cur.rowcount > 0, "restored_id": int(doc_id), "forced_duplicate": bool(conflict_row)}


def restore_deleted_document(doc_id: int) -> bool:
    """Wrapper retrocompatibile: ripristina dal Cestino solo in assenza di duplicati attivi."""
    res = restore_deleted_document_checked(doc_id, force_duplicate=False)
    return bool(res.get("ok"))


def list_deleted_documents() -> List[Dict[str, Any]]:
    """Elenca i documenti attualmente presenti nel Cestino."""
    return list_documents(only_deleted=True)


def get_trash_stats(old_days: int = 30) -> Dict[str, Any]:
    """Calcola numero documenti, quanti superano `old_days` e peso totale su disco nel Cestino."""
    from backend.storage.file_archive import resolve_archived_path

    with get_conn() as conn:
        rows = conn.execute(
            "SELECT id, pdf_path, deleted_at, "
            "CASE WHEN datetime(deleted_at) <= datetime('now', 'localtime', ?) THEN 1 ELSE 0 END AS is_old "
            "FROM documenti WHERE COALESCE(deleted_at, '') <> ''",
            (f"-{max(1, int(old_days))} days",),
        ).fetchall()
    seen_files = set()
    total_bytes = 0
    old_count = 0
    for r in rows:
        if int(r["is_old"] or 0) == 1:
            old_count += 1
        raw = str(r["pdf_path"] or "").strip()
        if not raw:
            continue
        resolved = resolve_archived_path(raw)
        if not resolved:
            continue
        target = resolved.resolve()
        if target in seen_files:
            continue
        seen_files.add(target)
        try:
            if target.exists() and target.is_file():
                total_bytes += int(target.stat().st_size or 0)
        except OSError:
            continue
    return {
        "count": len(rows),
        "old_count": old_count,
        "old_days_threshold": max(1, int(old_days)),
        "total_bytes": total_bytes,
        "total_mb": round(total_bytes / (1024 * 1024), 2),
    }


def empty_trash_with_stats() -> Dict[str, int]:
    """Svuota il Cestino e rimuove i file fisici (PDF/XML/P7M) non più referenziati."""
    with get_conn() as conn:
        paths = [
            str(r[0] or "").strip()
            for r in conn.execute(
                "SELECT pdf_path FROM documenti WHERE COALESCE(deleted_at, '') <> ''"
            ).fetchall()
        ]
        cur = conn.execute("DELETE FROM documenti WHERE COALESCE(deleted_at, '') <> ''")
        removed_count = int(cur.rowcount or 0)
        removed_files, freed_bytes = _remove_unreferenced_archive_files(conn, paths)
    return {
        "removed_count": removed_count,
        "removed_files_count": removed_files,
        "freed_bytes": freed_bytes,
    }


def empty_trash() -> int:
    """Svuota definitivamente tutti i documenti presenti nel Cestino."""
    return int(empty_trash_with_stats()["removed_count"])


def create_document_snapshot(doc_id: int, azione: str = "SALVA", keep: int = 10) -> Optional[int]:
    """Salva uno snapshot completo (testata + righe) in document_snapshots per Undo Livello 2.
    Lo snapshot `ORIGINALE_XML` è immutabile: viene creato una sola volta e non è mai eliminato dalla rotazione.
    """
    azione_norm = str(azione or "SALVA").strip().upper()
    doc = get_document_detail(doc_id)
    if not doc:
        return None
    with get_conn() as conn:
        if azione_norm == "ORIGINALE_XML":
            existing_orig = conn.execute(
                "SELECT id FROM document_snapshots WHERE documento_id = ? AND UPPER(azione) = 'ORIGINALE_XML' LIMIT 1",
                (int(doc_id),),
            ).fetchone()
            if existing_orig:
                return int(existing_orig["id"])
        snap_json = json.dumps(doc, ensure_ascii=False)
        cur = conn.execute(
            "INSERT INTO document_snapshots (documento_id, azione, snapshot_json) VALUES (?, ?, ?)",
            (int(doc_id), azione_norm, snap_json),
        )
        snap_id = int(cur.lastrowid)
        old_rows = conn.execute(
            "SELECT id FROM document_snapshots "
            "WHERE documento_id = ? AND UPPER(azione) <> 'ORIGINALE_XML' "
            "ORDER BY id DESC LIMIT -1 OFFSET ?",
            (int(doc_id), max(1, int(keep))),
        ).fetchall()
        for r in old_rows:
            conn.execute("DELETE FROM document_snapshots WHERE id = ?", (int(r["id"]),))
    return snap_id


def _normalize_doc_for_original_cmp(doc: Dict[str, Any]) -> Dict[str, Any]:
    """Estrae una firma confrontabile dei campi modificabili di testata e righe."""
    def _s(v: Any) -> str:
        return str(v if v is not None else "").strip()

    def _f(v: Any) -> Optional[float]:
        if v is None or v == "":
            return None
        try:
            return round(float(v), 4)
        except (TypeError, ValueError):
            return None

    righe = [
        (
            _s(r.get("codice_articolo")), _s(r.get("codice_fornitore")), _s(r.get("descrizione")),
            _f(r.get("quantita")), _s(r.get("um") or r.get("unita_misura")), _f(r.get("prezzo_unitario")),
            _f(r.get("moltiplicatore")), _s(r.get("sconti") or "0"), _f(r.get("prezzo_netto")),
            _f(r.get("importo_dichiarato")), _f(r.get("importo_calcolato")), _f(r.get("aliquota_iva")),
            _s(r.get("codice_bobina")), _s(r.get("note")),
        )
        for r in (doc.get("righe") or [])
    ]
    return {
        "fornitore": _s(doc.get("fornitore")),
        "destinatario_nome": _s(doc.get("destinatario_nome")),
        "destinatario_piva": _s(doc.get("destinatario_piva")),
        "tipo_documento": _s(doc.get("tipo_documento")).upper(),
        "numero_ddt": _s(doc.get("numero_ddt")),
        "data_ddt": _s(doc.get("data_ddt")),
        "imponibile": _f(doc.get("imponibile")),
        "iva_importo": _f(doc.get("iva_importo")),
        "totale_ivato": _f(doc.get("totale_ivato")),
        "totale_dichiarato": _f(doc.get("totale_dichiarato")),
        "data_scadenza": _s(doc.get("data_scadenza")),
        "riferimenti_ddt": _s(doc.get("riferimenti_ddt")),
        "pagato_al_ritiro": int(doc.get("pagato_al_ritiro") or 0),
        "nota_a_mano": _s(doc.get("nota_a_mano")),
        "valuta": _s(doc.get("valuta") or "EUR").upper(),
        "righe": righe,
    }


def get_original_xml_comparison(doc_id: int, current_doc: Dict[str, Any]) -> Dict[str, Any]:
    """Restituisce id dello snapshot ORIGINALE_XML e se la scheda corrente diverge davvero."""
    with get_conn() as conn:
        row = conn.execute(
            "SELECT id, snapshot_json FROM document_snapshots "
            "WHERE documento_id = ? AND UPPER(azione) = 'ORIGINALE_XML' "
            "ORDER BY id ASC LIMIT 1",
            (int(doc_id),),
        ).fetchone()
    if not row:
        return {"has_original_xml_snapshot": False, "original_xml_snapshot_id": None, "xml_modified_from_original": None}
    try:
        orig_doc = json.loads(row["snapshot_json"])
        is_mod = _normalize_doc_for_original_cmp(current_doc) != _normalize_doc_for_original_cmp(orig_doc)
    except Exception:
        is_mod = None
    return {
        "has_original_xml_snapshot": True,
        "original_xml_snapshot_id": int(row["id"]),
        "xml_modified_from_original": is_mod,
    }


def list_document_snapshots(doc_id: int) -> List[Dict[str, Any]]:
    """Elenca le versioni salvate (ultime 10 + eventuale ORIGINALE_XML immutabile)."""
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT id, documento_id, azione, created_at FROM document_snapshots "
            "WHERE documento_id = ? "
            "ORDER BY CASE WHEN UPPER(azione) = 'ORIGINALE_XML' THEN 1 ELSE 0 END ASC, id DESC",
            (int(doc_id),),
        ).fetchall()
    return [dict(r) for r in rows]


def restore_document_snapshot(doc_id: int, snapshot_id: Optional[int] = None) -> Optional[Dict[str, Any]]:
    """Ripristina testata e righe di un documento dallo snapshot (blocca se nel Cestino o chiuso con lucchetto)."""
    with get_conn() as conn:
        cur_doc = conn.execute(
            "SELECT id, locked_at, deleted_at FROM documenti WHERE id = ?", (int(doc_id),)
        ).fetchone()
        if not cur_doc or str(cur_doc["deleted_at"] or "").strip():
            return None
        if str(cur_doc["locked_at"] or "").strip():
            raise PermissionError("Documento chiuso con lucchetto: sbloccalo prima di ripristinare una versione precedente.")
        if snapshot_id is not None:
            row = conn.execute(
                "SELECT id, snapshot_json FROM document_snapshots WHERE documento_id = ? AND id = ?",
                (int(doc_id), int(snapshot_id)),
            ).fetchone()
        else:
            row = conn.execute(
                "SELECT id, snapshot_json FROM document_snapshots WHERE documento_id = ? ORDER BY id DESC LIMIT 1",
                (int(doc_id),),
            ).fetchone()
        if not row:
            return None
        snap = json.loads(row["snapshot_json"])
        ddt_key_cand = snap.get("ddt_key")
        if ddt_key_cand:
            conflict = conn.execute(
                "SELECT id FROM documenti WHERE ddt_key = ? AND id <> ?", (ddt_key_cand, int(doc_id))
            ).fetchone()
            if conflict:
                ddt_key_cand = None
        if ddt_key_cand:
            conn.execute("UPDATE documenti SET ddt_key = ? WHERE id = ?", (ddt_key_cand, int(doc_id)))
        conn.execute(
            """
            UPDATE documenti
            SET fornitore=?, destinatario_nome=?, destinatario_piva=?, tipo_documento=?,
                numero_ddt=?, data_ddt=?, anno=?, mese=?, pdf_path=?, pdf_sha256=?, totale_calcolato=?,
                totale_dichiarato=?, imponibile=?, iva_importo=?, totale_ivato=?, data_scadenza=?,
                riferimenti_ddt=?, squadratura=?, stato=?, motivo_revisione=?, ddt_cieco=?,
                modello_ai=?, source_type=?, source_channel=?,
                valuta=?, area_fiscale=?, tasso_cambio=?, controvalore_eur=?, nota_a_mano=?,
                qualita_scansione=?, nota_scansione=?, template_usato_id=?, template_layout_warning=?,
                pagato_al_ritiro=?, extra_json=?,
                updated_by_device=?, updated_at=datetime('now', 'localtime')
            WHERE id=?
            """,
            (
                snap.get("fornitore") or "",
                snap.get("destinatario_nome") or "",
                snap.get("destinatario_piva") or "",
                snap.get("tipo_documento") or "DA_REVISIONARE",
                snap.get("numero_ddt") or "",
                snap.get("data_ddt") or "",
                snap.get("anno"),
                snap.get("mese"),
                snap.get("pdf_path") or "",
                snap.get("pdf_sha256") or "",
                snap.get("totale_calcolato") or 0.0,
                snap.get("totale_dichiarato"),
                snap.get("imponibile"),
                snap.get("iva_importo"),
                snap.get("totale_ivato"),
                snap.get("data_scadenza"),
                snap.get("riferimenti_ddt"),
                snap.get("squadratura"),
                snap.get("stato") or "DA_REVISIONARE",
                snap.get("motivo_revisione") or "",
                1 if snap.get("ddt_cieco") else 0,
                snap.get("modello_ai") or "",
                snap.get("source_type") or "PDF",
                snap.get("source_channel") or "UPLOAD",
                snap.get("valuta") or "EUR",
                snap.get("area_fiscale") or "IT",
                snap.get("tasso_cambio"),
                snap.get("controvalore_eur"),
                snap.get("nota_a_mano") or "",
                snap.get("qualita_scansione") or "",
                snap.get("nota_scansione") or "",
                snap.get("template_usato_id"),
                snap.get("template_layout_warning") or "",
                1 if snap.get("pagato_al_ritiro") else 0,
                snap.get("extra_json") or "{}",
                get_setting("device_id"),
                int(doc_id),
            ),
        )
        conn.execute("DELETE FROM righe WHERE documento_id = ?", (int(doc_id),))
        for r in snap.get("righe") or []:
            conn.execute(
                """
                INSERT INTO righe (
                    documento_id, codice_articolo, codice_fornitore, codice_bobina, descrizione,
                    unita_misura, quantita, moltiplicatore, prezzo_unitario, sconti, prezzo_netto,
                    importo_calcolato, importo_dichiarato, aliquota_iva, note
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    int(doc_id),
                    r.get("codice_articolo") or "",
                    r.get("codice_fornitore") or "",
                    r.get("codice_bobina") or "",
                    r.get("descrizione") or "",
                    r.get("unita_misura") or "",
                    r.get("quantita") or 0.0,
                    r.get("moltiplicatore") if r.get("moltiplicatore") is not None else 1.0,
                    r.get("prezzo_unitario") or 0.0,
                    r.get("sconti") or "0",
                    r.get("prezzo_netto") or 0.0,
                    r.get("importo_calcolato") or 0.0,
                    r.get("importo_dichiarato"),
                    r.get("aliquota_iva"),
                    r.get("note") or "",
                ),
            )
    return get_document_detail(doc_id)


def get_archive_tree(tipo_documento: Optional[str] = None) -> Dict[str, Dict[str, int]]:
    """Restituisce il conteggio documenti raggruppato per anno e mese."""
    docs = list_documents(tipo_documento=tipo_documento)
    tree: Dict[str, Dict[str, int]] = {}
    for d in docs:
        y = str(d.get("anno") or "0")
        m = f"{int(d.get('mese') or 0):02d}"
        tree.setdefault(y, {})
        tree[y][m] = tree[y].get(m, 0) + 1
    return tree


def _norm_template_key(val: str) -> str:
    return re.sub(r"[^A-Z0-9]+", "", str(val or "").upper())


def list_templates(only_approved: bool = False, only_active: bool = False) -> List[Dict[str, Any]]:
    """Elenca i template di estrazione per fornitore (ordinati per uso/nome, senza limiti fissi)."""
    clauses: List[str] = []
    if only_approved:
        clauses.append("approvato = 1")
    if only_active:
        clauses.append("attivo = 1")
    where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    with get_conn() as conn:
        rows = conn.execute(
            f"SELECT * FROM template_fornitore {where} "
            f"ORDER BY utilizzo_count DESC, fornitore_label ASC, tipo_documento ASC, variante ASC"
        ).fetchall()
    out: List[Dict[str, Any]] = []
    for r in rows:
        d = dict(r)
        try:
            d["schema_colonne"] = json.loads(d.get("schema_colonne_json") or "[]")
        except Exception:
            d["schema_colonne"] = []
        out.append(d)
    return out


def get_template_by_id(template_id: int) -> Optional[Dict[str, Any]]:
    """Restituisce un singolo template fornitore per ID."""
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM template_fornitore WHERE id = ?", (int(template_id),)).fetchone()
    if not row:
        return None
    d = dict(row)
    try:
        d["schema_colonne"] = json.loads(d.get("schema_colonne_json") or "[]")
    except Exception:
        d["schema_colonne"] = []
    return d


def get_template_for_doc(fornitore: str, tipo_documento: str = "DDT") -> Optional[Dict[str, Any]]:
    """Trova il template attivo e approvato corrispondente a fornitore e tipo documento."""
    f_norm = _norm_template_key(fornitore)
    t_norm = str(tipo_documento or "DDT").strip().upper()
    if not f_norm:
        return None
    for tpl in list_templates(only_approved=True, only_active=True):
        if str(tpl.get("tipo_documento") or "").upper() != t_norm:
            continue
        k = _norm_template_key(tpl.get("fornitore_key") or "")
        if k and (k in f_norm or f_norm in k):
            return tpl
    return None


def upsert_template(data: Dict[str, Any]) -> Dict[str, Any]:
    """Crea o aggiorna un template fornitore multi-tipo/variante con area fiscale e parole di riconoscimento."""
    label = str(data.get("fornitore_label") or data.get("fornitore_key") or "").strip()
    key = _norm_template_key(data.get("fornitore_key") or label)
    if not key:
        raise ValueError("fornitore_key o fornitore_label obbligatorio.")
    tipo = str(data.get("tipo_documento") or "DDT").strip().upper()
    variante = str(data.get("variante") or "DEFAULT").strip().upper() or "DEFAULT"
    attivo = 1 if data.get("attivo", True) else 0
    area_fiscale = str(data.get("area_fiscale") or "IT").strip().upper()
    if area_fiscale not in ("IT", "UE", "EXTRA_UE"):
        area_fiscale = "IT"
    parole = str(data.get("parole_riconoscimento") or "").strip()
    if not parole:
        parole = f"{key}, {label}" if label and label.upper() != key.upper() else key
    cols = data.get("schema_colonne")
    cols_json = json.dumps(cols, ensure_ascii=False) if isinstance(cols, list) else str(data.get("schema_colonne_json") or "[]")
    istruzioni = str(data.get("istruzioni_ai") or "").strip()
    approvato = 1 if data.get("approvato", True) else 0
    estrai_codice_metel = 1 if data.get("estrai_codice_metel", False) else 0
    arrotondamento_modo = str(data.get("arrotondamento_modo") or "TOTALE_RIGA").strip().upper()
    if arrotondamento_modo not in ("TOTALE_RIGA", "NETTO_UNITARIO"):
        arrotondamento_modo = "TOTALE_RIGA"
    try:
        arrotondamento_decimali = max(2, min(4, int(data.get("arrotondamento_decimali") or 4)))
    except (TypeError, ValueError):
        arrotondamento_decimali = 4
    azienda_id = str(data.get("azienda_id") or "DEFAULT").strip() or "DEFAULT"
    device_id = get_setting("device_id")

    with get_conn() as conn:
        existing = conn.execute(
            "SELECT id, record_uuid FROM template_fornitore WHERE fornitore_key = ? AND tipo_documento = ? AND variante = ?",
            (key, tipo, variante),
        ).fetchone()
        rec_uuid = str(existing["record_uuid"] or uuid.uuid4()) if existing else str(data.get("record_uuid") or uuid.uuid4())
        conn.execute(
            """
            INSERT INTO template_fornitore (
                record_uuid, azienda_id, fornitore_key, fornitore_label, tipo_documento,
                variante, attivo, area_fiscale, parole_riconoscimento,
                schema_colonne_json, istruzioni_ai, approvato,
                estrai_codice_metel, arrotondamento_modo, arrotondamento_decimali,
                updated_by_device, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, datetime('now', 'localtime'))
            ON CONFLICT(fornitore_key, tipo_documento, variante) DO UPDATE SET
                fornitore_label = excluded.fornitore_label,
                attivo = excluded.attivo,
                area_fiscale = excluded.area_fiscale,
                parole_riconoscimento = excluded.parole_riconoscimento,
                schema_colonne_json = excluded.schema_colonne_json,
                istruzioni_ai = excluded.istruzioni_ai,
                approvato = excluded.approvato,
                estrai_codice_metel = excluded.estrai_codice_metel,
                arrotondamento_modo = excluded.arrotondamento_modo,
                arrotondamento_decimali = excluded.arrotondamento_decimali,
                consecutive_failures = 0,
                layout_warning = 0,
                updated_by_device = excluded.updated_by_device,
                updated_at = datetime('now', 'localtime')
            """,
            (
                rec_uuid, azienda_id, key, label or key, tipo,
                variante, attivo, area_fiscale, parole,
                cols_json, istruzioni, approvato,
                estrai_codice_metel, arrotondamento_modo, arrotondamento_decimali,
                device_id,
            ),
        )
        row = conn.execute(
            "SELECT * FROM template_fornitore WHERE fornitore_key = ? AND tipo_documento = ? AND variante = ?",
            (key, tipo, variante),
        ).fetchone()
    res = dict(row)
    try:
        res["schema_colonne"] = json.loads(res.get("schema_colonne_json") or "[]")
    except Exception:
        res["schema_colonne"] = []
    return res


def toggle_template_active(template_id: int, attivo: Optional[bool] = None) -> Optional[Dict[str, Any]]:
    """Attiva o disattiva un template senza eliminarlo."""
    with get_conn() as conn:
        row = conn.execute("SELECT id, attivo FROM template_fornitore WHERE id = ?", (int(template_id),)).fetchone()
        if not row:
            return None
        new_val = (1 if attivo else 0) if attivo is not None else (0 if int(row["attivo"] or 0) else 1)
        conn.execute(
            "UPDATE template_fornitore SET attivo = ?, updated_at = datetime('now', 'localtime') WHERE id = ?",
            (new_val, int(template_id)),
        )
    return get_template_by_id(template_id)


def delete_template(template_id: int) -> bool:
    """Elimina un template fornitore per ID."""
    with get_conn() as conn:
        cur = conn.execute("DELETE FROM template_fornitore WHERE id = ?", (int(template_id),))
        return cur.rowcount > 0


def record_template_outcome(template_id: Optional[int], success: bool) -> Optional[Dict[str, Any]]:
    """Aggiorna statistiche utilizzo e salute layout: dopo 2+ fallimenti consecutivi attiva layout_warning=1."""
    if not template_id:
        return None
    with get_conn() as conn:
        row = conn.execute(
            "SELECT id, utilizzo_count, consecutive_failures FROM template_fornitore WHERE id = ?",
            (int(template_id),),
        ).fetchone()
        if not row:
            return None
        uses = int(row["utilizzo_count"] or 0) + 1
        if success:
            failures = 0
            warn = 0
        else:
            failures = int(row["consecutive_failures"] or 0) + 1
            warn = 1 if failures >= 2 else 0
        conn.execute(
            """
            UPDATE template_fornitore
            SET utilizzo_count = ?, consecutive_failures = ?, layout_warning = ?,
                updated_at = datetime('now', 'localtime')
            WHERE id = ?
            """,
            (uses, failures, warn, int(template_id)),
        )
    return get_template_by_id(template_id)
