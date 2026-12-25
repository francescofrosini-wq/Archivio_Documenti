"""Suddivisione intelligente di PDF scansionati/multipagina con deduplicazione SHA-256 sui sottogruppi."""

import io
from dataclasses import dataclass
from typing import Dict, List, Optional, Set

from pypdf import PdfReader, PdfWriter

from backend.domain.rules_engine import apply_rules_to_text
from backend.pipeline.local_screening import extract_local_date
from backend.storage.database import find_document_by_sha256
from backend.storage.file_archive import compute_bytes_sha256


@dataclass
class PreparedDocumentGroup:
    """Singolo documento o pagina estratta pronta per l'eventuale invio a Gemini Flash."""

    pdf_bytes: bytes
    page_numbers: List[int]
    sha256: str
    needs_ai: bool = True
    tipo_locale: str = "DA_REVISIONARE"
    is_duplicate: bool = False
    duplicate_doc_id: Optional[int] = None
    doc_date_local: str = ""
    extracted_text: str = ""
    note: str = ""


def _slice_pages_bytes(reader: PdfReader, page_indices_zero_based: List[int]) -> bytes:
    writer = PdfWriter()
    for idx in page_indices_zero_based:
        writer.add_page(reader.pages[idx])
    buf = io.BytesIO()
    writer.write(buf)
    return buf.getvalue()


def prepare_pdf_groups(
    pdf_bytes: bytes,
    filename: str = "documento.pdf",
    split_scanned_per_page: bool = True,
    check_db_duplicates: bool = True,
    seen_group_hashes: Optional[Set[str]] = None,
    rules: Optional[List[Dict[str, object]]] = None,
) -> List[PreparedDocumentGroup]:
    """Prepara i gruppi PDF applicando regole locali, split delle scansioni e deduplicazione per sottogruppo."""
    reader = PdfReader(io.BytesIO(pdf_bytes))
    total_pages = len(reader.pages)
    if total_pages == 0:
        return []

    seen = seen_group_hashes if seen_group_hashes is not None else set()
    page_texts: List[str] = []
    for page in reader.pages:
        try:
            page_texts.append((page.extract_text() or "").strip())
        except Exception:
            page_texts.append("")
    full_text = "\n".join(page_texts).strip()
    doc_date_full, _ = extract_local_date(full_text, reader, filename)

    rule_res = apply_rules_to_text(full_text, current_tipo="DA_REVISIONARE", rules=rules)
    if rule_res["skip_to_review"]:
        grp_sha = compute_bytes_sha256(pdf_bytes)
        return [
            PreparedDocumentGroup(
                pdf_bytes=pdf_bytes,
                page_numbers=list(range(1, total_pages + 1)),
                sha256=grp_sha,
                needs_ai=False,
                tipo_locale="DA_REVISIONARE",
                doc_date_local=doc_date_full,
                extracted_text=full_text,
                note="Intercettato da regola SKIP_TO_REVIEW",
            )
        ]

    has_text = any(len(t) >= 30 for t in page_texts)
    if not has_text and split_scanned_per_page and total_pages > 1:
        groups: List[PreparedDocumentGroup] = []
        for idx in range(total_pages):
            grp_bytes = _slice_pages_bytes(reader, [idx])
            grp_sha = compute_bytes_sha256(grp_bytes)
            is_dup = False
            dup_id: Optional[int] = None
            note = f"Pagina scansionata {idx + 1}/{total_pages}"

            if grp_sha in seen:
                is_dup = True
                note = f"Pagina scansionata {idx + 1}/{total_pages}: duplicata nello stesso plico/lotto"
            elif check_db_duplicates:
                existing = find_document_by_sha256(grp_sha)
                if existing:
                    is_dup = True
                    dup_id = int(existing["id"])
                    note = f"Pagina scansionata {idx + 1}/{total_pages}: già archiviata (#{dup_id})"
            seen.add(grp_sha)

            groups.append(
                PreparedDocumentGroup(
                    pdf_bytes=grp_bytes,
                    page_numbers=[idx + 1],
                    sha256=grp_sha,
                    needs_ai=not is_dup,
                    tipo_locale="DA_REVISIONARE",
                    is_duplicate=is_dup,
                    duplicate_doc_id=dup_id,
                    doc_date_local=doc_date_full,
                    extracted_text="",
                    note=note,
                )
            )
        return groups

    grp_sha = compute_bytes_sha256(pdf_bytes)
    is_dup = False
    dup_id = None
    note = f"Documento intero ({total_pages} pag.)"
    if grp_sha in seen:
        is_dup = True
        note = "Documento duplicato nel lotto"
    elif check_db_duplicates:
        existing = find_document_by_sha256(grp_sha)
        if existing:
            is_dup = True
            dup_id = int(existing["id"])
            note = f"Documento già archiviato (#{dup_id})"
    seen.add(grp_sha)

    tipo_locale = rule_res["tipo_documento"] if rule_res["matched_rules"] else "DA_REVISIONARE"
    return [
        PreparedDocumentGroup(
            pdf_bytes=pdf_bytes,
            page_numbers=list(range(1, total_pages + 1)),
            sha256=grp_sha,
            needs_ai=not is_dup,
            tipo_locale=tipo_locale,
            is_duplicate=is_dup,
            duplicate_doc_id=dup_id,
            doc_date_local=doc_date_full,
            extracted_text=full_text,
            note=note,
        )
    ]
