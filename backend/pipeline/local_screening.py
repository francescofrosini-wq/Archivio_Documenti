"""Scrematura e ordinamento locale prima di Gemini Flash (Regola 5): integrità, SHA-256, pertinenza e data."""

import io
import re
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Dict, List, Optional, Set, Tuple

from pypdf import PdfReader

from backend.config import MAX_PDF_MB
from backend.domain.rules_engine import apply_rules_to_text
from backend.storage.database import find_document_by_sha256
from backend.storage.file_archive import compute_bytes_sha256

_STRONG_RELEVANCE_KEYWORDS = (
    "d.d.t",
    "ddt",
    "documento di trasporto",
    "bolla di trasporto",
    "bolla di consegna",
    "bolla di vendita",
    "bolla di reso",
    "fattura",
    "nota di credito",
    "conto visione",
    "preventivo",
    "offerta",
    "listino",
    "imponibile",
    "partita iva",
    "p.iva",
    "p. iva",
)

_WEAK_RELEVANCE_KEYWORDS = (
    "iva",
    "codice fiscale",
    "totale",
    "euro",
    "€",
    "quantita",
    "quantità",
    "q.ta",
    "q.tà",
    "prezzo",
    "sconto",
    "sconti",
    "articolo",
    "bobina",
    "fornitore",
    "destinatario",
    "causale",
    "vettore",
    "trasporto",
    "scadenza",
    "pagamento",
    "iban",
    "ordine",
    "cantiere",
    "commessa",
)

_DATE_WITH_CONTEXT_RE = re.compile(
    r"(?:data(?:\s+(?:doc(?:umento)?|ddt|fattura|emissione))?|del|emess[oa]\s+il)\s*[:\-]?\s*"
    r"(\d{1,2}[\/\-\.]\d{1,2}[\/\-\.]\d{2,4}|\d{4}[\/\-\.]\d{1,2}[\/\-\.]\d{1,2})",
    flags=re.IGNORECASE,
)
_GENERIC_DMY_RE = re.compile(r"\b(\d{1,2})[\/\-\.](\d{1,2})[\/\-\.](\d{2,4})\b")
_GENERIC_YMD_RE = re.compile(r"\b(20\d{2})[\/\-\._](\d{1,2})[\/\-\._](\d{1,2})\b")
_FILENAME_COMPACT_YMD_RE = re.compile(r"(?<!\d)(20\d{2})(0[1-9]|1[0-2])(0[1-9]|[12]\d|3[01])(?!\d)")
_PDF_META_DATE_RE = re.compile(r"D:(20\d{2})(\d{2})(\d{2})")
_PIVA_RE = re.compile(r"\b\d{11}\b")
_AMOUNT_RE = re.compile(r"\b\d{1,6}[,\.]\d{2}\b")


@dataclass
class IncomingFile:
    """File in ingresso da sottoporre a scrematura locale."""

    filename: str
    content: bytes
    source_channel: str = "UPLOAD"


@dataclass
class ScreeningResult:
    """Esito completo della scrematura locale su un singolo file."""

    filename: str
    source_channel: str
    file_sha256: str
    size_mb: float
    total_pages: int
    text_pages: int
    is_valid: bool
    is_duplicate: bool
    duplicate_doc_id: Optional[int]
    duplicate_source: str
    is_scanned: bool
    is_relevant: bool
    needs_ai: bool
    skip_to_review: bool
    tipo_locale: str
    doc_date_local: str
    date_source: str
    reason: str
    extracted_text: str
    pdf_bytes: bytes
    original_index: int = 0


def _try_build_iso_date(year: int, month: int, day: int) -> Optional[str]:
    if year < 100:
        year += 2000
    if not (2000 <= year <= 2099):
        return None
    try:
        dt = datetime(year, month, day)
        return dt.strftime("%Y-%m-%d")
    except ValueError:
        return None


def _parse_date_token(token: str) -> Optional[str]:
    tok = (token or "").strip()
    m_ymd = _GENERIC_YMD_RE.search(tok)
    if m_ymd:
        return _try_build_iso_date(int(m_ymd.group(1)), int(m_ymd.group(2)), int(m_ymd.group(3)))
    m_dmy = _GENERIC_DMY_RE.search(tok)
    if m_dmy:
        return _try_build_iso_date(int(m_dmy.group(3)), int(m_dmy.group(2)), int(m_dmy.group(1)))
    return None


