"""Archiviazione sicura su disco di PDF/XML, normalizzazione date, hash SHA-256 e merge PDF."""

import hashlib
import os
import re
import shutil
import uuid
from datetime import datetime
from pathlib import Path
from typing import Optional, Tuple

from pypdf import PdfReader, PdfWriter

from backend.config import ensure_data_dirs, get_paths
from backend.storage.database import add_log


def compute_bytes_sha256(data: bytes) -> str:
    """Calcola l'impronta SHA-256 esadecimale di un buffer binario."""
    return hashlib.sha256(data).hexdigest()


def compute_file_sha256(path: Path) -> str:
    """Calcola l'impronta SHA-256 di un file su disco in streaming (zero allocazione completa in RAM)."""
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        while True:
            chunk = fh.read(1024 * 1024)
            if not chunk:
                break
            digest.update(chunk)
    return digest.hexdigest()


def parse_doc_date(data_str: Optional[str]) -> Tuple[int, int, str]:
    """Normalizza una data testuale in (anno, mese, YYYY-MM-DD); fallback su anno/mese correnti."""
    raw = str(data_str or "").strip()
    now = datetime.now()
    if not raw or raw.upper() == "NON SPECIFICATO":
        return now.year, now.month, raw
    for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y", "%d.%m.%Y", "%d/%m/%y"):
        try:
            dt = datetime.strptime(raw[:10], fmt)
            return dt.year, dt.month, dt.strftime("%Y-%m-%d")
        except ValueError:
            continue
    m = re.search(r"(\d{1,2})[\/\-\.](\d{1,2})[\/\-\.](\d{2,4})", raw)
    if m:
        d, mo, y = int(m.group(1)), int(m.group(2)), int(m.group(3))
        if y < 100:
            y += 2000
        if 1 <= mo <= 12 and 1 <= d <= 31:
            return y, mo, f"{y:04d}-{mo:02d}-{d:02d}"
    return now.year, now.month, raw


_WIN_RESERVED_NAMES = {
    "CON", "PRN", "AUX", "NUL",
    "COM1", "COM2", "COM3", "COM4", "COM5", "COM6", "COM7", "COM8", "COM9",
    "LPT1", "LPT2", "LPT3", "LPT4", "LPT5", "LPT6", "LPT7", "LPT8", "LPT9",
}


def safe_slug(val: str, fallback: str = "DOC") -> str:
    """Produce un nome file/cartella sicuro composto solo da caratteri alfanumerici, _ e -."""
    cleaned = re.sub(r"[^A-Za-z0-9_\-]+", "_", str(val or "").strip()).strip("_")
    slug = (cleaned[:48] or fallback).upper()
    if slug in _WIN_RESERVED_NAMES:
        slug = f"_{slug}"
    return slug


def _normalize_extension(extension: str) -> str:
    ext = str(extension or ".pdf").strip().lower()
    if not ext.startswith("."):
        ext = "." + ext
    return ext if re.fullmatch(r"\.[a-z0-9]{1,8}", ext) else ".pdf"


def archive_document_file(
    src_path: Path,
    fornitore: str,
    numero_doc: str,
    anno: int,
    mese: int,
    tipo_documento: str = "DA_REVISIONARE",
    extension: Optional[str] = None,
) -> Path:
    """Copia un documento nell'archivio strutturato TIPO/ANNO/MESE/FORNITORE evitando sovrascritture."""
    paths = ensure_data_dirs()
    ext = _normalize_extension(extension or src_path.suffix or ".pdf")
    tipo_dir = safe_slug(tipo_documento, "DA_REVISIONARE")
    forn_dir = safe_slug(fornitore, "FORNITORE")
    num_slug = safe_slug(numero_doc, "SENZA_NUM")
    dest_dir = paths.archive_dir / tipo_dir / f"{anno:04d}" / f"{mese:02d}" / forn_dir
    dest_dir.mkdir(parents=True, exist_ok=True)
    dest_path = dest_dir / f"{tipo_dir}_{num_slug}{ext}"

    if not dest_path.exists():
        tmp_path = dest_dir / f".{dest_path.name}.{uuid.uuid4().hex[:6]}.tmp"
        shutil.copy2(str(src_path), str(tmp_path))
        os.replace(str(tmp_path), str(dest_path))
        return dest_path

    try:
        src_hash = compute_file_sha256(src_path)
        dst_hash = compute_file_sha256(dest_path)
        if src_hash == dst_hash:
            return dest_path
        alt_path = dest_dir / f"{tipo_dir}_{num_slug}_{src_hash[:8]}{ext}"
        if not alt_path.exists():
            tmp_alt = dest_dir / f".{alt_path.name}.{uuid.uuid4().hex[:6]}.tmp"
            shutil.copy2(str(src_path), str(tmp_alt))
            os.replace(str(tmp_alt), str(alt_path))
        return alt_path
    except Exception:
        alt_fallback = dest_dir / f"{tipo_dir}_{num_slug}_{uuid.uuid4().hex[:8]}{ext}"
        shutil.copy2(str(src_path), str(alt_fallback))
        return alt_fallback


