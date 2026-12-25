"""
Archivio Documenti Pro v3.1.6 — archivio_ddt_v3_server.py
Modalità: INTEGRALE
Server FastAPI locale (127.0.0.1:8765) allineato al backend completo (database WAL,
AI Gemini DPAPI/adattiva, Smart Merge, regole con versioning, template fornitore,
estrazione pagine PDF, riconciliazione, sync 2 PC e protezione mutazioni locali).
"""

import hashlib
import io
import json
import os
import secrets
import signal
import tempfile
import threading
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

from fastapi import Depends, FastAPI, File, Header, HTTPException, Query, UploadFile
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, Response, StreamingResponse
from openpyxl import Workbook
from pydantic import BaseModel, Field
from pypdf import PdfReader, PdfWriter

import archivio_ddt_v3_database as db
from archivio_ddt_v3_ai import (
    analyze_document_gaps_with_gemini,
    discover_google_models,
    extract_pdf_with_gemini,
    generate_company_aliases,
    get_company_profile,
    get_configured_ai_models,
    get_effective_api_key,
    propose_rule_with_gemini,
    propose_template_from_pdf,
    set_api_key_in_db,
    set_company_profile,
    set_configured_ai_models,
)
from archivio_ddt_v3_pdf_prep import MAX_PDF_MB, inspect_pdf_precheck, prepare_pdf_documents
from archivio_ddt_v3_reconcile import reconcile_month
from archivio_ddt_v3_rules import analyze_document_for_review, propose_rule_from_chat
from archivio_ddt_v3_services import (
    SQUARING_TOLERANCE_EUR,
    compute_ddt_key,
    compute_squaring,
    normalize_tipo_doc,
    recalc_lines_and_total,
    save_extracted_document,
)

BASE_DIR = Path(__file__).resolve().parent
INDEX_HTML_PATH = BASE_DIR / "archivio_ddt_v3_index.html"
LOCAL_SESSION_TOKEN = secrets.token_hex(24)

app = FastAPI(title="Archivio Documenti Pro", version=db.APP_VERSION)

_ACTIVITY_LOCK = threading.Lock()
_ACTIVITY_STATE: Dict[str, Any] = {
    "active": False,
    "phase": "PRONTO",
    "message": "In attesa di documenti",
    "progress": 0,
    "updated_at": time.time(),
}


def _set_activity(active: bool, phase: str, message: str, progress: int = 0) -> None:
    """Aggiorna lo stato di avanzamento letto dal polling del frontend."""
    with _ACTIVITY_LOCK:
        _ACTIVITY_STATE["active"] = bool(active)
        _ACTIVITY_STATE["phase"] = str(phase or "PRONTO")
        _ACTIVITY_STATE["message"] = str(message or "")
        _ACTIVITY_STATE["progress"] = max(0, min(100, int(progress)))
        _ACTIVITY_STATE["updated_at"] = time.time()


def _get_activity() -> Dict[str, Any]:
    with _ACTIVITY_LOCK:
        return dict(_ACTIVITY_STATE)


class TemplatePayload(BaseModel):
    fornitore_key: str = ""
    fornitore_label: str = ""
    tipo_documento: str = "DDT"
    schema_colonne: List[Dict[str, Any]] = Field(default_factory=list)
    istruzioni_ai: str = ""
    approvato: bool = True


class ApiKeyPayload(BaseModel):
    api_key: str = ""


class ModelsPayload(BaseModel):
    models_flash: Any = Field(default_factory=list)
    models_pro: Any = Field(default_factory=list)


class CompanyPayload(BaseModel):
    azienda_nome: str = ""
    azienda_piva: str = ""
    azienda_alias: str = ""


class SyncFolderPayload(BaseModel):
    sync_folder: str = ""


class SyncActionPayload(BaseModel):
    include_settings: bool = False


class ResetDbPayload(BaseModel):
    include_rules: bool = False
    include_settings: bool = False


class ExtractPagesPayload(BaseModel):
    pages: List[int] = Field(default_factory=list)


class RulePayload(BaseModel):
    nome: str = "Regola senza nome"
    attiva: bool = True
    priorita: int = 50
    ambito: str = "CLASSIFICAZIONE"
    pattern_match: str
    is_regex: bool = False
    azione_tipo: str = "SET_TIPO_DOCUMENTO"
    azione_valore: str = "DDT"
    motivo: str = "Salvataggio da UI"


