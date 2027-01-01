"""Rotte API per documenti, PDF, estrazione pagine, rielaborazione PRO, riconciliazione ed export Excel."""

import hashlib
import io
import re
import tempfile
from pathlib import Path
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import FileResponse, HTMLResponse, StreamingResponse
from openpyxl import Workbook
from pydantic import BaseModel, Field
from pypdf import PdfReader, PdfWriter

from backend.api.security import set_activity, verify_local_mutation
from backend.config import SQUARING_TOLERANCE_EUR
from backend.domain.accounting import (
    _to_optional_float,
    compute_squaring,
    recalc_lines_and_total,
)
from backend.domain.reconciliation import reconcile_month
from backend.domain.rules_engine import analyze_document_for_review
from backend.domain.smart_merge import merge_orphan_into_document, save_extracted_document
from backend.domain.validators import compute_ddt_key, norm_vendor_key, normalize_tipo_doc
from backend.ingestion.fatturapa_parser import FatturaPAError, is_fatturapa_filename
from backend.ingestion.fatturapa_preview import PREVIEW_CSP_HEADER, render_fatturapa_preview_html
from backend.pipeline.gemini_client import (
    analyze_document_gaps_with_gemini,
    extract_pdf_with_gemini,
    propose_template_from_pdf,
)
from backend.pipeline.template_selector import find_targeted_templates_for_vendor, format_templates_block
from backend.storage import database as db
from backend.storage.file_archive import (
    archive_document_file,
    move_archived_file,
    parse_doc_date,
    resolve_archived_path,
)
from backend.version import APP_VERSION

router = APIRouter(prefix="/api", tags=["documents"])


class ExtractPagesPayload(BaseModel):
    pages: List[int] = Field(default_factory=list)


class ReprocessPayload(BaseModel):
    mode: str = "flash"  # flash | pro | free
    template_id: Optional[int] = None


class MergeIntoPayload(BaseModel):
    target_doc_id: int


class LockDocPayload(BaseModel):
    acknowledge_notes: bool = False


class RestoreSnapshotPayload(BaseModel):
    snapshot_id: Optional[int] = None


def _excel_safe_text(val: Any) -> str:
    """Neutralizza potenziale Formula Injection in Excel prefissando con apostrofo i valori che iniziano con =+-@."""
    s = "" if val is None else str(val)
    if s and s[0] in ("=", "+", "-", "@", "\t", "\r"):
        return "'" + s
    return s


@router.get("/documents")
def api_documents_list(
    q: str = Query(default=""),
    anno: Optional[str] = Query(default=None),
    mese: Optional[str] = Query(default=None),
    tipo: str = Query(default=""),
    fornitore: str = Query(default=""),
    stato: str = Query(default=""),
) -> Dict[str, Any]:
    anno_int: Optional[int] = None
    mese_int: Optional[int] = None
    if anno is not None and str(anno).strip() != "":
        try:
            anno_int = int(str(anno).strip())
        except ValueError as exc:
            raise HTTPException(status_code=422, detail="Parametro 'anno' non valido.") from exc
    if mese is not None and str(mese).strip() != "":
        try:
            mese_int = int(str(mese).strip())
        except ValueError as exc:
            raise HTTPException(status_code=422, detail="Parametro 'mese' non valido.") from exc

    rows = db.list_documents(
        anno=anno_int,
        mese=mese_int,
        tipo_documento=tipo.strip() or None,
        fornitore=fornitore.strip() or None,
        stato=stato.strip() or None,
        q=q.strip() or None,
    )
    return {"ok": True, "documents": rows}


