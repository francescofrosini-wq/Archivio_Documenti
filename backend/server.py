"""Entry-point FastAPI modulare: ciclo di vita DB/coda, router API e rotte web multi-finestra."""

from contextlib import asynccontextmanager
from typing import AsyncIterator

from fastapi import FastAPI, HTTPException
from fastapi.responses import HTMLResponse, Response
from fastapi.staticfiles import StaticFiles

from backend.api import documents_routes, rules_routes, settings_routes, upload_routes
from backend.config import FRONTEND_DIR
from backend.pipeline.job_queue import reset_interrupted_jobs
from backend.storage import database as db
from backend.version import APP_NAME, APP_VERSION

INDEX_HTML_PATH = FRONTEND_DIR / "index.html"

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
    db.add_log("INFO", "SERVER", f"Avvio server {APP_NAME} v{APP_VERSION}.")
    yield


app = FastAPI(title=APP_NAME, version=APP_VERSION, lifespan=_lifespan)

app.include_router(upload_routes.router)
app.include_router(documents_routes.router)
app.include_router(rules_routes.router)
app.include_router(settings_routes.router)

if FRONTEND_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(FRONTEND_DIR)), name="static")


def _serve_frontend_shell() -> HTMLResponse:
    if not INDEX_HTML_PATH.exists():
        raise HTTPException(status_code=404, detail="Interfaccia web (frontend/index.html) non trovata.")
    return HTMLResponse(content=INDEX_HTML_PATH.read_text(encoding="utf-8"))


for _web_path in MULTIWINDOW_WEB_PATHS:
    app.add_api_route(_web_path, _serve_frontend_shell, methods=["GET"], response_class=HTMLResponse, include_in_schema=False)


@app.get("/favicon.ico", include_in_schema=False)
def favicon_empty() -> Response:
    return Response(status_code=204)