class RuleChatPayload(BaseModel):
    message: str
    doc_id: Optional[int] = None
    history: List[Dict[str, str]] = Field(default_factory=list)


@app.on_event("startup")
def on_startup() -> None:
    """Inizializza il database WAL ed esegue un backup di sicurezza all'avvio."""
    db.init_db()
    try:
        db.auto_backup_startup_db(keep=5)
    except Exception as exc:
        db.add_log("WARN", "STARTUP", f"Backup automatico iniziale saltato: {exc}")
    db.add_log("INFO", "SERVER", f"Avvio server FastAPI Archivio Documenti Pro v{db.APP_VERSION}.")


def _verify_local_mutation(
    x_local_token: Optional[str] = Header(default=None),
    origin: Optional[str] = Header(default=None),
) -> None:
    """Protegge le rotte mutanti verificando origine locale e, se fornito, token di sessione."""
    if origin and not origin.startswith(("http://127.0.0.1", "http://localhost")):
        raise HTTPException(status_code=403, detail="Origine non autorizzata per operazione locale.")
    if x_local_token is not None and not secrets.compare_digest(x_local_token, LOCAL_SESSION_TOKEN):
        raise HTTPException(status_code=401, detail="Token locale non valido.")


def _compute_alignment_status() -> Dict[str, Any]:
    """Calcola hash deterministico della configurazione attiva (regole, template, azienda, modelli)."""
    rules = db.list_rules(only_active=False)
    templates = db.list_templates(only_approved=False)
    profile = get_company_profile()
    models = get_configured_ai_models()
    payload = {
        "rules": rules,
        "templates": templates,
        "company_profile": profile,
        "models_flash": models["flash"],
        "models_pro": models["pro"],
    }
    raw = json.dumps(payload, sort_keys=True, ensure_ascii=False).encode("utf-8")
    state_hash = hashlib.sha256(raw).hexdigest()
    return {
        "ok": True,
        "version": db.APP_VERSION,
        "state_hash": state_hash,
        "rules_count": len(rules),
        "templates_count": len(templates),
    }


def _to_optional_float(val: Any) -> Optional[float]:
    if val is None or val == "":
        return None
    try:
        return float(str(val).replace(",", "."))
    except (TypeError, ValueError):
        return None


def _get_latest_backup_info() -> Dict[str, str]:
    try:
        if not db.BACKUP_DIR.exists():
            return {"name": "", "at": ""}
        backups = sorted(
            db.BACKUP_DIR.glob("archivio_documenti_*.db"),
            key=lambda p: p.stat().st_mtime,
            reverse=True,
        )
        if not backups:
            return {"name": "", "at": ""}
        latest = backups[0]
        ts = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(latest.stat().st_mtime))
        return {"name": latest.name, "at": ts}
    except Exception:
        return {"name": "", "at": ""}


@app.get("/", response_class=HTMLResponse)
def index_page() -> HTMLResponse:
    if not INDEX_HTML_PATH.exists():
        raise HTTPException(status_code=404, detail="archivio_ddt_v3_index.html non trovato.")
    return HTMLResponse(content=INDEX_HTML_PATH.read_text(encoding="utf-8"))


@app.get("/favicon.ico", include_in_schema=False)
def favicon_empty() -> Response:
    return Response(status_code=204)


@app.get("/api/status")
def api_status() -> Dict[str, Any]:
    _key, src = get_effective_api_key()
    docs = db.list_documents()
    non_scartati = [d for d in docs if str(d.get("stato") or "").upper() != "SCARTATO"]
    counts = {
        "total": len(non_scartati),
        "all": len(docs),
        "ok": sum(1 for d in docs if str(d.get("stato") or "").upper() == "OK"),
        "squadratura": sum(1 for d in docs if str(d.get("stato") or "").upper() == "SQUADRATURA"),
        "da_revisionare": sum(1 for d in docs if str(d.get("stato") or "").upper() == "DA_REVISIONARE"),
        "ddt_cieco": sum(1 for d in docs if str(d.get("stato") or "").upper() == "DDT CIECO"),
        "scartati": sum(1 for d in docs if str(d.get("stato") or "").upper() == "SCARTATO"),
    }
    models = get_configured_ai_models()
    bak = _get_latest_backup_info()
    return {
        "ok": True,
        "version": db.APP_VERSION,
        "api_key_source": src,
        "counts": counts,
        "models_flash": models["flash"],
        "models_pro": models["pro"],
        "company_profile": get_company_profile(),
        "sync_folder": db.get_sync_folder(),
        "sync_status": db.check_sync_status(),
        "last_backup_at": bak["at"],
        "last_backup_name": bak["name"],
        "activity": _get_activity(),
        "tree": db.get_archive_tree(),
    }


