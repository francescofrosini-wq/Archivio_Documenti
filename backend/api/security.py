"""Protezione delle mutazioni locali e stato di avanzamento live condiviso tra worker e UI."""

import secrets
import threading
import time
from typing import Any, Dict, Optional
from urllib.parse import urlparse, urlsplit

from fastapi import Header, HTTPException

from backend.config import get_port

LOCAL_SESSION_TOKEN = secrets.token_hex(24)
_ALLOWED_LOCAL_HOSTS = {"127.0.0.1", "localhost", "::1"}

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


def _is_valid_local_host(host_header: str) -> bool:
    """Verifica rigorosa dell'header Host (anti-DNS rebinding): solo loopback sulla porta locale configurata."""
    raw = str(host_header or "").strip()
    if not raw or any(ch in raw for ch in ("/", "\\", "@", "?", "#", " ", "\t")):
        return False
    try:
        parsed = urlsplit(f"//{raw}")
        hostname = (parsed.hostname or "").lower()
        port = parsed.port
    except Exception:
        return False
    if hostname not in _ALLOWED_LOCAL_HOSTS:
        return False
    if parsed.username is not None or parsed.password is not None or parsed.path or parsed.query or parsed.fragment:
        return False
    expected_port = get_port()
    if port is None:
        return expected_port == 80
    return port == expected_port


def _is_valid_local_origin(origin: str) -> bool:
    try:
        parsed = urlparse(origin.strip())
        port = parsed.port
    except Exception:
        return False
    if parsed.scheme not in ("http", "https"):
        return False
    if (parsed.hostname or "").lower() not in _ALLOWED_LOCAL_HOSTS:
        return False
    effective_port = port if port is not None else (443 if parsed.scheme == "https" else 80)
    return effective_port == get_port()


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
