"""Rotte API per precontrollo locale, caricamento singolo/multiplo, divisione blocchi grandi e coda Gemini Flash."""

import asyncio
import json
import tempfile
import threading
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Set

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile

from backend.api.security import get_activity, set_activity, verify_local_mutation
from backend.config import (
    DEFAULT_LARGE_BATCH_MB,
    DEFAULT_LARGE_BATCH_PAGES,
    MAX_BATCH_FILES,
    MAX_BATCH_TOTAL_MB,
    MAX_PDF_MB,
    SQUARING_TOLERANCE_EUR,
)
from backend.domain.accounting import compute_squaring, recalc_lines_and_total
from backend.domain.smart_merge import save_extracted_document
from backend.domain.validators import norm_doc_num_key, norm_vendor_key, normalize_tipo_doc
from backend.ingestion.fatturapa_parser import (
    FatturaPAError,
    FatturaPAMetadataError,
    is_fatturapa_filename,
    parse_fatturapa_bytes,
)
from backend.ingestion.zip_extractor import (
    ZipExtractionError,
    extract_supported_files_from_zip,
    is_zip_filename,
)
from backend.pipeline.gemini_client import (
    extract_prepared_group_with_flash,
    is_auto_pro_on_squaring_enabled,
)
from backend.pipeline.job_queue import (
    claim_next_pending_job,
    defer_job_in_queue,
    discard_job_from_queue,
    enqueue_screened_batch,
    force_send_filtered_job,
    get_queue_counts,
    list_jobs,
    mark_job_completed,
    mark_job_failed,
    resume_deferred_job,
    retry_failed_jobs,
    retry_missing_key_and_pending_jobs,
)
from backend.storage.secrets_dpapi import get_effective_api_key
from backend.pipeline.local_screening import IncomingFile, screen_and_sort_batch, validate_pdf_integrity
from backend.pipeline.pdf_splitter import prepare_pdf_groups
from backend.pipeline.scan_quality import analyze_pdf_quality, split_pdf_into_chunks
from backend.pipeline.template_selector import (
    find_targeted_templates_for_vendor,
    format_templates_block,
    select_initial_templates,
)
from backend.storage.database import (
    add_log,
    find_document_by_sha256,
    get_conn,
    get_setting,
    list_templates,
    record_template_outcome,
)
from backend.storage.file_archive import archive_document_file, compute_bytes_sha256, parse_doc_date

router = APIRouter(prefix="/api", tags=["upload-queue"])

_WORKER_LOCK = threading.Lock()
_WORKER_RUNNING = False
_WORKER_RERUN_REQUESTED = False
_WORKER_RERUN_OPTS: Optional[tuple[bool, bool, str, bool]] = None
_STOP_EVENT = threading.Event()


def _claim_sync_worker() -> bool:
    """Riserva l'esecuzione esclusiva della coda per chiamate sync_mode=True (zero collisioni col worker)."""
    global _WORKER_RUNNING, _WORKER_RERUN_REQUESTED, _WORKER_RERUN_OPTS
    with _WORKER_LOCK:
        if _WORKER_RUNNING:
            return False
        clear_queue_stop()
        _WORKER_RUNNING = True
        _WORKER_RERUN_REQUESTED = False
        _WORKER_RERUN_OPTS = None
        return True


def _release_sync_worker() -> None:
    global _WORKER_RUNNING, _WORKER_RERUN_REQUESTED, _WORKER_RERUN_OPTS
    with _WORKER_LOCK:
        should_rerun = _WORKER_RERUN_REQUESTED and not is_queue_stop_requested()
        rerun_opts = _WORKER_RERUN_OPTS
        _WORKER_RUNNING = False
        _WORKER_RERUN_REQUESTED = False
        _WORKER_RERUN_OPTS = None
    if not should_rerun:
        return
    try:
        pending = int(get_queue_counts().get("in_coda") or 0)
    except Exception as exc:
        add_log("WARN", "JOB_QUEUE", f"Impossibile verificare job in coda dopo upload sincrono: {exc}")
        return
    if pending > 0:
        if rerun_opts is not None:
            f_pro, s_scan, i_mode, d_blank = rerun_opts
            start_queue_worker_if_needed(
                force_pro=f_pro,
                split_scanned=s_scan,
                intake_mode=i_mode,
                discard_blank=d_blank,
                _preserve_stop=True,
            )
        else:
            start_queue_worker_if_needed(_preserve_stop=True)


def request_queue_stop() -> None:
    """Attiva lo stop morbido cooperativo: la coda si fermerà prima del file successivo."""
    global _WORKER_RERUN_REQUESTED, _WORKER_RERUN_OPTS
    with _WORKER_LOCK:
        _STOP_EVENT.set()
        _WORKER_RERUN_REQUESTED = False
        _WORKER_RERUN_OPTS = None


def clear_queue_stop() -> None:
    """Azzera la richiesta di stop morbido all'avvio di una nuova elaborazione."""
    _STOP_EVENT.clear()


def is_queue_stop_requested() -> bool:
    """Restituisce True se l'utente ha chiesto di fermare la coda dopo il file corrente."""
    return _STOP_EVENT.is_set()


def _get_large_batch_thresholds() -> tuple[int, float]:
    try:
        max_pages = max(5, int(get_setting("large_batch_max_pages") or DEFAULT_LARGE_BATCH_PAGES))
    except ValueError:
        max_pages = DEFAULT_LARGE_BATCH_PAGES
    try:
        max_mb = max(2.0, float(get_setting("large_batch_max_mb") or DEFAULT_LARGE_BATCH_MB))
    except ValueError:
        max_mb = DEFAULT_LARGE_BATCH_MB
    return max_pages, max_mb


def _parse_skip_pages_map(raw_json: str) -> Dict[str, Set[int]]:
    if not (raw_json or "").strip():
        return {}
    try:
        parsed = json.loads(raw_json)
    except Exception:
        return {}
    if not isinstance(parsed, dict):
        return {}
    out: Dict[str, Set[int]] = {}
    for fname, pages in parsed.items():
        if isinstance(pages, list):
            out[str(fname)] = {int(p) for p in pages if str(p).isdigit() and int(p) > 0}
    return out


def _estimate_doc_needs_retry(doc_ext: Any) -> tuple[bool, bool]:
    """Valuta in locale se un documento estratto rischia SQUADRATURA o DA_REVISIONARE prima di salvarlo."""
    tipo_norm = normalize_tipo_doc(doc_ext.tipo_documento, fallback="DA_REVISIONARE")
    _righe, tot_calc = recalc_lines_and_total([r.model_dump() for r in (doc_ext.righe or [])])
    _ref, squad = compute_squaring(doc_ext.imponibile, doc_ext.totale_documento_dichiarato, tot_calc)
    is_squaring = (
        squad is not None
        and squad > SQUARING_TOLERANCE_EUR
        and tipo_norm not in ("OFFERTA", "PREVENTIVO", "LISTINO")
    )
    is_review = tipo_norm == "DA_REVISIONARE"
    return is_squaring, is_review


