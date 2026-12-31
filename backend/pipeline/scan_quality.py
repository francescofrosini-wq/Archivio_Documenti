"""Precontrollo qualità scansioni locale e gratuito (Pillow): fogli bianchi, qualità, orientamento e blocchi grandi."""

import array
import io
import math
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple

from PIL import Image, ImageStat
from pypdf import PdfReader, PdfWriter

from backend.config import DEFAULT_LARGE_BATCH_MB, DEFAULT_LARGE_BATCH_PAGES, MIN_SCAN_RESOLUTION_PX

BLANK_LUMA_MIN = 246.0
BLANK_STD_MAX = 8.0
DARK_LUMA_MAX = 35.0
FADED_STD_MAX = 12.0
TEXT_PAGE_MIN_CHARS = 30
_MAX_SAFE_IMAGE_PIXELS = 40_000_000  # 40 MP anti-decompression-bomb per immagini estratte da PDF
Image.MAX_IMAGE_PIXELS = _MAX_SAFE_IMAGE_PIXELS


@dataclass
class PageQualityInfo:
    """Esito controllo qualità locale su una singola pagina del PDF."""

    page_number: int
    has_text: bool
    text_len: int
    is_blank: bool
    quality: str  # BUONA | BIANCA | SCARSA
    issue_code: str = ""  # "", BIANCA, SCURA, SBIADITA, BASSA_RISOLUZIONE
    warning: str = ""
    width_px: int = 0
    height_px: int = 0
    rotation_deg: int = 0
    is_landscape: bool = False
    orientation_warning: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return {
            "page_number": self.page_number,
            "has_text": self.has_text,
            "text_len": self.text_len,
            "is_blank": self.is_blank,
            "quality": self.quality,
            "issue_code": self.issue_code,
            "warning": self.warning,
            "width_px": self.width_px,
            "height_px": self.height_px,
            "rotation_deg": self.rotation_deg,
            "is_landscape": self.is_landscape,
            "orientation_warning": self.orientation_warning,
        }


@dataclass
class ChunkPart:
    """Sotto-blocco PDF ordinato prodotto dalla divisione automatica locale dei plichi grandi."""

    chunk_index: int
    total_chunks: int
    filename: str
    original_page_numbers: List[int]
    pdf_bytes: bytes
    note: str


@dataclass
class PdfQualityReport:
    """Riepilogo qualitativo completo di un PDF prima dell'invio a Gemini Flash."""

    pdf_kind: str  # PDF_NATIVO | SCANSIONE | MISTO
    recommended_mode: str  # SINGOLO | PLICO
    total_pages: int
    text_pages: int
    blank_pages: List[int] = field(default_factory=list)
    poor_pages: List[Dict[str, Any]] = field(default_factory=list)
    orientation_warnings: List[Dict[str, Any]] = field(default_factory=list)
    useful_pages: int = 0
    is_large_batch: bool = False
    suggested_chunks: List[Dict[str, Any]] = field(default_factory=list)
    estimated_seconds: int = 0
    pages: List[PageQualityInfo] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "pdf_kind": self.pdf_kind,
            "recommended_mode": self.recommended_mode,
            "total_pages": self.total_pages,
            "text_pages": self.text_pages,
            "useful_pages": self.useful_pages,
            "blank_pages": self.blank_pages,
            "blank_count": len(self.blank_pages),
            "poor_pages": self.poor_pages,
            "poor_count": len(self.poor_pages),
            "orientation_warnings": self.orientation_warnings,
            "is_large_batch": self.is_large_batch,
            "suggested_chunks": self.suggested_chunks,
            "estimated_seconds": self.estimated_seconds,
        }


def classify_pdf_kind(total_pages: int, text_pages: int) -> str:
    """Classifica un PDF come PDF_NATIVO, SCANSIONE oppure MISTO."""
    if total_pages <= 0:
        return "SCANSIONE"
    if text_pages <= 0:
        return "SCANSIONE"
    if text_pages >= total_pages:
        return "PDF_NATIVO"
    return "MISTO"


