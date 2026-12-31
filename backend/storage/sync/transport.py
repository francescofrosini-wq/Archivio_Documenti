"""Interfaccia SyncTransport astratta e driver FolderTransport atomico per cartelle cloud/USB.

Modulo agnostico: zero import di logica di dominio, riutilizzabile multi-progetto.
"""

from __future__ import annotations

import json
import os
import re
import time
import uuid
from abc import ABC, abstractmethod
from pathlib import Path
from typing import Any, Dict, List, Optional, Set

VAULT_FILENAME = "sync_vault.json"
MANIFEST_FILENAME = "sync_manifest.json"
SNAPSHOT_FILENAME = "sync_snapshot.enc"
BLOBS_DIRNAME = "blobs"
HISTORY_DIRNAME = "history"
MAX_VAULT_JSON_BYTES = 256 * 1024
MAX_MANIFEST_JSON_BYTES = 1024 * 1024
MAX_SNAPSHOT_ENC_BYTES = 300 * 1024 * 1024  # 300 MiB anti-DoS OOM/disco
MAX_BLOB_ENC_BYTES = 100 * 1024 * 1024  # 100 MiB anti-DoS OOM/disco

_BLOB_ID_RE = re.compile(r"^[a-f0-9]{64}$")
_SNAPSHOT_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9\-_]{7,83}$")
_HISTORY_REV_RE = re.compile(r"^r(\d{6,10})_([A-Za-z0-9][A-Za-z0-9\-_]{7,63})$")
_DEVICE_TAG_RE = re.compile(r"[^A-Za-z0-9_\-]")
_TRANSIENT_WINERRORS = {5, 32, 33}


def format_history_id(revision: int, snapshot_id: str) -> str:
    """Costruisce un nome storico ordinabile per revisione (immune dal mtime Dropbox)."""
    clean_id = validate_snapshot_id(snapshot_id)
    if _HISTORY_REV_RE.fullmatch(clean_id):
        return clean_id
    return f"r{max(0, int(revision)):06d}_{clean_id}"


def history_object_id(history_entry: str) -> str:
    """Estrae lo snapshot_id originale (usato nell'AAD) da un nome storico r######_<snapshot_id>."""
    clean = validate_snapshot_id(history_entry)
    m = _HISTORY_REV_RE.fullmatch(clean)
    return m.group(2) if m else clean


class TransportError(Exception):
    """Errore di lettura/scrittura o sicurezza path sul trasporto Sync."""


def validate_blob_id(blob_id: str) -> str:
    """Verifica che blob_id sia esattamente un HMAC-SHA256 esadecimale (anti-path-traversal)."""
    clean = str(blob_id or "").strip().lower()
    if not _BLOB_ID_RE.fullmatch(clean):
        raise TransportError(f"blob_id non valido: {blob_id!r}.")
    return clean


def validate_snapshot_id(snapshot_id: str) -> str:
    """Verifica che snapshot_id contenga solo caratteri sicuri (anti-path-traversal)."""
    clean = str(snapshot_id or "").strip()
    if not _SNAPSHOT_ID_RE.fullmatch(clean):
        raise TransportError(f"snapshot_id non valido: {snapshot_id!r}.")
    return clean


def _safe_device_tag(device_id: str) -> str:
    tag = _DEVICE_TAG_RE.sub("", str(device_id or "local"))[:16]
    return tag or "local"


def _is_transient_lock_error(exc: OSError) -> bool:
    if isinstance(exc, PermissionError):
        return True
    winerr = getattr(exc, "winerror", None)
    return winerr in _TRANSIENT_WINERRORS