def _invoke_extract_group(grp: Any, force_pro: bool = False, templates_block: Optional[str] = None) -> tuple[Any, str, float]:
    """Invoca extract_prepared_group_with_flash in modo retrocompatibile anche con mock a 2 parametri."""
    try:
        return extract_prepared_group_with_flash(
            grp,
            force_pro=force_pro,
            templates_block=templates_block,
        )
    except TypeError:
        return extract_prepared_group_with_flash(grp, force_pro=force_pro)


def _resolve_template_for_doc(
    doc_ext: Any,
    all_tpls: List[Dict[str, Any]],
    applied_tpl_ids: Set[int],
) -> tuple[Optional[int], str]:
    """Abbina un template SOLO al singolo documento estratto se presente nel prompt effettivo."""
    if not applied_tpl_ids or not all_tpls:
        return None, ""
    matched = find_targeted_templates_for_vendor(
        doc_ext.fornitore,
        doc_ext.tipo_documento,
        templates=all_tpls,
    )
    for tpl in matched:
        tid = tpl.get("id")
        if tid is not None and int(tid) in applied_tpl_ids:
            label = str(tpl.get("fornitore_label") or tpl.get("fornitore_key") or "").strip()
            return int(tid), label
    return None, ""


def _extract_group_two_speed(grp: Any, force_pro: bool = False) -> tuple[Any, str, float, List[Dict[str, Any]], Set[int]]:
    """Selezione Template a 2 velocità + 2° passaggio mirato Flash (mai cross-fornitore) + fallback opzionale PRO."""
    all_tpls = list_templates(only_approved=True, only_active=True)
    initial_tpls, strategy = select_initial_templates(grp.extracted_text, templates=all_tpls)
    applied_tpl_ids: Set[int] = {int(t["id"]) for t in initial_tpls if t.get("id") is not None}
    tpl_block = format_templates_block(initial_tpls)

    extracted, model_name, elapsed = _invoke_extract_group(
        grp,
        force_pro=force_pro,
        templates_block=tpl_block,
    )

    # Velocità 2 (scansioni pure / doc singolo): se 1° giro dà SQUADRATURA/DA_REVISIONARE e il fornitore ha template non inclusi -> 2° giro mirato!
    if strategy == "SCAN_TOP_USED" and len(extracted.documenti) == 1:
        first_doc = extracted.documenti[0]
        is_sq, is_rev = _estimate_doc_needs_retry(first_doc)
        matched_vendor_tpls = find_targeted_templates_for_vendor(
            first_doc.fornitore,
            first_doc.tipo_documento,
            templates=all_tpls,
        )
        if matched_vendor_tpls:
            missing_from_round1 = [t for t in matched_vendor_tpls if int(t["id"]) not in applied_tpl_ids]
            if (is_sq or is_rev) and missing_from_round1:
                add_log(
                    "INFO",
                    "AI_TEMPLATE",
                    f"2° passaggio mirato Flash su '{first_doc.fornitore}' con {len(matched_vendor_tpls)} template dedicati.",
                )
                targeted_block = format_templates_block(matched_vendor_tpls)
                extracted, model_name, elapsed2 = _invoke_extract_group(
                    grp,
                    force_pro=force_pro,
                    templates_block=targeted_block,
                )
                elapsed = round(elapsed + elapsed2, 2)
                tpl_block = targeted_block
                applied_tpl_ids = {int(t["id"]) for t in matched_vendor_tpls if t.get("id") is not None}

    # Fallback automatico a Gemini PRO sulle SQUADRATURE (solo se l'utente ha acceso la spunta in Impostazioni!)
    if not force_pro and is_auto_pro_on_squaring_enabled() and extracted.documenti:
        any_squaring = any(_estimate_doc_needs_retry(d)[0] for d in extracted.documenti)
        if any_squaring:
            add_log("INFO", "AI_PRO", "Spunta auto-PRO attiva: rilancio automatico con Gemini PRO per SQUADRATURA.")
            try:
                extracted, model_name, elapsed_pro = _invoke_extract_group(
                    grp,
                    force_pro=True,
                    templates_block=tpl_block,
                )
                elapsed = round(elapsed + elapsed_pro, 2)
            except Exception as exc:
                add_log("WARN", "AI_PRO", f"Fallback automatico Gemini PRO fallito (mantengo risultato Flash): {exc}")

    return extracted, model_name, elapsed, all_tpls, applied_tpl_ids


def _is_missing_header_val(val: str) -> bool:
    clean = str(val or "").strip().upper()
    return not clean or clean in ("NON SPECIFICATO", "N/D", "ND", "SCONOSCIUTO", "-")


