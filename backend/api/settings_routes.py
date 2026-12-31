"""Rotte API per stato sistema, impostazioni, modelli AI, azienda, Sync 2 PC, backup, log e arresto."""

import os
import re
import signal
import threading
import time
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from backend.api import sync_routes
from backend.api.security import get_activity, verify_local_mutation
from backend.config import DEFAULT_LARGE_BATCH_MB, DEFAULT_LARGE_BATCH_PAGES, SQUARING_TOLERANCE_EUR, get_network_mode, get_paths
from backend.ingestion.fatturapa_preview import VALID_PREVIEW_MODES, validate_custom_xsl
from backend.domain.rules_engine import list_rules
from backend.domain.validators import check_recipient_matches_company, generate_company_aliases
from backend.pipeline.gemini_client import (
    clear_session_model_caches,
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
    discard_blank_default: Optional[bool] = None
    large_batch_max_pages: Optional[int] = None
    large_batch_max_mb: Optional[float] = None


class CompanyPayload(BaseModel):
    azienda_nome: str = ""
    azienda_piva: str = ""
    azienda_alias: str = ""


class AddCompanyAliasPayload(BaseModel):
    alias: str
    doc_id: Optional[int] = None


class SyncFolderPayload(BaseModel):
    sync_folder: str = ""


class SyncActionPayload(BaseModel):
    include_settings: bool = False
    force_on_conflict: bool = False


class ResetDbPayload(BaseModel):
    include_rules: bool = False
    include_settings: bool = False
    confirm: bool = False


_RECIPIENT_REASON_PREFIXES = (
    "p.iva destinatario ",
    "destinatario mancante",
    "intestatario ",
)


def _strip_recipient_mismatch_reasons(raw_motivo: str) -> List[str]:
    kept: List[str] = []
    for part in str(raw_motivo or "").split("|"):
        clean = part.strip()
        if not clean:
            continue
        low = clean.lower()
        if any(low.startswith(prefix) for prefix in _RECIPIENT_REASON_PREFIXES):
            continue
        kept.append(clean)
    return kept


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
        "trash_count": len(db.list_deleted_documents()),
        "queue_counts": get_queue_counts(),
        "models_flash": models["flash"],
        "models_pro": models["pro"],
        "ai_auto_pro_on_squaring": is_auto_pro_on_squaring_enabled(),
        "discard_blank_default": (db.get_setting("discard_blank_default") or "1") != "0",
        "network_mode": get_network_mode(),
        "large_batch_max_pages": int(db.get_setting("large_batch_max_pages") or DEFAULT_LARGE_BATCH_PAGES),
        "large_batch_max_mb": float(db.get_setting("large_batch_max_mb") or DEFAULT_LARGE_BATCH_MB),
        "ui_preferences": {
            "shortcut_profile": db.get_setting("shortcut_profile") or "danea",
            "show_technical": (db.get_setting("ui_show_technical") or "0") == "1",
            "show_sidebar_clock": (db.get_setting("ui_show_sidebar_clock") or "1") != "0",
            "font_family": db.get_setting("ui_font_family") or "modern",
            "text_case_mode": db.get_setting("text_case_mode") or "original",
        },
        "localization": {
            "date_format": db.get_setting("locale_date_format") or "DD/MM/YYYY",
            "number_format": db.get_setting("locale_number_format") or "IT",
            "text_case_mode": db.get_setting("text_case_mode") or "original",
        },
        "fatturapa_preview": {
            "mode": (db.get_setting("fatturapa_preview_mode") or "STANDARD").strip().upper(),
            "has_custom_xsl": bool((db.get_setting("fatturapa_custom_xsl") or "").strip()),
        },
        "company_profile": db.get_company_profile(),
        "sync_folder": get_sync_folder(),
        "sync_status": check_sync_status(),
        "sync_enc_status": sync_routes.get_sync_enc_summary(deep=False, use_cache=True),
        "data_root": str(get_paths().data_root),
        "last_backup_at": bak["at"],
        "last_backup_name": bak["name"],
        "activity": get_activity(),
        "tree": db.get_archive_tree(),
    }