def atomic_replace_with_retry(
    src_tmp: Path,
    dest: Path,
    *,
    max_attempts: int = 6,
    base_delay: float = 0.05,
) -> None:
    """Esegue os.replace con exponential backoff su lock temporanei Windows/Dropbox/antivirus."""
    last_exc: Optional[OSError] = None
    for attempt in range(max(1, max_attempts)):
        try:
            os.replace(str(src_tmp), str(dest))
            return
        except OSError as exc:
            last_exc = exc
            if not _is_transient_lock_error(exc) or attempt == max_attempts - 1:
                break
            time.sleep(base_delay * (2 ** attempt))
    try:
        src_tmp.unlink(missing_ok=True)
    except OSError:
        pass
    raise TransportError(f"Impossibile aggiornare atomicamente {dest.name}: {last_exc}") from last_exc


def write_bytes_atomic(dest: Path, data: bytes, *, device_tag: str = "local") -> None:
    """Scrive un file su disco via .tmp univoco + flush + fsync + replace atomico con retry."""
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.parent / f".{dest.name}.{_safe_device_tag(device_tag)}.{uuid.uuid4().hex[:8]}.tmp"
    try:
        with open(tmp, "wb") as fh:
            fh.write(data)
            fh.flush()
            os.fsync(fh.fileno())
    except Exception as exc:
        try:
            tmp.unlink(missing_ok=True)
        except OSError:
            pass
        raise TransportError(f"Errore scrittura temporanea {dest.name}: {exc}") from exc
    atomic_replace_with_retry(tmp, dest)


def copy_file_atomic(
    src: Path,
    dest: Path,
    *,
    device_tag: str = "local",
    max_bytes: Optional[int] = None,
) -> None:
    """Copia src in dest via .tmp univoco + fsync + replace atomico con retry e limite byte opzionale."""
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.parent / f".{dest.name}.{_safe_device_tag(device_tag)}.{uuid.uuid4().hex[:8]}.tmp"
    copied = 0
    try:
        with open(src, "rb") as fin, open(tmp, "wb") as fout:
            while True:
                chunk = fin.read(1024 * 1024)
                if not chunk:
                    break
                copied += len(chunk)
                if max_bytes is not None and copied > max_bytes:
                    raise TransportError(f"Il file {src.name} supera la dimensione massima consentita ({max_bytes} B).")
                fout.write(chunk)
            fout.flush()
            os.fsync(fout.fileno())
    except TransportError:
        try:
            tmp.unlink(missing_ok=True)
        except OSError:
            pass
        raise
    except Exception as exc:
        try:
            tmp.unlink(missing_ok=True)
        except OSError:
            pass
        raise TransportError(f"Errore copia temporanea {dest.name}: {exc}") from exc
    atomic_replace_with_retry(tmp, dest)


class SyncTransport(ABC):
    """Contratto astratto per qualsiasi backend di trasporto Sync (cartella cloud, bundle, futuro LAN)."""

    @abstractmethod
    def read_vault(self) -> Optional[Dict[str, Any]]:
        """Legge sync_vault.json o None se il vault non è ancora inizializzato."""

    @abstractmethod
    def write_vault(self, vault: Dict[str, Any]) -> None:
        """Scrive atomicamente sync_vault.json."""

    @abstractmethod
    def read_manifest(self) -> Optional[Dict[str, Any]]:
        """Legge sync_manifest.json o None se assente."""

    @abstractmethod
    def write_manifest(self, manifest: Dict[str, Any]) -> None:
        """Scrive atomicamente sync_manifest.json."""

    @abstractmethod
    def snapshot_exists(self) -> bool:
        """True se lo snapshot cifrato corrente è presente."""

    @abstractmethod
    def read_snapshot(self, dest_path: Path) -> None:
        """Copia lo snapshot cifrato corrente in dest_path."""

    @abstractmethod
    def write_snapshot(self, src_path: Path) -> None:
        """Scrive atomicamente lo snapshot cifrato corrente."""

    def delete_snapshot(self) -> None:
        """Rimuove (best-effort) lo snapshot cifrato corrente, es. rollback del primo export fallito."""

    @abstractmethod
    def list_blobs(self) -> Set[str]:
        """Elenca i blob_id validi presenti sul trasporto."""

    @abstractmethod
    def read_blob(self, blob_id: str, dest_path: Path) -> None:
        """Copia un blob cifrato in dest_path."""

    @abstractmethod
    def write_blob(self, blob_id: str, src_path: Path) -> None:
        """Carica atomicamente un blob cifrato."""

    @abstractmethod
    def delete_blob(self, blob_id: str) -> None:
        """Elimina un blob cifrato orfano."""

    @abstractmethod
    def get_blob_age_seconds(self, blob_id: str) -> Optional[float]:
        """Restituisce l'età approssimativa del blob in secondi (usata solo come guardia GC)."""

    @abstractmethod
    def list_history(self) -> List[str]:
        """Restituisce gli snapshot_id archiviati in history/ (dal più recente al più vecchio)."""

    @abstractmethod
    def archive_snapshot_history(self, snapshot_id: str, src_path: Path) -> None:
        """Copia uno snapshot cifrato in history/<snapshot_id>.enc."""

    @abstractmethod
    def read_history_snapshot(self, snapshot_id: str, dest_path: Path) -> None:
        """Copia uno snapshot storico in dest_path."""

    @abstractmethod
    def prune_history(self, keep: int = 10) -> List[str]:
        """Conserva gli ultimi keep snapshot in history/ e rimuove i più vecchi."""