def _process_single_job(
    job: Dict[str, Any],
    force_pro: bool = False,
    split_scanned: bool = True,
    intake_mode: str = "AUTO",
    discard_blank: bool = True,
    job_index: int = 1,
    total_jobs: int = 1,
) -> List[int]:
    """Elabora un singolo job in coda (split locale + qualità -> gate -> Gemini Flash -> Smart Merge sicuro)."""
    job_id = int(job["id"])
    filename = str(job.get("filename") or f"job_{job_id}.pdf")
    stored_path = Path(str(job.get("stored_path") or ""))
    if not stored_path.exists():
        raise RuntimeError(f"File temporaneo di coda non trovato per '{filename}'.")

    pdf_bytes = stored_path.read_bytes()

    if is_fatturapa_filename(filename):
        parsed = parse_fatturapa_bytes(pdf_bytes, filename=filename)
        xml_bytes = parsed.pop("xml_bytes", b"")
        file_sha = compute_bytes_sha256(pdf_bytes)
        payload_sha = compute_bytes_sha256(xml_bytes) if xml_bytes else file_sha
        dup_existing = find_document_by_sha256(file_sha)
        if not dup_existing and payload_sha and payload_sha != file_sha:
            dup_existing = find_document_by_sha256(payload_sha)
        if dup_existing:
            add_log("INFO", "FATTURAPA", f"{filename}: saltato perché già archiviato (#{dup_existing['id']}).")
            return [int(dup_existing["id"])]

        anno, mese, data_iso = parse_doc_date(parsed["data_documento"])
        ext = ".p7m" if filename.lower().endswith(".p7m") else ".xml"
        archived = archive_document_file(
            stored_path,
            fornitore=parsed["fornitore"] or filename,
            numero_doc=parsed["numero_documento"] or f"XML_{payload_sha[:6]}",
            anno=anno,
            mese=mese,
            tipo_documento=parsed["tipo_documento"],
            extension=ext,
        )
        rif_ddt_str = ", ".join(
            f"{d['numero_ddt']}" + (f" ({d['data_ddt']})" if d.get("data_ddt") else "")
            for d in (parsed.get("riferimenti_ddt") or [])
            if d.get("numero_ddt")
        )
        scadenza_str = next(
            (p["scadenza"] for p in (parsed.get("pagamenti") or []) if p.get("scadenza")),
            None,
        )
        doc_id, _saved_stato, _merged = save_extracted_document(
            fornitore=parsed["fornitore"] or filename,
            destinatario_nome=parsed["acquirente_nome"],
            destinatario_piva=parsed["acquirente_piva"],
            tipo_documento=parsed["tipo_documento"],
            numero_ddt=parsed["numero_documento"] or f"XML-{payload_sha[:6].upper()}",
            data_ddt=data_iso,
            pdf_path=str(archived),
            pdf_sha256=payload_sha,
            totale_dichiarato=parsed["totale_dichiarato"],
            imponibile=parsed["imponibile"],
            iva_importo=parsed["imposta"],
            totale_ivato=parsed["totale_dichiarato"],
            data_scadenza=scadenza_str,
            riferimenti_ddt=rif_ddt_str or None,
            ddt_cieco=False,
            modello_ai="FATTURAPA_LOCAL",
            righe_in=parsed["righe"],
            motivo_extra=parsed["note"],
            extracted_text="",
            source_channel=str(job.get("source_channel") or "UPLOAD"),
            valuta=parsed["divisa"],
            batch_id=str(job.get("batch_id") or ""),
        )
        if str(_saved_stato or "").upper() == "OK":
            with get_conn() as conn:
                conn.execute(
                    "UPDATE documenti SET locked_at = datetime('now', 'localtime'), "
                    "updated_at = datetime('now', 'localtime') "
                    "WHERE id = ? AND COALESCE(locked_at, '') = ''",
                    (doc_id,),
                )
            add_log("INFO", "FATTURAPA", f"{filename}: doc #{doc_id} bloccato automaticamente in sola lettura (originale XML/P7M OK).", documento_id=doc_id)
        try:
            from backend.storage.database import create_document_snapshot

            create_document_snapshot(doc_id, azione="ORIGINALE_XML")
        except Exception:
            pass
        add_log("INFO", "FATTURAPA", f"{filename}: archiviato in locale come doc #{doc_id} (costo AI = 0 EUR).", documento_id=doc_id)
        return [doc_id]

    groups = prepare_pdf_groups(
        pdf_bytes,
        filename=filename,
        split_scanned_per_page=split_scanned,
        check_db_duplicates=True,
        intake_mode=intake_mode,
        discard_blank_pages=discard_blank,
    )
    if not groups:
        raise RuntimeError(f"PDF '{filename}' privo di pagine utili elaborabili (solo fogli bianchi/scartati).")

    created_ids: List[int] = []
    total_groups = len(groups)
    prev_continuation: Optional[Dict[str, Any]] = None

    total_jobs_safe = max(1, int(total_jobs), int(job_index))
    job_span = 90.0 / total_jobs_safe
    job_base = 5.0 + (max(1, int(job_index)) - 1) * job_span
    job_started_at = time.time()

    for idx, grp in enumerate(groups, start=1):
        completed_before = max(0, idx - 1)
        job_pct = min(99, int((completed_before / max(1, total_groups)) * 100))
        sub_frac = completed_before / max(1, total_groups)
        pct = min(98, max(5, int(job_base + sub_frac * job_span)))
        part_txt = f" · blocco {idx}/{total_groups}" if total_groups > 1 else ""
        job_lbl = f"File {job_index}/{total_jobs_safe}{part_txt}"
        set_activity(
            True,
            f"LETTURA {job_index}/{total_jobs_safe}",
            f"Lettura documento {job_index} di {total_jobs_safe}: {filename}{part_txt}",
            pct,
            job_progress=job_pct,
            job_started_at=job_started_at,
            job_label=job_lbl,
        )

        if grp.is_duplicate:
            if grp.duplicate_doc_id:
                created_ids.append(grp.duplicate_doc_id)
            add_log("INFO", "PIPELINE", f"{filename} gruppo {idx}: saltato perché duplicato ({grp.note}).")
            prev_continuation = None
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
                    batch_id=str(job.get("batch_id") or ""),
                )
                created_ids.append(doc_id)
                prev_continuation = None
                continue

            extracted, model_name, _elapsed, all_tpls, applied_tpl_ids = _extract_group_two_speed(
                grp, force_pro=force_pro
            )
            for doc_ext in extracted.documenti:
                used_tpl_id, used_tpl_label = _resolve_template_for_doc(doc_ext, all_tpls, applied_tpl_ids)
                fornitore_val = doc_ext.fornitore
                numero_val = doc_ext.numero_documento
                tipo_norm = normalize_tipo_doc(doc_ext.tipo_documento, fallback="DA_REVISIONARE")
                extra_notes: List[str] = []
                if grp.quality_warning:
                    extra_notes.append(f"Qualità scansione: {grp.quality_warning}")
                if str(doc_ext.qualita_scansione or "").upper() in ("SCARSA", "ILLEGGIBILE"):
                    extra_notes.append(
                        f"AI qualita_scansione={doc_ext.qualita_scansione}"
                        + (f": {doc_ext.nota_scansione}" if doc_ext.nota_scansione else "")
                    )

                # Abbinamento sicuro pagina N+1 priva di intestazione: MAI fusione forzata se appartiene ad altro doc!
                if prev_continuation and _is_missing_header_val(numero_val):
                    same_or_missing_vendor = _is_missing_header_val(fornitore_val) or (
                        norm_vendor_key(fornitore_val) == norm_vendor_key(prev_continuation["fornitore"])
                    )
                    if same_or_missing_vendor and not _is_missing_header_val(prev_continuation["numero"]):
                        fornitore_val = prev_continuation["fornitore"]
                        numero_val = prev_continuation["numero"]
                        if tipo_norm == "DA_REVISIONARE":
                            tipo_norm = prev_continuation["tipo"]
                        extra_notes.append(
                            f"Continuazione automatica verificata su {fornitore_val} {numero_val}."
                        )
                    else:
                        tipo_norm = "DA_REVISIONARE"
                        extra_notes.append(
                            "Possibile pagina di continuazione con fornitore ambiguo: usa 'Unisci a un altro documento'."
                        )
                elif prev_continuation and not _is_missing_header_val(numero_val):
                    if norm_doc_num_key(numero_val) != norm_doc_num_key(prev_continuation["numero"]):
                        prev_continuation = None

                is_sq_pre, is_rev_pre = _estimate_doc_needs_retry(doc_ext)
                layout_warn_msg = ""
                if used_tpl_id and (is_sq_pre or is_rev_pre):
                    layout_warn_msg = (
                        f"Il template '{used_tpl_label or used_tpl_id}' potrebbe non combaciare più con questo layout "
                        "(forse il fornitore ha cambiato grafica): prova 'Riprova lettura libera' o 'Aggiorna Template'."
                    )

                anno, mese, _data_iso = parse_doc_date(doc_ext.data_documento or grp.doc_date_local)
                archived = archive_document_file(
                    g_tmp_path,
                    fornitore=fornitore_val,
                    numero_doc=numero_val,
                    anno=anno,
                    mese=mese,
                    tipo_documento=tipo_norm,
                )
                doc_id, saved_stato, _merged = save_extracted_document(
                    fornitore=fornitore_val,
                    destinatario_nome=doc_ext.destinatario_nome,
                    destinatario_piva=doc_ext.destinatario_piva,
                    tipo_documento=tipo_norm,
                    numero_ddt=numero_val,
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
                    motivo_extra=" | ".join(extra_notes),
                    extracted_text=grp.extracted_text,
                    evidenza_trasporto=doc_ext.evidenza_trasporto,
                    is_scan=(grp.pdf_kind == "SCANSIONE"),
                    source_channel=str(job.get("source_channel") or "UPLOAD"),
                    valuta=doc_ext.valuta,
                    area_fiscale=doc_ext.area_fiscale,
                    qualita_scansione=doc_ext.qualita_scansione,
                    nota_scansione=doc_ext.nota_scansione,
                    nota_a_mano=doc_ext.nota_a_mano,
                    template_usato_id=used_tpl_id,
                    template_layout_warning=layout_warn_msg,
                    batch_id=str(job.get("batch_id") or ""),
                )
                if used_tpl_id:
                    record_template_outcome(used_tpl_id, success=(saved_stato == "OK"))
                created_ids.append(doc_id)

                if bool(doc_ext.ha_pagina_successiva) and not _is_missing_header_val(numero_val):
                    prev_continuation = {
                        "fornitore": fornitore_val,
                        "numero": numero_val,
                        "tipo": tipo_norm,
                    }
                else:
                    prev_continuation = None
        finally:
            g_tmp_path.unlink(missing_ok=True)

    return created_ids