@router.post("/settings/api-key", dependencies=[Depends(verify_local_mutation)])
def api_set_api_key(payload: ApiKeyPayload) -> Dict[str, Any]:
    set_api_key_in_db(payload.api_key)
    clear_session_model_caches()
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
    if payload.discard_blank_default is not None:
        db.set_setting("discard_blank_default", "1" if payload.discard_blank_default else "0")
    if payload.large_batch_max_pages is not None:
        db.set_setting("large_batch_max_pages", str(max(5, int(payload.large_batch_max_pages))))
    if payload.large_batch_max_mb is not None:
        db.set_setting("large_batch_max_mb", str(max(2.0, float(payload.large_batch_max_mb))))
    return {
        "ok": True,
        "ai_auto_pro_on_squaring": is_auto_pro_on_squaring_enabled(),
        "discard_blank_default": (db.get_setting("discard_blank_default") or "1") != "0",
        "large_batch_max_pages": int(db.get_setting("large_batch_max_pages") or DEFAULT_LARGE_BATCH_PAGES),
        "large_batch_max_mb": float(db.get_setting("large_batch_max_mb") or DEFAULT_LARGE_BATCH_MB),
    }


@router.post("/settings/company", dependencies=[Depends(verify_local_mutation)])
def api_set_company(payload: CompanyPayload) -> Dict[str, Any]:
    db.set_company_profile(payload.azienda_nome, payload.azienda_piva, payload.azienda_alias)
    return {"ok": True, "company_profile": db.get_company_profile()}


@router.post("/settings/company/add-alias", dependencies=[Depends(verify_local_mutation)])
def api_add_company_alias(payload: AddCompanyAliasPayload) -> Dict[str, Any]:
    """Aggiunge un nuovo alias aziendale in 1 clic e rivaluta opzionalmente lo stato del documento indicato."""
    new_alias = str(payload.alias or "").strip()
    if not new_alias:
        return JSONResponse(status_code=400, content={"ok": False, "detail": "Alias aziendale vuoto."})

    prof = db.get_company_profile()
    existing_list = [a.strip() for a in (prof.get("alias") or "").split(",") if a.strip()]
    if not any(a.lower() == new_alias.lower() for a in existing_list):
        existing_list.append(new_alias)
        db.set_company_profile(prof.get("nome") or "", prof.get("piva") or "", ", ".join(existing_list))
        db.add_log("INFO", "COMPANY", f"Aggiunto nuovo alias aziendale: '{new_alias}'.", documento_id=payload.doc_id)

    updated_doc = None
    if payload.doc_id:
        doc = db.get_document_detail(int(payload.doc_id))
        if doc and not doc.get("is_deleted") and not doc.get("is_locked"):
            new_prof = db.get_company_profile()
            ok_comp, comp_reason = check_recipient_matches_company(
                str(doc.get("destinatario_nome") or ""),
                str(doc.get("destinatario_piva") or ""),
                profile=new_prof,
                active_rules=list_rules(only_active=True),
            )
            if ok_comp and str(doc.get("stato") or "").upper() == "DA_REVISIONARE":
                tipo_d = str(doc.get("tipo_documento") or "").upper()
                squad = doc.get("squadratura")
                remaining_reasons = _strip_recipient_mismatch_reasons(str(doc.get("motivo_revisione") or ""))
                if remaining_reasons:
                    next_stato = "DA_REVISIONARE"
                    next_motivo = " | ".join(remaining_reasons)
                elif tipo_d not in ("DA_REVISIONARE", "CONTO_VISIONE"):
                    if squad is not None and float(squad) > SQUARING_TOLERANCE_EUR and tipo_d not in ("OFFERTA", "PREVENTIVO", "LISTINO"):
                        next_stato = "SQUADRATURA"
                        next_motivo = f"Squadratura di {float(squad):.2f} €."
                    else:
                        next_stato = "OK"
                        next_motivo = ""
                else:
                    next_stato = "DA_REVISIONARE"
                    next_motivo = " | ".join(remaining_reasons)
                with db.get_conn() as conn:
                    conn.execute(
                        "UPDATE documenti SET stato = ?, motivo_revisione = ?, updated_at = datetime('now', 'localtime') WHERE id = ?",
                        (next_stato, next_motivo, int(payload.doc_id)),
                    )
            updated_doc = db.get_document_detail(int(payload.doc_id))
            _ = comp_reason
        elif doc:
            updated_doc = doc

    return {
        "ok": True,
        "alias_added": new_alias,
        "company_profile": db.get_company_profile(),
        "document": updated_doc,
        "message": f"Alias '{new_alias}' aggiunto al profilo aziendale.",
    }


