"""Coda lavori persistente su SQLite per elaborazioni locali, rete di salvataggio (Forza invio) e invii ordinati a Gemini."""

import json
import uuid
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

from backend.config import ensure_data_dirs
from backend.pipeline.local_screening import ScreeningResult
from backend.storage.database import add_log, get_conn
from backend.storage.file_archive import safe_slug

JOB_STATUS_PENDING = "IN_CODA"
JOB_STATUS_DEFERRED = "POSTICIPATO"
JOB_STATUS_RUNNING = "IN_ELABORAZIONE"
JOB_STATUS_DONE = "COMPLETATO"
JOB_STATUS_DUPLICATE = "DUPLICATO"
JOB_STATUS_FILTERED = "SCARTATO_LOCALE"
JOB_STATUS_ERROR = "ERRORE"


def create_batch_id() -> str:
    """Genera un codice univoco leggibile per il plico: PL-YYYYMMDD-HHMM-XXXX."""
    stamp = datetime.now().strftime("%Y%m%d-%H%M")
    return f"PL-{stamp}-{uuid.uuid4().hex[:4].upper()}"


def is_missing_api_key_error(error_message: Optional[str]) -> bool:
    """Riconosce in modo rigoroso gli errori dovuti a chiave Gemini API mancante/non configurata."""
    low = str(error_message or "").strip().lower()
    if not low:
        return False
    if "api key gemini non configurata" in low:
        return True
    has_key_ref = "api key" in low or "api_key" in low or "chiave gemini" in low or "chiave api" in low
    has_missing = "non configurat" in low or "mancant" in low
    return has_key_ref and has_missing


def _get_staging_dir() -> Path:
    paths = ensure_data_dirs()
    staging = paths.data_root / "queue_staging"
    staging.mkdir(parents=True, exist_ok=True)
    return staging


def _persist_staging_pdf(batch_id: str, order_idx: int, item: ScreeningResult) -> str:
    if not item.pdf_bytes:
        return ""
    staging = _get_staging_dir() / batch_id
    staging.mkdir(parents=True, exist_ok=True)
    stem = safe_slug(Path(item.filename).stem, "DOC")
    dest = staging / f"{order_idx:04d}_{stem}_{item.file_sha256[:8]}.pdf"
    dest.write_bytes(item.pdf_bytes)
    return str(dest)