def resolve_archived_path(file_path: Optional[str]) -> Optional[Path]:
    """Risolve un percorso archiviato garantendo contenimento in archive_dir e compatibilità multi-PC (Casa <-> Ufficio)."""
    if not file_path:
        return None
    archive_root = get_paths().archive_dir.resolve()
    raw = str(file_path).strip()
    p = Path(raw)
    candidates = [p] if p.is_absolute() else [archive_root / p, archive_root / p.name]

    # Riconversione percorsi provenienti da un altro PC Windows/utente dopo l'ultimo segmento archivio_documenti[/\]
    norm_raw = raw.replace("\\", "/")
    marker = "/archivio_documenti/"
    lower_norm = norm_raw.lower()
    idx = lower_norm.rfind(marker)
    if idx != -1:
        rel_part = norm_raw[idx + len(marker):].strip("/")
    elif lower_norm.startswith("archivio_documenti/"):
        rel_part = norm_raw[len("archivio_documenti/"):].strip("/")
    else:
        rel_part = ""
    if rel_part:
        candidates.append(archive_root / Path(*[seg for seg in rel_part.split("/") if seg]))

    for cand in candidates:
        try:
            resolved = cand.resolve()
        except Exception:
            continue
        if resolved.is_relative_to(archive_root) and resolved.exists() and resolved.is_file():
            return resolved
    return None


def move_archived_file(
    file_path: Optional[str],
    fornitore: str,
    numero_doc: str,
    anno: int,
    mese: int,
    tipo_documento: str = "DA_REVISIONARE",
) -> str:
    """Riallinea la posizione di un file già archiviato dopo una modifica di anagrafica/data/tipo."""
    if not file_path:
        return ""
    src = resolve_archived_path(file_path)
    if not src or not src.exists():
        return str(file_path)
    paths = ensure_data_dirs()
    ext = _normalize_extension(src.suffix or ".pdf")
    tipo_dir = safe_slug(tipo_documento, "DA_REVISIONARE")
    forn_dir = safe_slug(fornitore, "FORNITORE")
    num_slug = safe_slug(numero_doc, "SENZA_NUM")
    dest_dir = paths.archive_dir / tipo_dir / f"{anno:04d}" / f"{mese:02d}" / forn_dir
    dest_dir.mkdir(parents=True, exist_ok=True)
    dest_path = dest_dir / f"{tipo_dir}_{num_slug}{ext}"
    try:
        if src.resolve() == dest_path.resolve():
            return str(dest_path)
        if not dest_path.exists():
            tmp_path = dest_dir / f".{dest_path.name}.{uuid.uuid4().hex[:6]}.tmp"
            shutil.copy2(str(src), str(tmp_path))
            os.replace(str(tmp_path), str(dest_path))
            return str(dest_path)
        src_hash = compute_file_sha256(src)
        dst_hash = compute_file_sha256(dest_path)
        if src_hash == dst_hash:
            return str(dest_path)
        alt_path = dest_dir / f"{tipo_dir}_{num_slug}_{src_hash[:8]}{ext}"
        if not alt_path.exists():
            tmp_alt = dest_dir / f".{alt_path.name}.{uuid.uuid4().hex[:6]}.tmp"
            shutil.copy2(str(src), str(tmp_alt))
            os.replace(str(tmp_alt), str(alt_path))
        return str(alt_path)
    except Exception:
        return str(src)


def merge_pdf_files(prev_pdf_path: Optional[str], new_pdf_path: str, doc_id: int) -> str:
    """Unisce due PDF archiviati distinti in un nuovo PDF senza perdere pagine."""
    if not prev_pdf_path:
        return new_pdf_path
    prev_resolved = resolve_archived_path(prev_pdf_path)
    new_resolved = resolve_archived_path(new_pdf_path)
    if not prev_resolved or not new_resolved:
        return new_pdf_path or str(prev_pdf_path)
    if prev_resolved.resolve() == new_resolved.resolve():
        return str(prev_resolved)
    try:
        prev_sha = compute_file_sha256(prev_resolved)
        new_sha = compute_file_sha256(new_resolved)
        if prev_sha == new_sha:
            return str(prev_resolved)
        writer = PdfWriter()
        for src_p in (prev_resolved, new_resolved):
            reader = PdfReader(str(src_p))
            for page in reader.pages:
                writer.add_page(page)
        merged_name = f"{prev_resolved.stem}_merged_{new_sha[:6]}.pdf"
        merged_path = prev_resolved.parent / merged_name
        with open(merged_path, "wb") as out_f:
            writer.write(out_f)
        add_log(
            "INFO",
            "SMART_MERGE",
            f"Doc #{doc_id}: PDF uniti ({prev_resolved.name} + {new_resolved.name} -> {merged_path.name}).",
            documento_id=doc_id,
        )
        return str(merged_path)
    except Exception as exc:
        add_log(
            "WARN",
            "SMART_MERGE",
            f"Doc #{doc_id}: merge PDF fallito ({exc}), mantengo nuovo PDF.",
            documento_id=doc_id,
        )
        return str(new_resolved)