def process_pending_queue_sync(
    batch_id: Optional[str] = None,
    force_pro: bool = False,
    split_scanned: bool = True,
    intake_mode: str = "AUTO",
    discard_blank: bool = True,
) -> Dict[str, Any]:
    """Elabora in sequenza cronologica tutti i job IN_CODA (usato sia dal worker background sia dai test)."""
    processed = 0
    failed = 0
    stopped = False
    all_doc_ids: List[int] = []
    initial_pending = int(get_queue_counts(batch_id=batch_id).get("in_coda") or 0)
    total_expected = max(1, initial_pending)
    while True:
        if is_queue_stop_requested():
            stopped = True
            add_log("INFO", "JOB_QUEUE", f"Coda fermata in sicurezza dall'utente dopo {processed} file elaborati.")
            break
        job = claim_next_pending_job(batch_id=batch_id)
        if not job:
            break
        jid = int(job["id"])
        job_idx = processed + failed + 1
        pending_after = int(get_queue_counts(batch_id=batch_id).get("in_coda") or 0)
        total_expected = max(total_expected, job_idx + pending_after)
        fname = str(job.get("filename") or f"#{jid}")
        date_tag = f" [{job['doc_date_local']}]" if job.get("doc_date_local") else ""
        start_pct = min(95, max(5, int(5 + ((job_idx - 1) / max(1, total_expected)) * 90)))
        job_lbl = f"File {job_idx}/{total_expected}"
        set_activity(
            True,
            f"CODA {job_idx}/{total_expected}",
            f"Avvio documento {job_idx} di {total_expected}: {fname}{date_tag}...",
            start_pct,
            job_progress=0,
            job_started_at=time.time(),
            job_label=job_lbl,
        )
        try:
            doc_ids = _process_single_job(
                job,
                force_pro=force_pro,
                split_scanned=split_scanned,
                intake_mode=intake_mode,
                discard_blank=discard_blank,
                job_index=job_idx,
                total_jobs=total_expected,
            )
            mark_job_completed(jid, doc_ids)
            all_doc_ids.extend(doc_ids)
            processed += 1
        except Exception as exc:
            mark_job_failed(jid, str(exc))
            add_log("ERROR", "JOB_QUEUE", f"Errore job #{jid} ({fname}): {exc}")
            failed += 1

    if stopped:
        remaining = int(get_queue_counts(batch_id=batch_id).get("in_coda") or 0)
        final_msg = f"Coda fermata: {processed} elaborati, {failed} errori, {remaining} rimasti in attesa."
        set_activity(False, "FERMATA", final_msg, 0)
    else:
        final_msg = f"Coda completata: {processed} file elaborati, {failed} errori."
        set_activity(False, "COMPLETATO" if failed == 0 else "ERRORE", final_msg, 100 if failed == 0 else 0)
    return {"processed": processed, "failed": failed, "stopped": stopped, "document_ids": all_doc_ids}


def start_queue_worker_if_needed(
    force_pro: bool = False,
    split_scanned: bool = True,
    intake_mode: str = "AUTO",
    discard_blank: bool = True,
    *,
    _preserve_stop: bool = False,
) -> bool:
    """Avvia un worker background singolo (con flag rerun anti lost-wakeup se già in chiusura)."""
    global _WORKER_RUNNING, _WORKER_RERUN_REQUESTED, _WORKER_RERUN_OPTS
    with _WORKER_LOCK:
        if _preserve_stop and is_queue_stop_requested():
            return False
        if _WORKER_RUNNING:
            if not is_queue_stop_requested():
                _WORKER_RERUN_REQUESTED = True
                _WORKER_RERUN_OPTS = (force_pro, split_scanned, intake_mode, discard_blank)
            return False
        if not _preserve_stop:
            clear_queue_stop()
        _WORKER_RUNNING = True
        _WORKER_RERUN_REQUESTED = False
        _WORKER_RERUN_OPTS = None

    def _run() -> None:
        global _WORKER_RUNNING, _WORKER_RERUN_REQUESTED, _WORKER_RERUN_OPTS
        opts = (force_pro, split_scanned, intake_mode, discard_blank)
        try:
            while True:
                process_pending_queue_sync(batch_id=None, force_pro=opts[0], split_scanned=opts[1], intake_mode=opts[2], discard_blank=opts[3])
                with _WORKER_LOCK:
                    should_recheck = _WORKER_RERUN_REQUESTED and not is_queue_stop_requested()
                    next_opts, _WORKER_RERUN_REQUESTED, _WORKER_RERUN_OPTS = _WORKER_RERUN_OPTS, False, None
                    if not should_recheck:
                        _WORKER_RUNNING = False
                        return
                if next_opts is not None:
                    opts = next_opts
                if int(get_queue_counts().get("in_coda") or 0) <= 0:
                    with _WORKER_LOCK:
                        if _WORKER_RERUN_REQUESTED and not is_queue_stop_requested():
                            if _WORKER_RERUN_OPTS is not None:
                                opts = _WORKER_RERUN_OPTS
                            _WORKER_RERUN_REQUESTED, _WORKER_RERUN_OPTS = False, None
                            continue
                        _WORKER_RUNNING = False
                        return
        except Exception:
            with _WORKER_LOCK:
                _WORKER_RUNNING, _WORKER_RERUN_REQUESTED, _WORKER_RERUN_OPTS = False, False, None
            raise

    threading.Thread(target=_run, daemon=True, name="archivio-queue-worker").start()
    return True


_UPLOAD_READ_CHUNK_BYTES = 1024 * 1024


async def _read_upload_limited(upload: UploadFile, max_bytes: int) -> tuple[bytes, bool]:
    """Legge un file caricato a blocchi fermandosi appena supera max_bytes (anti-RAM exhaustion)."""
    buf = bytearray()
    while True:
        chunk = await upload.read(_UPLOAD_READ_CHUNK_BYTES)
        if not chunk:
            return bytes(buf), False
        if len(buf) + len(chunk) > max_bytes:
            return b"", True
        buf.extend(chunk)


