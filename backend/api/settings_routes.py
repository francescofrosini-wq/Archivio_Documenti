"""Rotte API per stato sistema, impostazioni, modelli AI, azienda, Sync 2 PC, backup, log e arresto."""

import os
import signal
import threading
import time
from typing import Any, Dict, Optional

from fastapi import APIRouter, Depends, Query
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from backend.api.security import get_activity, verify_local_mutation
from backend.config import DEFAULT_LARGE_BATCH_MB, DEFAULT_LARGE_BATCH_PAGES, get_network_mode, get_paths
from backend.domain.validators import generate_company_aliases
from backend.pipeline.gemini_client import (
    discover_google_models,
    get_configured_ai_models,
    is_auto_pro_on_squaring_enabled,
    set_configured_ai_models,
)
from backend.pipeline.job_queue import get_queue_counts
from backend.storage import database as db
from backend.storage.secrets_dpapi import get_effective_api_key, set_api_key_in_db
from backend.storage.sync_manager import (
    check_sync_status,
    export_sync_snapshot,
    get_sync_folder,
    import_sync_snapshot,
    set_sync_folder,
)
from backend.version import APP_NAME, APP_VERSION, SCHEMA_VERSION

router = APIRouter(prefix="/api", tags=["settings-system"])


class ApiKeyPayload(BaseModel):
    api_key: str = ""


class ModelsPayload(BaseModel):
    models_flash: Any = Field(default_factory=list)
    models_pro: Any = Field(default_factory=list)


class AiPreferencesPayload(BaseModel):
    ai_auto_pro_on_squaring: Optional[bool] = None
    large_batch_max_pages: Optional[int] = None
    large_batch_max_mb: Optional[float] = None


class CompanyPayload(BaseModel):
    azienda_nome: str = ""
    azienda_piva: str = ""
    azienda_alias: str = ""


class SyncFolderPayload(BaseModel):
    sync_folder: str = ""


class SyncActionPayload(BaseModel):
    include_settings: bool = False
    force_on_conflict: bool = False


class ResetDbPayload(BaseModel):
    include_rules: bool = False
    include_settings: bool = False


def _get_latest_backup_info() -> Dict[str, str]:
    try:
        backup_dir = get_paths().backup_dir
        if not backup_dir.exists():
            return {"name": "", "at": ""}
        backups = sorted(backup_dir.glob("archivio_documenti_*.db"), key=lambda p: p.stat().st_mtime, reverse=True)
        if not backups:
            return {"name": "", "at": ""}
        latest = backups[0]
        return {
            "name": latest.name,
            "at": time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(latest.stat().st_mtime)),
        }
    except Exception:
        return {"name": "", "at": ""}


@router.get("/status")
def api_status() -> Dict[str, Any]:
    _key, src = get_effective_api_key()
    docs = db.list_documents()
    non_scartati = [d for d in docs if str(d.get("stato") or "").upper() != "SCARTATO"]
    counts = {
        "total": len(non_scartati),
        "all": len(docs),
        "ok": sum(1 for d in docs if str(d.get("stato") or "").upper() == "OK"),
        "squadratura": sum(1 for d in docs if str(d.get("stato") or "").upper() == "SQUADRATURA"),
        "da_revisionare": sum(1 for d in docs if str(d.get("stato") or "").upper() == "DA_REVISIONARE"),
        "ddt_cieco": sum(1 for d in docs if str(d.get("stato") or "").upper() == "DDT CIECO"),
        "scartati": sum(1 for d in docs if str(d.get("stato") or "").upper() == "SCARTATO"),
    }
    models = get_configured_ai_models()
    bak = _get_latest_backup_info()
    return {
        "ok": True,
        "app_name": APP_NAME,
        "version": APP_VERSION,
        "schema_version": SCHEMA_VERSION,
        "api_key_source": src,
        "counts": counts,
        "queue_counts": get_queue_counts(),
        "models_flash": models["flash"],
        "models_pro": models["pro"],
        "ai_auto_pro_on_squaring": is_auto_pro_on_squaring_enabled(),
        "network_mode": get_network_mode(),
        "large_batch_max_pages": int(db.get_setting("large_batch_max_pages") or DEFAULT_LARGE_BATCH_PAGES),
        "large_batch_max_mb": float(db.get_setting("large_batch_max_mb") or DEFAULT_LARGE_BATCH_MB),
        "company_profile": db.get_company_profile(),
        "sync_folder": get_sync_folder(),
        "sync_status": check_sync_status(),
        "data_root": str(get_paths().data_root),
        "last_backup_at": bak["at"],
        "last_backup_name": bak["name"],
        "activity": get_activity(),
        "tree": db.get_archive_tree(),
    }


@router.post("/settings/api-key", dependencies=[Depends(verify_local_mutation)])
def api_set_api_key(payload: ApiKeyPayload) -> Dict[str, Any]:
    set_api_key_in_db(payload.api_key)
    _k, src = get_effective_api_key()
    return {"ok": True, "source": src}


