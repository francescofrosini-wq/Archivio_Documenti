"""Rotte API per caricamento singolo/multiplo, scrematura locale, coda persistente e worker Gemini Flash."""

import tempfile
import threading
from pathlib import Path
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile

from backend.api.security import set_activity, verify_local_mutation
from backend.domain.smart_merge import save_extracted_document
from backend.domain.validators import normalize_tipo_doc
from backend.pipeline.gemini_client import extract_prepared_group_with_flash
from backend.pipeline.job_queue import (
    claim_next_pending_job,
    enqueue_screened_batch,
    get_queue_counts,
    list_jobs,
    mark_job_completed,
    mark_job_failed,
    retry_failed_jobs,
)
from backend.pipeline.local_screening import IncomingFile, screen_and_sort_batch
from backend.pipeline.pdf_splitter import prepare_pdf_groups
from backend.storage.database import add_log
from backend.storage.file_archive import archive_document_file, parse_doc_date

router = APIRouter(prefix="/api", tags=["upload-queue"])

_WORKER_LOCK = threading.Lock()
_WORKER_RUNNING = False


def _process_single_job(job: Dict[str, Any], force_pro: bool = False, split_scanned: bool = True) -> List[int]:
    """Elabora un singolo job in coda (split locale -> gate -> Gemini Flash -> Smart Merge)."""
    job_id = int(job["id"])
    filename = str(job.get("filename") or f"job_{job_id}.pdf")
    stored_path = Path(str(job.get("stored_path") or ""))
    if not stored_path.exists():
        raise RuntimeError(f"File temporaneo di coda non trovato per '{filename}'.")

    pdf_bytes = stored_path.read_bytes()
    groups = prepare_pdf_groups(
        pdf_bytes,
        filename=filename,
        split_scanned_per_page=split_scanned,
        check_db_duplicates=True,
    )
    if not groups:
        raise RuntimeError(f"PDF '{filename}' privo di pagine elaborabili.")

    created_ids: List[int] = []
    total_groups = len(groups)
    for idx, grp in enumerate(groups, start=1):
        pct = 20 + int((idx - 1) / max(1, total_groups) * 70)
        set_activity(True, "AI_ESTRAZIONE", f"{filename}: gruppo {idx}/{total_groups} ({grp.note})", pct)

        if grp.is_duplicate:
            if grp.duplicate_doc_id:
                created_ids.append(grp.duplicate_doc_id)
            add_log("INFO", "PIPELINE", f"{filename} gruppo {idx}: saltato perché duplicato ({grp.note}).")
            continue

        with tempfile.NamedTemporaryFile(suffix=".pdf", delete=False) as g_tmp:
            g_tmp_path = Path(g_tmp.name)
            g_tmp.write(grp.pdf_bytes)

        try:
            if not grp.needs_ai:
                anno, mese, data_iso = parse_doc_date(grp.doc_date_local)
                archived = archive_document_file(
                    g_tmp_path,
                    fornitore=filename,
                    numero_doc=f"REV_{grp.sha256[:6]}",
                    anno=anno,
                    mese=mese,
                    tipo_documento="DA_REVISIONARE",
                )
                doc_id, _st, _merged = save_extracted_document(
                    fornitore=filename,
                    destinatario_nome="",
                    destinatario_piva="",
                    tipo_documento="DA_REVISIONARE",
                    numero_ddt=f"REV-{grp.sha256[:6].upper()}",
                    data_ddt=data_iso,
                    pdf_path=str(archived),
                    pdf_sha256=grp.sha256,
                    totale_dichiarato=None,
                    imponibile=None,
                    iva_importo=None,
                    totale_ivato=None,
                    data_scadenza=None,
                    riferimenti_ddt=None,
                    ddt_cieco=False,
                    modello_ai="RULES_ONLY",
                    righe_in=[],
                    motivo_extra=grp.note,
                    extracted_text=grp.extracted_text,
                    source_channel=str(job.get("source_channel") or "UPLOAD"),
                )
                created_ids.append(doc_id)
                continue

            extracted, model_name, _elapsed = extract_prepared_group_with_flash(grp, force_pro=force_pro)
            for doc_ext in extracted.documenti:
                anno, mese, _data_iso = parse_doc_date(doc_ext.data_documento or grp.doc_date_local)
                tipo_norm = normalize_tipo_doc(doc_ext.tipo_documento, fallback="DA_REVISIONARE")
                archived = archive_document_file(
                    g_tmp_path,
                    fornitore=doc_ext.fornitore,
                    numero_doc=doc_ext.numero_documento,
                    anno=anno,
                    mese=mese,
                    tipo_documento=tipo_norm,
                )
                doc_id, _st, _merged = save_extracted_document(
                    fornitore=doc_ext.fornitore,
                    destinatario_nome=doc_ext.destinatario_nome,
                    destinatario_piva=doc_ext.destinatario_piva,
                    tipo_documento=tipo_norm,
                    numero_ddt=doc_ext.numero_documento,
                    data_ddt=doc_ext.data_documento or grp.doc_date_local,
                    pdf_path=str(archived),
                    pdf_sha256=grp.sha256,
                    totale_dichiarato=doc_ext.totale_documento_dichiarato,
                    imponibile=doc_ext.imponibile,
                    iva_importo=doc_ext.iva_importo,
                    totale_ivato=doc_ext.totale_ivato,
                    data_scadenza=doc_ext.data_scadenza,
                    riferimenti_ddt=doc_ext.riferimenti_ddt,
                    ddt_cieco=doc_ext.ddt_cieco,
                    modello_ai=model_name,
                    righe_in=[r.model_dump() for r in doc_ext.righe],
                    extracted_text=grp.extracted_text,
                    source_channel=str(job.get("source_channel") or "UPLOAD"),
                )
                created_ids.append(doc_id)
        finally:
            g_tmp_path.unlink(missing_ok=True)

    return created_ids