def enqueue_screened_batch(batch_result: Dict[str, Any], batch_id: Optional[str] = None) -> Dict[str, Any]:
    """Salva l'intero lotto scremato nella tabella job_queue preservando l'ordine cronologico calcolato."""
    bid = batch_id or create_batch_id()
    ordered_ready: List[ScreeningResult] = batch_result.get("ordered_ready") or []
    duplicates: List[ScreeningResult] = batch_result.get("duplicates") or []
    invalid: List[ScreeningResult] = batch_result.get("invalid") or []
    irrelevant: List[ScreeningResult] = batch_result.get("irrelevant") or []

    created_job_ids: List[int] = []
    with get_conn() as conn:
        for order_idx, item in enumerate(ordered_ready, start=1):
            stored_path = _persist_staging_pdf(bid, order_idx, item)
            cur = conn.execute(
                """
                INSERT INTO job_queue (
                    batch_id, filename, stored_path, file_sha256, source_type, source_channel,
                    doc_date_local, priority_order, status, is_scanned, needs_ai, local_reason
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    bid,
                    item.filename,
                    stored_path,
                    item.file_sha256,
                    item.pdf_kind or "PDF",
                    item.source_channel,
                    item.doc_date_local,
                    order_idx,
                    JOB_STATUS_PENDING,
                    1 if item.is_scanned else 0,
                    1 if item.needs_ai else 0,
                    item.reason,
                ),
            )
            created_job_ids.append(int(cur.lastrowid))

        for item in duplicates:
            res_ids = json.dumps([item.duplicate_doc_id] if item.duplicate_doc_id else [])
            conn.execute(
                """
                INSERT INTO job_queue (
                    batch_id, filename, stored_path, file_sha256, source_type, source_channel,
                    doc_date_local, priority_order, status, is_scanned, needs_ai, local_reason, result_doc_ids
                ) VALUES (?, ?, '', ?, ?, ?, '', 0, ?, ?, 0, ?, ?)
                """,
                (
                    bid,
                    item.filename,
                    item.file_sha256,
                    item.pdf_kind or "PDF",
                    item.source_channel,
                    JOB_STATUS_DUPLICATE,
                    1 if item.is_scanned else 0,
                    item.reason,
                    res_ids,
                ),
            )

        for idx_inv, item in enumerate(invalid, start=1):
            conn.execute(
                """
                INSERT INTO job_queue (
                    batch_id, filename, stored_path, file_sha256, source_type, source_channel,
                    doc_date_local, priority_order, status, is_scanned, needs_ai, local_reason
                ) VALUES (?, ?, '', ?, 'PDF_INVALIDO', ?, ?, 0, ?, 0, 0, ?)
                """,
                (
                    bid,
                    item.filename,
                    item.file_sha256,
                    item.source_channel,
                    item.doc_date_local,
                    JOB_STATUS_FILTERED,
                    item.reason,
                ),
            )

        # Per i file integri ma filtrati (pertinenza o regola SCARTA_IN_LOCALE) conserviamo lo staging per 'Forza invio'
        for idx_irr, item in enumerate(irrelevant, start=1):
            stored_path = _persist_staging_pdf(bid, 9000 + idx_irr, item)
            conn.execute(
                """
                INSERT INTO job_queue (
                    batch_id, filename, stored_path, file_sha256, source_type, source_channel,
                    doc_date_local, priority_order, status, is_scanned, needs_ai, local_reason
                ) VALUES (?, ?, ?, ?, ?, ?, ?, 0, ?, ?, 0, ?)
                """,
                (
                    bid,
                    item.filename,
                    stored_path,
                    item.file_sha256,
                    item.pdf_kind or "PDF",
                    item.source_channel,
                    item.doc_date_local,
                    JOB_STATUS_FILTERED,
                    1 if item.is_scanned else 0,
                    item.reason,
                ),
            )

    summary = dict(batch_result.get("summary") or {})
    add_log(
        "INFO",
        "JOB_QUEUE",
        (
            f"Lotto {bid}: ricevuti={summary.get('total_received', 0)}, "
            f"accodati={len(created_job_ids)}, duplicati={len(duplicates)}, "
            f"scartati_locali={len(invalid) + len(irrelevant)}."
        ),
    )
    return {"batch_id": bid, "queued_job_ids": created_job_ids, "summary": summary}


def retry_missing_key_and_pending_jobs(batch_id: Optional[str] = None) -> Dict[str, int]:
    """Rimette in coda solo i job falliti per chiave Gemini mancante (lascia fermi gli altri errori) e conta i job IN_CODA."""
    with get_conn() as conn:
        if batch_id:
            rows = conn.execute(
                "SELECT id, error_message FROM job_queue WHERE status = ? AND batch_id = ?",
                (JOB_STATUS_ERROR, batch_id.strip()),
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT id, error_message FROM job_queue WHERE status = ?",
                (JOB_STATUS_ERROR,),
            ).fetchall()
        to_retry = [int(r["id"]) for r in rows if is_missing_api_key_error(r["error_message"])]
        for jid in to_retry:
            conn.execute(
                "UPDATE job_queue SET status = ?, error_message = '', updated_at = datetime('now', 'localtime') "
                "WHERE id = ? AND status = ?",
                (JOB_STATUS_PENDING, jid, JOB_STATUS_ERROR),
            )
        if batch_id:
            pending_cnt = int(
                conn.execute(
                    "SELECT COUNT(*) FROM job_queue WHERE status = ? AND batch_id = ?",
                    (JOB_STATUS_PENDING, batch_id.strip()),
                ).fetchone()[0]
            )
        else:
            pending_cnt = int(
                conn.execute(
                    "SELECT COUNT(*) FROM job_queue WHERE status = ?",
                    (JOB_STATUS_PENDING,),
                ).fetchone()[0]
            )
    if to_retry:
        add_log(
            "INFO",
            "JOB_QUEUE",
            f"Rimessi in coda {len(to_retry)} job fermati per chiave Gemini mancante (totale pronti: {pending_cnt}).",
        )
    return {"retried_missing_key": len(to_retry), "pending_count": pending_cnt}


def list_jobs(
    batch_id: Optional[str] = None,
    status: Optional[str] = None,
    limit: int = 100,
) -> List[Dict[str, Any]]:
    """Restituisce i job della coda filtrati per lotto o stato, indicando se è possibile forzare l'invio a Gemini."""
    clauses: List[str] = []
    params: List[Any] = []
    if batch_id:
        clauses.append("batch_id = ?")
        params.append(batch_id.strip())
    if status:
        clauses.append("UPPER(status) = ?")
        params.append(status.strip().upper())
    where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    params.append(max(1, min(int(limit or 100), 500)))
    with get_conn() as conn:
        rows = conn.execute(
            f"SELECT * FROM job_queue {where} ORDER BY id DESC LIMIT ?",
            tuple(params),
        ).fetchall()
    out: List[Dict[str, Any]] = []
    for r in rows:
        d = dict(r)
        try:
            d["result_doc_ids"] = json.loads(d.get("result_doc_ids") or "[]")
        except Exception:
            d["result_doc_ids"] = []
        spath = str(d.get("stored_path") or "").strip()
        d["can_force_send"] = bool(
            d.get("status") == JOB_STATUS_FILTERED and spath and Path(spath).exists()
        )
        d["is_missing_key_error"] = bool(
            d.get("status") == JOB_STATUS_ERROR and is_missing_api_key_error(d.get("error_message"))
        )
        out.append(d)
    return out


def claim_next_pending_job(batch_id: Optional[str] = None) -> Optional[Dict[str, Any]]:
    """Prende in carico atomicamente il prossimo file in coda rispettando l'ordine cronologico (Regola 5)."""
    from backend.config import ensure_data_dirs
    import sqlite3

    paths = ensure_data_dirs()
    conn = sqlite3.connect(str(paths.db_path), timeout=15.0, isolation_level=None)
    conn.row_factory = sqlite3.Row
    try:
        conn.execute("PRAGMA busy_timeout = 10000;")
        conn.execute("BEGIN IMMEDIATE;")
        if batch_id:
            row = conn.execute(
                "SELECT * FROM job_queue WHERE status = ? AND batch_id = ? "
                "ORDER BY priority_order ASC, id ASC LIMIT 1",
                (JOB_STATUS_PENDING, batch_id.strip()),
            ).fetchone()
        else:
            row = conn.execute(
                "SELECT * FROM job_queue WHERE status = ? "
                "ORDER BY CASE WHEN COALESCE(doc_date_local, '') = '' THEN 1 ELSE 0 END ASC, "
                "doc_date_local ASC, priority_order ASC, id ASC LIMIT 1",
                (JOB_STATUS_PENDING,),
            ).fetchone()
        if not row:
            conn.execute("COMMIT;")
            return None
        jid = int(row["id"])
        cur = conn.execute(
            """
            UPDATE job_queue
            SET status = ?, attempts = attempts + 1, updated_at = datetime('now', 'localtime')
            WHERE id = ? AND status = ?
            """,
            (JOB_STATUS_RUNNING, jid, JOB_STATUS_PENDING),
        )
        if cur.rowcount != 1:
            conn.execute("ROLLBACK;")
            return None
        updated = conn.execute("SELECT * FROM job_queue WHERE id = ?", (jid,)).fetchone()
        conn.execute("COMMIT;")
        return dict(updated) if updated else None
    except Exception:
        if conn.in_transaction:
            conn.execute("ROLLBACK;")
        raise
    finally:
        conn.close()


def force_send_filtered_job(job_id: int) -> Optional[Dict[str, Any]]:
    """Rete di salvataggio: forza l'invio a Gemini Flash di un job SCARTATO_LOCALE (se il PDF di staging è presente)."""
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM job_queue WHERE id = ?", (int(job_id),)).fetchone()
        if not row or str(row["status"] or "").upper() != JOB_STATUS_FILTERED:
            return None
        spath = str(row["stored_path"] or "").strip()
        if not spath or not Path(spath).exists():
            raise ValueError("File PDF temporaneo non più disponibile per questo elemento scartato.")
        new_reason = f"Invio forzato manualmente dall'utente (era: {str(row['local_reason'] or '').strip()})"[:500]
        cur = conn.execute(
            "UPDATE job_queue SET status = ?, needs_ai = 1, error_message = '', local_reason = ?, "
            "updated_at = datetime('now', 'localtime') WHERE id = ? AND status = ?",
            (JOB_STATUS_PENDING, new_reason, int(job_id), JOB_STATUS_FILTERED),
        )
        if cur.rowcount != 1:
            return None
        updated = conn.execute("SELECT * FROM job_queue WHERE id = ?", (int(job_id),)).fetchone()
    add_log("INFO", "JOB_QUEUE", f"Job #{job_id}: forzato invio manuale a Gemini Flash.")
    return dict(updated) if updated else None


def defer_job_in_queue(job_id: int) -> Optional[Dict[str, Any]]:
    """Posticipa un job IN_CODA mettendolo in stato POSTICIPATO (saltato dal worker finché non viene ripreso)."""
    with get_conn() as conn:
        cur = conn.execute(
            """
            UPDATE job_queue
            SET status = ?, updated_at = datetime('now', 'localtime')
            WHERE id = ? AND status = ?
            """,
            (JOB_STATUS_DEFERRED, int(job_id), JOB_STATUS_PENDING),
        )
        if cur.rowcount == 0:
            return None
        updated = conn.execute("SELECT * FROM job_queue WHERE id = ?", (int(job_id),)).fetchone()
    add_log("INFO", "JOB_QUEUE", f"Job #{job_id}: posticipato dall'utente.")
    return dict(updated) if updated else None


def resume_deferred_job(job_id: int) -> Optional[Dict[str, Any]]:
    """Rimette in coda (IN_CODA) un job precedentemente POSTICIPATO."""
    with get_conn() as conn:
        cur = conn.execute(
            """
            UPDATE job_queue
            SET status = ?, error_message = '', updated_at = datetime('now', 'localtime')
            WHERE id = ? AND status = ?
            """,
            (JOB_STATUS_PENDING, int(job_id), JOB_STATUS_DEFERRED),
        )
        if cur.rowcount == 0:
            return None
        updated = conn.execute("SELECT * FROM job_queue WHERE id = ?", (int(job_id),)).fetchone()
    add_log("INFO", "JOB_QUEUE", f"Job #{job_id}: rimesso in coda dall'utente.")
    return dict(updated) if updated else None


def discard_job_from_queue(job_id: int, reason: str = "Scartato manualmente dall'utente") -> bool:
    """Scarta un job dalla coda solo se non è già completato o in elaborazione attiva."""
    with get_conn() as conn:
        cur = conn.execute(
            """
            UPDATE job_queue
            SET status = ?, needs_ai = 0, local_reason = ?, error_message = '',
                updated_at = datetime('now', 'localtime')
            WHERE id = ? AND status IN (?, ?, ?, ?)
            """,
            (
                JOB_STATUS_FILTERED,
                str(reason or "Scartato manualmente")[:500],
                int(job_id),
                JOB_STATUS_PENDING,
                JOB_STATUS_DEFERRED,
                JOB_STATUS_ERROR,
                JOB_STATUS_FILTERED,
            ),
        )
        if cur.rowcount == 0:
            return False
    add_log("INFO", "JOB_QUEUE", f"Job #{job_id}: scartato manualmente ({reason}).")
    return True


def mark_job_completed(job_id: int, doc_ids: List[int], note: str = "") -> None:
    """Segna un job completato e rimuove il file temporaneo di staging."""
    with get_conn() as conn:
        row = conn.execute("SELECT stored_path, local_reason FROM job_queue WHERE id = ?", (int(job_id),)).fetchone()
        final_reason = note or (str(row["local_reason"] or "") if row else "")
        conn.execute(
            """
            UPDATE job_queue
            SET status = ?, result_doc_ids = ?, local_reason = ?, error_message = '',
                updated_at = datetime('now', 'localtime')
            WHERE id = ?
            """,
            (JOB_STATUS_DONE, json.dumps(doc_ids), final_reason, int(job_id)),
        )
    if row and row["stored_path"]:
        try:
            Path(str(row["stored_path"])).unlink(missing_ok=True)
        except Exception:
            pass


def mark_job_failed(job_id: int, error_message: str) -> None:
    """Registra l'errore di un job mantenendo il file in staging per consentire un retry sicuro."""
    with get_conn() as conn:
        conn.execute(
            """
            UPDATE job_queue
            SET status = ?, error_message = ?, updated_at = datetime('now', 'localtime')
            WHERE id = ?
            """,
            (JOB_STATUS_ERROR, str(error_message or "")[:1500], int(job_id)),
        )


def retry_failed_jobs(batch_id: Optional[str] = None) -> int:
    """Rimette in coda tutti i job falliti (es. dopo un calo temporaneo di rete)."""
    with get_conn() as conn:
        if batch_id:
            cur = conn.execute(
                "UPDATE job_queue SET status = ?, error_message = '', updated_at = datetime('now', 'localtime') "
                "WHERE status = ? AND batch_id = ?",
                (JOB_STATUS_PENDING, JOB_STATUS_ERROR, batch_id.strip()),
            )
        else:
            cur = conn.execute(
                "UPDATE job_queue SET status = ?, error_message = '', updated_at = datetime('now', 'localtime') "
                "WHERE status = ?",
                (JOB_STATUS_PENDING, JOB_STATUS_ERROR),
            )
        return cur.rowcount


def reset_interrupted_jobs(max_attempts: int = 3) -> int:
    """Al riavvio rimette in coda i job interrotti; oltre max_attempts li ferma in ERRORE (anti-loop)."""
    with get_conn() as conn:
        conn.execute(
            "UPDATE job_queue SET status = ?, "
            "error_message = 'Interrotto più volte durante l''elaborazione: riprova manualmente.', "
            "updated_at = datetime('now', 'localtime') "
            "WHERE status = ? AND attempts >= ?",
            (JOB_STATUS_ERROR, JOB_STATUS_RUNNING, max(1, int(max_attempts))),
        )
        cur = conn.execute(
            "UPDATE job_queue SET status = ?, updated_at = datetime('now', 'localtime') "
            "WHERE status = ? AND attempts < ?",
            (JOB_STATUS_PENDING, JOB_STATUS_RUNNING, max(1, int(max_attempts))),
        )
        return cur.rowcount


def get_queue_counts(batch_id: Optional[str] = None) -> Dict[str, int]:
    """Restituisce i contatori sintetici degli stati della coda (per badge sidebar e banner live)."""
    where = "WHERE batch_id = ?" if batch_id else ""
    params = (batch_id.strip(),) if batch_id else ()
    counts = {
        "in_coda": 0,
        "posticipati": 0,
        "in_elaborazione": 0,
        "completati": 0,
        "duplicati": 0,
        "scartati_locali": 0,
        "errori": 0,
    }
    mapping = {
        JOB_STATUS_PENDING: "in_coda",
        JOB_STATUS_DEFERRED: "posticipati",
        JOB_STATUS_RUNNING: "in_elaborazione",
        JOB_STATUS_DONE: "completati",
        JOB_STATUS_DUPLICATE: "duplicati",
        JOB_STATUS_FILTERED: "scartati_locali",
        JOB_STATUS_ERROR: "errori",
    }
    with get_conn() as conn:
        rows = conn.execute(
            f"SELECT status, COUNT(*) AS cnt FROM job_queue {where} GROUP BY status",
            params,
        ).fetchall()
    for r in rows:
        k = mapping.get(str(r["status"] or "").upper())
        if k:
            counts[k] = int(r["cnt"])
    return counts
