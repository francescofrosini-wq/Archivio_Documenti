"""Protezione delle mutazioni locali e stato di avanzamento live condiviso tra worker e UI."""

import secrets
import threading
import time
from typing import Any, Dict, Optional

from fastapi import Header, HTTPException

LOCAL_SESSION_TOKEN = secrets.token_hex(24)

_ACTIVITY_LOCK = threading.Lock()
_ACTIVITY_STATE: Dict[str, Any] = {
    "active": False,
    "phase": "PRONTO",
    "message": "In attesa di documenti",
    "progress": 0,
    "updated_at": time.time(),
}


def set_activity(active: bool, phase: str, message: str, progress: int = 0) -> None:
    """Aggiorna lo stato operativo live letto dal polling delle finestre aperte."""
    with _ACTIVITY_LOCK:
        _ACTIVITY_STATE["active"] = bool(active)
        _ACTIVITY_STATE["phase"] = str(phase or "PRONTO")
        _ACTIVITY_STATE["message"] = str(message or "")
        _ACTIVITY_STATE["progress"] = max(0, min(100, int(progress)))
        _ACTIVITY_STATE["updated_at"] = time.time()


def get_activity() -> Dict[str, Any]:
    """Restituisce una copia thread-safe dello stato di avanzamento corrente."""
    with _ACTIVITY_LOCK:
        return dict(_ACTIVITY_STATE)


def verify_local_mutation(
    x_local_token: Optional[str] = Header(default=None),
    origin: Optional[str] = Header(default=None),
) -> None:
    """Consente operazioni di scrittura solo da origine locale (127.0.0.1 / localhost)."""
    if origin and not origin.startswith(("http://127.0.0.1", "http://localhost")):
        raise HTTPException(status_code=403, detail="Origine non autorizzata per operazione locale.")
    if x_local_token is not None and not secrets.compare_digest(x_local_token, LOCAL_SESSION_TOKEN):
        raise HTTPException(status_code=401, detail="Token locale non valido.")
