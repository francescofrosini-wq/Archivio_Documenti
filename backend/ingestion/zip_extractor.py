"""Estrazione locale sicura di archivi .zip per /ingresso (MIG-19: anti-zip-bomb, anti-path-traversal)."""

import io
import stat
import zipfile
from dataclasses import dataclass, field
from pathlib import PurePosixPath
from typing import List, Tuple

from backend.config import MAX_BATCH_FILES, MAX_BATCH_TOTAL_MB, MAX_PDF_MB

_ALLOWED_EXTENSIONS = (".pdf", ".xml", ".p7m")
_IGNORED_NAMES = {"thumbs.db", "desktop.ini", ".ds_store"}
_MAX_COMPRESSION_RATIO = 100.0
_READ_CHUNK_BYTES = 65536


class ZipExtractionError(ValueError):
    """Errore deterministico di sicurezza o formato nell'archivio .zip."""


@dataclass
class ExtractedZipEntry:
    """Singolo file valido estratto da un archivio .zip."""

    filename: str
    content: bytes
    source_zip: str


@dataclass
class ZipExtractionResult:
    """Esito completo dell'estrazione di un archivio .zip."""

    entries: List[ExtractedZipEntry] = field(default_factory=list)
    notices: List[str] = field(default_factory=list)
    ignored_count: int = 0
    nested_zip_rejected: int = 0


def is_zip_filename(filename: str) -> bool:
    """Restituisce True se il file ha estensione .zip."""
    return (filename or "").strip().lower().endswith(".zip")


def _is_symlink(info: zipfile.ZipInfo) -> bool:
    mode = info.external_attr >> 16
    return stat.S_ISLNK(mode)


def _safe_basename(raw_name: str) -> str:
    """Estrae solo il nome file finale, neutralizzando separatori Windows/POSIX e path traversal."""
    normalized = (raw_name or "").replace("\\", "/").strip()
    if not normalized or normalized.endswith("/"):
        return ""
    parts = [p for p in PurePosixPath(normalized).parts if p not in ("", ".", "/")]
    if not parts or any(p == ".." for p in parts):
        return ""
    if any(p.lower() == "__macosx" for p in parts):
        return ""
    base = parts[-1].strip()
    if not base or base.startswith("._") or base.lower() in _IGNORED_NAMES:
        return ""
    return base


def _dedup_filename(name: str, used_lower: set[str]) -> str:
    """Evita collisioni di nome se lo zip contiene omonimi in sottocartelle diverse."""
    if name.lower() not in used_lower:
        used_lower.add(name.lower())
        return name
    low = name.lower()
    if low.endswith(".xml.p7m"):
        stem, ext = name[:-8], name[-8:]
    else:
        dot = name.rfind(".")
        stem, ext = (name[:dot], name[dot:]) if dot > 0 else (name, "")
    idx = 2
    while True:
        candidate = f"{stem}_{idx}{ext}"
        if candidate.lower() not in used_lower:
            used_lower.add(candidate.lower())
            return candidate
        idx += 1


def _read_entry_limited(zf: zipfile.ZipFile, info: zipfile.ZipInfo, max_bytes: int) -> Tuple[bytes, bool]:
    """Legge un membro dello zip in streaming rispettando max_bytes reali (anti-zip-bomb)."""
    buf = bytearray()
    with zf.open(info, "r") as stream:
        while True:
            chunk = stream.read(_READ_CHUNK_BYTES)
            if not chunk:
                break
            if len(buf) + len(chunk) > max_bytes:
                return b"", True
            buf.extend(chunk)
    return bytes(buf), False