@router.post("/settings/company/aliases", dependencies=[Depends(verify_local_mutation)])
def api_gen_aliases(payload: CompanyPayload) -> Dict[str, Any]:
    return {"ok": True, "aliases": generate_company_aliases(payload.azienda_nome)}


@router.post("/settings/sync-folder", dependencies=[Depends(verify_local_mutation)])
def api_set_sync_folder(payload: SyncFolderPayload) -> Any:
    clean = str(payload.sync_folder or "").strip()
    if clean:
        err = sync_routes._validate_sync_folder_path(clean, mode="legacy")
        if err:
            return JSONResponse(status_code=400, content={"ok": False, "detail": err})
    folder = set_sync_folder(clean)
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


_SECRET_REDACT_RE = re.compile(r"(AIza[0-9A-Za-z\-_]{20,}|sk-[0-9A-Za-z]{16,}|ghp_[0-9A-Za-z]{20,})")


def _sanitize_diag_text(raw: str, active_api_key: str = "") -> str:
    txt = str(raw or "")
    if active_api_key and len(active_api_key) >= 8:
        txt = txt.replace(active_api_key, "[REDACTED]")
    return _SECRET_REDACT_RE.sub("[REDACTED]", txt)


@router.get("/diagnostics")
def api_diagnostics() -> Dict[str, Any]:
    """Report diagnostico pronto da copiare per supporto: garantito zero API Key e zero password."""
    active_key, key_src = get_effective_api_key()
    st = api_status()
    counts = st["counts"]
    q_counts = st["queue_counts"]
    sync_st = st["sync_status"] or {}

    recent_issues: List[Dict[str, Any]] = []
    for lg in db.list_logs(limit=250):
        if str(lg.get("livello") or "").upper() in ("ERROR", "WARN"):
            recent_issues.append(
                {
                    "created_at": lg.get("created_at") or "",
                    "livello": lg.get("livello") or "",
                    "modulo": lg.get("modulo") or "",
                    "messaggio": _sanitize_diag_text(str(lg.get("messaggio") or ""), active_key),
                }
            )
            if len(recent_issues) >= 20:
                break

    lines = [
        f"=== DIAGNOSTICA {APP_NAME} v{APP_VERSION} ===",
        f"Data report: {time.strftime('%Y-%m-%d %H:%M:%S')}",
        f"Schema DB: v{SCHEMA_VERSION} | Modalità rete: {st['network_mode']}",
        f"Sorgente API Key: {key_src} (valore MAI incluso)",
        f"Modelli Flash: {', '.join(st['models_flash']) or 'N/D'}",
        f"Modelli PRO: {', '.join(st['models_pro']) or 'N/D'}",
        f"Auto PRO su squadratura: {'SI' if st['ai_auto_pro_on_squaring'] else 'NO'} | Scarta fogli bianchi: {'SI' if st['discard_blank_default'] else 'NO'}",
        f"Soglia blocchi grandi: {st['large_batch_max_pages']} pag / {st['large_batch_max_mb']} MB",
        f"Sync 2 PC: {'ATTIVO' if sync_st.get('configured') else 'NON CONFIGURATO'} — {_sanitize_diag_text(sync_st.get('message') or '', active_key)}",
        f"Ultimo backup locale: {st['last_backup_at'] or 'N/D'}",
        (
            f"Documenti: tot={counts['total']} | OK={counts['ok']} | SQUADRATURA={counts['squadratura']} | "
            f"DA_REVISIONARE={counts['da_revisionare']} | DDT_CIECO={counts['ddt_cieco']} | SCARTATI={counts['scartati']}"
        ),
        (
            f"Coda: in_coda={q_counts.get('in_coda', 0)} | in_elab={q_counts.get('in_elaborazione', 0)} | "
            f"completati={q_counts.get('completati', 0)} | errori={q_counts.get('errori', 0)}"
        ),
        "",
        f"--- Ultimi {len(recent_issues)} avvisi/errori (WARN/ERROR) ---",
    ]
    if recent_issues:
        for item in recent_issues:
            lines.append(f"[{item['created_at']}] [{item['livello']}] [{item['modulo']}] {item['messaggio']}")
    else:
        lines.append("Nessun avviso o errore registrato.")

    diag_text = _sanitize_diag_text("\n".join(lines), active_key)
    return {
        "ok": True,
        "version": APP_VERSION,
        "schema_version": SCHEMA_VERSION,
        "api_key_source": key_src,
        "counts": counts,
        "queue_counts": q_counts,
        "recent_issues": recent_issues,
        "text": diag_text,
    }