@app.get("/api/documents")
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


@app.get("/api/documents/{doc_id}")
def api_document_detail(doc_id: int) -> Dict[str, Any]:
    doc = db.get_document_detail(doc_id)
    if not doc:
        raise HTTPException(status_code=404, detail="Documento non trovato.")
    return {"ok": True, "document": doc}


@app.get("/api/documents/{doc_id}/pdf")
def api_document_pdf(doc_id: int) -> FileResponse:
    doc = db.get_document_detail(doc_id)
    if not doc:
        raise HTTPException(status_code=404, detail="Documento non trovato.")
    pdf_path = db.resolve_archived_pdf_path(doc.get("pdf_path"))
    if not pdf_path:
        raise HTTPException(status_code=404, detail="PDF archiviato non disponibile.")
    return FileResponse(path=str(pdf_path), media_type="application/pdf", filename=pdf_path.name)


@app.put("/api/documents/{doc_id}", dependencies=[Depends(_verify_local_mutation)])
def api_document_update(doc_id: int, payload: Dict[str, Any]) -> Dict[str, Any]:
    """Aggiorna anagrafica e righe del documento preservando la precedenza di imponibile su totale_dichiarato."""
    existing = db.get_document_detail(doc_id)
    if not existing:
        raise HTTPException(status_code=404, detail="Documento non trovato.")

    fornitore = str(payload.get("fornitore", existing.get("fornitore") or "")).strip()
    dest_nome = str(payload.get("destinatario_nome", existing.get("destinatario_nome") or "")).strip()
    dest_piva = str(payload.get("destinatario_piva", existing.get("destinatario_piva") or "")).strip()
    tipo_doc = normalize_tipo_doc(
        payload.get("tipo_documento", existing.get("tipo_documento")),
        fallback=str(existing.get("tipo_documento") or "DA_REVISIONARE"),
    )
    numero_ddt = str(payload.get("numero_ddt", existing.get("numero_ddt") or "")).strip()
    data_raw = str(payload.get("data_ddt", existing.get("data_ddt") or "")).strip()
    anno, mese, data_norm = db.parse_ddt_date(data_raw)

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

    righe_input = payload.get("righe") if "righe" in payload and isinstance(payload.get("righe"), list) else existing.get("righe", [])
    righe_calc, tot_calc = recalc_lines_and_total(righe_input)

    _tot_ref, squad = compute_squaring(imponibile, totale_dich, tot_calc)
    stato_req = str(payload.get("stato", existing.get("stato") or "OK")).strip().upper()
    motivo_rev = str(payload.get("motivo_revisione", existing.get("motivo_revisione") or "")).strip()

    if stato_req == "OK":
        if squad is not None and squad > SQUARING_TOLERANCE_EUR and tipo_doc not in ("OFFERTA", "PREVENTIVO"):
            stato_final = "SQUADRATURA"
            motivo_rev = f"Squadratura di {squad:.2f} € (calc={tot_calc:.2f}, rif={float(_tot_ref or 0.0):.2f})."
        else:
            stato_final = "OK"
            if "motivo_revisione" not in payload:
                motivo_rev = ""
    else:
        stato_final = stato_req or "DA_REVISIONARE"

    new_pdf_path = db.move_archived_pdf(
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
            "SELECT id FROM documenti WHERE ddt_key = ? AND id <> ?",
            (new_ddt_key, doc_id),
        ).fetchone()
        key_to_store = str(existing.get("ddt_key") or new_ddt_key) if conflict else new_ddt_key
        conn.execute(
            """
            UPDATE documenti
            SET ddt_key=?, fornitore=?, destinatario_nome=?, destinatario_piva=?, tipo_documento=?,
                numero_ddt=?, data_ddt=?, anno=?, mese=?, pdf_path=?, totale_calcolato=?,
                totale_dichiarato=?, imponibile=?, iva_importo=?, totale_ivato=?, data_scadenza=?,
                riferimenti_ddt=?, squadratura=?, stato=?, motivo_revisione=?
            WHERE id=?
            """,
            (
                key_to_store, fornitore, dest_nome, dest_piva, tipo_doc,
                numero_ddt, data_norm, anno, mese, new_pdf_path, tot_calc,
                totale_dich, imponibile, iva_imp, tot_ivato, data_scad,
                rif_ddt, squad, stato_final, motivo_rev, doc_id,
            ),
        )
        if "righe" in payload and isinstance(payload.get("righe"), list):
            conn.execute("DELETE FROM righe WHERE documento_id = ?", (doc_id,))
            for r in righe_calc:
                conn.execute(
                    """
                    INSERT INTO righe (
                        documento_id, codice_articolo, codice_bobina, descrizione, unita_misura,
                        quantita, moltiplicatore, prezzo_unitario, sconti, prezzo_netto,
                        importo_calcolato, importo_dichiarato, aliquota_iva, note
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        doc_id,
                        r["codice_articolo"],
                        r.get("codice_bobina", ""),
                        r["descrizione"],
                        r["unita_misura"],
                        r["quantita"],
                        r["moltiplicatore"],
                        r["prezzo_unitario"],
                        r["sconti"],
                        r["prezzo_netto"],
                        r["importo_calcolato"],
                        r["importo_dichiarato"],
                        r["aliquota_iva"],
                        r["note"],
                    ),
                )

    updated = db.get_document_detail(doc_id)
    db.add_log("INFO", "UPDATE_DOC", f"Aggiornato documento #{doc_id} (stato={stato_final}, tot={tot_calc:.2f}).", documento_id=doc_id)
    return {"ok": True, "document": updated}


@app.delete("/api/documents/{doc_id}", dependencies=[Depends(_verify_local_mutation)])
def api_document_delete(doc_id: int) -> Dict[str, Any]:
    with db.get_conn() as conn:
        cur = conn.execute("DELETE FROM documenti WHERE id = ?", (doc_id,))
        if cur.rowcount == 0:
            raise HTTPException(status_code=404, detail="Documento non trovato.")
    db.add_log("WARN", "DELETE_DOC", f"Eliminato documento #{doc_id}", documento_id=doc_id)
    return {"ok": True, "deleted_id": doc_id}


@app.post("/api/documents/{doc_id}/extract-pdf-pages", dependencies=[Depends(_verify_local_mutation)])
def api_document_extract_pdf_pages(doc_id: int, payload: ExtractPagesPayload) -> Dict[str, Any]:
    """Estrae le pagine richieste (1-based) dal PDF del documento e le riarchivia."""
    doc = db.get_document_detail(doc_id)
    if not doc:
        raise HTTPException(status_code=404, detail="Documento non trovato.")
    src_pdf = db.resolve_archived_pdf_path(doc.get("pdf_path"))
    if not src_pdf:
        raise HTTPException(status_code=404, detail="PDF archiviato non disponibile.")

    reader = PdfReader(str(src_pdf))
    total_pages = len(reader.pages)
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
        anno = int(doc.get("anno") or db.parse_ddt_date(doc.get("data_ddt"))[0])
        mese = int(doc.get("mese") or db.parse_ddt_date(doc.get("data_ddt"))[1])
        archived = db.archive_pdf_file(
            tmp_path,
            fornitore=str(doc.get("fornitore") or "FORNITORE"),
            numero_doc=num_label,
            anno=anno,
            mese=mese,
            tipo_documento=str(doc.get("tipo_documento") or "DDT"),
        )
        new_sha = hashlib.sha256(archived.read_bytes()).hexdigest()
        with db.get_conn() as conn:
            conn.execute(
                "UPDATE documenti SET pdf_path = ?, pdf_sha256 = ? WHERE id = ?",
                (str(archived), new_sha, doc_id),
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


@app.post("/api/documents/{doc_id}/reprocess-pro", dependencies=[Depends(_verify_local_mutation)])
def api_document_reprocess_pro(doc_id: int) -> Dict[str, Any]:
    """Rielabora il PDF del documento con i modelli PRO sostituendo integralmente i dati."""
    doc = db.get_document_detail(doc_id)
    if not doc:
        raise HTTPException(status_code=404, detail="Documento non trovato.")
    src_pdf = db.resolve_archived_pdf_path(doc.get("pdf_path"))
    if not src_pdf:
        raise HTTPException(status_code=404, detail="PDF archiviato non disponibile per rielaborazione PRO.")

    _set_activity(True, "AI_PRO", f"Rielaborazione PRO documento #{doc_id}...", 35)
    try:
        pdf_bytes = src_pdf.read_bytes()
        extracted, model_name, elapsed = extract_pdf_with_gemini(pdf_bytes, force_pro=True)
        if not extracted.documenti:
            raise RuntimeError("Nessun documento restituito dal modello PRO.")
        first = extracted.documenti[0]
        righe_dicts = [r.model_dump() for r in first.righe]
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
            righe_in=righe_dicts,
            replace_existing=True,
            target_doc_id=doc_id,
        )
        _set_activity(False, "COMPLETATO", f"Doc #{new_id} rielaborato con {model_name} in {elapsed}s (stato: {stato})", 100)
        db.add_log("INFO", "REPROCESS_PRO", f"Doc #{new_id} rielaborato con {model_name} in {elapsed}s.", documento_id=new_id)
        return {"ok": True, "document": db.get_document_detail(new_id), "model": model_name, "elapsed": elapsed}
    except Exception as exc:
        _set_activity(False, "ERRORE", f"Errore PRO #{doc_id}: {exc}", 0)
        db.add_log("ERROR", "REPROCESS_PRO", f"Errore PRO #{doc_id}: {exc}", documento_id=doc_id)
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/documents/{doc_id}/analyze-gaps", dependencies=[Depends(_verify_local_mutation)])
def api_document_analyze_gaps(doc_id: int) -> Dict[str, Any]:
    """Analizza lacune del documento via Gemini (con fallback locale se AI non disponibile)."""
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


@app.post("/api/documents/{doc_id}/propose-template", dependencies=[Depends(_verify_local_mutation)])
def api_document_propose_template(doc_id: int) -> Dict[str, Any]:
    """Usa Gemini per proporre una bozza di template colonne dal PDF del documento."""
    doc = db.get_document_detail(doc_id)
    if not doc:
        raise HTTPException(status_code=404, detail="Documento non trovato.")
    src_pdf = db.resolve_archived_pdf_path(doc.get("pdf_path"))
    if not src_pdf:
        raise HTTPException(status_code=404, detail="PDF archiviato non disponibile.")
    try:
        proposal, model_used = propose_template_from_pdf(
            src_pdf.read_bytes(),
            fornitore_hint=str(doc.get("fornitore") or ""),
            tipo_hint=str(doc.get("tipo_documento") or "DDT"),
        )
        return {"ok": True, "model": model_used, "proposal": proposal}
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/upload", dependencies=[Depends(_verify_local_mutation)])
async def api_upload(
    file: UploadFile = File(...),
    force_pro: bool = Query(default=False),
    split_scanned: bool = Query(default=True),
) -> Dict[str, Any]:
    """Carica un PDF, valida header/dimensione, prepara eventuali gruppi e salva tramite Smart Merge."""
    filename = file.filename or "upload.pdf"
    pdf_bytes = await file.read()
    if not pdf_bytes.startswith(b"%PDF-"):
        raise HTTPException(status_code=400, detail="Il file caricato non ha intestazione PDF valida (%PDF-).")
    size_mb = len(pdf_bytes) / (1024 * 1024)
    if size_mb > MAX_PDF_MB:
        raise HTTPException(status_code=400, detail=f"File troppo grande ({size_mb:.1f} MB > {MAX_PDF_MB} MB).")

    file_sha = hashlib.sha256(pdf_bytes).hexdigest()
    with db.get_conn() as conn:
        dup = conn.execute("SELECT id, stato FROM documenti WHERE pdf_sha256 = ?", (file_sha,)).fetchone()
        if dup:
            _set_activity(False, "DUPLICATO", f"{filename}: già archiviato come documento #{dup['id']}", 100)
            return {
                "ok": True,
                "duplicate": True,
                "document_id": int(dup["id"]),
                "stato": dup["stato"],
                "message": f"PDF già presente (#{dup['id']}).",
            }

    _set_activity(True, "PRECHECK", f"Analisi preliminare {filename}...", 15)
    with tempfile.NamedTemporaryFile(suffix=".pdf", delete=False) as tmp_f:
        tmp_path = Path(tmp_f.name)
        tmp_f.write(pdf_bytes)

    created_ids: List[int] = []
    merged_count = 0
    try:
        precheck = inspect_pdf_precheck(tmp_path, sha256=file_sha)
        groups = prepare_pdf_documents(tmp_path, split_scanned_per_page=split_scanned)
        if not groups:
            raise HTTPException(status_code=400, detail="PDF vuoto o senza pagine leggibili.")

        total_groups = len(groups)
        for idx, grp in enumerate(groups, start=1):
            pct = 20 + int((idx - 1) / max(1, total_groups) * 70)
            _set_activity(True, "AI_ESTRAZIONE", f"{filename}: gruppo {idx}/{total_groups} ({grp.note})...", pct)
            grp_sha = hashlib.sha256(grp.pdf_bytes).hexdigest()

            with tempfile.NamedTemporaryFile(suffix=".pdf", delete=False) as g_tmp:
                g_tmp_path = Path(g_tmp.name)
                g_tmp.write(grp.pdf_bytes)

            try:
                if not grp.needs_ai:
                    anno, mese, data_iso = db.parse_ddt_date("")
                    archived = db.archive_pdf_file(g_tmp_path, filename, f"REV_{grp_sha[:6]}", anno, mese, grp.tipo_locale)
                    doc_id, _st, was_merged = save_extracted_document(
                        fornitore=filename,
                        destinatario_nome="",
                        destinatario_piva="",
                        tipo_documento=grp.tipo_locale,
                        numero_ddt=f"REV-{grp_sha[:6].upper()}",
                        data_ddt=data_iso,
                        pdf_path=str(archived),
                        pdf_sha256=grp_sha,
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
                    )
                    created_ids.append(doc_id)
                    if was_merged:
                        merged_count += 1
                    continue

                extracted, model_name, _elapsed = extract_pdf_with_gemini(grp.pdf_bytes, force_pro=force_pro)
                for doc_ext in extracted.documenti:
                    anno, mese, _data_iso = db.parse_ddt_date(doc_ext.data_documento)
                    tipo_norm = normalize_tipo_doc(doc_ext.tipo_documento, fallback="DA_REVISIONARE")
                    archived = db.archive_pdf_file(
                        g_tmp_path,
                        fornitore=doc_ext.fornitore,
                        numero_doc=doc_ext.numero_documento,
                        anno=anno,
                        mese=mese,
                        tipo_documento=tipo_norm,
                    )
                    doc_id, _st, was_merged = save_extracted_document(
                        fornitore=doc_ext.fornitore,
                        destinatario_nome=doc_ext.destinatario_nome,
                        destinatario_piva=doc_ext.destinatario_piva,
                        tipo_documento=tipo_norm,
                        numero_ddt=doc_ext.numero_documento,
                        data_ddt=doc_ext.data_documento,
                        pdf_path=str(archived),
                        pdf_sha256=grp_sha,
                        totale_dichiarato=doc_ext.totale_documento_dichiarato,
                        imponibile=doc_ext.imponibile,
                        iva_importo=doc_ext.iva_importo,
                        totale_ivato=doc_ext.totale_ivato,
                        data_scadenza=doc_ext.data_scadenza,
                        riferimenti_ddt=doc_ext.riferimenti_ddt,
                        ddt_cieco=doc_ext.ddt_cieco,
                        modello_ai=model_name,
                        righe_in=[r.model_dump() for r in doc_ext.righe],
                    )
                    created_ids.append(doc_id)
                    if was_merged:
                        merged_count += 1
            finally:
                g_tmp_path.unlink(missing_ok=True)

        msg = f"{filename}: elaborati {len(created_ids)} documenti (merge: {merged_count})."
        _set_activity(False, "COMPLETATO", msg, 100)
        db.add_log("INFO", "UPLOAD", msg)
        return {
            "ok": True,
            "duplicate": False,
            "precheck": precheck,
            "document_ids": created_ids,
            "merged_count": merged_count,
            "message": msg,
        }
    except HTTPException:
        _set_activity(False, "ERRORE", f"Upload rifiutato per {filename}", 0)
        raise
    except Exception as exc:
        _set_activity(False, "ERRORE", f"Errore upload {filename}: {exc}", 0)
        db.add_log("ERROR", "UPLOAD", f"Errore upload {filename}: {exc}")
        raise HTTPException(status_code=500, detail=str(exc)) from exc
    finally:
        tmp_path.unlink(missing_ok=True)


@app.get("/api/rules")
def api_list_rules(only_active: bool = Query(default=False)) -> Dict[str, Any]:
    return {"ok": True, "rules": db.list_rules(only_active=only_active)}


@app.post("/api/rules", dependencies=[Depends(_verify_local_mutation)])
def api_create_rule(payload: RulePayload) -> Dict[str, Any]:
    rule = db.create_rule(payload.model_dump(), motivo=payload.motivo)
    return {"ok": True, "rule": rule}


@app.put("/api/rules/{rule_id}", dependencies=[Depends(_verify_local_mutation)])
def api_update_rule(rule_id: int, payload: Dict[str, Any]) -> Dict[str, Any]:
    updated = db.update_rule(rule_id, payload, motivo=str(payload.get("motivo") or "Modifica UI"))
    if not updated:
        raise HTTPException(status_code=404, detail="Regola non trovata.")
    return {"ok": True, "rule": updated}


@app.delete("/api/rules/{rule_id}", dependencies=[Depends(_verify_local_mutation)])
def api_delete_rule(rule_id: int) -> Dict[str, Any]:
    if not db.delete_rule(rule_id):
        raise HTTPException(status_code=404, detail="Regola non trovata.")
    return {"ok": True, "deleted_id": rule_id}


@app.get("/api/rules/{rule_id}/versions")
def api_rule_versions(rule_id: int) -> Dict[str, Any]:
    return {"ok": True, "versions": db.get_rule_versions(regola_id=rule_id)}


@app.post("/api/rules/{rule_id}/rollback/{version_id}", dependencies=[Depends(_verify_local_mutation)])
def api_rule_rollback(rule_id: int, version_id: int) -> Dict[str, Any]:
    res = db.rollback_rule(rule_id, version_id)
    if not res:
        raise HTTPException(status_code=404, detail="Versione regola non trovata.")
    return {"ok": True, "rule": res}


@app.post("/api/rules/chat-propose", dependencies=[Depends(_verify_local_mutation)])
def api_rules_chat_propose(payload: RuleChatPayload) -> Dict[str, Any]:
    doc_ctx = db.get_document_detail(payload.doc_id) if payload.doc_id else None
    try:
        prop, reply, model_used = propose_rule_with_gemini(payload.message, doc_context=doc_ctx, history=payload.history)
        return {"ok": True, "model": model_used, "reply": reply, "proposed_rule": prop}
    except Exception:
        prop, reply = propose_rule_from_chat(payload.message, doc_context=doc_ctx, history=payload.history)
        return {"ok": True, "model": "LOCALE", "reply": reply, "proposed_rule": prop}


@app.get("/api/templates")
def api_list_templates(only_approved: bool = Query(default=False)) -> Dict[str, Any]:
    return {"ok": True, "templates": db.list_templates(only_approved=only_approved)}


@app.post("/api/templates", dependencies=[Depends(_verify_local_mutation)])
def api_templates_save(payload: TemplatePayload) -> Dict[str, Any]:
    try:
        saved = db.upsert_template(payload.model_dump())
        return {"ok": True, "template": saved}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/settings/api-key", dependencies=[Depends(_verify_local_mutation)])
def api_set_api_key(payload: ApiKeyPayload) -> Dict[str, Any]:
    set_api_key_in_db(payload.api_key)
    _k, src = get_effective_api_key()
    return {"ok": True, "source": src}


@app.get("/api/settings/models/discover")
def api_discover_models() -> Dict[str, Any]:
    try:
        found = discover_google_models()
        return {"ok": True, **found}
    except Exception as exc:
        return {"ok": False, "all": [], "flash": [], "pro": [], "error": str(exc)}


@app.post("/api/settings/models", dependencies=[Depends(_verify_local_mutation)])
def api_set_models(payload: ModelsPayload) -> Dict[str, Any]:
    res = set_configured_ai_models(payload.models_flash, payload.models_pro)
    return {"ok": True, "models_flash": res["flash"], "models_pro": res["pro"]}


@app.post("/api/settings/company", dependencies=[Depends(_verify_local_mutation)])
def api_set_company(payload: CompanyPayload) -> Dict[str, Any]:
    set_company_profile(payload.azienda_nome, payload.azienda_piva, payload.azienda_alias)
    return {"ok": True, "company_profile": get_company_profile()}


@app.post("/api/settings/company/aliases", dependencies=[Depends(_verify_local_mutation)])
def api_gen_aliases(payload: CompanyPayload) -> Dict[str, Any]:
    aliases = generate_company_aliases(payload.azienda_nome)
    return {"ok": True, "aliases": aliases}


@app.post("/api/settings/sync-folder", dependencies=[Depends(_verify_local_mutation)])
def api_set_sync_folder(payload: SyncFolderPayload) -> Dict[str, Any]:
    folder = db.set_sync_folder(payload.sync_folder)
    return {"ok": True, "sync_folder": folder, "sync_status": db.check_sync_status()}


@app.post("/api/sync/export", dependencies=[Depends(_verify_local_mutation)])
def api_sync_export(payload: SyncActionPayload) -> Dict[str, Any]:
    return db.export_sync_snapshot(include_settings=payload.include_settings)


@app.post("/api/sync/import", dependencies=[Depends(_verify_local_mutation)])
def api_sync_import(payload: SyncActionPayload = SyncActionPayload()) -> Dict[str, Any]:
    return db.import_sync_snapshot(include_settings=payload.include_settings)


@app.get("/api/alignment/status")
def api_alignment_status() -> Dict[str, Any]:
    return _compute_alignment_status()


@app.get("/api/alignment/export")
def api_export_alignment() -> Dict[str, Any]:
    return _compute_alignment_status()


@app.get("/api/logs")
def api_logs(
    livello: Optional[str] = Query(default=None),
    q: Optional[str] = Query(default=None),
    limit: int = Query(default=200),
) -> Dict[str, Any]:
    return {"ok": True, "logs": db.list_logs(livello=livello, q=q, limit=limit)}


@app.delete("/api/logs", dependencies=[Depends(_verify_local_mutation)])
def api_logs_clear() -> Dict[str, Any]:
    db.clear_logs()
    return {"ok": True}


@app.get("/api/reconcile")
def api_reconcile(
    anno: Optional[int] = Query(default=None),
    mese: Optional[int] = Query(default=None),
) -> Dict[str, Any]:
    return {"ok": True, "report": reconcile_month(anno=anno, mese=mese)}


@app.get("/api/export/excel")
def api_export_excel() -> StreamingResponse:
    wb = Workbook()
    ws = wb.active
    ws.title = "Documenti"
    ws.append([
        "ID", "Tipo", "Fornitore", "Numero", "Data", "Destinatario", "P.IVA",
        "Tot. Calcolato", "Imponibile", "IVA", "Tot. Dichiarato", "Squadratura", "Stato", "Modello AI",
    ])
    for d in db.list_documents():
        ws.append([
            d.get("id"), d.get("tipo_documento"), d.get("fornitore"), d.get("numero_ddt"),
            d.get("data_ddt"), d.get("destinatario_nome"), d.get("destinatario_piva"),
            d.get("totale_calcolato"), d.get("imponibile"), d.get("iva_importo"),
            d.get("totale_dichiarato"), d.get("squadratura"), d.get("stato"), d.get("modello_ai"),
        ])
    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    return StreamingResponse(
        buf,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": "attachment; filename=archivio_documenti_v3_1_6.xlsx"},
    )


@app.post("/api/backup", dependencies=[Depends(_verify_local_mutation)])
def api_backup_endpoint() -> Dict[str, Any]:
    bak = db.auto_backup_startup_db(keep=10)
    return {"ok": True, "backup": bak.name if bak else None}


@app.post("/api/db/maintenance", dependencies=[Depends(_verify_local_mutation)])
def api_db_maintenance() -> Dict[str, Any]:
    return db.run_db_maintenance(retention_days=90)


@app.post("/api/db/reset", dependencies=[Depends(_verify_local_mutation)])
def api_db_reset(payload: ResetDbPayload) -> Dict[str, Any]:
    return db.reset_database(include_rules=payload.include_rules, include_settings=payload.include_settings)


@app.post("/api/shutdown", dependencies=[Depends(_verify_local_mutation)])
def api_shutdown() -> JSONResponse:
    db.add_log("WARN", "SERVER", "Arresto richiesto da interfaccia.")

    def _terminate() -> None:
        os.kill(os.getpid(), signal.SIGTERM)

    threading.Timer(0.4, _terminate).start()
    return JSONResponse({"ok": True, "message": "Arresto in corso..."})