@router.get("/settings/models/discover")
def api_discover_models() -> Dict[str, Any]:
    try:
        return {"ok": True, **discover_google_models()}
    except Exception as exc:
        return {"ok": False, "all": [], "flash": [], "pro": [], "error": str(exc)}


@router.post("/settings/models", dependencies=[Depends(verify_local_mutation)])
def api_set_models(payload: ModelsPayload) -> Dict[str, Any]:
    res = set_configured_ai_models(payload.models_flash, payload.models_pro)
    return {"ok": True, "models_flash": res["flash"], "models_pro": res["pro"]}


@router.post("/settings/ai-preferences", dependencies=[Depends(verify_local_mutation)])
def api_set_ai_preferences(payload: AiPreferencesPayload) -> Dict[str, Any]:
    if payload.ai_auto_pro_on_squaring is not None:
        db.set_setting("ai_auto_pro_on_squaring", "1" if payload.ai_auto_pro_on_squaring else "0")
    if payload.large_batch_max_pages is not None:
        db.set_setting("large_batch_max_pages", str(max(5, int(payload.large_batch_max_pages))))
    if payload.large_batch_max_mb is not None:
        db.set_setting("large_batch_max_mb", str(max(2.0, float(payload.large_batch_max_mb))))
    return {
        "ok": True,
        "ai_auto_pro_on_squaring": is_auto_pro_on_squaring_enabled(),
        "large_batch_max_pages": int(db.get_setting("large_batch_max_pages") or DEFAULT_LARGE_BATCH_PAGES),
        "large_batch_max_mb": float(db.get_setting("large_batch_max_mb") or DEFAULT_LARGE_BATCH_MB),
    }


@router.post("/settings/company", dependencies=[Depends(verify_local_mutation)])
def api_set_company(payload: CompanyPayload) -> Dict[str, Any]:
    db.set_company_profile(payload.azienda_nome, payload.azienda_piva, payload.azienda_alias)
    return {"ok": True, "company_profile": db.get_company_profile()}


@router.post("/settings/company/aliases", dependencies=[Depends(verify_local_mutation)])
def api_gen_aliases(payload: CompanyPayload) -> Dict[str, Any]:
    return {"ok": True, "aliases": generate_company_aliases(payload.azienda_nome)}


@router.post("/settings/sync-folder", dependencies=[Depends(verify_local_mutation)])
def api_set_sync_folder(payload: SyncFolderPayload) -> Dict[str, Any]:
    folder = set_sync_folder(payload.sync_folder)
    return {"ok": True, "sync_folder": folder, "sync_status": check_sync_status()}


@router.post("/sync/export", dependencies=[Depends(verify_local_mutation)])
def api_sync_export(payload: SyncActionPayload) -> Dict[str, Any]:
    return export_sync_snapshot(include_settings=payload.include_settings)


@router.post("/sync/import", dependencies=[Depends(verify_local_mutation)])
def api_sync_import(payload: SyncActionPayload) -> Dict[str, Any]:
    return import_sync_snapshot(
        include_settings=payload.include_settings,
        force_on_conflict=payload.force_on_conflict,
    )


@router.get("/logs")
def api_logs(
    livello: Optional[str] = Query(default=None),
    q: Optional[str] = Query(default=None),
    limit: int = Query(default=200),
) -> Dict[str, Any]:
    return {"ok": True, "logs": db.list_logs(livello=livello, q=q, limit=limit)}


@router.delete("/logs", dependencies=[Depends(verify_local_mutation)])
def api_logs_clear() -> Dict[str, Any]:
    db.clear_logs()
    return {"ok": True}


@router.post("/backup", dependencies=[Depends(verify_local_mutation)])
def api_backup_endpoint() -> Dict[str, Any]:
    bak = db.create_db_backup(keep=15, reason="manual")
    return {"ok": True, "backup": bak.name if bak else None}


@router.post("/db/maintenance", dependencies=[Depends(verify_local_mutation)])
def api_db_maintenance() -> Dict[str, Any]:
    return db.run_db_maintenance(retention_days=90)


@router.post("/db/reset", dependencies=[Depends(verify_local_mutation)])
def api_db_reset(payload: ResetDbPayload) -> Dict[str, Any]:
    return db.reset_database(include_rules=payload.include_rules, include_settings=payload.include_settings)


@router.post("/shutdown", dependencies=[Depends(verify_local_mutation)])
def api_shutdown() -> JSONResponse:
    db.add_log("WARN", "SERVER", "Arresto richiesto da interfaccia.")

    def _terminate() -> None:
        os.kill(os.getpid(), signal.SIGTERM)

    threading.Timer(0.4, _terminate).start()
    return JSONResponse({"ok": True, "message": "Arresto in corso..."})