@router.get("/logs")
def api_logs(
    livello: Optional[str] = Query(default=None),
    modulo: Optional[str] = Query(default=None),
    q: Optional[str] = Query(default=None),
    limit: int = Query(default=200),
) -> Dict[str, Any]:
    return {"ok": True, "logs": db.list_logs(livello=livello, modulo=modulo, q=q, limit=limit)}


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
def api_db_reset(payload: ResetDbPayload) -> Any:
    if not payload.confirm:
        return JSONResponse(
            status_code=400,
            content={"ok": False, "detail": "Conferma esplicitamente il reset dell'archivio (confirm=true)."},
        )
    res = db.reset_database(include_rules=payload.include_rules, include_settings=payload.include_settings)
    if payload.include_settings:
        sync_routes._clear_vault_cache()
    return res


DEFAULT_SECONDARY_TYPES_POLICY: Dict[str, str] = {
    "CONTO_VISIONE": "DA_REVISIONARE",
    "OFFERTA": "ARCHIVIA",
    "PREVENTIVO": "ARCHIVIA",
    "LISTINO": "ARCHIVIA",
    "TRASFERIMENTO_INTERNO": "ARCHIVIA",
    "ALLEGATO_COLLO": "ARCHIVIA",
}

ALLOWED_SECONDARY_ACTIONS = ("DA_REVISIONARE", "ARCHIVIA", "SCARTA")


class SecondaryTypesPolicyPayload(BaseModel):
    policies: Dict[str, str] = Field(default_factory=dict)


class UiPreferencesPayload(BaseModel):
    shortcut_profile: Optional[str] = None
    show_technical: Optional[bool] = None
    show_sidebar_clock: Optional[bool] = None
    font_family: Optional[str] = None
    text_case_mode: Optional[str] = None


class LocalizationPayload(BaseModel):
    date_format: Optional[str] = None
    number_format: Optional[str] = None
    text_case_mode: Optional[str] = None


ALLOWED_DATE_FORMATS = ("DD/MM/YYYY", "DD/MM/YY", "YYYY-MM-DD", "MM/DD/YYYY")
ALLOWED_NUMBER_FORMATS = ("IT", "CH", "US")
ALLOWED_FONT_FAMILIES = ("modern", "classic", "readable", "tech")
ALLOWED_SHORTCUT_PROFILES = ("danea", "standard")
ALLOWED_TEXT_CASES = ("original", "upper")


@router.get("/settings/ui-preferences")
def api_get_ui_preferences() -> Dict[str, Any]:
    return {
        "ok": True,
        "shortcut_profile": db.get_setting("shortcut_profile") or "danea",
        "show_technical": (db.get_setting("ui_show_technical") or "0") == "1",
        "show_sidebar_clock": (db.get_setting("ui_show_sidebar_clock") or "1") != "0",
        "font_family": db.get_setting("ui_font_family") or "modern",
        "text_case_mode": db.get_setting("text_case_mode") or "original",
    }


@router.post("/settings/ui-preferences", dependencies=[Depends(verify_local_mutation)])
def api_save_ui_preferences(payload: UiPreferencesPayload) -> Dict[str, Any]:
    if payload.shortcut_profile is not None:
        sp = str(payload.shortcut_profile).strip().lower()
        if sp in ALLOWED_SHORTCUT_PROFILES:
            db.set_setting("shortcut_profile", sp)
    if payload.show_technical is not None:
        db.set_setting("ui_show_technical", "1" if payload.show_technical else "0")
    if payload.show_sidebar_clock is not None:
        db.set_setting("ui_show_sidebar_clock", "1" if payload.show_sidebar_clock else "0")
    if payload.font_family is not None:
        ff = str(payload.font_family).strip().lower()
        if ff in ALLOWED_FONT_FAMILIES:
            db.set_setting("ui_font_family", ff)
    if payload.text_case_mode is not None:
        tc = str(payload.text_case_mode).strip().lower()
        if tc in ALLOWED_TEXT_CASES:
            db.set_setting("text_case_mode", tc)
    return api_get_ui_preferences()


