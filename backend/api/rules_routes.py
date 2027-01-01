"""Rotte API per regole di automazione (con versioning/rollback) e template fornitore."""

from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field

from backend.api.security import verify_local_mutation
from backend.domain import rules_engine
from backend.pipeline.gemini_client import propose_rule_with_gemini
from backend.storage import database as db

router = APIRouter(prefix="/api", tags=["rules-templates"])


class RulePayload(BaseModel):
    nome: str = "Regola senza nome"
    attiva: bool = True
    priorita: int = 50
    ambito: str = "CLASSIFICAZIONE"
    pattern_match: str
    is_regex: bool = False
    azione_tipo: str = "SET_TIPO_DOCUMENTO"
    azione_valore: str = "DA_REVISIONARE"
    motivo: str = "Salvataggio da UI"


class RuleChatPayload(BaseModel):
    message: str
    doc_id: Optional[int] = None
    history: List[Dict[str, str]] = Field(default_factory=list)


class TemplatePayload(BaseModel):
    fornitore_key: str = ""
    fornitore_label: str = ""
    tipo_documento: str = "DDT"
    variante: str = "DEFAULT"
    attivo: bool = True
    area_fiscale: str = "IT"
    parole_riconoscimento: str = ""
    schema_colonne: List[Dict[str, Any]] = Field(default_factory=list)
    istruzioni_ai: str = ""
    approvato: bool = True
    estrai_codice_metel: bool = False
    arrotondamento_modo: str = "TOTALE_RIGA"
    arrotondamento_decimali: int = 4


@router.get("/rules")
def api_list_rules(only_active: bool = Query(default=False)) -> Dict[str, Any]:
    return {"ok": True, "rules": rules_engine.list_rules(only_active=only_active)}


@router.post("/rules", dependencies=[Depends(verify_local_mutation)])
def api_create_rule(payload: RulePayload) -> Dict[str, Any]:
    try:
        rule = rules_engine.create_rule(payload.model_dump(), motivo=payload.motivo)
        return {"ok": True, "rule": rule}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.put("/rules/{rule_id}", dependencies=[Depends(verify_local_mutation)])
def api_update_rule(rule_id: int, payload: Dict[str, Any]) -> Dict[str, Any]:
    try:
        updated = rules_engine.update_rule(rule_id, payload, motivo=str(payload.get("motivo") or "Modifica UI"))
    except ValueError as exc:
        msg = str(exc)
        status = 409 if "duplicat" in msg.lower() else 400
        raise HTTPException(status_code=status, detail=msg) from exc
    if not updated:
        raise HTTPException(status_code=404, detail="Regola non trovata.")
    return {"ok": True, "rule": updated}


@router.delete("/rules/{rule_id}", dependencies=[Depends(verify_local_mutation)])
def api_delete_rule(rule_id: int) -> Dict[str, Any]:
    if not rules_engine.delete_rule(rule_id):
        raise HTTPException(status_code=404, detail="Regola non trovata.")
    return {"ok": True, "deleted_id": rule_id}


@router.get("/rules/{rule_id}/versions")
def api_rule_versions(rule_id: int) -> Dict[str, Any]:
    return {"ok": True, "versions": rules_engine.get_rule_versions(regola_id=rule_id)}


@router.post("/rules/{rule_id}/rollback/{version_id}", dependencies=[Depends(verify_local_mutation)])
def api_rule_rollback(rule_id: int, version_id: int) -> Dict[str, Any]:
    res = rules_engine.rollback_rule(rule_id, version_id)
    if not res:
        raise HTTPException(status_code=404, detail="Versione regola non trovata.")
    return {"ok": True, "rule": res}


@router.post("/rules/chat-propose", dependencies=[Depends(verify_local_mutation)])
def api_rules_chat_propose(payload: RuleChatPayload) -> Dict[str, Any]:
    doc_ctx = db.get_document_detail(payload.doc_id) if payload.doc_id else None
    try:
        prop, reply, model_used = propose_rule_with_gemini(payload.message, doc_context=doc_ctx, history=payload.history)
        return {"ok": True, "model": model_used, "reply": reply, "proposed_rule": prop}
    except Exception:
        prop, reply = rules_engine.propose_rule_from_chat(payload.message, doc_context=doc_ctx)
        return {"ok": True, "model": "LOCALE", "reply": reply, "proposed_rule": prop}


@router.get("/templates")
def api_list_templates(only_approved: bool = Query(default=False)) -> Dict[str, Any]:
    return {"ok": True, "templates": db.list_templates(only_approved=only_approved)}


@router.post("/templates", dependencies=[Depends(verify_local_mutation)])
def api_templates_save(payload: TemplatePayload) -> Dict[str, Any]:
    try:
        saved = db.upsert_template(payload.model_dump())
        return {"ok": True, "template": saved}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/templates/{template_id}/toggle", dependencies=[Depends(verify_local_mutation)])
def api_templates_toggle(template_id: int) -> Dict[str, Any]:
    updated = db.toggle_template_active(template_id)
    if not updated:
        raise HTTPException(status_code=404, detail="Template non trovato.")
    return {"ok": True, "template": updated}


@router.delete("/templates/{template_id}", dependencies=[Depends(verify_local_mutation)])
def api_templates_delete(template_id: int) -> Dict[str, Any]:
    if not db.delete_template(template_id):
        raise HTTPException(status_code=404, detail="Template non trovato.")
    return {"ok": True, "deleted_id": template_id}