def extract_local_date(full_text: str, reader: Optional[PdfReader], filename: str) -> Tuple[str, str]:
    """Estrae una data preliminare in locale (testo -> nome file -> metadati PDF) per l'ordinamento cronologico."""
    if full_text:
        m_ctx = _DATE_WITH_CONTEXT_RE.search(full_text)
        if m_ctx:
            iso = _parse_date_token(m_ctx.group(1))
            if iso:
                return iso, "TEXT"
        for m_ymd in _GENERIC_YMD_RE.finditer(full_text):
            iso = _try_build_iso_date(int(m_ymd.group(1)), int(m_ymd.group(2)), int(m_ymd.group(3)))
            if iso:
                return iso, "TEXT"
        for m_dmy in _GENERIC_DMY_RE.finditer(full_text):
            iso = _try_build_iso_date(int(m_dmy.group(3)), int(m_dmy.group(2)), int(m_dmy.group(1)))
            if iso:
                return iso, "TEXT"

    if filename:
        iso_fn = _parse_date_token(filename)
        if iso_fn:
            return iso_fn, "FILENAME"
        m_compact = _FILENAME_COMPACT_YMD_RE.search(filename)
        if m_compact:
            iso_c = _try_build_iso_date(int(m_compact.group(1)), int(m_compact.group(2)), int(m_compact.group(3)))
            if iso_c:
                return iso_c, "FILENAME"

    if reader is not None:
        try:
            meta = reader.metadata or {}
            for key in ("/CreationDate", "/ModDate"):
                raw_meta = str(meta.get(key) or "")
                m_meta = _PDF_META_DATE_RE.search(raw_meta)
                if m_meta:
                    iso_m = _try_build_iso_date(int(m_meta.group(1)), int(m_meta.group(2)), int(m_meta.group(3)))
                    if iso_m:
                        return iso_m, "METADATA"
        except Exception:
            pass

    return "", "NONE"


def validate_pdf_integrity(pdf_bytes: bytes, filename: str = "documento.pdf") -> Dict[str, Any]:
    """Verifica integrità PDF in locale: non vuoto, header %PDF-, limite peso, non cifrato, leggibile, >0 pagine."""
    if not pdf_bytes:
        return {"ok": False, "reason": f"{filename}: file vuoto (0 byte).", "size_mb": 0.0, "total_pages": 0, "text_pages": 0, "full_text": "", "reader": None}

    size_mb = round(len(pdf_bytes) / (1024 * 1024), 2)
    if not pdf_bytes.startswith(b"%PDF-"):
        return {"ok": False, "reason": f"{filename}: intestazione PDF non valida (manca %PDF-).", "size_mb": size_mb, "total_pages": 0, "text_pages": 0, "full_text": "", "reader": None}
    if size_mb > MAX_PDF_MB:
        return {"ok": False, "reason": f"{filename}: file troppo grande ({size_mb:.2f} MB > limite {MAX_PDF_MB} MB).", "size_mb": size_mb, "total_pages": 0, "text_pages": 0, "full_text": "", "reader": None}

    try:
        reader = PdfReader(io.BytesIO(pdf_bytes))
    except Exception as exc:
        return {"ok": False, "reason": f"{filename}: PDF corrotto o illeggibile ({exc}).", "size_mb": size_mb, "total_pages": 0, "text_pages": 0, "full_text": "", "reader": None}

    if getattr(reader, "is_encrypted", False):
        return {"ok": False, "reason": f"{filename}: PDF protetto da password/cifrato (non elaborabile).", "size_mb": size_mb, "total_pages": 0, "text_pages": 0, "full_text": "", "reader": None}

    try:
        total_pages = len(reader.pages)
    except Exception as exc:
        return {"ok": False, "reason": f"{filename}: struttura pagine PDF danneggiata ({exc}).", "size_mb": size_mb, "total_pages": 0, "text_pages": 0, "full_text": "", "reader": None}

    if total_pages == 0:
        return {"ok": False, "reason": f"{filename}: PDF senza pagine (0 pagine).", "size_mb": size_mb, "total_pages": 0, "text_pages": 0, "full_text": "", "reader": None}

    text_parts: List[str] = []
    text_pages = 0
    for page in reader.pages:
        try:
            txt = (page.extract_text() or "").strip()
        except Exception:
            txt = ""
        text_parts.append(txt)
        if len(txt) >= 30:
            text_pages += 1

    return {
        "ok": True,
        "reason": "Integrità PDF verificata.",
        "size_mb": size_mb,
        "total_pages": total_pages,
        "text_pages": text_pages,
        "full_text": "\n".join(text_parts).strip(),
        "reader": reader,
    }