def process_pending_queue_sync(
    batch_id: Optional[str] = None,
    force_pro: bool = False,
    split_scanned: bool = True,
) -> Dict[str, Any]:
    """Elabora in sequenza cronologica tutti i job IN_CODA (usato sia dal worker background sia dai test)."""
    processed = 0
    failed = 0
    all_doc_ids: List[int] = []
    while True:
        job = claim_next_pending_job(batch_id=batch_id)
        if not job:
            break
        jid = int(job["id"])
        fname = str(job.get("filename") or f"#{jid}")
        date_tag = f" [{job['doc_date_local']}]" if job.get("doc_date_local") else ""
        set_activity(True, "CODA_AI", f"Elaborazione in ordine cronologico: {fname}{date_tag}...", 35)
        try:
            doc_ids = _process_single_job(job, force_pro=force_pro, split_scanned=split_scanned)
            mark_job_completed(jid, doc_ids)
            all_doc_ids.extend(doc_ids)
            processed += 1
        except Exception as exc:
            mark_job_failed(jid, str(exc))
            add_log("ERROR", "JOB_QUEUE", f"Errore job #{jid} ({fname}): {exc}")
            failed += 1

    final_msg = f"Coda completata: {processed} file elaborati, {failed} errori."
    set_activity(False, "COMPLETATO" if failed == 0 else "ERRORE", final_msg, 100 if failed == 0 else 0)
    return {"processed": processed, "failed": failed, "document_ids": all_doc_ids}


def start_queue_worker_if_needed(force_pro: bool = False, split_scanned: bool = True) -> bool:
    """Avvia un worker background singolo se non è già attivo."""
    global _WORKER_RUNNING
    with _WORKER_LOCK:
        if _WORKER_RUNNING:
            return False
        _WORKER_RUNNING = True

    def _run() -> None:
        global _WORKER_RUNNING
        try:
            process_pending_queue_sync(batch_id=None, force_pro=force_pro, split_scanned=split_scanned)
        finally:
            with _WORKER_LOCK:
                _WORKER_RUNNING = False

    threading.Thread(target=_run, daemon=True, name="archivio-queue-worker").start()
    return True


def is_queue_worker_running() -> bool:
    with _WORKER_LOCK:
        return _WORKER_RUNNING