def _image_to_grayscale_l(im: Image.Image) -> Image.Image:
    """Converte in scala di grigi 0..255 evitando falsi SCURA su alpha trasparente e artefatti su 16-bit/float."""
    if im.mode in ("RGBA", "LA", "PA", "RGBa") or (im.mode == "P" and "transparency" in im.info):
        rgba = im.convert("RGBA")
        white_bg = Image.new("RGBA", rgba.size, (255, 255, 255, 255))
        return Image.alpha_composite(white_bg, rgba).convert("L")
    if im.mode in ("I;16", "I;16L", "I;16B", "I;16N"):
        im16 = im if im.mode == "I;16" else im.convert("I")
        return im16.point(lambda v: v * (1.0 / 256.0)).convert("L")
    if im.mode == "F":
        arr = array.array("f")
        arr.frombytes(im.tobytes("raw", "F"))
        if not arr:
            return Image.new("L", im.size, 0)
        has_non_finite = False
        f_lo = math.inf
        f_hi = -math.inf
        for v in arr:
            if math.isfinite(v):
                if v < f_lo:
                    f_lo = v
                if v > f_hi:
                    f_hi = v
            else:
                has_non_finite = True
        if not math.isfinite(f_lo):
            return Image.new("L", im.size, 0)
        scale = 255.0 if (f_lo >= 0.0 and f_hi <= 1.0) else 1.0
        if not has_non_finite and f_hi <= f_lo:
            return Image.new("L", im.size, max(0, min(255, int(round(f_lo * scale)))))
        if not has_non_finite:
            if scale == 255.0:
                return im.point(lambda v: v * 255.0).convert("L")
            return im.convert("L")
        out_buf = bytearray(len(arr))
        for idx, v in enumerate(arr):
            if math.isfinite(v):
                scaled = int(round(v * scale))
                out_buf[idx] = 0 if scaled < 0 else (255 if scaled > 255 else scaled)
        return Image.frombytes("L", im.size, bytes(out_buf))
    if im.mode == "I":
        lo, hi = im.getextrema()
        lo_f = float(lo)
        hi_f = float(hi)
        if lo_f >= 0.0 and 255.0 < hi_f <= 65535.0:
            if hi_f <= lo_f:
                return Image.new("L", im.size, max(0, min(255, int(round(lo_f * (1.0 / 256.0))))))
            return im.point(lambda v: v * (1.0 / 256.0)).convert("L")
        if hi_f <= lo_f:
            val = max(0, min(255, int(round(lo_f))))
            return Image.new("L", im.size, val)
        return im.convert("L")
    return im.convert("L")


def _extract_primary_image_metrics(page: Any) -> Optional[Tuple[int, int, float, float]]:
    """Estrae l'immagine principale embedded nella pagina PDF e ne misura dimensioni, luminanza e contrasto."""
    best_area = -1
    best_metrics: Optional[Tuple[int, int, float, float]] = None
    try:
        images = list(getattr(page, "images", []) or [])
    except Exception:
        return None

    for img_file in images:
        raw = getattr(img_file, "data", None)
        if not raw:
            continue
        try:
            with Image.open(io.BytesIO(raw)) as im:
                w, h = im.size
                area = w * h
                if area <= 0 or area > _MAX_SAFE_IMAGE_PIXELS or area <= best_area:
                    continue
                gray = _image_to_grayscale_l(im)
                stat = ImageStat.Stat(gray)
                mean_luma = float(stat.mean[0]) if stat.mean else 255.0
                std_luma = float(stat.stddev[0]) if stat.stddev else 0.0
                best_area = area
                best_metrics = (int(w), int(h), round(mean_luma, 2), round(std_luma, 2))
        except (Image.DecompressionBombError, Exception):
            continue
    return best_metrics


def _page_has_drawing_ops(page: Any) -> bool:
    """Verifica se la pagina contiene almeno un contenuto vettoriale/grafico non vuoto."""
    try:
        contents = page.get_contents()
        if contents is None:
            return False
        data = contents.get_data() or b""
        return len(data.strip()) > 20
    except Exception:
        return False