def extract_supported_files_from_zip(
    zip_bytes: bytes,
    zip_filename: str,
    *,
    max_files: int = MAX_BATCH_FILES,
    max_file_bytes: int = MAX_PDF_MB * 1024 * 1024,
    max_total_bytes: int = MAX_BATCH_TOTAL_MB * 1024 * 1024,
) -> ZipExtractionResult:
    """Estrae in memoria solo file .pdf, .xml e .p7m da uno .zip con controlli di sicurezza rigorosi."""
    if not zip_bytes:
        raise ZipExtractionError(f"{zip_filename}: archivio ZIP vuoto (0 byte).")
    if len(zip_bytes) > max_total_bytes:
        raise ZipExtractionError(
            f"{zip_filename}: archivio ZIP troppo grande (limite {MAX_BATCH_TOTAL_MB} MB)."
        )

    try:
        zf = zipfile.ZipFile(io.BytesIO(zip_bytes), "r")
    except (zipfile.BadZipFile, OSError, ValueError) as exc:
        raise ZipExtractionError(f"{zip_filename}: archivio ZIP corrotto o non valido ({exc}).") from exc

    res = ZipExtractionResult()
    used_names: set[str] = set()
    total_extracted_bytes = 0

    with zf:
        infos = zf.infolist()
        if len(infos) > max_files * 3:
            raise ZipExtractionError(
                f"{zip_filename}: troppi elementi nell'archivio ZIP (possibile anomalia)."
            )

        for info in infos:
            if info.is_dir():
                continue
            if _is_symlink(info):
                res.ignored_count += 1
                res.notices.append(f"{zip_filename}: ignorato collegamento simbolico '{info.filename}'.")
                continue

            raw_norm = (info.filename or "").replace("\\", "/")
            if ".." in PurePosixPath(raw_norm).parts:
                raise ZipExtractionError(
                    f"{zip_filename}: percorso non sicuro nell'archivio ZIP ('{info.filename}')."
                )

            base_name = _safe_basename(info.filename)
            if not base_name:
                continue

            low = base_name.lower()
            if low.endswith(".zip"):
                res.nested_zip_rejected += 1
                res.notices.append(
                    f"{zip_filename}: archivio ZIP annidato ignorato per sicurezza ('{base_name}')."
                )
                continue

            if not low.endswith(_ALLOWED_EXTENSIONS):
                res.ignored_count += 1
                res.notices.append(f"{zip_filename}: file non supportato ignorato ('{base_name}').")
                continue

            if len(res.entries) >= max_files:
                raise ZipExtractionError(
                    f"{zip_filename}: supera il limite di {max_files} file estraibili per lotto."
                )

            # Verifica preventiva dimensione e rapporto compressione (anti-zip-bomb)
            if info.file_size > max_file_bytes:
                raise ZipExtractionError(
                    f"{zip_filename}: '{base_name}' supera il limite per singolo file ({MAX_PDF_MB} MB)."
                )
            if total_extracted_bytes + info.file_size > max_total_bytes:
                raise ZipExtractionError(
                    f"{zip_filename}: dimensione totale estratta oltre il limite ({MAX_BATCH_TOTAL_MB} MB)."
                )
            if info.compress_size > 0 and (info.file_size / info.compress_size) > _MAX_COMPRESSION_RATIO:
                raise ZipExtractionError(
                    f"{zip_filename}: rapporto di compressione anomalo su '{base_name}' (blocco anti-zip-bomb)."
                )
            if info.flag_bits & 0x1:
                raise ZipExtractionError(
                    f"{zip_filename}: '{base_name}' è protetto da password (non supportato)."
                )

            remaining = max_total_bytes - total_extracted_bytes
            cap = min(max_file_bytes, remaining)
            try:
                content, too_big = _read_entry_limited(zf, info, cap)
            except (zipfile.BadZipFile, RuntimeError, OSError, ValueError) as exc:
                raise ZipExtractionError(
                    f"{zip_filename}: impossibile leggere '{base_name}' ({exc})."
                ) from exc

            if too_big:
                raise ZipExtractionError(
                    f"{zip_filename}: '{base_name}' supera il limite di dimensione consentito (blocco anti-zip-bomb)."
                )

            if info.compress_size > 0 and (len(content) / info.compress_size) > _MAX_COMPRESSION_RATIO:
                raise ZipExtractionError(
                    f"{zip_filename}: rapporto di compressione reale anomalo su '{base_name}'."
                )

            total_extracted_bytes += len(content)
            safe_name = _dedup_filename(base_name, used_names)
            res.entries.append(ExtractedZipEntry(filename=safe_name, content=content, source_zip=zip_filename))

    return res