def is_queue_worker_running() -> bool:
    with _WORKER_LOCK:
        return _WORKER_RUNNING


def _precheck_single_content_sync(
    fname: str,
    content: bytes,
    *,
    max_pages: int,
    max_mb: float,
    discard_blank: bool,
) -> Dict[str, Any]:
    sha = compute_bytes_sha256(content) if content else ""
    if is_fatturapa_filename(fname):
        size_mb = round(len(content) / (1024 * 1024), 2) if content else 0.0
        try:
            parsed = parse_fatturapa_bytes(content, filename=fname)
        except FatturaPAMetadataError as exc:
            return {
                "ok": True,
                "useful_pages": 0,
                "blank_count": 0,
                "poor_count": 0,
                "is_large_batch": False,
                "has_warning": False,
                "item": {
                    "filename": fname,
                    "ok": True,
                    "ignored_info": True,
                    "info_message": str(exc),
                    "size_mb": size_mb,
                    "is_duplicate": False,
                    "duplicate_doc_id": None,
                    "pdf_kind": "METADATI_SDI",
                    "recommended_mode": "SINGOLO",
                    "needs_ai": False,
                    "total_pages": 0,
                    "useful_pages": 0,
                    "blank_pages": [],
                    "poor_pages": [],
                    "orientation_warnings": [],
                    "is_large_batch": False,
                },
            }
        except FatturaPAError as exc:
            return {
                "ok": False,
                "item": {
                    "filename": fname,
                    "ok": False,
                    "error": str(exc),
                    "size_mb": size_mb,
                    "pdf_kind": "NON_VALIDO",
                    "recommended_mode": "SINGOLO",
                },
            }
        xml_bytes = parsed.pop("xml_bytes", b"")
        payload_sha = compute_bytes_sha256(xml_bytes) if xml_bytes else sha
        dup = find_document_by_sha256(sha)
        if not dup and payload_sha and payload_sha != sha:
            dup = find_document_by_sha256(payload_sha)
        trashed_dup = None
        if not dup:
            cand = find_document_by_sha256(sha, include_deleted=True)
            if not cand and payload_sha and payload_sha != sha:
                cand = find_document_by_sha256(payload_sha, include_deleted=True)
            if cand and str(cand.get("deleted_at") or "").strip():
                trashed_dup = cand
        return {
            "ok": True,
            "useful_pages": 1,
            "blank_count": 0,
            "poor_count": 0,
            "is_large_batch": False,
            "has_warning": bool(dup or trashed_dup or not parsed["squadratura_ok"] or parsed["tipo_documento"] == "DA_REVISIONARE"),
            "item": {
                "filename": fname,
                "ok": True,
                "size_mb": size_mb,
                "is_duplicate": bool(dup),
                "duplicate_doc_id": int(dup["id"]) if dup else None,
                "in_trash": bool(trashed_dup),
                "trashed_doc_id": int(trashed_dup["id"]) if trashed_dup else None,
                "pdf_kind": parsed["source_format"],
                "recommended_mode": "SINGOLO",
                "needs_ai": False,
                "total_pages": 1,
                "useful_pages": 1,
                "blank_pages": [],
                "poor_pages": [],
                "orientation_warnings": [],
                "is_large_batch": False,
            },
        }
    integrity = validate_pdf_integrity(content, filename=fname)
    if not integrity["ok"]:
        return {
            "ok": False,
            "item": {
                "filename": fname,
                "ok": False,
                "error": integrity["reason"],
                "size_mb": integrity["size_mb"],
                "pdf_kind": "NON_VALIDO",
                "recommended_mode": "SINGOLO",
            },
        }
    dup = find_document_by_sha256(sha)
    trashed_dup = None
    if not dup:
        cand = find_document_by_sha256(sha, include_deleted=True)
        if cand and str(cand.get("deleted_at") or "").strip():
            trashed_dup = cand
    q_rep = analyze_pdf_quality(
        integrity["reader"],
        size_mb=integrity["size_mb"],
        page_texts=integrity["page_texts"],
        max_pages_threshold=max_pages,
        max_mb_threshold=max_mb,
        discard_blank=discard_blank,
    )
    rep_dict = q_rep.to_dict()
    rep_dict["in_trash"] = bool(trashed_dup)
    rep_dict["trashed_doc_id"] = int(trashed_dup["id"]) if trashed_dup else None
    return {
        "ok": True,
        "useful_pages": q_rep.useful_pages,
        "blank_count": len(q_rep.blank_pages),
        "poor_count": len(q_rep.poor_pages),
        "is_large_batch": q_rep.is_large_batch,
        "has_warning": bool(
            q_rep.is_large_batch or q_rep.blank_pages or q_rep.poor_pages or q_rep.orientation_warnings or dup or trashed_dup
        ),
        "item": {
            "filename": fname,
            "ok": True,
            "size_mb": integrity["size_mb"],
            "is_duplicate": bool(dup),
            "duplicate_doc_id": int(dup["id"]) if dup else None,
            **rep_dict,
        },
    }


def _prepare_upload_batch_item_sync(
    fname: str,
    content: bytes,
    *,
    mode_norm: str,
    chunk_limit: int,
    discard_blank: bool,
    skip_set: Set[int],
) -> tuple[List[IncomingFile], List[str]]:
    if is_fatturapa_filename(fname):
        return [IncomingFile(filename=fname, content=content, source_channel="UPLOAD")], []
    integrity = validate_pdf_integrity(content, filename=fname)
    if not integrity["ok"]:
        return [IncomingFile(filename=fname, content=content, source_channel="UPLOAD")], []

    file_mode = mode_norm
    if file_mode == "AUTO":
        file_mode = "SINGOLO" if integrity["pdf_kind"] == "PDF_NATIVO" else "PLICO"

    needs_rewrite = (
        bool(skip_set)
        or (file_mode == "PLICO" and integrity["total_pages"] > chunk_limit)
        or (discard_blank and integrity["pdf_kind"] != "PDF_NATIVO")
    )
    if not needs_rewrite:
        return [IncomingFile(filename=fname, content=content, source_channel="UPLOAD")], []

    chunks, q_rep = split_pdf_into_chunks(
        content,
        base_filename=fname,
        max_pages_per_chunk=chunk_limit,
        discard_blank=discard_blank,
        skip_page_numbers=skip_set,
        intake_mode=file_mode,
    )
    if not chunks:
        return [], [f"{fname}: nessuna pagina utile rimasta (solo fogli bianchi/scartati)."]
    notices: List[str] = []
    if len(chunks) > 1:
        notices.append(
            f"{fname} ({q_rep.useful_pages} pag. utili): diviso automaticamente in {len(chunks)} sotto-blocchi locali."
        )
    parts = [IncomingFile(filename=part.filename, content=part.pdf_bytes, source_channel="UPLOAD") for part in chunks]
    return parts, notices


