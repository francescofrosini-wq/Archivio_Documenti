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
    """Crea un backup consistente del database SQLite usando l'API online backup."""
    paths = ensure_data_dirs()
    if not paths.db_path.exists() or paths.db_path.stat().st_size == 0:
        return None
    safe_reason = re.sub(r"[^a-zA-Z0-9_\-]+", "_", str(reason or "auto")).strip("_") or "auto"
    ts = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
    bak_path = paths.backup_dir / f"archivio_documenti_{safe_reason}_{ts}.db"
    src = sqlite3.connect(str(paths.db_path), timeout=10.0)
    dst = sqlite3.connect(str(bak_path), timeout=10.0)
    try:
        src.backup(dst)
    finally:
        dst.close()
        src.close()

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
    """Azzera documenti e log in sicurezza dopo aver creato un backup completo."""
    backup = create_db_backup(keep=15, reason="pre_reset")
    with get_conn() as conn:
        conn.execute("DELETE FROM righe")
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


def find_document_by_sha256(sha256_hex: str) -> Optional[Dict[str, Any]]:
    """Cerca un documento già archiviato tramite hash SHA-256."""
    if not sha256_hex:
        return None
    with get_conn() as conn:
        row = conn.execute(
            "SELECT id, stato, fornitore, numero_ddt, tipo_documento, pdf_path "
            "FROM documenti WHERE pdf_sha256 = ? LIMIT 1",
            (sha256_hex.strip().lower(),),
        ).fetchone()
    return dict(row) if row else None


def _enrich_doc_extra(doc: Dict[str, Any]) -> Dict[str, Any]:
    """Espone in modo leggibile auto_corrections e auto_corrections_count estratti da extra_json."""
    corrs: List[str] = []
    raw_extra = doc.get("extra_json")
    if raw_extra:
        try:
            obj = json.loads(raw_extra)
            if isinstance(obj, dict) and isinstance(obj.get("auto_corrections"), list):
                corrs = [str(x) for x in obj["auto_corrections"] if str(x).strip()]
        except Exception:
            corrs = []
    doc["auto_corrections"] = corrs
    doc["auto_corrections_count"] = len(corrs)
    return doc


def list_documents(
    anno: Optional[int] = None,
    mese: Optional[int] = None,
    tipo_documento: Optional[str] = None,
    fornitore: Optional[str] = None,
    stato: Optional[str] = None,
    q: Optional[str] = None,
) -> List[Dict[str, Any]]:
    """Restituisce l'elenco documenti filtrato per anno, mese, tipo, fornitore, stato o testo libero."""
    clauses: List[str] = []
    params: List[Any] = []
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


def delete_document(doc_id: int) -> bool:
    """Elimina un documento e le sue righe (ON DELETE CASCADE)."""
    with get_conn() as conn:
        cur = conn.execute("DELETE FROM documenti WHERE id = ?", (int(doc_id),))
        return cur.rowcount > 0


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
                schema_colonne_json, istruzioni_ai, approvato, updated_by_device, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, datetime('now', 'localtime'))
            ON CONFLICT(fornitore_key, tipo_documento, variante) DO UPDATE SET
                fornitore_label = excluded.fornitore_label,
                attivo = excluded.attivo,
                area_fiscale = excluded.area_fiscale,
                parole_riconoscimento = excluded.parole_riconoscimento,
                schema_colonne_json = excluded.schema_colonne_json,
                istruzioni_ai = excluded.istruzioni_ai,
                approvato = excluded.approvato,
                consecutive_failures = 0,
                layout_warning = 0,
                updated_by_device = excluded.updated_by_device,
                updated_at = datetime('now', 'localtime')
            """,
            (
                rec_uuid, azienda_id, key, label or key, tipo,
                variante, attivo, area_fiscale, parole,
                cols_json, istruzioni, approvato, device_id,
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
