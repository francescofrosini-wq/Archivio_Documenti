"""Spacchettamento sicuro in memoria di archivi .zip per FatturePA e PDF (MIG-19)."""

from __future__ import annotations

import io
import zipfile
from dataclasses import dataclass, field
from pathlib import PurePosixPath
from typing import List, Optional, Tuple

from backend.config import MAX_PDF_MB

ZIP_MAX_FILES = 200
ZIP_MAX_UNCOMPRESSED_BYTES = 100 * 1024 * 1024  # 100 MB
ZIP_MAX_RATIO = 50
ALLOWED_ZIP_INNER_EXTENSIONS = (".pdf", ".xml", ".p7m")
_IGNORED_SYSTEM_NAMES = {".ds_store", "thumbs.db", "desktop.ini"}


@dataclass
class UnpackZipResult:
    """Esito dello spacchettamento locale di un archivio .zip."""

    extracted: List[Tuple[str, bytes]] = field(default_factory=list)
    ignored_files: List[str] = field(default_factory=list)
    error: Optional[str] = None


def is_zip_filename(filename: str) -> bool:
    """Riconosce i file archivio .zip dal nome file."""
    return (filename or "").strip().lower().endswith(".zip")


def _is_system_junk(raw_name: str) -> bool:
    norm = raw_name.replace("\\", "/")
    parts = [p for p in norm.split("/") if p]
    if not parts:
        return True
    if any(p == "__MACOSX" or p.startswith("._") for p in parts):
        return True
    return parts[-1].lower() in _IGNORED_SYSTEM_NAMES


def _has_unsafe_path(raw_name: str) -> bool:
    norm = raw_name.replace("\\", "/")
    if norm.startswith("/") or (len(norm) >= 2 and norm[1] == ":"):
        return True
    parts = PurePosixPath(norm).parts
    return any(part in ("..", "") and idx > 0 for idx, part in enumerate(parts)) or ".." in parts


def _dedup_inner_name(base_name: str, seen: set[str]) -> str:
    if base_name.lower() not in seen:
        seen.add(base_name.lower())
        return base_name
    stem = base_name
    suffix = ""
    if base_name.lower().endswith(".xml.p7m"):
        stem = base_name[:-8]
        suffix = ".xml.p7m"
    elif "." in base_name:
        dot = base_name.rfind(".")
        stem = base_name[:dot]
        suffix = base_name[dot:]
    idx = 2
    while True:
        cand = f"{stem} ({idx}){suffix}"
        if cand.lower() not in seen:
            seen.add(cand.lower())
            return cand
        idx += 1


def unpack_zip_bytes(zip_bytes: bytes, zip_filename: str = "archivio.zip") -> UnpackZipResult:
    """Estrae in sicurezza PDF, XML e P7M da uno .zip con protezioni anti zip-bomb e anti path-traversal."""
    if not zip_bytes:
        return UnpackZipResult(error=f"{zip_filename}: archivio ZIP vuoto.")

    max_single_bytes = MAX_PDF_MB * 1024 * 1024
    try:
        zf_ctx = zipfile.ZipFile(io.BytesIO(zip_bytes), mode="r")
    except (zipfile.BadZipFile, OSError) as exc:
        return UnpackZipResult(error=f"{zip_filename}: archivio ZIP non valido o corrotto ({exc}).")

    extracted: List[Tuple[str, bytes]] = []
    ignored: List[str] = []
    seen_names: set[str] = set()
    total_uncompressed = 0
    non_junk_count = 0

    with zf_ctx as zf:
        for info in zf.infolist():
            if info.is_dir():
                continue
            raw_name = info.filename or ""
            if _is_system_junk(raw_name):
                continue
            if _has_unsafe_path(raw_name):
                return UnpackZipResult(
                    error=f"{zip_filename}: percorso non sicuro rilevato dentro l'archivio ({raw_name})."
                )

            non_junk_count += 1
            if non_junk_count > ZIP_MAX_FILES:
                return UnpackZipResult(
                    error=f"{zip_filename}: troppi file nell'archivio (limite massimo {ZIP_MAX_FILES} file)."
                )

            clean_name = PurePosixPath(raw_name.replace("\\", "/")).name
            if not clean_name:
                continue

            lower_name = clean_name.lower()
            if not lower_name.endswith(ALLOWED_ZIP_INNER_EXTENSIONS):
                ignored.append(clean_name)
                continue

            if info.file_size > max_single_bytes:
                return UnpackZipResult(
                    error=f"{zip_filename}: il file '{clean_name}' supera il limite di {MAX_PDF_MB} MB."
                )
            if info.compress_size > 0 and info.file_size > 5 * 1024 * 1024:
                if (info.file_size / info.compress_size) > ZIP_MAX_RATIO:
                    return UnpackZipResult(
                        error=f"{zip_filename}: rapporto di compressione anomalo su '{clean_name}' (bloccato)."
                    )

            total_uncompressed += max(0, int(info.file_size))
            if total_uncompressed > ZIP_MAX_UNCOMPRESSED_BYTES:
                return UnpackZipResult(
                    error=f"{zip_filename}: dimensione totale decompressa oltre il limite di 100 MB."
                )

            try:
                with zf.open(info, mode="r") as member:
                    data = member.read(max_single_bytes + 1)
            except (RuntimeError, zipfile.BadZipFile, OSError) as exc:
                return UnpackZipResult(
                    error=f"{zip_filename}: impossibile leggere '{clean_name}' ({exc})."
                )

            if len(data) > max_single_bytes:
                return UnpackZipResult(
                    error=f"{zip_filename}: il file '{clean_name}' supera il limite di {MAX_PDF_MB} MB."
                )

            if len(data) != info.file_size:
                total_uncompressed = total_uncompressed - max(0, int(info.file_size)) + len(data)
                if total_uncompressed > ZIP_MAX_UNCOMPRESSED_BYTES:
                    return UnpackZipResult(
                        error=f"{zip_filename}: dimensione totale decompressa oltre il limite di 100 MB."
                    )

            unique_name = _dedup_inner_name(clean_name, seen_names)
            extracted.append((unique_name, data))

    return UnpackZipResult(extracted=extracted, ignored_files=ignored, error=None)