def inspect_page_quality(page: Any, page_number: int, extracted_text: Optional[str] = None) -> PageQualityInfo:
    """Analizza una singola pagina PDF in locale (testo, foglio bianco, qualità immagine e orientamento)."""
    if extracted_text is None:
        try:
            extracted_text = (page.extract_text() or "").strip()
        except Exception:
            extracted_text = ""

    text_len = len(extracted_text)
    has_text = text_len >= TEXT_PAGE_MIN_CHARS

    rotation_deg = 0
    try:
        rotation_deg = int(page.get("/Rotate") or 0) % 360
    except Exception:
        rotation_deg = 0

    is_landscape = False
    try:
        mb = page.mediabox
        w_pt = abs(float(mb.width))
        h_pt = abs(float(mb.height))
        if rotation_deg in (90, 270):
            w_pt, h_pt = h_pt, w_pt
        is_landscape = w_pt > h_pt * 1.05
    except Exception:
        is_landscape = False

    orient_parts: List[str] = []
    if rotation_deg != 0:
        orient_parts.append(f"rotazione {rotation_deg}°")
    if is_landscape:
        orient_parts.append("orientamento orizzontale")
    orientation_warning = f"Pag. {page_number}: {', '.join(orient_parts)}" if orient_parts else ""

    if has_text:
        img_w = img_h = 0
        try:
            for img_file in list(getattr(page, "images", []) or []):
                raw = getattr(img_file, "data", None)
                if not raw:
                    continue
                with Image.open(io.BytesIO(raw)) as im:
                    w, h = im.size
                    if w * h > img_w * img_h:
                        img_w, img_h = int(w), int(h)
        except Exception:
            pass
        return PageQualityInfo(
            page_number=page_number,
            has_text=True,
            text_len=text_len,
            is_blank=False,
            quality="BUONA",
            width_px=img_w,
            height_px=img_h,
            rotation_deg=rotation_deg,
            is_landscape=is_landscape,
            orientation_warning=orientation_warning,
        )

    metrics = _extract_primary_image_metrics(page)
    if metrics is None:
        has_ops = _page_has_drawing_ops(page)
        if not has_ops and text_len == 0:
            return PageQualityInfo(
                page_number=page_number,
                has_text=False,
                text_len=0,
                is_blank=True,
                quality="BIANCA",
                issue_code="BIANCA_VUOTA",
                warning="Foglio vuoto senza contenuto",
                rotation_deg=rotation_deg,
                is_landscape=is_landscape,
                orientation_warning=orientation_warning,
            )
        return PageQualityInfo(
            page_number=page_number,
            has_text=False,
            text_len=text_len,
            is_blank=False,
            quality="BUONA",
            rotation_deg=rotation_deg,
            is_landscape=is_landscape,
            orientation_warning=orientation_warning,
        )

    w_px, h_px, mean_luma, std_luma = metrics
    if mean_luma >= BLANK_LUMA_MIN and std_luma <= BLANK_STD_MAX:
        return PageQualityInfo(
            page_number=page_number,
            has_text=False,
            text_len=text_len,
            is_blank=True,
            quality="BIANCA",
            issue_code="BIANCA",
            warning="Foglio bianco (retro vuoto)",
            width_px=w_px,
            height_px=h_px,
            rotation_deg=rotation_deg,
            is_landscape=is_landscape,
            orientation_warning=orientation_warning,
        )

    if mean_luma <= DARK_LUMA_MAX:
        return PageQualityInfo(
            page_number=page_number,
            has_text=False,
            text_len=text_len,
            is_blank=False,
            quality="SCARSA",
            issue_code="SCURA",
            warning="Scansione troppo scura/nera: ripeti la scansione o inserisci a mano",
            width_px=w_px,
            height_px=h_px,
            rotation_deg=rotation_deg,
            is_landscape=is_landscape,
            orientation_warning=orientation_warning,
        )

    if std_luma <= FADED_STD_MAX:
        return PageQualityInfo(
            page_number=page_number,
            has_text=False,
            text_len=text_len,
            is_blank=False,
            quality="SCARSA",
            issue_code="SBIADITA",
            warning="Scansione sbiadita (contrasto bassissimo): ripeti la scansione o inserisci a mano",
            width_px=w_px,
            height_px=h_px,
            rotation_deg=rotation_deg,
            is_landscape=is_landscape,
            orientation_warning=orientation_warning,
        )

    if min(w_px, h_px) < MIN_SCAN_RESOLUTION_PX:
        return PageQualityInfo(
            page_number=page_number,
            has_text=False,
            text_len=text_len,
            is_blank=False,
            quality="SCARSA",
            issue_code="BASSA_RISOLUZIONE",
            warning=(
                f"Risoluzione bassa ({w_px}x{h_px} px < {MIN_SCAN_RESOLUTION_PX} px): "
                "ripeti la scansione o inserisci a mano"
            ),
            width_px=w_px,
            height_px=h_px,
            rotation_deg=rotation_deg,
            is_landscape=is_landscape,
            orientation_warning=orientation_warning,
        )

    return PageQualityInfo(
        page_number=page_number,
        has_text=False,
        text_len=text_len,
        is_blank=False,
        quality="BUONA",
        width_px=w_px,
        height_px=h_px,
        rotation_deg=rotation_deg,
        is_landscape=is_landscape,
        orientation_warning=orientation_warning,
    )