def evaluate_local_relevance(
    full_text: str,
    is_scanned: bool,
    rules: Optional[List[Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    """Filtro di pertinenza locale: applica regole utente, scarta testi estranei, preserva sempre le scansioni."""
    rule_res = apply_rules_to_text(full_text, current_tipo="DA_REVISIONARE", rules=rules)
    if rule_res["skip_to_review"]:
        return {
            "is_relevant": True,
            "needs_ai": False,
            "skip_to_review": True,
            "tipo_locale": "DA_REVISIONARE",
            "reason": "Intercettato in locale da regola utente SKIP_TO_REVIEW (invio AI saltato).",
        }

    if is_scanned:
        return {
            "is_relevant": True,
            "needs_ai": True,
            "skip_to_review": False,
            "tipo_locale": "DA_REVISIONARE",
            "reason": "PDF scansionato senza testo selezionabile: preservato e inoltrato a Gemini Flash.",
        }

    if rule_res["matched_rules"]:
        return {
            "is_relevant": True,
            "needs_ai": True,
            "skip_to_review": False,
            "tipo_locale": rule_res["tipo_documento"],
            "reason": f"Pertinente per regola utente ({rule_res['tipo_documento']}).",
        }

    low = (full_text or "").lower()
    if any(kw in low for kw in _STRONG_RELEVANCE_KEYWORDS):
        return {
            "is_relevant": True,
            "needs_ai": True,
            "skip_to_review": False,
            "tipo_locale": "DA_REVISIONARE",
            "reason": "Documento fiscale/logistico pertinente rilevato in locale.",
        }

    weak_hits = sum(1 for kw in _WEAK_RELEVANCE_KEYWORDS if kw in low)
    has_piva = _PIVA_RE.search(full_text or "") is not None
    has_amount = _AMOUNT_RE.search(full_text or "") is not None
    if weak_hits >= 2 or (weak_hits >= 1 and (has_piva or has_amount)):
        return {
            "is_relevant": True,
            "needs_ai": True,
            "skip_to_review": False,
            "tipo_locale": "DA_REVISIONARE",
            "reason": "Segnali contabili/commerciali rilevati in locale.",
        }

    return {
        "is_relevant": False,
        "needs_ai": False,
        "skip_to_review": False,
        "tipo_locale": "DA_REVISIONARE",
        "reason": "Scartato in locale: testo leggibile privo di riferimenti fiscali, contabili o logistici.",
    }


def sort_screened_items(items: List[ScreeningResult]) -> List[ScreeningResult]:
    """Ordina i documenti dal più vecchio al più recente (documenti senza data in coda in ordine stabile)."""
    return sorted(
        items,
        key=lambda item: (
            1 if not item.doc_date_local else 0,
            item.doc_date_local or "9999-99-99",
            item.original_index,
        ),
    )


def screen_and_sort_batch(
    incoming_files: List[IncomingFile],
    check_db_duplicate: bool = True,
    rules: Optional[List[Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    """Esegue l'intera scrematura locale (integrità -> SHA-256 -> pertinenza -> data -> ordinamento cronologico)."""
    ready: List[ScreeningResult] = []
    duplicates: List[ScreeningResult] = []
    invalid: List[ScreeningResult] = []
    irrelevant: List[ScreeningResult] = []
    seen_batch_hashes: Set[str] = set()

    for idx, item in enumerate(incoming_files):
        fname = item.filename or f"documento_{idx + 1}.pdf"
        file_sha = compute_bytes_sha256(item.content) if item.content else ""

        integrity = validate_pdf_integrity(item.content, filename=fname)
        if not integrity["ok"]:
            invalid.append(
                ScreeningResult(
                    filename=fname,
                    source_channel=item.source_channel,
                    file_sha256=file_sha,
                    size_mb=integrity["size_mb"],
                    total_pages=0,
                    text_pages=0,
                    is_valid=False,
                    is_duplicate=False,
                    duplicate_doc_id=None,
                    duplicate_source="",
                    is_scanned=False,
                    is_relevant=False,
                    needs_ai=False,
                    skip_to_review=False,
                    tipo_locale="DA_REVISIONARE",
                    doc_date_local="",
                    date_source="NONE",
                    reason=integrity["reason"],
                    extracted_text="",
                    pdf_bytes=b"",
                    original_index=idx,
                )
            )
            continue

        # Deduplicazione intra-lotto
        if file_sha in seen_batch_hashes:
            duplicates.append(
                ScreeningResult(
                    filename=fname,
                    source_channel=item.source_channel,
                    file_sha256=file_sha,
                    size_mb=integrity["size_mb"],
                    total_pages=integrity["total_pages"],
                    text_pages=integrity["text_pages"],
                    is_valid=True,
                    is_duplicate=True,
                    duplicate_doc_id=None,
                    duplicate_source="BATCH",
                    is_scanned=(integrity["total_pages"] > 0 and integrity["text_pages"] == 0),
                    is_relevant=True,
                    needs_ai=False,
                    skip_to_review=False,
                    tipo_locale="DA_REVISIONARE",
                    doc_date_local="",
                    date_source="NONE",
                    reason=f"{fname}: duplicato identico nello stesso lotto di caricamento (SHA-256).",
                    extracted_text="",
                    pdf_bytes=b"",
                    original_index=idx,
                )
            )
            continue
        seen_batch_hashes.add(file_sha)

        # Deduplicazione contro DB locale
        if check_db_duplicate:
            existing = find_document_by_sha256(file_sha)
            if existing:
                duplicates.append(
                    ScreeningResult(
                        filename=fname,
                        source_channel=item.source_channel,
                        file_sha256=file_sha,
                        size_mb=integrity["size_mb"],
                        total_pages=integrity["total_pages"],
                        text_pages=integrity["text_pages"],
                        is_valid=True,
                        is_duplicate=True,
                        duplicate_doc_id=int(existing["id"]),
                        duplicate_source="DB",
                        is_scanned=(integrity["total_pages"] > 0 and integrity["text_pages"] == 0),
                        is_relevant=True,
                        needs_ai=False,
                        skip_to_review=False,
                        tipo_locale="DA_REVISIONARE",
                        doc_date_local="",
                        date_source="NONE",
                        reason=f"{fname}: già archiviato nel database come documento #{existing['id']} (SHA-256).",
                        extracted_text="",
                        pdf_bytes=b"",
                        original_index=idx,
                    )
                )
                continue

        is_scanned = integrity["total_pages"] > 0 and integrity["text_pages"] == 0
        full_text = integrity["full_text"]
        rel = evaluate_local_relevance(full_text, is_scanned=is_scanned, rules=rules)
        doc_date_local, date_source = extract_local_date(full_text, integrity["reader"], fname)

        res = ScreeningResult(
            filename=fname,
            source_channel=item.source_channel,
            file_sha256=file_sha,
            size_mb=integrity["size_mb"],
            total_pages=integrity["total_pages"],
            text_pages=integrity["text_pages"],
            is_valid=True,
            is_duplicate=False,
            duplicate_doc_id=None,
            duplicate_source="",
            is_scanned=is_scanned,
            is_relevant=rel["is_relevant"],
            needs_ai=rel["needs_ai"],
            skip_to_review=rel["skip_to_review"],
            tipo_locale=rel["tipo_locale"],
            doc_date_local=doc_date_local,
            date_source=date_source,
            reason=rel["reason"],
            extracted_text=full_text,
            pdf_bytes=item.content if rel["is_relevant"] else b"",
            original_index=idx,
        )

        if not rel["is_relevant"]:
            irrelevant.append(res)
        else:
            ready.append(res)

    ordered_ready = sort_screened_items(ready)
    return {
        "ordered_ready": ordered_ready,
        "duplicates": duplicates,
        "invalid": invalid,
        "irrelevant": irrelevant,
        "summary": {
            "total_received": len(incoming_files),
            "ready_for_processing": len(ordered_ready),
            "ready_for_ai": sum(1 for x in ordered_ready if x.needs_ai),
            "skip_to_review_local": sum(1 for x in ordered_ready if x.skip_to_review),
            "duplicates_skipped": len(duplicates),
            "invalid_rejected": len(invalid),
            "irrelevant_filtered": len(irrelevant),
        },
    }
