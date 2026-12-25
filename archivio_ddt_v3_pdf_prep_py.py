"""
Archivio Documenti Pro v3.1.6 — archivio_ddt_v3_pdf_prep.py
Pre-controllo PDF, classificazione locale leggera e suddivisione di PDF scansionati
o multi-documento in gruppi pronti per l'estrazione AI.
"""

import io
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional

from pypdf import PdfReader, PdfWriter

from archivio_ddt_v3_rules import apply_rules_to_text

MAX_PDF_MB = 25


@dataclass
class PreparedDocumentGroup:
    pdf_bytes: bytes
    page_numbers: List[int]
    needs_ai: bool = True
    tipo_locale: str = "DA_REVISIONARE"
    has_missing_next_page: bool = False
    note: str = ""


def inspect_pdf_precheck(
    pdf_path: Path,
    sha256: str = "",
    existing_doc_id: Optional[int] = None,
) -> Dict[str, Any]:
    size_bytes = pdf_path.stat().st_size if pdf_path.exists() else 0
    size_mb = round(size_bytes / (1024 * 1024), 2)
    reader = PdfReader(str(pdf_path))
    total_pages = len(reader.pages)
    text_pages = 0
    for page in reader.pages:
        try:
            txt = (page.extract_text() or "").strip()
        except Exception:
            txt = ""
        if len(txt) >= 30:
            text_pages += 1
    return {
        "filename": pdf_path.name,
        "size_mb": size_mb,
        "total_pages": total_pages,
        "text_pages": text_pages,
        "is_scanned_likely": (total_pages > 0 and text_pages == 0),
        "sha256": sha256,
        "existing_doc_id": existing_doc_id,
    }


def _slice_pages_bytes(reader: PdfReader, page_indices_zero_based: List[int]) -> bytes:
    writer = PdfWriter()
    for idx in page_indices_zero_based:
        writer.add_page(reader.pages[idx])
    buf = io.BytesIO()
    writer.write(buf)
    return buf.getvalue()


def prepare_pdf_documents(
    pdf_path: Path,
    split_scanned_per_page: bool = True,
) -> List[PreparedDocumentGroup]:
    reader = PdfReader(str(pdf_path))
    total_pages = len(reader.pages)
    if total_pages == 0:
        return []

    full_text_parts: List[str] = []
    for p in reader.pages:
        try:
            full_text_parts.append((p.extract_text() or "").strip())
        except Exception:
            full_text_parts.append("")
    full_text = "\n".join(full_text_parts).strip()

    rule_res = apply_rules_to_text(full_text, current_tipo="DDT")
    if rule_res["skip_to_review"]:
        return [
            PreparedDocumentGroup(
                pdf_bytes=pdf_path.read_bytes(),
                page_numbers=list(range(1, total_pages + 1)),
                needs_ai=False,
                tipo_locale="DA_REVISIONARE",
                note="Intercettato da regola SKIP_TO_REVIEW",
            )
        ]

    has_text = any(len(t) >= 30 for t in full_text_parts)
    if not has_text and split_scanned_per_page and total_pages > 1:
        groups: List[PreparedDocumentGroup] = []
        for idx in range(total_pages):
            groups.append(
                PreparedDocumentGroup(
                    pdf_bytes=_slice_pages_bytes(reader, [idx]),
                    page_numbers=[idx + 1],
                    needs_ai=True,
                    tipo_locale="DDT",
                    note=f"Pagina scansionata {idx + 1}/{total_pages}",
                )
            )
        return groups

    return [
        PreparedDocumentGroup(
            pdf_bytes=pdf_path.read_bytes(),
            page_numbers=list(range(1, total_pages + 1)),
            needs_ai=True,
            tipo_locale=rule_res["tipo_documento"] if rule_res["matched_rules"] else "DDT",
            note=f"Documento intero ({total_pages} pag.)",
        )
    ]