class FolderTransport(SyncTransport):
    """Trasporto basato su cartella locale/cloud (Dropbox, OneDrive, Google Drive, USB)."""

    def __init__(self, root_dir: Path, device_id: str = "local") -> None:
        self.root_dir = Path(root_dir).resolve()
        self.device_tag = _safe_device_tag(device_id)
        self.blobs_dir = self.root_dir / BLOBS_DIRNAME
        self.history_dir = self.root_dir / HISTORY_DIRNAME

    @staticmethod
    def _is_link_or_junction(path: Path) -> bool:
        try:
            return path.is_symlink() or (hasattr(path, "is_junction") and path.is_junction())
        except OSError:
            return True

    def _ensure_contained(self, path: Path) -> Path:
        cur = path
        while cur != self.root_dir and cur != cur.parent:
            if self._is_link_or_junction(cur):
                raise TransportError(f"Symlink/junction non consentito nella cartella Sync: {cur.name}.")
            cur = cur.parent
        try:
            resolved = path.resolve()
        except OSError as exc:
            raise TransportError(f"Percorso Sync non risolvibile: {path.name}: {exc}") from exc
        if not resolved.is_relative_to(self.root_dir):
            raise TransportError(f"Percorso fuori dalla cartella Sync: {path}.")
        return resolved

    def _ensure_size_within(self, path: Path, max_bytes: int, label: str) -> None:
        try:
            if not path.is_file():
                raise TransportError(f"{label} non è un file regolare.")
            size = path.stat().st_size
        except TransportError:
            raise
        except OSError as exc:
            raise TransportError(f"Impossibile verificare dimensione di {label}: {exc}") from exc
        if size > max_bytes:
            raise TransportError(f"{label} supera la dimensione massima consentita ({size} B > {max_bytes} B).")

    def _vault_path(self) -> Path:
        return self._ensure_contained(self.root_dir / VAULT_FILENAME)

    def _manifest_path(self) -> Path:
        return self._ensure_contained(self.root_dir / MANIFEST_FILENAME)

    def _snapshot_path(self) -> Path:
        return self._ensure_contained(self.root_dir / SNAPSHOT_FILENAME)

    def _blob_path(self, blob_id: str) -> Path:
        clean = validate_blob_id(blob_id)
        return self._ensure_contained(self.blobs_dir / f"{clean}.enc")

    def _history_path(self, snapshot_id: str) -> Path:
        clean = validate_snapshot_id(snapshot_id)
        return self._ensure_contained(self.history_dir / f"{clean}.enc")

    def _read_json_limited(self, path: Path, max_bytes: int, label: str) -> Optional[Dict[str, Any]]:
        if not path.exists():
            return None
        try:
            if not path.is_file():
                raise TransportError(f"{label} non è un file regolare.")
            size = path.stat().st_size
            if size > max_bytes:
                raise TransportError(
                    f"{label} supera la dimensione massima consentita ({size} B > {max_bytes} B)."
                )
            with open(path, "rb") as fh:
                raw = fh.read(max_bytes + 1)
        except TransportError:
            raise
        except OSError as exc:
            raise TransportError(f"Impossibile leggere {label}: {exc}") from exc
        if len(raw) > max_bytes:
            raise TransportError(f"{label} supera la dimensione massima consentita ({max_bytes} B).")
        try:
            data = json.loads(raw.decode("utf-8"))
        except Exception as exc:
            raise TransportError(f"{label} non è un JSON UTF-8 valido: {exc}") from exc
        if not isinstance(data, dict):
            raise TransportError(f"{label} non contiene un oggetto JSON valido.")
        return data

    def read_vault(self) -> Optional[Dict[str, Any]]:
        return self._read_json_limited(self._vault_path(), MAX_VAULT_JSON_BYTES, VAULT_FILENAME)

    def write_vault(self, vault: Dict[str, Any]) -> None:
        self.root_dir.mkdir(parents=True, exist_ok=True)
        payload = json.dumps(vault, ensure_ascii=False, indent=2).encode("utf-8")
        write_bytes_atomic(self._vault_path(), payload, device_tag=self.device_tag)

    def read_manifest(self) -> Optional[Dict[str, Any]]:
        return self._read_json_limited(self._manifest_path(), MAX_MANIFEST_JSON_BYTES, MANIFEST_FILENAME)

    def write_manifest(self, manifest: Dict[str, Any]) -> None:
        self.root_dir.mkdir(parents=True, exist_ok=True)
        payload = json.dumps(manifest, ensure_ascii=False, indent=2).encode("utf-8")
        write_bytes_atomic(self._manifest_path(), payload, device_tag=self.device_tag)

    def snapshot_exists(self) -> bool:
        path = self._snapshot_path()
        return path.exists() and path.is_file()

    def read_snapshot(self, dest_path: Path) -> None:
        src = self._snapshot_path()
        if not src.exists():
            raise TransportError("Snapshot cifrato remoto non trovato.")
        self._ensure_size_within(src, MAX_SNAPSHOT_ENC_BYTES, SNAPSHOT_FILENAME)
        copy_file_atomic(src, dest_path, device_tag=self.device_tag, max_bytes=MAX_SNAPSHOT_ENC_BYTES)

    def write_snapshot(self, src_path: Path) -> None:
        self.root_dir.mkdir(parents=True, exist_ok=True)
        self._ensure_size_within(src_path, MAX_SNAPSHOT_ENC_BYTES, SNAPSHOT_FILENAME)
        copy_file_atomic(src_path, self._snapshot_path(), device_tag=self.device_tag, max_bytes=MAX_SNAPSHOT_ENC_BYTES)

    def delete_snapshot(self) -> None:
        path = self._snapshot_path()
        if path.exists():
            path.unlink(missing_ok=True)

    def list_blobs(self) -> Set[str]:
        if not self.blobs_dir.exists():
            return set()
        safe_dir = self._ensure_contained(self.blobs_dir)
        if not safe_dir.is_dir():
            raise TransportError("Cartella blobs/ non valida nella cartella Sync.")
        found: Set[str] = set()
        for entry in safe_dir.iterdir():
            if not entry.is_file() or self._is_link_or_junction(entry) or entry.suffix != ".enc":
                continue
            stem = entry.stem.lower()
            if _BLOB_ID_RE.fullmatch(stem):
                found.add(stem)
        return found

    def read_blob(self, blob_id: str, dest_path: Path) -> None:
        src = self._blob_path(blob_id)
        if not src.exists():
            raise TransportError(f"Blob cifrato mancante sul trasporto: {blob_id}.")
        self._ensure_size_within(src, MAX_BLOB_ENC_BYTES, f"blob {blob_id}")
        copy_file_atomic(src, dest_path, device_tag=self.device_tag, max_bytes=MAX_BLOB_ENC_BYTES)

    def write_blob(self, blob_id: str, src_path: Path) -> None:
        safe_dir = self._ensure_contained(self.blobs_dir)
        safe_dir.mkdir(parents=True, exist_ok=True)
        self._ensure_size_within(src_path, MAX_BLOB_ENC_BYTES, f"blob {blob_id}")
        copy_file_atomic(src_path, self._blob_path(blob_id), device_tag=self.device_tag, max_bytes=MAX_BLOB_ENC_BYTES)

    def delete_blob(self, blob_id: str) -> None:
        path = self._blob_path(blob_id)
        if path.exists():
            path.unlink()

    def get_blob_age_seconds(self, blob_id: str) -> Optional[float]:
        path = self._blob_path(blob_id)
        if not path.exists():
            return None
        return max(0.0, time.time() - path.stat().st_mtime)

    def list_history(self) -> List[str]:
        if not self.history_dir.exists():
            return []
        safe_dir = self._ensure_contained(self.history_dir)
        if not safe_dir.is_dir():
            raise TransportError("Cartella history/ non valida nella cartella Sync.")
        entries = []
        for p in safe_dir.iterdir():
            if p.is_file() and not self._is_link_or_junction(p) and p.suffix == ".enc" and _SNAPSHOT_ID_RE.fullmatch(p.stem):
                m = _HISTORY_REV_RE.fullmatch(p.stem)
                rev_key = int(m.group(1)) if m else -1
                entries.append((rev_key, p.stem))
        entries.sort(key=lambda item: (item[0], item[1]), reverse=True)
        return [stem for _, stem in entries]

    def archive_snapshot_history(self, snapshot_id: str, src_path: Path) -> None:
        safe_dir = self._ensure_contained(self.history_dir)
        safe_dir.mkdir(parents=True, exist_ok=True)
        self._ensure_size_within(src_path, MAX_SNAPSHOT_ENC_BYTES, f"history {snapshot_id}")
        copy_file_atomic(src_path, self._history_path(snapshot_id), device_tag=self.device_tag, max_bytes=MAX_SNAPSHOT_ENC_BYTES)

    def read_history_snapshot(self, snapshot_id: str, dest_path: Path) -> None:
        src = self._history_path(snapshot_id)
        if not src.exists():
            raise TransportError(f"Snapshot storico non trovato: {snapshot_id}.")
        self._ensure_size_within(src, MAX_SNAPSHOT_ENC_BYTES, f"history {snapshot_id}")
        copy_file_atomic(src, dest_path, device_tag=self.device_tag, max_bytes=MAX_SNAPSHOT_ENC_BYTES)

    def prune_history(self, keep: int = 10) -> List[str]:
        removed: List[str] = []
        keep_n = max(1, int(keep))
        ids = self.list_history()
        for old_id in ids[keep_n:]:
            path = self._history_path(old_id)
            if path.exists():
                try:
                    path.unlink()
                except OSError as exc:
                    raise TransportError(f"Impossibile rimuovere snapshot storico {old_id}: {exc}") from exc
                removed.append(old_id)
        return removed

    def cleanup_stale_tmp(self, max_age_seconds: int = 3600) -> List[str]:
        """Elimina file .tmp orfani più vecchi di max_age_seconds senza toccare trasferimenti attivi o symlink."""
        if not self.root_dir.exists():
            return []
        now = time.time()
        removed: List[str] = []
        for base in (self.root_dir, self.blobs_dir, self.history_dir):
            if not base.exists():
                continue
            try:
                safe_base = self._ensure_contained(base)
            except TransportError:
                continue
            if not safe_base.is_dir():
                continue
            try:
                entries = list(safe_base.iterdir())
            except OSError:
                continue
            for p in entries:
                try:
                    if p.is_file() and not self._is_link_or_junction(p) and p.name.startswith(".") and p.suffix == ".tmp":
                        if now - p.stat().st_mtime >= max_age_seconds:
                            p.unlink(missing_ok=True)
                            removed.append(p.name)
                except OSError:
                    continue
        return removed