@router.get("/settings/localization")
def api_get_localization() -> Dict[str, Any]:
    return {
        "ok": True,
        "date_format": db.get_setting("locale_date_format") or "DD/MM/YYYY",
        "number_format": db.get_setting("locale_number_format") or "IT",
        "text_case_mode": db.get_setting("text_case_mode") or "original",
        "allowed_date_formats": list(ALLOWED_DATE_FORMATS),
        "allowed_number_formats": list(ALLOWED_NUMBER_FORMATS),
        "allowed_text_cases": list(ALLOWED_TEXT_CASES),
    }


@router.post("/settings/localization", dependencies=[Depends(verify_local_mutation)])
def api_save_localization(payload: LocalizationPayload) -> Dict[str, Any]:
    if payload.date_format is not None:
        df = str(payload.date_format).strip().upper()
        if df in ALLOWED_DATE_FORMATS:
            db.set_setting("locale_date_format", df)
    if payload.number_format is not None:
        nf = str(payload.number_format).strip().upper()
        if nf in ALLOWED_NUMBER_FORMATS:
            db.set_setting("locale_number_format", nf)
    if payload.text_case_mode is not None:
        tc = str(payload.text_case_mode).strip().lower()
        if tc in ALLOWED_TEXT_CASES:
            db.set_setting("text_case_mode", tc)
    return api_get_localization()


class FatturaPAPreviewPayload(BaseModel):
    mode: Optional[str] = None
    custom_xsl: Optional[str] = None
    clear_custom_xsl: bool = False


@router.post("/settings/fatturapa-preview", dependencies=[Depends(verify_local_mutation)])
def api_save_fatturapa_preview(payload: FatturaPAPreviewPayload) -> Dict[str, Any]:
    if payload.clear_custom_xsl:
        db.set_setting("fatturapa_custom_xsl", "")
    elif payload.custom_xsl is not None:
        try:
            validated = validate_custom_xsl(payload.custom_xsl)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        db.set_setting("fatturapa_custom_xsl", validated)
    if payload.mode is not None:
        m = str(payload.mode).strip().upper()
        if m not in VALID_PREVIEW_MODES:
            raise HTTPException(status_code=400, detail="Modello anteprima FatturaPA non valido.")
        db.set_setting("fatturapa_preview_mode", m)
    return {
        "ok": True,
        "mode": (db.get_setting("fatturapa_preview_mode") or "STANDARD").strip().upper(),
        "has_custom_xsl": bool((db.get_setting("fatturapa_custom_xsl") or "").strip()),
    }


@router.get("/settings/secondary-types")
def api_get_secondary_types() -> Dict[str, Any]:
    import json as _json

    raw = db.get_setting("secondary_types_policy_json")
    merged = dict(DEFAULT_SECONDARY_TYPES_POLICY)
    if raw:
        try:
            loaded = _json.loads(raw)
            if isinstance(loaded, dict):
                for k, v in loaded.items():
                    ku = str(k).upper().strip()
                    vu = str(v).upper().strip()
                    if ku in merged and vu in ALLOWED_SECONDARY_ACTIONS:
                        merged[ku] = vu
        except Exception:
            pass
    return {"ok": True, "policies": merged, "allowed_actions": list(ALLOWED_SECONDARY_ACTIONS)}


@router.post("/settings/secondary-types", dependencies=[Depends(verify_local_mutation)])
def api_save_secondary_types(payload: SecondaryTypesPolicyPayload) -> Dict[str, Any]:
    import json as _json

    merged = dict(DEFAULT_SECONDARY_TYPES_POLICY)
    for k, v in (payload.policies or {}).items():
        ku = str(k).upper().strip()
        vu = str(v).upper().strip()
        if ku in merged and vu in ALLOWED_SECONDARY_ACTIONS:
            merged[ku] = vu
    db.set_setting("secondary_types_policy_json", _json.dumps(merged, ensure_ascii=False))
    return {"ok": True, "policies": merged}


@router.post("/shutdown", dependencies=[Depends(verify_local_mutation)])
def api_shutdown() -> JSONResponse:
    db.add_log("WARN", "SERVER", "Arresto richiesto da interfaccia.")

    def _terminate() -> None:
        os.kill(os.getpid(), signal.SIGTERM)

    threading.Timer(0.4, _terminate).start()
    return JSONResponse({"ok": True, "message": "Arresto in corso..."})
