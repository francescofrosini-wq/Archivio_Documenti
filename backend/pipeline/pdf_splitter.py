"""Suddivisione intelligente di PDF scansionati/multipagina con filtro fogli bianchi, qualità e deduplicazione SHA-256."""

import io
from dataclasses import dataclass
from typing import Dict, List, Optional, Set

from pypdf import PdfReader, PdfWriter

from backend.domain.rules_engine import apply_rules_to_text
from backend.pipeline.local_screening import extract_local_date
from backend.pipeline.scan_quality import analyze_pdf_quality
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
    quality_warning: str = ""
    pdf_kind: str = "PDF_NATIVO"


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
    intake_mode: str = "AUTO",
    discard_blank_pages: bool = True,
    skip_page_numbers: Optional[Set[int]] = None,
) -> List[PreparedDocumentGroup]:
    """Prepara i gruppi PDF applicando controlli qualità, scarto fogli bianchi, regole locali e deduplicazione."""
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

    size_mb = round(len(pdf_bytes) / (1024 * 1024), 2)
    q_report = analyze_pdf_quality(
        reader,
        size_mb=size_mb,
        page_texts=page_texts,
        discard_blank=discard_blank_pages,
    )
    skip_set = set(skip_page_numbers or set())
    if discard_blank_pages:
        skip_set.update(q_report.blank_pages)

    kept_indices = [i for i in range(total_pages) if (i + 1) not in skip_set]
    if not kept_indices:
        return []

    kept_texts = [page_texts[i] for i in kept_indices]
    full_text = "\n".join(kept_texts).strip()
    is_scanned = q_report.pdf_kind == "SCANSIONE"
    doc_date_full, _ = extract_local_date(full_text, reader, filename, ignore_metadata=is_scanned)

    rule_res = apply_rules_to_text(full_text, current_tipo="DA_REVISIONARE", rules=rules)
    if rule_res["skip_to_review"]:
        kept_bytes = pdf_bytes if len(kept_indices) == total_pages else _slice_pages_bytes(reader, kept_indices)
        grp_sha = compute_bytes_sha256(kept_bytes)
        return [
            PreparedDocumentGroup(
                pdf_bytes=kept_bytes,
                page_numbers=[i + 1 for i in kept_indices],
                sha256=grp_sha,
                needs_ai=False,
                tipo_locale="DA_REVISIONARE",
                doc_date_local=doc_date_full,
                extracted_text=full_text,
                note="Intercettato da regola SKIP_TO_REVIEW",
                pdf_kind=q_report.pdf_kind,
            )
        ]

    mode_norm = (intake_mode or "AUTO").strip().upper()
    text_page_count = sum(1 for t in kept_texts if len(t) >= 30)
    mostly_scanned = text_page_count == 0 or (len(kept_texts) > 1 and text_page_count < (len(kept_texts) / 2))
    is_mixed_bundle = q_report.pdf_kind == "MISTO" and len(kept_indices) > 1
    should_split_pages = (
        len(kept_indices) > 1
        and (
            mode_norm == "PLICO"
            or (mode_norm == "AUTO" and (mostly_scanned or is_mixed_bundle) and split_scanned_per_page)
        )
    )

    if should_split_pages:
        groups: List[PreparedDocumentGroup] = []
        useful_total = len(kept_indices)
        for pos, page_idx in enumerate(kept_indices, start=1):
            p_info = q_report.pages[page_idx]
            grp_bytes = _slice_pages_bytes(reader, [page_idx])
            grp_sha = compute_bytes_sha256(grp_bytes)
            is_dup = False
            dup_id: Optional[int] = None
            note = f"Pagina utile {pos}/{useful_total} (pag. {page_idx + 1} del plico)"
            q_warn = p_info.warning if p_info.quality == "SCARSA" else ""
            if p_info.orientation_warning:
                q_warn = f"{q_warn} | {p_info.orientation_warning}".strip(" |")

            if grp_sha in seen:
                is_dup = True
                note = f"Pagina {page_idx + 1}/{total_pages}: duplicata nello stesso plico/lotto"
            elif check_db_duplicates:
                existing = find_document_by_sha256(grp_sha)
                if existing:
                    is_dup = True
                    dup_id = int(existing["id"])
                    note = f"Pagina {page_idx + 1}/{total_pages}: già archiviata (#{dup_id})"
            seen.add(grp_sha)

            groups.append(
                PreparedDocumentGroup(
                    pdf_bytes=grp_bytes,
                    page_numbers=[page_idx + 1],
                    sha256=grp_sha,
                    needs_ai=not is_dup,
                    tipo_locale="DA_REVISIONARE",
                    is_duplicate=is_dup,
                    duplicate_doc_id=dup_id,
                    doc_date_local=doc_date_full,
                    extracted_text=page_texts[page_idx],
                    note=note,
                    quality_warning=q_warn,
                    pdf_kind=q_report.pdf_kind,
                )
            )
        return groups

    # Documento singolo (anche multipagina), comunque ripulito da fogli bianchi e soggetto ai controlli qualitativi
    kept_bytes = pdf_bytes if len(kept_indices) == total_pages else _slice_pages_bytes(reader, kept_indices)
    grp_sha = compute_bytes_sha256(kept_bytes)
    is_dup = False
    dup_id = None
    note = f"Documento singolo ({len(kept_indices)} pag. utili su {total_pages})"
    if q_report.blank_pages and discard_blank_pages:
        note += f" — scartati {len(q_report.blank_pages)} fogli bianchi"

    poor_warns = [
        f"Pag. {q_report.pages[i].page_number}: {q_report.pages[i].warning}"
        for i in kept_indices
        if q_report.pages[i].quality == "SCARSA"
    ]
    q_warn_all = " | ".join(poor_warns)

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
            pdf_bytes=kept_bytes,
            page_numbers=[i + 1 for i in kept_indices],
            sha256=grp_sha,
            needs_ai=not is_dup,
            tipo_locale=tipo_locale,
            is_duplicate=is_dup,
            duplicate_doc_id=dup_id,
            doc_date_local=doc_date_full,
            extracted_text=full_text,
            note=note,
            quality_warning=q_warn_all,
            pdf_kind=q_report.pdf_kind,
        )
    ]