@router.post("/precheck-batch", dependencies=[Depends(verify_local_mutation)])
async def api_precheck_batch(
    files: List[UploadFile] = File(...),
    discard_blank: bool = Query(default=True),
) -> Dict[str, Any]:
    """Precontrollo locale 100% gratuito prima dell'invio: tipo PDF, fogli bianchi, qualità, orientamento e blocchi grandi."""
    if not files:
        raise HTTPException(status_code=400, detail="Nessun file ricevuto per il precontrollo.")
    if len(files) > MAX_BATCH_FILES:
        raise HTTPException(status_code=400, detail=f"Troppi file nel lotto (limite {MAX_BATCH_FILES} file).")

    max_pages, max_mb = _get_large_batch_thresholds()
    items_out: List[Dict[str, Any]] = []
    has_warnings = False
    total_useful_pages = 0
    total_blank_pages = 0
    total_poor_pages = 0
    any_large_batch = False

    max_upload_bytes = MAX_PDF_MB * 1024 * 1024
    max_total_bytes = MAX_BATCH_TOTAL_MB * 1024 * 1024
    total_read_bytes = 0
    zip_notices: List[str] = []
    expanded_count = 0
    for f in files:
        fname = f.filename or "documento.pdf"
        remaining_bytes = max_total_bytes - total_read_bytes
        if remaining_bytes <= 0:
            has_warnings = True
            items_out.append(
                {
                    "filename": fname,
                    "ok": False,
                    "error": f"{fname}: dimensione totale del lotto oltre il limite ({MAX_BATCH_TOTAL_MB} MB).",
                    "size_mb": 0.0,
                    "pdf_kind": "NON_VALIDO",
                    "recommended_mode": "SINGOLO",
                }
            )
            continue
        file_cap = max_total_bytes - total_read_bytes if is_zip_filename(fname) else min(max_upload_bytes, remaining_bytes)
        content, too_large = await _read_upload_limited(f, file_cap)
        if too_large:
            has_warnings = True
            err_msg = (
                f"{fname}: file troppo grande (limite {MAX_PDF_MB} MB)."
                if file_cap == max_upload_bytes and not is_zip_filename(fname)
                else f"{fname}: dimensione totale del lotto oltre il limite ({MAX_BATCH_TOTAL_MB} MB)."
            )
            items_out.append(
                {
                    "filename": fname,
                    "ok": False,
                    "error": err_msg,
                    "size_mb": round(float(file_cap) / (1024 * 1024), 2),
                    "pdf_kind": "NON_VALIDO",
                    "recommended_mode": "SINGOLO",
                }
            )
            continue

        if is_zip_filename(fname):
            rem_files = max(0, MAX_BATCH_FILES - expanded_count)
            try:
                zres = await asyncio.to_thread(
                    extract_supported_files_from_zip,
                    content,
                    fname,
                    max_files=rem_files,
                    max_file_bytes=max_upload_bytes,
                    max_total_bytes=remaining_bytes,
                )
            except ZipExtractionError as exc:
                has_warnings = True
                items_out.append(
                    {
                        "filename": fname,
                        "ok": False,
                        "error": str(exc),
                        "size_mb": round(len(content) / (1024 * 1024), 2),
                        "pdf_kind": "NON_VALIDO",
                        "recommended_mode": "SINGOLO",
                    }
                )
                continue
            zip_notices.extend(zres.notices)
            if not zres.entries:
                zip_notices.append(f"{fname}: nessun file PDF, XML o P7M trovato nell'archivio ZIP.")
            candidates = [(e.filename, e.content) for e in zres.entries]
        else:
            candidates = [(fname, content)]

        for cand_name, cand_bytes in candidates:
            if expanded_count >= MAX_BATCH_FILES:
                has_warnings = True
                items_out.append(
                    {
                        "filename": cand_name,
                        "ok": False,
                        "error": f"{cand_name}: superato il limite di {MAX_BATCH_FILES} file nel lotto.",
                        "size_mb": round(len(cand_bytes) / (1024 * 1024), 2),
                        "pdf_kind": "NON_VALIDO",
                        "recommended_mode": "SINGOLO",
                    }
                )
                continue
            expanded_count += 1
            total_read_bytes += len(cand_bytes)
            res = await asyncio.to_thread(
                _precheck_single_content_sync,
                cand_name,
                cand_bytes,
                max_pages=max_pages,
                max_mb=max_mb,
                discard_blank=discard_blank,
            )
            items_out.append(res["item"])
            if not res["ok"]:
                has_warnings = True
                continue
            total_useful_pages += res["useful_pages"]
            total_blank_pages += res["blank_count"]
            total_poor_pages += res["poor_count"]
            if res["is_large_batch"]:
                any_large_batch = True
            if res["has_warning"]:
                has_warnings = True

    recommended_mode = "PLICO" if any(i.get("recommended_mode") == "PLICO" for i in items_out if i.get("ok")) else "SINGOLO"
    return {
        "ok": True,
        "thresholds": {"max_pages": max_pages, "max_mb": max_mb},
        "recommended_mode": recommended_mode,
        "has_warnings": has_warnings,
        "any_large_batch": any_large_batch,
        "notices": zip_notices,
        "totals": {
            "files": len(items_out),
            "useful_pages": total_useful_pages,
            "blank_pages": total_blank_pages,
            "poor_pages": total_poor_pages,
        },
        "files": items_out,
    }