def analyze_pdf_quality(
    reader: PdfReader,
    size_mb: float,
    page_texts: Optional[List[str]] = None,
    max_pages_threshold: int = DEFAULT_LARGE_BATCH_PAGES,
    max_mb_threshold: float = DEFAULT_LARGE_BATCH_MB,
    discard_blank: bool = True,
) -> PdfQualityReport:
    """Analizza tutte le pagine di un PDF calcolando tipo, fogli bianchi, qualità e piano di chunking locale."""
    total_pages = len(reader.pages)
    pages_info: List[PageQualityInfo] = []
    text_pages = 0
    blank_pages: List[int] = []
    poor_pages: List[Dict[str, Any]] = []
    orientation_warnings: List[Dict[str, Any]] = []

    for idx, page in enumerate(reader.pages):
        p_txt = page_texts[idx] if (page_texts is not None and idx < len(page_texts)) else None
        info = inspect_page_quality(page, page_number=idx + 1, extracted_text=p_txt)
        pages_info.append(info)

    # Se l'intero PDF non ha né testo né immagini raster estraibili (es. PDF vettoriali/XObject), non marcare tutto come bianco
    has_any_real_content = any(
        p.has_text or p.width_px > 0 or (not p.is_blank) for p in pages_info
    )
    if not has_any_real_content:
        for p in pages_info:
            if p.issue_code == "BIANCA_VUOTA":
                p.is_blank = False
                p.quality = "BUONA"
                p.issue_code = ""
                p.warning = ""

    for info in pages_info:
        if info.has_text:
            text_pages += 1
        if info.is_blank:
            blank_pages.append(info.page_number)
        if info.quality == "SCARSA":
            poor_pages.append(info.to_dict())
        if info.orientation_warning and not info.is_blank:
            orientation_warnings.append(
                {
                    "page_number": info.page_number,
                    "rotation_deg": info.rotation_deg,
                    "is_landscape": info.is_landscape,
                    "warning": info.orientation_warning,
                }
            )

    pdf_kind = classify_pdf_kind(total_pages, text_pages)
    # Rileva plichi scansionati con strato OCR integrato (es. Epson Scan "PDF con testo leggibile"):
    # molte pagine con immagini raster a piena pagina oppure PDF pesante >= 10 pagine.
    large_image_pages = sum(1 for p in pages_info if min(p.width_px, p.height_px) >= 600)
    is_ocr_scanned_batch = (
        total_pages >= 6 and large_image_pages >= max(1, total_pages // 2)
    ) or (total_pages >= 10 and float(size_mb) >= 1.5)
    recommended_mode = (
        "PLICO"
        if (is_ocr_scanned_batch or (pdf_kind != "PDF_NATIVO" and total_pages > 1))
        else "SINGOLO"
    )

    useful_indices = [
        p.page_number for p in pages_info if not (discard_blank and p.is_blank)
    ]
    useful_pages = len(useful_indices)

    safe_max_pages = max(1, int(max_pages_threshold or DEFAULT_LARGE_BATCH_PAGES))
    is_large = useful_pages > safe_max_pages or float(size_mb) > float(max_mb_threshold or DEFAULT_LARGE_BATCH_MB)

    suggested_chunks: List[Dict[str, Any]] = []
    if useful_pages > safe_max_pages:
        num_chunks = math.ceil(useful_pages / safe_max_pages)
        for c_idx in range(num_chunks):
            sub = useful_indices[c_idx * safe_max_pages : (c_idx + 1) * safe_max_pages]
            suggested_chunks.append(
                {
                    "part": c_idx + 1,
                    "total_parts": num_chunks,
                    "page_from": sub[0],
                    "page_to": sub[-1],
                    "pages_count": len(sub),
                    "label": f"parte {c_idx + 1}/{num_chunks}: pag. {sub[0]}-{sub[-1]}",
                }
            )

    sec_per_unit = 4 if pdf_kind == "PDF_NATIVO" else 3
    estimated_seconds = max(3, (1 if recommended_mode == "SINGOLO" else useful_pages) * sec_per_unit)

    return PdfQualityReport(
        pdf_kind=pdf_kind,
        recommended_mode=recommended_mode,
        total_pages=total_pages,
        text_pages=text_pages,
        blank_pages=blank_pages,
        poor_pages=poor_pages,
        orientation_warnings=orientation_warnings,
        useful_pages=useful_pages,
        is_large_batch=is_large,
        suggested_chunks=suggested_chunks,
        estimated_seconds=estimated_seconds,
        pages=pages_info,
    )


def split_pdf_into_chunks(
    pdf_bytes: bytes,
    base_filename: str,
    max_pages_per_chunk: int = DEFAULT_LARGE_BATCH_PAGES,
    discard_blank: bool = True,
    skip_page_numbers: Optional[Set[int]] = None,
    intake_mode: str = "PLICO",
) -> Tuple[List[ChunkPart], PdfQualityReport]:
    """Filtra fogli bianchi / pagine scartate e divide automaticamente i plichi grandi in sotto-blocchi ordinati."""
    reader = PdfReader(io.BytesIO(pdf_bytes))
    size_mb = round(len(pdf_bytes) / (1024 * 1024), 2)
    report = analyze_pdf_quality(
        reader,
        size_mb=size_mb,
        max_pages_threshold=max_pages_per_chunk,
        discard_blank=discard_blank,
    )
    skip_set = set(skip_page_numbers or set())
    if discard_blank:
        skip_set.update(report.blank_pages)

    kept_pages = [p.page_number for p in report.pages if p.page_number not in skip_set]
    if not kept_pages:
        return [], report

    stem = Path(base_filename or "documento.pdf").stem
    suffix = Path(base_filename or "documento.pdf").suffix or ".pdf"

    # In modalità SINGOLO il file resta 1 documento indivisibile (ma comunque ripulito da fogli bianchi/scartati)
    mode_norm = (intake_mode or "PLICO").strip().upper()
    if mode_norm == "SINGOLO" or len(kept_pages) <= max(1, int(max_pages_per_chunk)):
        if len(kept_pages) == report.total_pages:
            out_bytes = pdf_bytes
        else:
            writer = PdfWriter()
            for pno in kept_pages:
                writer.add_page(reader.pages[pno - 1])
            buf = io.BytesIO()
            writer.write(buf)
            out_bytes = buf.getvalue()
        note = f"Pagine utili: {len(kept_pages)}/{report.total_pages}"
        if report.blank_pages and discard_blank:
            note += f" (scartati {len(report.blank_pages)} fogli bianchi)"
        return [
            ChunkPart(
                chunk_index=1,
                total_chunks=1,
                filename=base_filename,
                original_page_numbers=kept_pages,
                pdf_bytes=out_bytes,
                note=note,
            )
        ], report

    chunk_size = max(1, int(max_pages_per_chunk))
    total_chunks = math.ceil(len(kept_pages) / chunk_size)
    parts: List[ChunkPart] = []
    for c_idx in range(total_chunks):
        sub_pages = kept_pages[c_idx * chunk_size : (c_idx + 1) * chunk_size]
        writer = PdfWriter()
        for pno in sub_pages:
            writer.add_page(reader.pages[pno - 1])
        buf = io.BytesIO()
        writer.write(buf)
        part_label = f"parte {c_idx + 1}/{total_chunks}: pag. {sub_pages[0]}-{sub_pages[-1]}"
        part_filename = f"{stem} - Parte {c_idx + 1} di {total_chunks} (pag. {sub_pages[0]}-{sub_pages[-1]}){suffix}"
        parts.append(
            ChunkPart(
                chunk_index=c_idx + 1,
                total_chunks=total_chunks,
                filename=part_filename,
                original_page_numbers=sub_pages,
                pdf_bytes=buf.getvalue(),
                note=f"Blocco grande diviso in locale ({part_label})",
            )
        )
    return parts, report