@router.post("/upload-batch", dependencies=[Depends(verify_local_mutation)])
async def api_upload_batch(
    files: List[UploadFile] = File(...),
    force_pro: bool = Query(default=False),
    split_scanned: bool = Query(default=True),
    sync_mode: bool = Query(default=False),
) -> Dict[str, Any]:
    """Carica uno o più PDF, esegue scrematura + ordinamento cronologico in locale e accoda per Gemini Flash."""
    if not files:
        raise HTTPException(status_code=400, detail="Nessun file ricevuto.")

    set_activity(True, "SCREMATURA_LOCALE", f"Controllo integrità, hash e pertinenza su {len(files)} file...", 12)
    incoming: List[IncomingFile] = []
    for f in files:
        content = await f.read()
        incoming.append(IncomingFile(filename=f.filename or "documento.pdf", content=content, source_channel="UPLOAD"))

    batch_res = screen_and_sort_batch(incoming, check_db_duplicate=True)
    enq = enqueue_screened_batch(batch_res)
    summary = enq["summary"]

    ordered_preview = [
        {
            "filename": x.filename,
            "doc_date_local": x.doc_date_local or "SENZA DATA",
            "is_scanned": x.is_scanned,
            "needs_ai": x.needs_ai,
            "reason": x.reason,
        }
        for x in batch_res["ordered_ready"]
    ]
    skipped_items = [
        {"filename": x.filename, "category": "DUPLICATO", "reason": x.reason, "duplicate_doc_id": x.duplicate_doc_id}
        for x in batch_res["duplicates"]
    ] + [
        {"filename": x.filename, "category": "NON_VALIDO", "reason": x.reason}
        for x in batch_res["invalid"]
    ] + [
        {"filename": x.filename, "category": "NON_PERTINENTE", "reason": x.reason}
        for x in batch_res["irrelevant"]
    ]

    msg = (
        f"Ricevuti {summary['total_received']} PDF: "
        f"{summary['ready_for_processing']} ordinati e accodati per Gemini Flash, "
        f"{summary['duplicates_skipped']} duplicati saltati, "
        f"{summary['invalid_rejected'] + summary['irrelevant_filtered']} filtrati in locale."
    )

    sync_exec: Optional[Dict[str, Any]] = None
    if summary["ready_for_processing"] > 0:
        if sync_mode:
            sync_exec = process_pending_queue_sync(batch_id=enq["batch_id"], force_pro=force_pro, split_scanned=split_scanned)
        else:
            start_queue_worker_if_needed(force_pro=force_pro, split_scanned=split_scanned)
    else:
        set_activity(False, "SCREMATO_LOCALE", msg, 100)

    return {
        "ok": True,
        "batch_id": enq["batch_id"],
        "summary": summary,
        "ordered_queue": ordered_preview,
        "skipped_local": skipped_items,
        "sync_result": sync_exec,
        "message": msg,
    }


@router.post("/upload", dependencies=[Depends(verify_local_mutation)])
async def api_upload_single(
    file: UploadFile = File(...),
    force_pro: bool = Query(default=False),
    split_scanned: bool = Query(default=True),
) -> Dict[str, Any]:
    """Compatibilità upload singolo: applica comunque scrematura locale completa prima di Gemini Flash."""
    content = await file.read()
    filename = file.filename or "upload.pdf"
    batch_res = screen_and_sort_batch([IncomingFile(filename=filename, content=content)], check_db_duplicate=True)

    if batch_res["invalid"]:
        raise HTTPException(status_code=400, detail=batch_res["invalid"][0].reason)
    if batch_res["duplicates"]:
        dup = batch_res["duplicates"][0]
        set_activity(False, "DUPLICATO", dup.reason, 100)
        return {"ok": True, "duplicate": True, "document_id": dup.duplicate_doc_id, "message": dup.reason}
    if batch_res["irrelevant"]:
        irr = batch_res["irrelevant"][0]
        enqueue_screened_batch(batch_res)
        set_activity(False, "SCARTATO_LOCALE", irr.reason, 100)
        return {"ok": True, "filtered_local": True, "document_ids": [], "message": irr.reason}

    enq = enqueue_screened_batch(batch_res)
    exec_res = process_pending_queue_sync(batch_id=enq["batch_id"], force_pro=force_pro, split_scanned=split_scanned)
    if exec_res["failed"] > 0 and not exec_res["document_ids"]:
        jobs = list_jobs(batch_id=enq["batch_id"], limit=5)
        err_msg = jobs[0].get("error_message") if jobs else "Errore elaborazione documento."
        raise HTTPException(status_code=500, detail=err_msg)
    return {
        "ok": True,
        "duplicate": False,
        "batch_id": enq["batch_id"],
        "document_ids": exec_res["document_ids"],
        "message": f"{filename}: elaborati {len(exec_res['document_ids'])} documenti.",
    }


@router.get("/queue")
def api_queue_status(
    batch_id: Optional[str] = Query(default=None),
    status: Optional[str] = Query(default=None),
    limit: int = Query(default=100),
) -> Dict[str, Any]:
    """Restituisce l'elenco dei lavori in coda, i contatori e lo stato del worker."""
    return {
        "ok": True,
        "worker_running": is_queue_worker_running(),
        "counts": get_queue_counts(batch_id=batch_id),
        "jobs": list_jobs(batch_id=batch_id, status=status, limit=limit),
    }


@router.post("/queue/retry-failed", dependencies=[Depends(verify_local_mutation)])
def api_queue_retry_failed(batch_id: Optional[str] = Query(default=None)) -> Dict[str, Any]:
    """Rimette in coda tutti i file falliti e riavvia il worker."""
    retried = retry_failed_jobs(batch_id=batch_id)
    if retried > 0:
        start_queue_worker_if_needed()
    return {"ok": True, "retried": retried, "message": f"Rimessi in coda {retried} file."}