def _attach_xml_cmp(doc: Optional[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    if not doc or not doc.get("id"):
        return doc
    cmp_info = db.get_original_xml_comparison(int(doc["id"]), doc)
    doc.update(cmp_info)
    return doc


@router.get("/documents/{doc_id}")
def api_document_detail(doc_id: int) -> Dict[str, Any]:
    doc = _attach_xml_cmp(db.get_document_detail(doc_id))
    if not doc:
        raise HTTPException(status_code=404, detail="Documento non trovato.")
    return {"ok": True, "document": doc}


@router.get("/documents/{doc_id}/neighbors")
def api_document_neighbors(doc_id: int) -> Dict[str, Any]:
    """Restituisce precedente (ID inferiore), successivo (ID superiore) e prossimo da revisionare."""
    all_docs = [d for d in db.list_documents() if str(d.get("stato") or "").upper() != "SCARTATO"]
    ids_asc = sorted(int(d["id"]) for d in all_docs)
    prev_id = None
    next_id = None
    if doc_id in ids_asc:
        idx = ids_asc.index(doc_id)
        if idx > 0:
            prev_id = ids_asc[idx - 1]
        if idx < len(ids_asc) - 1:
            next_id = ids_asc[idx + 1]

    review_ids_desc = [
        int(d["id"])
        for d in all_docs
        if str(d.get("stato") or "").upper() in ("DA_REVISIONARE", "SQUADRATURA")
    ]
    others_review = [rid for rid in review_ids_desc if rid != doc_id]
    next_review_id = None
    if others_review:
        after = [rid for rid in others_review if rid < doc_id]  # lista ordinata DESC per id
        next_review_id = after[0] if after else others_review[0]

    return {
        "ok": True,
        "prev_id": prev_id,
        "next_id": next_id,
        "next_review_id": next_review_id,
        "remaining_review_count": len(others_review),
    }


@router.get("/documents/{doc_id}/merge-candidates")
def api_document_merge_candidates(doc_id: int) -> Dict[str, Any]:
    """Suggerisce i migliori documenti madre in cui unire un documento orfano (stesso fornitore/data in cima)."""
    src = db.get_document_detail(doc_id)
    if not src:
        raise HTTPException(status_code=404, detail="Documento non trovato.")
    src_vend = norm_vendor_key(str(src.get("fornitore") or ""))
    src_date = str(src.get("data_ddt") or "")[:10]
    src_ym = (src.get("anno"), src.get("mese"))

    candidates = []
    for d in db.list_documents():
        if int(d["id"]) == doc_id or str(d.get("stato") or "").upper() == "SCARTATO":
            continue
        score = 0
        d_vend = norm_vendor_key(str(d.get("fornitore") or ""))
        if src_vend and d_vend and (src_vend in d_vend or d_vend in src_vend):
            score += 50
        if src_date and str(d.get("data_ddt") or "")[:10] == src_date:
            score += 30
        elif (d.get("anno"), d.get("mese")) == src_ym:
            score += 10
        if str(d.get("stato") or "").upper() in ("SQUADRATURA", "DA_REVISIONARE"):
            score += 15
        candidates.append(
            {
                "id": d["id"],
                "fornitore": d.get("fornitore") or "",
                "tipo_documento": d.get("tipo_documento") or "",
                "numero_ddt": d.get("numero_ddt") or "",
                "data_ddt": d.get("data_ddt") or "",
                "stato": d.get("stato") or "",
                "totale_calcolato": d.get("totale_calcolato") or 0.0,
                "score": score,
            }
        )
    candidates.sort(key=lambda c: (-c["score"], -int(c["id"])))
    return {"ok": True, "candidates": candidates[:40]}


@router.post("/documents/{doc_id}/merge-into", dependencies=[Depends(verify_local_mutation)])
def api_document_merge_into(doc_id: int, payload: MergeIntoPayload) -> Dict[str, Any]:
    """Unisce righe e PDF di doc_id (orfano) dentro target_doc_id ed elimina l'orfano (con validazione pre-snapshot)."""
    if doc_id == payload.target_doc_id:
        raise HTTPException(status_code=400, detail="Impossibile unire un documento con sé stesso.")
    src_doc = db.get_document_detail(doc_id)
    tgt_doc = db.get_document_detail(payload.target_doc_id)
    if not src_doc or src_doc.get("is_deleted"):
        raise HTTPException(status_code=404, detail=f"Documento orfano #{doc_id} non trovato.")
    if not tgt_doc or tgt_doc.get("is_deleted"):
        raise HTTPException(status_code=404, detail=f"Documento destinazione #{payload.target_doc_id} non trovato.")
    if src_doc.get("is_locked") or tgt_doc.get("is_locked"):
        raise HTTPException(status_code=423, detail="Uno dei due documenti è chiuso con lucchetto: sbloccalo prima di unire.")

    db.create_document_snapshot(payload.target_doc_id, azione="PRE_UNISCI")
    try:
        res = merge_orphan_into_document(doc_id, payload.target_doc_id)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {
        "ok": True,
        **res,
        "document": db.get_document_detail(res["target_doc_id"]),
        "message": f"Documento #{doc_id} unito in #{res['target_doc_id']} (+{res['added_rows']} righe) ed eliminato.",
    }


@router.get("/documents/{doc_id}/pdf")
def api_document_pdf(doc_id: int) -> FileResponse:
    doc = db.get_document_detail(doc_id)
    if not doc:
        raise HTTPException(status_code=404, detail="Documento non trovato.")
    pdf_path = resolve_archived_path(doc.get("pdf_path"))
    if not pdf_path:
        raise HTTPException(status_code=404, detail="PDF archiviato non disponibile.")
    return FileResponse(
        path=str(pdf_path),
        media_type="application/pdf",
        filename=pdf_path.name, content_disposition_type="inline",
        headers={"X-Content-Type-Options": "nosniff"},
    )


@router.get("/documents/{doc_id}/preview")
def api_document_preview(doc_id: int):
    """Restituisce anteprima HTML sicura e stampabile per FatturaPA .xml/.p7m, oppure PDF inline per PDF."""
    doc = db.get_document_detail(doc_id)
    if not doc:
        raise HTTPException(status_code=404, detail="Documento non trovato.")
    file_path = resolve_archived_path(doc.get("pdf_path"))
    if not file_path:
        raise HTTPException(status_code=404, detail="File archiviato non disponibile.")
    src_type = str(doc.get("source_type") or "").upper()
    if src_type in ("FATTURAPA_XML", "FATTURAPA_P7M") or is_fatturapa_filename(file_path.name):
        try:
            html_doc = render_fatturapa_preview_html(file_path.read_bytes(), filename=file_path.name)
        except FatturaPAError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        return HTMLResponse(
            content=html_doc,
            headers={"Content-Security-Policy": PREVIEW_CSP_HEADER, "X-Content-Type-Options": "nosniff"},
        )
    return FileResponse(
        path=str(file_path),
        media_type="application/pdf",
        filename=file_path.name,
        content_disposition_type="inline",
    )


@router.put("/documents/{doc_id}", dependencies=[Depends(verify_local_mutation)])
def api_document_update(doc_id: int, payload: Dict[str, Any]) -> Dict[str, Any]:
    """Aggiorna documento e righe applicando Regole 1–4, snapshot Undo Liv. 2 e protezione lucchetto."""
    existing = db.get_document_detail(doc_id)
    if not existing or existing.get("is_deleted"):
        raise HTTPException(status_code=404, detail="Documento non trovato.")
    if str(existing.get("locked_at") or "").strip():
        raise HTTPException(
            status_code=423,
            detail="Documento chiuso con lucchetto: sbloccalo prima di modificare.",
        )

    db.create_document_snapshot(doc_id, azione="SALVA")

    fornitore = str(payload.get("fornitore", existing.get("fornitore") or "")).strip()
    dest_nome = str(payload.get("destinatario_nome", existing.get("destinatario_nome") or "")).strip()
    dest_piva = str(payload.get("destinatario_piva", existing.get("destinatario_piva") or "")).strip()
    tipo_doc = normalize_tipo_doc(
        payload.get("tipo_documento", existing.get("tipo_documento")),
        fallback=str(existing.get("tipo_documento") or "DA_REVISIONARE"),
    )
    numero_ddt = str(payload.get("numero_ddt", existing.get("numero_ddt") or "")).strip()
    data_raw = str(payload.get("data_ddt", existing.get("data_ddt") or "")).strip()
    anno, mese, data_norm = parse_doc_date(data_raw)

    imponibile = _to_optional_float(payload["imponibile"]) if "imponibile" in payload else existing.get("imponibile")
    totale_dich = (
        _to_optional_float(payload["totale_dichiarato"])
        if "totale_dichiarato" in payload
        else existing.get("totale_dichiarato")
    )
    iva_imp = _to_optional_float(payload["iva_importo"]) if "iva_importo" in payload else existing.get("iva_importo")
    tot_ivato = _to_optional_float(payload["totale_ivato"]) if "totale_ivato" in payload else existing.get("totale_ivato")
    data_scad = payload.get("data_scadenza", existing.get("data_scadenza"))
    rif_ddt = payload.get("riferimenti_ddt", existing.get("riferimenti_ddt"))
    valuta = (str(payload.get("valuta", existing.get("valuta") or "EUR")).strip().upper() or "EUR")[:8]
    area_fiscale = str(payload.get("area_fiscale", existing.get("area_fiscale") or "IT")).strip().upper()
    if area_fiscale not in ("IT", "UE", "EXTRA_UE"):
        area_fiscale = "IT"
    tasso_cambio = _to_optional_float(payload["tasso_cambio"]) if "tasso_cambio" in payload else existing.get("tasso_cambio")
    controvalore_eur = (
        _to_optional_float(payload["controvalore_eur"])
        if "controvalore_eur" in payload
        else existing.get("controvalore_eur")
    )
    nota_a_mano = str(payload.get("nota_a_mano", existing.get("nota_a_mano") or "")).strip()
    pagato_al_ritiro = (
        1
        if bool(payload.get("pagato_al_ritiro", existing.get("pagato_al_ritiro", 0)))
        else 0
    )
    if valuta == "EUR":
        tasso_cambio = None
        controvalore_eur = None
    elif tasso_cambio and controvalore_eur is None and (imponibile or totale_dich):
        controvalore_eur = round(float(imponibile or totale_dich or 0.0) * float(tasso_cambio), 2)

    righe_input = (
        payload.get("righe")
        if "righe" in payload and isinstance(payload.get("righe"), list)
        else existing.get("righe", [])
    )
    righe_calc, tot_calc = recalc_lines_and_total(righe_input)
    tot_ref, squad = compute_squaring(imponibile, totale_dich, tot_calc)

    stato_req = str(payload.get("stato", existing.get("stato") or "DA_REVISIONARE")).strip().upper()
    motivo_rev = str(payload.get("motivo_revisione", existing.get("motivo_revisione") or "")).strip()

    if stato_req == "OK":
        if tipo_doc == "DA_REVISIONARE":
            stato_final = "DA_REVISIONARE"
            if not motivo_rev:
                motivo_rev = "Assegna prima un tipo documento valido per approvare il documento."
        elif squad is not None and squad > SQUARING_TOLERANCE_EUR and tipo_doc not in ("OFFERTA", "PREVENTIVO", "LISTINO"):
            stato_final = "SQUADRATURA"
            motivo_rev = f"Squadratura di {squad:.2f} € (calcolato {tot_calc:.2f}, riferimento {float(tot_ref or 0.0):.2f})."
        else:
            stato_final = "OK"
            if "motivo_revisione" not in payload:
                motivo_rev = ""
    elif (
        stato_req == "SQUADRATURA"
        and tipo_doc != "DA_REVISIONARE"
        and (squad is None or squad <= SQUARING_TOLERANCE_EUR)
    ):
        stato_final = "OK"
        if "motivo_revisione" not in payload:
            motivo_rev = ""
    else:
        stato_final = stato_req or "DA_REVISIONARE"

    new_pdf_path = move_archived_file(
        existing.get("pdf_path"),
        fornitore=fornitore,
        numero_doc=numero_ddt,
        anno=anno,
        mese=mese,
        tipo_documento=tipo_doc,
    )
    new_ddt_key = compute_ddt_key(fornitore, numero_ddt, tipo_doc)

    with db.get_conn() as conn:
        conflict = conn.execute(
            "SELECT id FROM documenti WHERE ddt_key = ? AND id <> ? AND COALESCE(deleted_at, '') = ''",
            (new_ddt_key, doc_id),
        ).fetchone()
        key_to_store = str(existing.get("ddt_key") or new_ddt_key) if conflict else new_ddt_key
        cur = conn.execute(
            """
            UPDATE documenti
            SET ddt_key=?, fornitore=?, destinatario_nome=?, destinatario_piva=?, tipo_documento=?,
                numero_ddt=?, data_ddt=?, anno=?, mese=?, pdf_path=?, totale_calcolato=?,
                totale_dichiarato=?, imponibile=?, iva_importo=?, totale_ivato=?, data_scadenza=?,
                riferimenti_ddt=?, squadratura=?, stato=?, motivo_revisione=?,
                valuta=?, area_fiscale=?, tasso_cambio=?, controvalore_eur=?, nota_a_mano=?,
                pagato_al_ritiro=?,
                updated_by_device=?, updated_at=datetime('now', 'localtime')
            WHERE id=? AND COALESCE(locked_at, '') = '' AND COALESCE(deleted_at, '') = ''
            """,
            (
                key_to_store, fornitore, dest_nome, dest_piva, tipo_doc,
                numero_ddt, data_norm, anno, mese, new_pdf_path, tot_calc,
                totale_dich, imponibile, iva_imp, tot_ivato, data_scad,
                rif_ddt, squad, stato_final, motivo_rev,
                valuta, area_fiscale, tasso_cambio, controvalore_eur, nota_a_mano,
                pagato_al_ritiro,
                db.get_setting("device_id"), doc_id,
            ),
        )
        if cur.rowcount == 0:
            raise HTTPException(
                status_code=423,
                detail="Documento chiuso con lucchetto o spostato nel Cestino in un'altra finestra.",
            )
        if "righe" in payload and isinstance(payload.get("righe"), list):
            conn.execute("DELETE FROM righe WHERE documento_id = ?", (doc_id,))
            for r in righe_calc:
                conn.execute(
                    """
                    INSERT INTO righe (
                        documento_id, codice_articolo, codice_fornitore, codice_bobina, descrizione, unita_misura,
                        quantita, moltiplicatore, prezzo_unitario, sconti, prezzo_netto,
                        importo_calcolato, importo_dichiarato, aliquota_iva, note
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        doc_id, r["codice_articolo"], r.get("codice_fornitore", ""), r.get("codice_bobina", ""),
                        r["descrizione"], r["unita_misura"],
                        r["quantita"], r["moltiplicatore"], r["prezzo_unitario"], r["sconti"], r["prezzo_netto"],
                        r["importo_calcolato"], r["importo_dichiarato"], r["aliquota_iva"], r["note"],
                    ),
                )

    updated = _attach_xml_cmp(db.get_document_detail(doc_id))
    db.add_log("INFO", "UPDATE_DOC", f"Aggiornato documento #{doc_id} (stato={stato_final}, tot={tot_calc:.2f}).", documento_id=doc_id)
    return {"ok": True, "document": updated}


@router.post("/documents/{doc_id}/lock", dependencies=[Depends(verify_local_mutation)])
def api_document_lock(doc_id: int, payload: Optional[LockDocPayload] = None) -> Dict[str, Any]:
    """Chiude il lucchetto del documento registrando locked_at (richiede accettazione esplicita se ci sono note/mancanze residue)."""
    doc = db.get_document_detail(doc_id)
    if not doc or doc.get("is_deleted"):
        raise HTTPException(status_code=404, detail="Documento non trovato.")
    if doc.get("is_locked"):
        return {"ok": True, "document": doc}
    ack = bool(payload.acknowledge_notes) if payload else False
    motivo_raw = str(doc.get("motivo_revisione") or "").strip()
    is_legacy_fpa_info = bool(
        re.fullmatch(r"FatturaPA\s+\S+\s+letta in locale a costo AI zero\.?", motivo_raw, flags=re.IGNORECASE)
    )
    motivo_eff = "" if is_legacy_fpa_info else motivo_raw
    has_warnings = bool(
        motivo_eff
        or str(doc.get("template_layout_warning") or "").strip()
        or (doc.get("auto_corrections") or [])
        or str(doc.get("stato") or "").upper() in ("DA_REVISIONARE", "SQUADRATURA", "DDT CIECO")
    )
    if has_warnings and not ack:
        raise HTTPException(
            status_code=409,
            detail="Sono presenti note, correzioni automatiche o mancanze residue: conferma la presa visione prima di chiudere il lucchetto.",
        )
    with db.get_conn() as conn:
        conn.execute(
            "UPDATE documenti SET locked_at = datetime('now', 'localtime'), updated_at = datetime('now', 'localtime') WHERE id = ?",
            (doc_id,),
        )
    db.add_log("INFO", "LOCK_DOC", f"Documento #{doc_id} chiuso con lucchetto (ack_notes={ack}).", documento_id=doc_id)
    return {"ok": True, "document": db.get_document_detail(doc_id)}


@router.post("/documents/{doc_id}/unlock", dependencies=[Depends(verify_local_mutation)])
def api_document_unlock(doc_id: int) -> Dict[str, Any]:
    """Sblocca un documento chiuso con lucchetto per consentire modifiche controllate."""
    doc = db.get_document_detail(doc_id)
    if not doc or doc.get("is_deleted"):
        raise HTTPException(status_code=404, detail="Documento non trovato.")
    with db.get_conn() as conn:
        conn.execute(
            "UPDATE documenti SET locked_at = '', updated_at = datetime('now', 'localtime') WHERE id = ?",
            (doc_id,),
        )
    db.add_log("INFO", "UNLOCK_DOC", f"Documento #{doc_id} sbloccato per modifica.", documento_id=doc_id)
    return {"ok": True, "document": db.get_document_detail(doc_id)}


@router.get("/documents/{doc_id}/snapshots")
def api_document_snapshots(doc_id: int) -> Dict[str, Any]:
    """Elenca le versioni salvate (ultime 10) per Undo Livello 2."""
    if not db.get_document_detail(doc_id):
        raise HTTPException(status_code=404, detail="Documento non trovato.")
    return {"ok": True, "snapshots": db.list_document_snapshots(doc_id)}


@router.post("/documents/{doc_id}/restore-snapshot", dependencies=[Depends(verify_local_mutation)])
def api_document_restore_snapshot(doc_id: int, payload: Optional[RestoreSnapshotPayload] = None) -> Dict[str, Any]:
    """Ripristina l'ultimo snapshot salvato (o uno specifico) per Undo Livello 2."""
    snap_id = payload.snapshot_id if payload else None
    try:
        restored = db.restore_document_snapshot(doc_id, snapshot_id=snap_id)
    except PermissionError as exc:
        raise HTTPException(status_code=423, detail=str(exc)) from exc
    if not restored:
        raise HTTPException(status_code=404, detail="Nessuna versione precedente disponibile per questo documento.")
    db.add_log("INFO", "UNDO_SNAPSHOT", f"Ripristinato snapshot documento #{doc_id} (snap={snap_id or 'ultimo'}).", documento_id=doc_id)
    return {"ok": True, "document": _attach_xml_cmp(restored)}


@router.delete("/documents/{doc_id}", dependencies=[Depends(verify_local_mutation)])
def api_document_delete(doc_id: int, permanent: bool = Query(default=False)) -> Dict[str, Any]:
    """Di default sposta nel Cestino recuperabile (soft-delete Undo Liv. 3); blocca se il documento è chiuso con lucchetto."""
    doc = db.get_document_detail(doc_id)
    if not doc:
        raise HTTPException(status_code=404, detail="Documento non trovato.")
    if doc.get("is_locked") and not doc.get("is_deleted"):
        raise HTTPException(status_code=423, detail="Documento chiuso con lucchetto: sbloccalo prima di spostarlo nel Cestino o eliminarlo.")
    if permanent:
        deleted, removed_files, freed_bytes = db.delete_document_with_stats(doc_id)
        if not deleted:
            raise HTTPException(status_code=404, detail="Documento non trovato.")
        db.add_log(
            "WARN",
            "DELETE_DOC",
            f"Eliminato definitivamente documento #{doc_id} (file rimossi={removed_files}, byte liberati={freed_bytes}).",
            documento_id=doc_id,
        )
        return {
            "ok": True,
            "deleted_id": doc_id,
            "trashed": False,
            "permanent": True,
            "removed_files_count": removed_files,
            "freed_bytes": freed_bytes,
        }
    if not db.soft_delete_document(doc_id):
        raise HTTPException(status_code=404, detail="Documento non trovato o già nel Cestino.")
    db.add_log("WARN", "TRASH_DOC", f"Documento #{doc_id} spostato nel Cestino.", documento_id=doc_id)
    return {"ok": True, "deleted_id": doc_id, "trashed": True, "permanent": False}


@router.get("/trash")
def api_trash_list() -> Dict[str, Any]:
    """Elenca i documenti nel Cestino recuperabile con statistiche di età e spazio."""
    return {
        "ok": True,
        "documents": db.list_deleted_documents(),
        "stats": db.get_trash_stats(old_days=30),
    }


@router.post("/trash/{doc_id}/restore", dependencies=[Depends(verify_local_mutation)])
def api_trash_restore(doc_id: int, force_duplicate: bool = Query(default=False)) -> Dict[str, Any]:
    """Ripristina un documento dal Cestino bloccando duplicati attivi salvo conferma esplicita."""
    res = db.restore_deleted_document_checked(doc_id, force_duplicate=force_duplicate)
    if not res.get("ok"):
        if res.get("reason") == "conflict":
            conflict_id = int(res.get("conflict_doc_id") or 0)
            raise HTTPException(
                status_code=409,
                detail=f"Esiste già un documento identico in archivio (#{conflict_id}). Apri quello già presente oppure conferma se vuoi ripristinarne comunque una copia.",
            )
        raise HTTPException(status_code=404, detail="Documento non trovato nel Cestino.")
    db.add_log(
        "INFO",
        "RESTORE_DOC",
        f"Documento #{doc_id} ripristinato dal Cestino (copia forzata={bool(res.get('forced_duplicate'))}).",
        documento_id=doc_id,
    )
    return {
        "ok": True,
        "restored_id": doc_id,
        "forced_duplicate": bool(res.get("forced_duplicate")),
        "document": db.get_document_detail(doc_id),
    }


@router.delete("/trash", dependencies=[Depends(verify_local_mutation)])
def api_trash_empty() -> Dict[str, Any]:
    """Svuota definitivamente tutti i documenti presenti nel Cestino e i relativi file orfani."""
    stats = db.empty_trash_with_stats()
    db.add_log(
        "WARN",
        "EMPTY_TRASH",
        f"Cestino svuotato definitivamente ({stats['removed_count']} documenti, {stats['removed_files_count']} file rimossi).",
    )
    return {"ok": True, **stats}


@router.post("/documents/{doc_id}/extract-pdf-pages", dependencies=[Depends(verify_local_mutation)])
def api_document_extract_pdf_pages(doc_id: int, payload: ExtractPagesPayload) -> Dict[str, Any]:
    doc = db.get_document_detail(doc_id)
    if not doc or doc.get("is_deleted"):
        raise HTTPException(status_code=404, detail="Documento non trovato.")
    if doc.get("is_locked"):
        raise HTTPException(status_code=423, detail="Documento chiuso con lucchetto: sbloccalo prima di modificare il PDF.")
    src_pdf = resolve_archived_path(doc.get("pdf_path"))
    if not src_pdf:
        raise HTTPException(status_code=404, detail="PDF archiviato non disponibile.")
    db.create_document_snapshot(doc_id, azione="PRE_EXTRACT_PAGES")

    try:
        reader = PdfReader(str(src_pdf))
        total_pages = len(reader.pages)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Impossibile leggere il PDF archiviato: {exc}") from exc
    valid_pages: List[int] = []
    seen = set()
    for p in payload.pages or []:
        try:
            pi = int(p)
        except (TypeError, ValueError):
            continue
        if 1 <= pi <= total_pages and pi not in seen:
            seen.add(pi)
            valid_pages.append(pi)
    if not valid_pages:
        raise HTTPException(status_code=400, detail=f"Nessuna pagina valida richiesta (totale pagine PDF: {total_pages}).")

    writer = PdfWriter()
    for p_num in valid_pages:
        writer.add_page(reader.pages[p_num - 1])

    with tempfile.NamedTemporaryFile(suffix=".pdf", delete=False) as tmp_f:
        tmp_path = Path(tmp_f.name)
        writer.write(tmp_f)

    try:
        page_tag = "_".join(str(x) for x in valid_pages)
        num_label = f"{doc.get('numero_ddt') or doc_id}_P{page_tag}"
        anno = int(doc.get("anno") or parse_doc_date(doc.get("data_ddt"))[0])
        mese = int(doc.get("mese") or parse_doc_date(doc.get("data_ddt"))[1])
        archived = archive_document_file(
            tmp_path,
            fornitore=str(doc.get("fornitore") or "FORNITORE"),
            numero_doc=num_label,
            anno=anno,
            mese=mese,
            tipo_documento=str(doc.get("tipo_documento") or "DA_REVISIONARE"),
        )
        new_sha = hashlib.sha256(archived.read_bytes()).hexdigest()
        with db.get_conn() as conn:
            cur = conn.execute(
                "UPDATE documenti SET pdf_path = ?, pdf_sha256 = ? "
                "WHERE id = ? AND COALESCE(locked_at, '') = '' AND COALESCE(deleted_at, '') = ''",
                (str(archived), new_sha, doc_id),
            )
            if cur.rowcount == 0:
                raise HTTPException(
                    status_code=423,
                    detail="Documento chiuso con lucchetto o spostato nel Cestino in un'altra finestra.",
                )
    finally:
        tmp_path.unlink(missing_ok=True)

    db.add_log("INFO", "PDF_EXTRACT", f"Doc #{doc_id}: estratte pagine {valid_pages} -> {archived.name}", documento_id=doc_id)
    return {
        "ok": True,
        "doc_id": doc_id,
        "pages": valid_pages,
        "pdf_path": str(archived),
        "document": db.get_document_detail(doc_id),
    }


def _run_document_reprocess(doc_id: int, mode: str = "pro", template_id: Optional[int] = None) -> Dict[str, Any]:
    doc = db.get_document_detail(doc_id)
    if not doc or doc.get("is_deleted"):
        raise HTTPException(status_code=404, detail="Documento non trovato.")
    if doc.get("is_locked"):
        raise HTTPException(status_code=423, detail="Documento chiuso con lucchetto: sbloccalo prima di rielaborarlo.")
    src_pdf = resolve_archived_path(doc.get("pdf_path"))
    if not src_pdf:
        raise HTTPException(status_code=404, detail="PDF archiviato non disponibile per rielaborazione.")

    db.create_document_snapshot(doc_id, azione=f"PRE_RIELABORA_{(mode or 'flash').strip().upper()}")

    mode_norm = (mode or "flash").strip().lower()
    force_pro = mode_norm == "pro"
    free_reading = mode_norm == "free"

    templates_block: Optional[str] = None
    used_tpl_id: Optional[int] = None
    used_tpl_label = ""
    if not free_reading:
        if template_id:
            chosen = db.get_template_by_id(template_id)
            if not chosen:
                raise HTTPException(status_code=404, detail=f"Template #{template_id} non trovato.")
            templates_block = format_templates_block([chosen])
            used_tpl_id = int(chosen["id"])
            used_tpl_label = str(chosen.get("fornitore_label") or chosen.get("fornitore_key") or "")
        else:
            vendor_tpls = find_targeted_templates_for_vendor(
                str(doc.get("fornitore") or ""),
                str(doc.get("tipo_documento") or ""),
            )
            if vendor_tpls:
                templates_block = format_templates_block(vendor_tpls)
                used_tpl_id = int(vendor_tpls[0]["id"])
                used_tpl_label = str(vendor_tpls[0].get("fornitore_label") or vendor_tpls[0].get("fornitore_key") or "")

    phase_lbl = "AI_FREE" if free_reading else ("AI_PRO" if force_pro else "AI_FLASH")
    set_activity(True, phase_lbl, f"Rielaborazione ({mode_norm.upper()}) documento #{doc_id}...", 35)
    try:
        pdf_bytes = src_pdf.read_bytes()
        extracted, model_name, elapsed = extract_pdf_with_gemini(
            pdf_bytes,
            force_pro=force_pro,
            templates_block=templates_block,
            free_reading=free_reading,
        )
        if not extracted.documenti:
            raise RuntimeError("Nessun documento restituito dal modello AI.")
        first = extracted.documenti[0]
        new_id, stato, _merged = save_extracted_document(
            fornitore=first.fornitore,
            destinatario_nome=first.destinatario_nome,
            destinatario_piva=first.destinatario_piva,
            tipo_documento=first.tipo_documento,
            numero_ddt=first.numero_documento,
            data_ddt=first.data_documento,
            pdf_path=str(src_pdf),
            pdf_sha256=str(doc.get("pdf_sha256") or hashlib.sha256(pdf_bytes).hexdigest()),
            totale_dichiarato=first.totale_documento_dichiarato,
            imponibile=first.imponibile,
            iva_importo=first.iva_importo,
            totale_ivato=first.totale_ivato,
            data_scadenza=first.data_scadenza,
            riferimenti_ddt=first.riferimenti_ddt,
            ddt_cieco=first.ddt_cieco,
            modello_ai=model_name,
            righe_in=[r.model_dump() for r in first.righe],
            replace_existing=True,
            target_doc_id=doc_id,
            valuta=first.valuta,
            area_fiscale=first.area_fiscale,
            qualita_scansione=first.qualita_scansione,
            nota_scansione=first.nota_scansione,
            nota_a_mano=first.nota_a_mano,
            template_usato_id=used_tpl_id,
            template_layout_warning="",
        )
        if used_tpl_id:
            db.record_template_outcome(used_tpl_id, success=(stato == "OK"))
            if stato in ("SQUADRATURA", "DA_REVISIONARE"):
                warn_txt = (
                    f"Il template '{used_tpl_label}' potrebbe non combaciare più con questo layout "
                    "(forse il fornitore ha cambiato grafica): prova 'Riprova lettura libera' o 'Aggiorna Template'."
                )
                with db.get_conn() as conn:
                    conn.execute("UPDATE documenti SET template_layout_warning = ? WHERE id = ?", (warn_txt, new_id))
        set_activity(False, "COMPLETATO", f"Doc #{new_id} rielaborato ({mode_norm}) con {model_name} in {elapsed}s (stato: {stato})", 100)
        return {"ok": True, "document": db.get_document_detail(new_id), "model": model_name, "elapsed": elapsed, "mode": mode_norm}
    except Exception as exc:
        set_activity(False, "ERRORE", f"Errore rielaborazione #{doc_id}: {exc}", 0)
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/documents/{doc_id}/reprocess", dependencies=[Depends(verify_local_mutation)])
def api_document_reprocess(doc_id: int, payload: Optional[ReprocessPayload] = None) -> Dict[str, Any]:
    """Rielabora il documento con Flash (template mirato o scelto), PRO oppure lettura libera (senza template)."""
    req = payload or ReprocessPayload()
    return _run_document_reprocess(doc_id, mode=req.mode, template_id=req.template_id)


@router.post("/documents/{doc_id}/reprocess-pro", dependencies=[Depends(verify_local_mutation)])
def api_document_reprocess_pro(doc_id: int) -> Dict[str, Any]:
    return _run_document_reprocess(doc_id, mode="pro")


@router.post("/documents/{doc_id}/analyze-gaps", dependencies=[Depends(verify_local_mutation)])
def api_document_analyze_gaps(doc_id: int) -> Dict[str, Any]:
    doc = db.get_document_detail(doc_id)
    if not doc:
        raise HTTPException(status_code=404, detail="Documento non trovato.")
    try:
        report, model_used = analyze_document_gaps_with_gemini(doc)
        return {"ok": True, "model": model_used, "report": report}
    except Exception as exc:
        local_txt = " ".join(str(r.get("descrizione") or "") for r in (doc.get("righe") or []))
        fallback = analyze_document_for_review(
            text=local_txt,
            fornitore=str(doc.get("fornitore") or ""),
            current_tipo=str(doc.get("tipo_documento") or "DA_REVISIONARE"),
        )
        fallback["avviso_ai"] = str(exc)
        return {"ok": True, "model": "LOCALE", "report": fallback}


@router.post("/documents/{doc_id}/propose-template", dependencies=[Depends(verify_local_mutation)])
def api_document_propose_template(doc_id: int) -> Dict[str, Any]:
    doc = db.get_document_detail(doc_id)
    if not doc:
        raise HTTPException(status_code=404, detail="Documento non trovato.")
    src_pdf = resolve_archived_path(doc.get("pdf_path"))
    if not src_pdf:
        raise HTTPException(status_code=404, detail="PDF archiviato non disponibile.")
    try:
        proposal, model_used = propose_template_from_pdf(
            src_pdf.read_bytes(),
            fornitore_hint=str(doc.get("fornitore") or ""),
            tipo_hint=str(doc.get("tipo_documento") or "DA_REVISIONARE"),
        )
        return {"ok": True, "model": model_used, "proposal": proposal}
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/documents/reapply-metel", dependencies=[Depends(verify_local_mutation)])
def api_reapply_metel() -> Dict[str, Any]:
    """Azione locale a costo AI zero: riapplica la regola Comoli/METEL alle righe dei fornitori con template abilitato."""
    from backend.domain.validators import split_metel_code_from_description

    db.create_db_backup(keep=15, reason="pre_reapply_metel")
    metel_keys = [
        norm_vendor_key(str(t.get("fornitore_key") or ""))
        for t in db.list_templates(only_active=True)
        if int(t.get("estrai_codice_metel") or 0) == 1
    ]
    metel_keys = [k for k in metel_keys if k]
    if not metel_keys:
        return {"ok": True, "updated_rows": 0, "updated_docs": 0, "message": "Nessun template fornitore ha attiva l'opzione METEL."}

    updated_rows = 0
    updated_docs = 0
    for d in db.list_documents():
        if str(d.get("locked_at") or "").strip():
            continue
        f_norm = norm_vendor_key(str(d.get("fornitore") or ""))
        if not any(k in f_norm or f_norm in k for k in metel_keys if f_norm):
            continue
        detail = db.get_document_detail(int(d["id"]))
        if not detail:
            continue
        updates = []
        for r in detail.get("righe") or []:
            new_cod, new_desc, new_cf = split_metel_code_from_description(
                str(r.get("codice_articolo") or ""),
                str(r.get("descrizione") or ""),
                str(r.get("codice_fornitore") or ""),
                enable_metel=True,
            )
            if (new_cod, new_desc, new_cf) != (
                str(r.get("codice_articolo") or ""),
                str(r.get("descrizione") or ""),
                str(r.get("codice_fornitore") or ""),
            ):
                updates.append((new_cod, new_desc, new_cf, int(r["id"])))
        if updates:
            db.create_document_snapshot(int(d["id"]), azione="PRE_METEL")
            with db.get_conn() as conn:
                conn.executemany(
                    "UPDATE righe SET codice_articolo = ?, descrizione = ?, codice_fornitore = ? WHERE id = ?",
                    updates,
                )
            updated_rows += len(updates)
            updated_docs += 1
    db.add_log("INFO", "METEL", f"Regola METEL riapplicata in locale: {updated_rows} righe su {updated_docs} documenti.")
    return {
        "ok": True,
        "updated_rows": updated_rows,
        "updated_docs": updated_docs,
        "message": f"Aggiornate {updated_rows} righe su {updated_docs} documenti (costo AI zero).",
    }


@router.get("/reconcile")
def api_reconcile(
    anno: Optional[int] = Query(default=None),
    mese: Optional[int] = Query(default=None),
) -> Dict[str, Any]:
    return {"ok": True, "report": reconcile_month(anno=anno, mese=mese)}


def _format_export_date(iso_val: Any, fmt: str) -> str:
    raw = str(iso_val or "").strip()
    if len(raw) >= 10 and raw[4] == "-" and raw[7] == "-":
        yyyy, mm, dd = raw[:4], raw[5:7], raw[8:10]
        if fmt == "DD/MM/YY":
            dpart = f"{dd}/{mm}/{yyyy[2:]}"
        elif fmt == "MM/DD/YYYY":
            dpart = f"{mm}/{dd}/{yyyy}"
        elif fmt == "YYYY-MM-DD":
            dpart = f"{yyyy}-{mm}-{dd}"
        else:
            dpart = f"{dd}/{mm}/{yyyy}"
        if len(raw) >= 16 and raw[10] in (" ", "T"):
            return f"{dpart} {raw[11:16]}"
        return dpart
    return raw


@router.get("/export/excel")
def api_export_excel() -> StreamingResponse:
    wb = Workbook()
    ws = wb.active
    ws.title = "Documenti"
    date_fmt = db.get_setting("locale_date_format") or "DD/MM/YYYY"
    text_case = (db.get_setting("text_case_mode") or "original").strip().lower()
    ws.append(
        [
            "ID", "Tipo", "Fornitore", "Numero", "Data", "Destinatario", "P.IVA",
            "Tot. Calcolato", "Imponibile", "IVA", "Tot. Dichiarato", "Squadratura",
            "Stato", "Chiuso il", "Pagato al ritiro", "Modello AI",
        ]
    )
    for d in db.list_documents():
        if str(d.get("stato") or "").upper() == "SCARTATO":
            continue
        forn = str(d.get("fornitore") or "")
        dest = str(d.get("destinatario_nome") or "")
        if text_case == "upper":
            forn = forn.upper()
            dest = dest.upper()
        ws.append(
            [
                d.get("id"), d.get("tipo_documento"), _excel_safe_text(forn), _excel_safe_text(d.get("numero_ddt")),
                _format_export_date(d.get("data_ddt"), date_fmt), _excel_safe_text(dest), _excel_safe_text(d.get("destinatario_piva")),
                d.get("totale_calcolato"), d.get("imponibile"), d.get("iva_importo"),
                d.get("totale_dichiarato"), d.get("squadratura"), d.get("stato"),
                _format_export_date(d.get("locked_at"), date_fmt),
                "SÌ" if int(d.get("pagato_al_ritiro") or 0) == 1 else "NO",
                _excel_safe_text(d.get("modello_ai")),
            ]
        )
    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    filename = f"archivio_documenti_v{APP_VERSION.replace('.', '_')}.xlsx"
    return StreamingResponse(
        buf,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f"attachment; filename={filename}"},
    )
