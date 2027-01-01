"""Entry-point FastAPI modulare: ciclo di vita DB/coda, router API e rotte web multi-finestra."""

import os
import socket
import threading
import time
import webbrowser
from contextlib import asynccontextmanager
from typing import AsyncIterator

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles

from backend.api import documents_routes, rules_routes, settings_routes, sync_routes, upload_routes
from backend.api.security import LOCAL_SESSION_TOKEN, _is_valid_local_host
from backend.config import FRONTEND_DIR, get_port
from backend.pipeline.job_queue import get_queue_counts, reset_interrupted_jobs
from backend.storage import database as db
from backend.version import APP_NAME, APP_VERSION

INDEX_HTML_PATH = FRONTEND_DIR / "index.html"
SHELL_CSP_HEADER = (
    "default-src 'self'; "
    "script-src 'self'; "
    "style-src 'self' 'unsafe-inline'; "
    "img-src 'self' data:; "
    "object-src 'none'; "
    "base-uri 'self'; "
    "frame-ancestors 'none'"
)


def _open_browser_when_ready(url: str = "") -> None:
    """Apre il browser predefinito quando il server locale risponde (sostituisce PowerShell nascosto in avvia.bat)."""
    port = get_port()
    target_url = url or f"http://127.0.0.1:{port}/documenti"
    for _ in range(50):
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=0.5):
                webbrowser.open(target_url)
                return
        except OSError:
            time.sleep(0.25)

MULTIWINDOW_WEB_PATHS = (
    "/",
    "/ingresso",
    "/documenti",
    "/documenti/{doc_id}",
    "/cestino",
    "/riconciliazione",
    "/fornitori",
    "/regole",
    "/impostazioni",
    "/articoli",
    "/cantieri",
    "/cantieri/{cantiere_id}",
    "/offerte",
    "/esportazioni",
)


@asynccontextmanager
async def _lifespan(_app: FastAPI) -> AsyncIterator[None]:
    """Inizializza DB WAL, esegue migrazioni sicure, backup all'avvio e ripristina eventuali job interrotti."""
    db.init_db()
    try:
        db.create_db_backup(keep=10, reason="startup")
    except Exception as exc:
        db.add_log("WARN", "STARTUP", f"Backup automatico iniziale saltato: {exc}")
    recovered = reset_interrupted_jobs()
    if recovered > 0:
        db.add_log("INFO", "STARTUP", f"Ripristinati {recovered} lavori interrotti in coda.")
    try:
        counts = get_queue_counts()
        if recovered > 0 or int(counts.get("in_coda") or 0) > 0:
            upload_routes.start_queue_worker_if_needed()
    except Exception as exc:
        db.add_log("WARN", "STARTUP", f"Riavvio automatico worker coda saltato: {exc}")
    if os.environ.get("ARCHIVIO_OPEN_BROWSER", "").strip() == "1":
        threading.Thread(target=_open_browser_when_ready, daemon=True).start()
    db.add_log("INFO", "SERVER", f"Avvio server {APP_NAME} v{APP_VERSION}.")
    yield


app = FastAPI(title=APP_NAME, version=APP_VERSION, lifespan=_lifespan)


@app.middleware("http")
async def _enforce_local_host_middleware(request: Request, call_next):
    """Blocca richieste con header Host esterno o porta diversa (anti-DNS rebinding anche su GET /)."""
    host_header = request.headers.get("host", "")
    if not _is_valid_local_host(host_header):
        return JSONResponse(status_code=403, content={"detail": "Host locale non autorizzato."})
    return await call_next(request)

app.include_router(upload_routes.router)
app.include_router(documents_routes.router)
app.include_router(rules_routes.router)
app.include_router(settings_routes.router)
app.include_router(sync_routes.router)

if FRONTEND_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(FRONTEND_DIR)), name="static")


def _serve_frontend_shell() -> HTMLResponse:
    if not INDEX_HTML_PATH.exists():
        raise HTTPException(status_code=404, detail="Interfaccia web (frontend/index.html) non trovata.")
    html_text = INDEX_HTML_PATH.read_text(encoding="utf-8")
    meta_tag = f'<meta name="archivio-local-token" content="{LOCAL_SESSION_TOKEN}" />'
    if "</head>" in html_text:
        html_text = html_text.replace("</head>", f"  {meta_tag}\n</head>", 1)
    return HTMLResponse(
        content=html_text,
        headers={
            "Content-Security-Policy": SHELL_CSP_HEADER,
            "X-Content-Type-Options": "nosniff",
            "Referrer-Policy": "no-referrer",
            "X-Frame-Options": "DENY",
        },
    )


for _web_path in MULTIWINDOW_WEB_PATHS:
    app.add_api_route(_web_path, _serve_frontend_shell, methods=["GET"], response_class=HTMLResponse, include_in_schema=False)


@app.get("/favicon.ico", include_in_schema=False)
def favicon_empty() -> Response:
    return Response(status_code=204)