@router.post("/upload-batch", dependencies=[Depends(verify_local_mutation)])
async def api_upload_batch(
    files: List[UploadFile] = File(...),
    force_pro: bool = Query(default=False),
    split_scanned: bool = Query(default=True),
    intake_mode: str = Query(default="AUTO"),
    discard_blank: bool = Query(default=True),
    skip_pages_json: str = Query(default=""),
    max_pages_per_chunk: int = Query(default=0),
    sync_mode: bool = Query(default=False),
) -> Dict[str, Any]:
    """Carica PDF, divide automaticamente i blocchi grandi in locale, scarta fogli bianchi/scelti e accoda ordinati."""
    if not files:
        raise HTTPException(status_code=400, detail="Nessun file ricevuto.")
    if len(files) > MAX_BATCH_FILES:
        raise HTTPException(status_code=400, detail=f"Troppi file nel lotto (limite {MAX_BATCH_FILES} file).")

    cfg_max_pages, _cfg_max_mb = _get_large_batch_thresholds()
    chunk_limit = max_pages_per_chunk if max_pages_per_chunk > 0 else cfg_max_pages
    skip_map = _parse_skip_pages_map(skip_pages_json)
    mode_norm = (intake_mode or "AUTO").strip().upper()
    if mode_norm not in ("AUTO", "SINGOLO", "PLICO"):
        mode_norm = "AUTO"
    effective_split_scanned = False if mode_norm == "SINGOLO" else split_scanned

    set_activity(True, "SCREMATURA_LOCALE", f"Precontrollo, eventuale divisione blocchi e scrematura su {len(files)} file...", 12)

    incoming: List[IncomingFile] = []
    chunked_notices: List[str] = []
    max_upload_bytes = MAX_PDF_MB * 1024 * 1024
    max_total_bytes = MAX_BATCH_TOTAL_MB * 1024 * 1024
    total_read_bytes = 0
    expanded_count = 0
    for f in files:
        fname = f.filename or "documento.pdf"
        remaining_bytes = max_total_bytes - total_read_bytes
        if remaining_bytes <= 0:
            set_activity(False, "ERRORE", f"Lotto troppo grande (limite totale {MAX_BATCH_TOTAL_MB} MB).", 0)
            raise HTTPException(
                status_code=413,
                detail=f"Dimensione totale del lotto oltre il limite di {MAX_BATCH_TOTAL_MB} MB.",
            )
        file_cap = max_total_bytes - total_read_bytes if is_zip_filename(fname) else min(max_upload_bytes, remaining_bytes)
        content, too_large = await _read_upload_limited(f, file_cap)
        if too_large:
            detail_msg = (
                f"{fname}: file troppo grande (oltre il limite di {MAX_PDF_MB} MB)."
                if file_cap == max_upload_bytes and not is_zip_filename(fname)
                else f"Dimensione totale del lotto oltre il limite di {MAX_BATCH_TOTAL_MB} MB."
            )
            set_activity(False, "ERRORE", detail_msg, 0)
            raise HTTPException(status_code=413, detail=detail_msg)

        if is_zip_filename(fname):
            rem_files = max(0, MAX_BATCH_FILES - expanded_count)
            try:
                zres = await asyncio.to_thread(
                    extract_supported_files_from_zip,
                    content,
                    fname,
                    max_files=rem_files,
                    max_file_bytes=max_upload_bytes,
                    max_total_bytes=remaining_bytes,
                )
            except ZipExtractionError as exc:
                chunked_notices.append(str(exc))
                continue
            chunked_notices.extend(zres.notices)
            if not zres.entries:
                chunked_notices.append(f"{fname}: nessun file PDF, XML o P7M trovato nell'archivio ZIP.")
            candidates = [(e.filename, e.content) for e in zres.entries]
        else:
            candidates = [(fname, content)]

        for cand_name, cand_bytes in candidates:
            if expanded_count >= MAX_BATCH_FILES:
                chunked_notices.append(f"{cand_name}: superato il limite di {MAX_BATCH_FILES} file nel lotto.")
                break
            expanded_count += 1
            total_read_bytes += len(cand_bytes)
            parts, notices = await asyncio.to_thread(
                _prepare_upload_batch_item_sync,
                cand_name,
                cand_bytes,
                mode_norm=mode_norm,
                chunk_limit=chunk_limit,
                discard_blank=discard_blank,
                skip_set=skip_map.get(cand_name, set()),
            )
            incoming.extend(parts)
            chunked_notices.extend(notices)

    if not incoming:
        msg = "Nessuna pagina utile da elaborare (tutti i fogli erano bianchi o scartati)."
        set_activity(False, "SCREMATO_LOCALE", msg, 100)
        return {
            "ok": True,
            "batch_id": "",
            "summary": {
                "total_received": len(files),
                "ready_for_processing": 0,
                "ready_for_ai": 0,
                "skip_to_review_local": 0,
                "duplicates_skipped": 0,
                "invalid_rejected": 0,
                "irrelevant_filtered": 0,
            },
            "chunked_notices": chunked_notices,
            "ordered_queue": [],
            "skipped_local": [],
            "sync_result": None,
            "message": msg,
        }

    batch_res = await asyncio.to_thread(
        screen_and_sort_batch,
        incoming,
        check_db_duplicate=True,
        discard_blank=discard_blank,
    )
    enq = await asyncio.to_thread(enqueue_screened_batch, batch_res)
    summary = enq["summary"]

    ordered_preview = [
        {
            "filename": x.filename,
            "doc_date_local": x.doc_date_local or "SENZA DATA",
            "date_source": x.date_source,
            "pdf_kind": x.pdf_kind,
            "is_scanned": x.is_scanned,
            "needs_ai": x.needs_ai,
            "reason": x.reason,
            "quality_summary": x.quality_summary,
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
        f"Ricevuti {summary['total_received']} elementi: "
        f"{summary['ready_for_processing']} ordinati e accodati per Gemini Flash, "
        f"{summary['duplicates_skipped']} duplicati saltati, "
        f"{summary['invalid_rejected'] + summary['irrelevant_filtered']} filtrati in locale."
    )
    if chunked_notices:
        msg += " " + " ".join(chunked_notices)

    sync_exec: Optional[Dict[str, Any]] = None
    _api_key, key_src = get_effective_api_key()
    missing_api_key = key_src == "NONE" or not _api_key
    any_needs_ai = any(x.needs_ai for x in batch_res["ordered_ready"])
    if summary["ready_for_processing"] > 0:
        if missing_api_key and any_needs_ai and not sync_mode:
            warn_msg = (
                f"Plico {enq['batch_id']}: {summary['ready_for_processing']} file salvati in attesa. "
                "Manca la chiave Gemini AI nelle Impostazioni: appena la inserisci potrai avviare subito l'elaborazione."
            )
            msg = warn_msg
            add_log("WARN", "JOB_QUEUE", warn_msg)
            set_activity(False, "IN_ATTESA_API", warn_msg, 0)
        elif sync_mode:
            if not _claim_sync_worker():
                raise HTTPException(
                    status_code=409,
                    detail="Elaborazione coda già in corso. Attendi la fine prima di avviare un invio sincrono.",
                )
            try:
                sync_exec = await asyncio.to_thread(
                    process_pending_queue_sync,
                    batch_id=enq["batch_id"],
                    force_pro=force_pro,
                    split_scanned=effective_split_scanned,
                    intake_mode=mode_norm,
                    discard_blank=discard_blank,
                )
            finally:
                _release_sync_worker()
        else:
            start_queue_worker_if_needed(
                force_pro=force_pro,
                split_scanned=effective_split_scanned,
                intake_mode=mode_norm,
                discard_blank=discard_blank,
            )
    else:
        set_activity(False, "SCREMATO_LOCALE", msg, 100)

    return {
        "ok": True,
        "batch_id": enq["batch_id"],
        "missing_api_key": bool(missing_api_key),
        "summary": summary,
        "chunked_notices": chunked_notices,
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
    intake_mode: str = Query(default="AUTO"),
    discard_blank: bool = Query(default=True),
) -> Dict[str, Any]:
    """Compatibilità upload singolo: applica comunque scrematura locale completa prima di Gemini Flash."""
    filename = file.filename or "upload.pdf"
    content, too_large = await _read_upload_limited(file, MAX_PDF_MB * 1024 * 1024)
    if too_large:
        raise HTTPException(
            status_code=413,
            detail=f"{filename}: file troppo grande (oltre il limite di {MAX_PDF_MB} MB).",
        )
    batch_res = await asyncio.to_thread(
        screen_and_sort_batch,
        [IncomingFile(filename=filename, content=content)],
        check_db_duplicate=True,
        discard_blank=discard_blank,
    )

    if batch_res["invalid"]:
        raise HTTPException(status_code=400, detail=batch_res["invalid"][0].reason)
    if batch_res["duplicates"]:
        dup = batch_res["duplicates"][0]
        set_activity(False, "DUPLICATO", dup.reason, 100)
        return {"ok": True, "duplicate": True, "document_id": dup.duplicate_doc_id, "message": dup.reason}
    if batch_res["irrelevant"]:
        irr = batch_res["irrelevant"][0]
        await asyncio.to_thread(enqueue_screened_batch, batch_res)
        set_activity(False, "SCARTATO_LOCALE", irr.reason, 100)
        return {"ok": True, "filtered_local": True, "document_ids": [], "message": irr.reason}

    enq = await asyncio.to_thread(enqueue_screened_batch, batch_res)
    if not _claim_sync_worker():
        raise HTTPException(
            status_code=409,
            detail="Elaborazione coda già in corso. File salvato in attesa: riprova tra qualche secondo.",
        )
    try:
        exec_res = await asyncio.to_thread(
            process_pending_queue_sync,
            batch_id=enq["batch_id"],
            force_pro=force_pro,
            split_scanned=split_scanned,
            intake_mode=intake_mode,
            discard_blank=discard_blank,
        )
    finally:
        _release_sync_worker()
    if exec_res.get("stopped") and not exec_res["document_ids"]:
        return {
            "ok": False,
            "stopped": True,
            "duplicate": False,
            "batch_id": enq["batch_id"],
            "document_ids": [],
            "message": f"{filename}: elaborazione fermata su richiesta prima del completamento.",
        }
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
        "stop_requested": is_queue_stop_requested(),
        "activity": get_activity(),
        "counts": get_queue_counts(batch_id=batch_id),
        "jobs": list_jobs(batch_id=batch_id, status=status, limit=limit),
    }


