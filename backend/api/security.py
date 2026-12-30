"""Protezione delle mutazioni locali e stato di avanzamento live condiviso tra worker e UI."""

import secrets
import threading
import time
from typing import Any, Dict, Optional
from urllib.parse import urlparse

from fastapi import Header, HTTPException

LOCAL_SESSION_TOKEN = secrets.token_hex(24)
_ALLOWED_LOCAL_HOSTS = {"127.0.0.1", "localhost"}

_ACTIVITY_LOCK = threading.Lock()
_ACTIVITY_STATE: Dict[str, Any] = {
    "active": False,
    "phase": "PRONTO",
    "message": "In attesa di documenti",
    "progress": 0,
    "job_progress": 0,
    "job_started_at": 0.0,
    "job_label": "",
    "updated_at": time.time(),
}


def set_activity(
    active: bool,
    phase: str,
    message: str,
    progress: int = 0,
    *,
    job_progress: Optional[int] = None,
    job_started_at: Optional[float] = None,
    job_label: Optional[str] = None,
) -> None:
    """Aggiorna lo stato operativo live letto dal polling delle finestre aperte."""
    with _ACTIVITY_LOCK:
        _ACTIVITY_STATE["active"] = bool(active)
        _ACTIVITY_STATE["phase"] = str(phase or "PRONTO")
        _ACTIVITY_STATE["message"] = str(message or "")
        _ACTIVITY_STATE["progress"] = max(0, min(100, int(progress)))
        if job_progress is not None:
            _ACTIVITY_STATE["job_progress"] = max(0, min(100, int(job_progress)))
        elif not active:
            _ACTIVITY_STATE["job_progress"] = 0
        if job_started_at is not None:
            _ACTIVITY_STATE["job_started_at"] = max(0.0, float(job_started_at))
        elif not active:
            _ACTIVITY_STATE["job_started_at"] = 0.0
        if job_label is not None:
            _ACTIVITY_STATE["job_label"] = str(job_label)
        elif not active:
            _ACTIVITY_STATE["job_label"] = ""
        _ACTIVITY_STATE["updated_at"] = time.time()


def get_activity() -> Dict[str, Any]:
    """Restituisce una copia thread-safe dello stato di avanzamento corrente."""
    with _ACTIVITY_LOCK:
        return dict(_ACTIVITY_STATE)


def _is_valid_local_origin(origin: str) -> bool:
    try:
        parsed = urlparse(origin.strip())
    except Exception:
        return False
    return parsed.scheme in ("http", "https") and (parsed.hostname or "").lower() in _ALLOWED_LOCAL_HOSTS


def verify_local_mutation(
    x_local_token: Optional[str] = Header(default=None),
    origin: Optional[str] = Header(default=None),
    sec_fetch_site: Optional[str] = Header(default=None),
) -> None:
    """Consente operazioni di scrittura solo da origine locale rigorosa e con token sessione su richieste browser."""
    if origin and not _is_valid_local_origin(origin):
        raise HTTPException(status_code=403, detail="Origine non autorizzata per operazione locale.")
    if sec_fetch_site and sec_fetch_site.strip().lower() not in ("same-origin", "none"):
        raise HTTPException(status_code=403, detail="Richiesta esterna bloccata per sicurezza.")
    browser_context = bool(origin or sec_fetch_site)
    if browser_context:
        if not x_local_token or not secrets.compare_digest(x_local_token, LOCAL_SESSION_TOKEN):
            raise HTTPException(status_code=401, detail="Sessione locale non valida: ricarica la pagina.")
    elif x_local_token is not None and not secrets.compare_digest(x_local_token, LOCAL_SESSION_TOKEN):
        raise HTTPException(status_code=401, detail="Token locale non valido.")