@router.post("/queue/stop", dependencies=[Depends(verify_local_mutation)])
def api_queue_stop() -> Dict[str, Any]:
    """Chiede lo stop morbido della coda: il file corrente termina pulito, i successivi restano IN_CODA."""
    running = is_queue_worker_running()
    request_queue_stop()
    msg = (
        "Stop richiesto: la coda si fermerà in sicurezza al termine del file corrente."
        if running
        else "Stop registrato: nessun worker attivo al momento."
    )
    add_log("INFO", "JOB_QUEUE", msg)
    return {
        "ok": True,
        "worker_running": running,
        "stop_requested": True,
        "message": msg,
    }


@router.post("/queue/retry-failed", dependencies=[Depends(verify_local_mutation)])
def api_queue_retry_failed(batch_id: Optional[str] = Query(default=None)) -> Dict[str, Any]:
    """Rimette in coda tutti i file falliti e riavvia il worker."""
    retried = retry_failed_jobs(batch_id=batch_id)
    if retried > 0:
        start_queue_worker_if_needed()
    return {"ok": True, "retried": retried, "message": f"Rimessi in coda {retried} file."}


@router.post("/queue/start-ready", dependencies=[Depends(verify_local_mutation)])
def api_queue_start_ready(batch_id: Optional[str] = Query(default=None)) -> Dict[str, Any]:
    """Riprende solo job IN_CODA ed errori per chiave Gemini mancante (lascia fermi gli altri errori)."""
    api_key, key_src = get_effective_api_key()
    if not api_key or key_src == "NONE":
        return {
            "ok": False,
            "missing_api_key": True,
            "started": False,
            "retried_missing_key": 0,
            "pending_count": int(get_queue_counts(batch_id=batch_id).get("in_coda") or 0),
            "message": "Inserisci prima la chiave Gemini AI in Impostazioni.",
        }
    res = retry_missing_key_and_pending_jobs(batch_id=batch_id)
    started = False
    if res["pending_count"] > 0:
        started = start_queue_worker_if_needed()
    return {
        "ok": True,
        "missing_api_key": False,
        "started": started,
        **res,
        "message": (
            f"Elaborazione avviata su {res['pending_count']} file in attesa"
            + (f" ({res['retried_missing_key']} ripresi dopo inserimento chiave AI)." if res["retried_missing_key"] else ".")
            if res["pending_count"] > 0
            else "Nessun file in attesa o fermato per chiave AI mancante."
        ),
    }


@router.post("/jobs/{job_id}/force-send", dependencies=[Depends(verify_local_mutation)])
def api_job_force_send(job_id: int, sync_mode: bool = Query(default=False)) -> Dict[str, Any]:
    """Forza l'invio a Gemini Flash di un file scartato in locale (rete di salvataggio)."""
    try:
        job = force_send_filtered_job(job_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if not job:
        raise HTTPException(status_code=404, detail=f"Job #{job_id} non trovato.")

    sync_res = None
    if sync_mode:
        if not _claim_sync_worker():
            raise HTTPException(
                status_code=409,
                detail="Elaborazione coda già in corso. Attendi la fine prima di forzare l'invio sincrono.",
            )
        try:
            sync_res = process_pending_queue_sync(batch_id=str(job.get("batch_id") or ""))
        finally:
            _release_sync_worker()
    else:
        start_queue_worker_if_needed()
    return {
        "ok": True,
        "job_id": job_id,
        "sync_result": sync_res,
        "message": f"Job #{job_id} ({job['filename']}) rimesso in coda con invio forzato a Gemini Flash.",
    }


@router.post("/jobs/{job_id}/defer", dependencies=[Depends(verify_local_mutation)])
def api_job_defer(job_id: int) -> Dict[str, Any]:
    """Posticipa un job IN_CODA così che il worker lo salti finché non viene rimesso in coda."""
    job = defer_job_in_queue(job_id)
    if not job:
        raise HTTPException(status_code=404, detail=f"Job #{job_id} non trovato o non in coda.")
    return {"ok": True, "job_id": job_id, "message": f"Job #{job_id} ({job['filename']}) posticipato."}


@router.post("/jobs/{job_id}/resume", dependencies=[Depends(verify_local_mutation)])
def api_job_resume(job_id: int) -> Dict[str, Any]:
    """Rimette in coda (IN_CODA) un job POSTICIPATO e avvia il worker se la chiave AI è configurata."""
    job = resume_deferred_job(job_id)
    if not job:
        raise HTTPException(status_code=404, detail=f"Job #{job_id} non trovato o non posticipato.")
    started = False
    api_key, key_src = get_effective_api_key()
    if api_key and key_src != "NONE":
        started = start_queue_worker_if_needed()
    return {
        "ok": True,
        "job_id": job_id,
        "started": started,
        "message": (
            f"Job #{job_id} ({job['filename']}) rimesso in coda e avviato."
            if started
            else f"Job #{job_id} ({job['filename']}) rimesso in coda."
        ),
    }


@router.post("/jobs/{job_id}/discard", dependencies=[Depends(verify_local_mutation)])
def api_job_discard(job_id: int) -> Dict[str, Any]:
    """Scarta manualmente un job dalla coda escludendolo dai lavori utili."""
    ok = discard_job_from_queue(job_id)
    if not ok:
        raise HTTPException(status_code=404, detail=f"Job #{job_id} non trovato.")
    return {"ok": True, "job_id": job_id, "message": f"Job #{job_id} scartato dal plico."}
