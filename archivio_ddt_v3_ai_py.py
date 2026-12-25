"""
Archivio Documenti Pro v3.1.6 — archivio_ddt_v3_ai.py
Integrazione Gemini AI con cifratura DPAPI su Windows, profilo/alias aziendali,
cache 404 per sessione, gestione adattiva 429 (PerMinute cooldown/retryDelay vs PerDay skip),
retry su 503/504/429, fallback JSON non-schema, parser Pydantic resiliente,
template fornitore Human-in-the-Loop, auto-mappatura campi PDF e assistente regole AI.
"""

import base64
import ctypes
import json
import os
import re
import threading
import time
from typing import Any, Dict, List, Optional, Set, Tuple

from google import genai
from google.genai import types
from pydantic import BaseModel, Field, field_validator

from archivio_ddt_v3_database import add_log, get_conn, list_rules, list_templates

FLASH_MODEL_CANDIDATES: List[str] = [
    "gemini-3.5-flash-lite",
    "gemini-3.8-flash",
]

PRO_MODEL_CANDIDATES: List[str] = [
    "gemini-3.8-flash",
    "gemini-3.5-flash-lite",
]

_DEAD_MODELS_SESSION: Set[str] = set()
_QUOTA_DEAD_MODELS_SESSION: Set[str] = set()
_MODEL_COOLDOWN_UNTIL: Dict[str, float] = {}
_AI_SESSION_LOCK = threading.Lock()


def _mark_dead_model(model_name: str) -> None:
    with _AI_SESSION_LOCK:
        _DEAD_MODELS_SESSION.add(model_name)


def _mark_quota_dead_model(model_name: str) -> None:
    with _AI_SESSION_LOCK:
        _QUOTA_DEAD_MODELS_SESSION.add(model_name)


def _set_model_cooldown(model_name: str, delay_seconds: float) -> None:
    with _AI_SESSION_LOCK:
        _MODEL_COOLDOWN_UNTIL[model_name] = time.time() + max(1.0, float(delay_seconds))


def _get_model_cooldown_remaining(model_name: str) -> float:
    with _AI_SESSION_LOCK:
        until = _MODEL_COOLDOWN_UNTIL.get(model_name, 0.0)
        rem = until - time.time()
        return max(0.0, rem)


def _clear_session_model_caches() -> None:
    with _AI_SESSION_LOCK:
        _DEAD_MODELS_SESSION.clear()
        _QUOTA_DEAD_MODELS_SESSION.clear()
        _MODEL_COOLDOWN_UNTIL.clear()


def _get_session_dead_models() -> Set[str]:
    with _AI_SESSION_LOCK:
        return set(_DEAD_MODELS_SESSION) | set(_QUOTA_DEAD_MODELS_SESSION)


def _is_model_excluded_in_session(model_name: str) -> bool:
    with _AI_SESSION_LOCK:
        return model_name in _DEAD_MODELS_SESSION or model_name in _QUOTA_DEAD_MODELS_SESSION


def _parse_retry_delay_seconds(err_s: str, default_s: float = 20.0) -> float:
    if not err_s:
        return default_s
    m = re.search(r"retryDelay['\"]?\s*[:=]\s*['\"]?(\d+(?:\.\d+)?)s?", err_s, re.IGNORECASE)
    if m:
        return max(1.0, float(m.group(1)))
    m2 = re.search(r"retry\s+in\s+(\d+(?:\.\d+)?)s", err_s, re.IGNORECASE)
    if m2:
        return max(1.0, float(m2.group(1)))
    return default_s


def _is_daily_quota_error(err_s: str) -> bool:
    u = (err_s or "").upper()
    if "429" not in u and "RESOURCE_EXHAUSTED" not in u:
        return False
    if "PERDAY" in u or "PER DAY" in u or "DAILY" in u:
        return True
    if "PERMINUTE" in u or "PER MINUTE" in u:
        return False
    delay = _parse_retry_delay_seconds(err_s, default_s=0.0)
    if delay > 65.0:
        return True
    return False


def _is_rate_limit_per_minute_error(err_s: str) -> bool:
    u = (err_s or "").upper()
    if "429" not in u and "RESOURCE_EXHAUSTED" not in u:
        return False
    if _is_daily_quota_error(err_s):
        return False
    if "PERMINUTE" in u or "PER MINUTE" in u or "RETRYDELAY" in u or "RETRY IN " in u:
        return True
    return "EXCEEDED YOUR CURRENT QUOTA" in u


def _parse_models_list(val: Any, fallback: List[str]) -> List[str]:
    if isinstance(val, list):
        items = [str(x or "").strip() for x in val if str(x or "").strip()]
    elif isinstance(val, str):
        items = [x.strip() for x in re.split(r"[,;\n]+", val) if x.strip()]
    else:
        items = []
    seen: Set[str] = set()
    out: List[str] = []
    for item in items:
        low = item.lower()
        if low not in seen:
            seen.add(low)
            out.append(item)
    return out or list(fallback)


def get_configured_ai_models() -> Dict[str, List[str]]:
    raw_flash = _get_setting("ai_models_flash")
    raw_pro = _get_setting("ai_models_pro")
    flash_list = list(FLASH_MODEL_CANDIDATES)
    pro_list = list(PRO_MODEL_CANDIDATES)
    if raw_flash:
        try:
            flash_list = _parse_models_list(json.loads(raw_flash), FLASH_MODEL_CANDIDATES)
        except Exception:
            flash_list = _parse_models_list(raw_flash, FLASH_MODEL_CANDIDATES)
    if raw_pro:
        try:
            pro_list = _parse_models_list(json.loads(raw_pro), PRO_MODEL_CANDIDATES)
        except Exception:
            pro_list = _parse_models_list(raw_pro, PRO_MODEL_CANDIDATES)
    return {"flash": flash_list, "pro": pro_list}


def set_configured_ai_models(flash_models: Any, pro_models: Any) -> Dict[str, List[str]]:
    flash_list = _parse_models_list(flash_models, FLASH_MODEL_CANDIDATES)
    pro_list = _parse_models_list(pro_models, PRO_MODEL_CANDIDATES)
    _set_setting("ai_models_flash", json.dumps(flash_list, ensure_ascii=False))
    _set_setting("ai_models_pro", json.dumps(pro_list, ensure_ascii=False))
    _clear_session_model_caches()
    return {"flash": flash_list, "pro": pro_list}


def _prune_and_persist_dead_model(model_name: str, reason: str = "404 NOT_FOUND") -> None:
    target = (model_name or "").strip().lower()
    if not target:
        return
    cfg = get_configured_ai_models()
    orig_flash = list(cfg["flash"])
    orig_pro = list(cfg["pro"])
    new_flash = [m for m in orig_flash if m.strip().lower() != target]
    new_pro = [m for m in orig_pro if m.strip().lower() != target]

    changed = (len(new_flash) != len(orig_flash)) or (len(new_pro) != len(orig_pro))
    if not changed:
        return

    final_flash = new_flash or list(FLASH_MODEL_CANDIDATES)
    final_pro = new_pro or list(PRO_MODEL_CANDIDATES)
    _set_setting("ai_models_flash", json.dumps(final_flash, ensure_ascii=False))
    _set_setting("ai_models_pro", json.dumps(final_pro, ensure_ascii=False))
    add_log(
        "WARN",
        "AI_MODELS",
        (
            f"Rimosso automaticamente modello '{model_name}' ({reason}) dagli elenchi salvati. "
            f"Flash: {orig_flash} -> {final_flash} | Pro: {orig_pro} -> {final_pro}"
        ),
    )


def discover_google_models() -> Dict[str, List[str]]:
    api_key, _src = get_effective_api_key()
    if not api_key:
        raise RuntimeError("API Key Gemini non configurata.")
    client = genai.Client(api_key=api_key, http_options={"timeout": 20000})
    found: List[str] = []
    for m in client.models.list():
        name = str(getattr(m, "name", "") or "").replace("models/", "").strip()
        if not name or not name.startswith("gemini-"):
            continue
        lower = name.lower()
        if any(skip in lower for skip in ("embedding", "imagen", "veo", "tts", "audio", "live", "aqa")):
            continue
        found.append(name)
    unique_found = _parse_models_list(sorted(set(found), reverse=True), [])
    flash_found = [m for m in unique_found if "flash" in m.lower()]
    pro_found = [m for m in unique_found if "pro" in m.lower()]
    if not pro_found:
        pro_found = list(flash_found)
    return {
        "all": unique_found,
        "flash": flash_found or list(FLASH_MODEL_CANDIDATES),
        "pro": (pro_found[:4] if pro_found else list(PRO_MODEL_CANDIDATES)),
    }


class RigaEstratta(BaseModel):
    codice_articolo: str = Field(default="")
    codice_bobina: str = Field(default="")
    descrizione: str = Field(default="")
    unita_misura: str = Field(default="")
    quantita: float = Field(default=0.0)
    moltiplicatore: float = Field(default=1.0)
    prezzo_unitario: float = Field(default=0.0)
    sconti: str = Field(default="0")
    prezzo_netto: float = Field(default=0.0)
    importo_dichiarato: Optional[float] = Field(default=None)
    aliquota_iva: Optional[float] = Field(default=None)
    note_riga: str = Field(default="")

    @field_validator("codice_articolo", "codice_bobina", "descrizione", "unita_misura", "sconti", "note_riga", mode="before")
    @classmethod
    def _coerce_str_field(cls, v: Any, info: Any) -> str:
        default = "0" if getattr(info, "field_name", "") == "sconti" else ""
        if v is None:
            return default
        if isinstance(v, dict):
            for key in ("codice", "nome", "valore", "testo", "descrizione"):
                if v.get(key):
                    return str(v[key]).strip()
            return json.dumps(v, ensure_ascii=False)
        s = str(v).strip()
        return s if s else default

    @field_validator("quantita", "moltiplicatore", "prezzo_unitario", "prezzo_netto", mode="before")
    @classmethod
    def _coerce_float_default(cls, v: Any, info: Any) -> float:
        default = 1.0 if getattr(info, "field_name", "") == "moltiplicatore" else 0.0
        if v is None or v == "":
            return default
        if isinstance(v, (int, float)):
            return float(v)
        if isinstance(v, dict):
            for key in ("valore", "importo", "quantita", "prezzo"):
                if v.get(key) is not None:
                    return cls._coerce_float_default(v[key], info)
            return default
        s = str(v).strip().replace("€", "").replace(" ", "")
        if "," in s and "." in s:
            s = s.replace(".", "").replace(",", ".")
        else:
            s = s.replace(",", ".")
        m = re.search(r"-?\d+(?:\.\d+)?", s)
        return float(m.group(0)) if m else default

    @field_validator("importo_dichiarato", "aliquota_iva", mode="before")
    @classmethod
    def _coerce_optional_float(cls, v: Any) -> Optional[float]:
        if v is None or v == "":
            return None
        if isinstance(v, (int, float)):
            return float(v)
        if isinstance(v, dict):
            for key in ("valore", "importo", "aliquota"):
                if v.get(key) is not None:
                    return cls._coerce_optional_float(v[key])
            return None
        s = str(v).strip().replace("%", "").replace("€", "").replace(" ", "")
        if "," in s and "." in s:
            s = s.replace(".", "").replace(",", ".")
        else:
            s = s.replace(",", ".")
        m = re.search(r"-?\d+(?:\.\d+)?", s)
        return float(m.group(0)) if m else None


class DocumentoEstratto(BaseModel):
    fornitore: str = Field(default="NON SPECIFICATO")
    destinatario_nome: str = Field(default="")
    destinatario_piva: str = Field(default="")
    tipo_documento: str = Field(default="DDT")
    numero_documento: str = Field(default="NON SPECIFICATO")
    data_documento: str = Field(default="NON SPECIFICATO")
    totale_documento_dichiarato: Optional[float] = Field(default=None)
    imponibile: Optional[float] = Field(default=None)
    iva_importo: Optional[float] = Field(default=None)
    totale_ivato: Optional[float] = Field(default=None)
    data_scadenza: Optional[str] = Field(default=None)
    riferimenti_ddt: Optional[str] = Field(default=None)
    ddt_cieco: bool = Field(default=False)
    ha_pagina_successiva: bool = Field(default=False)
    righe: List[RigaEstratta] = Field(default_factory=list)

    @field_validator("fornitore", "destinatario_nome", "destinatario_piva", "tipo_documento", "numero_documento", "data_documento", mode="before")
    @classmethod
    def _coerce_doc_str(cls, v: Any, info: Any) -> str:
        fallback = {
            "fornitore": "NON SPECIFICATO",
            "numero_documento": "NON SPECIFICATO",
            "data_documento": "NON SPECIFICATO",
            "tipo_documento": "DDT",
        }.get(getattr(info, "field_name", ""), "")
        if v is None:
            return fallback
        if isinstance(v, dict):
            for key in ("ragione_sociale", "nome", "denominazione", "piva", "partita_iva", "numero", "data", "valore"):
                val = v.get(key)
                if isinstance(val, str) and val.strip():
                    return val.strip()
            return fallback
        s = str(v).strip()
        return s or fallback

    @field_validator("totale_documento_dichiarato", "imponibile", "iva_importo", "totale_ivato", mode="before")
    @classmethod
    def _coerce_doc_float(cls, v: Any) -> Optional[float]:
        if v is None or v == "":
            return None
        if isinstance(v, (int, float)):
            return float(v)
        if isinstance(v, dict):
            for key in ("importo", "valore", "totale"):
                if v.get(key) is not None:
                    return cls._coerce_doc_float(v[key])
            return None
        s = str(v).strip().replace("€", "").replace(" ", "")
        if "," in s and "." in s:
            s = s.replace(".", "").replace(",", ".")
        else:
            s = s.replace(",", ".")
        m = re.search(r"-?\d+(?:\.\d+)?", s)
        return float(m.group(0)) if m else None


class EstrazioneMultiplaV3(BaseModel):
    documenti: List[DocumentoEstratto] = Field(default_factory=list)


class _DATA_BLOB(ctypes.Structure):
    _fields_ = [("cbData", ctypes.c_uint32), ("pbData", ctypes.POINTER(ctypes.c_byte))]


def _dpapi_protect(plain: str) -> str:
    data = plain.encode("utf-8")
    if os.name == "nt" and data:
        try:
            in_buf = (ctypes.c_byte * len(data))(*data)
            blob_in = _DATA_BLOB(len(data), in_buf)
            blob_out = _DATA_BLOB()
            if ctypes.windll.crypt32.CryptProtectData(ctypes.byref(blob_in), "ArchivioDDT", None, None, None, 0, ctypes.byref(blob_out)):
                try:
                    raw_out = bytes(blob_out.pbData[: blob_out.cbData])
                    return "dpapi:" + base64.b64encode(raw_out).decode("ascii")
                finally:
                    ctypes.windll.kernel32.LocalFree(blob_out.pbData)
        except Exception as exc:
            add_log("WARN", "DPAPI", f"CryptProtectData fallita, uso fallback b64: {exc}")
    if data:
        add_log("WARN", "DPAPI", "Protezione API Key in fallback b64: chiave non cifrata con DPAPI.")
    return "b64:" + base64.b64encode(data).decode("ascii")


def _dpapi_unprotect(enc: str) -> str:
    if not enc:
        return ""
    if enc.startswith("dpapi:") and os.name == "nt":
        try:
            raw = base64.b64decode(enc[6:].encode("ascii"))
            in_buf = (ctypes.c_byte * len(raw))(*raw)
            blob_in = _DATA_BLOB(len(raw), in_buf)
            blob_out = _DATA_BLOB()
            if ctypes.windll.crypt32.CryptUnprotectData(ctypes.byref(blob_in), None, None, None, None, 0, ctypes.byref(blob_out)):
                try:
                    return bytes(blob_out.pbData[: blob_out.cbData]).decode("utf-8")
                finally:
                    ctypes.windll.kernel32.LocalFree(blob_out.pbData)
        except Exception:
            return ""
    if enc.startswith("b64:"):
        try:
            return base64.b64decode(enc[4:].encode("utf-8")).decode("utf-8")
        except Exception:
            return ""
    return enc


def _get_setting(chiave: str) -> str:
    try:
        with get_conn() as conn:
            row = conn.execute("SELECT valore FROM impostazioni WHERE chiave = ?", (chiave,)).fetchone()
            return str(row["valore"] or "") if row else ""
    except Exception:
        return ""


def _set_setting(chiave: str, valore: str) -> None:
    with get_conn() as conn:
        conn.execute(
            "INSERT INTO impostazioni (chiave, valore) VALUES (?, ?) ON CONFLICT(chiave) DO UPDATE SET valore = excluded.valore",
            (chiave, valore),
        )


def set_api_key_in_db(api_key: str) -> None:
    clean = (api_key or "").strip()
    _set_setting("gemini_api_key_enc", _dpapi_protect(clean) if clean else "")


def get_effective_api_key() -> Tuple[str, str]:
    enc = _get_setting("gemini_api_key_enc")
    if enc:
        dec = _dpapi_unprotect(enc).strip()
        if dec:
            return dec, "DB"
    for env_name in ("GEMINI_API_KEY", "GOOGLE_API_KEY"):
        val = (os.environ.get(env_name) or "").strip()
        if val:
            return val, f"ENV:{env_name}"
    return "", "NONE"


def get_company_profile() -> Dict[str, str]:
    return {
        "nome": _get_setting("azienda_nome").strip(),
        "piva": _get_setting("azienda_piva").strip(),
        "alias": _get_setting("azienda_alias").strip(),
    }


def set_company_profile(nome: str, piva: str, alias: str) -> None:
    _set_setting("azienda_nome", (nome or "").strip())
    _set_setting("azienda_piva", (piva or "").strip())
    _set_setting("azienda_alias", (alias or "").strip())


def generate_company_aliases(nome: str) -> List[str]:
    base = (nome or "").strip()
    if not base:
        return []
    aliases: List[str] = [base]
    cleaned = re.sub(r"\b(S\.?R\.?L\.?S?|S\.?R\.?L\.?|S\.?P\.?A\.?|S\.?N\.?C\.?|S\.?A\.?S\.?)\b", "", base, flags=re.IGNORECASE)
    cleaned = re.sub(r"\s+", " ", cleaned).strip(" ,.-")
    if cleaned and cleaned.lower() != base.lower():
        aliases.append(cleaned)
    tokens = [t for t in re.findall(r"[A-Za-z0-9]{2,}", cleaned or base)]
    if len(tokens) >= 2:
        initials = "".join(t[0].upper() for t in tokens[:4])
        if len(initials) >= 2:
            aliases.append(initials)
    seen: Set[str] = set()
    out: List[str] = []
    for a in aliases:
        k = a.lower()
        if k not in seen:
            seen.add(k)
            out.append(a)
    return out


def _norm_digits(val: str) -> str:
    return re.sub(r"[^0-9]", "", val or "")


def _norm_text_cmp(val: str) -> str:
    return re.sub(r"[^A-Z0-9]", "", (val or "").upper())


def check_recipient_matches_company(dest_nome: str, dest_piva: str, profile: Optional[Dict[str, str]] = None) -> Tuple[bool, str]:
    prof = profile if profile is not None else get_company_profile()
    comp_nome = (prof.get("nome") or "").strip()
    comp_piva = _norm_digits(prof.get("piva") or "")
    aliases = [a.strip() for a in (prof.get("alias") or "").split(",") if a.strip()]

    active_rules = list_rules(only_active=True)
    company_labels = [
        str(r.get("azione_valore") or "Errore intestatario").strip()
        for r in active_rules
        if str(r.get("azione_tipo") or "").upper() == "CHECK_AZIENDA_ETICHETTA"
    ]
    label_suffix = f" ({', '.join(company_labels)})" if company_labels else ""

    if not comp_nome and not comp_piva and not aliases and not company_labels:
        return True, ""

    d_piva = _norm_digits(dest_piva)
    if comp_piva and len(d_piva) == 11:
        if comp_piva == d_piva:
            return True, ""
        return False, f"P.IVA destinatario '{dest_piva}' diversa da azienda '{prof.get('piva')}'{label_suffix}."

    d_cmp = _norm_text_cmp(dest_nome)
    if not d_cmp:
        if company_labels:
            return False, f"Destinatario mancante{label_suffix}."
        return True, ""

    candidates = [comp_nome] + aliases
    for cand in candidates:
        c_cmp = _norm_text_cmp(cand)
        if c_cmp and (c_cmp in d_cmp or d_cmp in c_cmp):
            return True, ""

    if company_labels or comp_nome or comp_piva:
        return False, f"Intestatario '{dest_nome}' non corrisponde a '{comp_nome or 'azienda'}'{label_suffix}."
    return True, ""


def _build_templates_prompt_block() -> str:
    try:
        tpls = list_templates(only_approved=True)
    except Exception:
        return ""
    if not tpls:
        return ""
    lines = ["TEMPLATE FORNITORI APPROVATI (applica quello corrispondente al documento):"]
    for t in tpls[:12]:
        label = str(t.get("fornitore_label") or t.get("fornitore_key") or "").strip()
        tipo = str(t.get("tipo_documento") or "DDT").strip()
        instr = str(t.get("istruzioni_ai") or "").strip()
        if label and instr:
            lines.append(f"- [{label} | {tipo}]: {instr}")
    return "\n".join(lines) if len(lines) > 1 else ""


def _normalize_doc_dict(raw_doc: Dict[str, Any]) -> Dict[str, Any]:
    doc = dict(raw_doc)
    for src_key, name_key, piva_key in (
        ("fornitore", "fornitore", "fornitore_piva"),
        ("destinatario", "destinatario_nome", "destinatario_piva"),
        ("cliente", "destinatario_nome", "destinatario_piva"),
    ):
        val = doc.get(src_key)
        if isinstance(val, dict):
            nome = val.get("ragione_sociale") or val.get("nome") or val.get("denominazione") or doc.get(name_key) or ""
            piva = val.get("partita_iva") or val.get("piva") or val.get("vat") or doc.get(piva_key) or ""
            doc[name_key] = nome
            if piva_key == "destinatario_piva" and piva and not doc.get("destinatario_piva"):
                doc["destinatario_piva"] = piva
    return doc


def _parse_gemini_payload(raw_text: str) -> EstrazioneMultiplaV3:
    cleaned = (raw_text or "").strip()
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```[a-zA-Z]*\s*", "", cleaned)
        cleaned = re.sub(r"\s*```$", "", cleaned).strip()
    try:
        return EstrazioneMultiplaV3.model_validate_json(cleaned)
    except Exception:
        data = json.loads(cleaned)
        if isinstance(data, dict) and "documenti" in data:
            docs = [_normalize_doc_dict(x) for x in (data.get("documenti") or []) if isinstance(x, dict)]
            return EstrazioneMultiplaV3.model_validate({"documenti": docs})
        if isinstance(data, list):
            docs = [_normalize_doc_dict(x) for x in data if isinstance(x, dict)]
            return EstrazioneMultiplaV3(documenti=[DocumentoEstratto.model_validate(x) for x in docs])
        if isinstance(data, dict):
            return EstrazioneMultiplaV3(documenti=[DocumentoEstratto.model_validate(_normalize_doc_dict(data))])
        raise


def _parse_json_obj_safe(raw_text: str) -> Dict[str, Any]:
    cleaned = (raw_text or "").strip()
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```[a-zA-Z]*\s*", "", cleaned)
        cleaned = re.sub(r"\s*```$", "", cleaned).strip()
    data = json.loads(cleaned)
    return data if isinstance(data, dict) else {"reply": cleaned}


def _is_transient_error(err_s: str) -> bool:
    u = err_s.upper()
    return any(tok in u for tok in ("503", "UNAVAILABLE", "504", "DEADLINE_EXCEEDED", "429", "RESOURCE_EXHAUSTED"))


def _generate_text_json(prompt: str, force_pro: bool = False) -> Tuple[Dict[str, Any], str]:
    api_key, _src = get_effective_api_key()
    if not api_key:
        raise RuntimeError("API Key Gemini non configurata.")
    cfg_models = get_configured_ai_models()
    candidates = cfg_models["pro"] if force_pro else cfg_models["flash"]
    skip_models = _get_session_dead_models()
    ordered_models = [m for m in candidates if m not in skip_models] or list(candidates)
    client = genai.Client(api_key=api_key, http_options={"timeout": 45000})
    last_err: Optional[Exception] = None
    for model_name in ordered_models:
        rem = _get_model_cooldown_remaining(model_name)
        if rem > 0 and len(ordered_models) > 1:
            continue
        if rem > 0:
            time.sleep(min(rem + 1.0, 65.0))
        try:
            cfg = types.GenerateContentConfig(temperature=0.1, response_mime_type="application/json")
            resp = client.models.generate_content(model=model_name, contents=[prompt], config=cfg)
            return _parse_json_obj_safe(getattr(resp, "text", "") or "{}"), model_name
        except Exception as exc:
            last_err = exc
            err_s = str(exc)
            if "404" in err_s or "NOT_FOUND" in err_s:
                _mark_dead_model(model_name)
                _prune_and_persist_dead_model(model_name, "404 NOT_FOUND")
            elif _is_daily_quota_error(err_s):
                _mark_quota_dead_model(model_name)
                add_log("WARN", "AI", f"Modello {model_name} in skip sessione per quota giornaliera esaurita (PerDay).")
            elif _is_rate_limit_per_minute_error(err_s):
                delay = _parse_retry_delay_seconds(err_s, default_s=20.0)
                _set_model_cooldown(model_name, delay + 1.0)
                add_log("WARN", "AI", f"Modello {model_name} in cooldown {delay:.1f}s per rate limit (PerMinute).")
            continue
    raise RuntimeError(f"Chiamata Gemini JSON fallita: {last_err}")


def extract_pdf_with_gemini(pdf_bytes: bytes, force_pro: bool = False) -> Tuple[EstrazioneMultiplaV3, str, float]:
    api_key, _src = get_effective_api_key()
    if not api_key:
        raise RuntimeError("API Key Gemini non configurata. Apri Impostazioni e inserisci la chiave.")

    cfg_models = get_configured_ai_models()
    candidates = cfg_models["pro"] if force_pro else cfg_models["flash"]
    skip_models = _get_session_dead_models()
    ordered_models = [m for m in candidates if m not in skip_models] or list(candidates)

    templates_block = _build_templates_prompt_block()
    prompt = (
        "Estrai tutti i documenti fiscali/logistici presenti in questo PDF in formato JSON conforme a "
        "{\"documenti\": [{\"fornitore\": \"\", \"destinatario_nome\": \"\", \"destinatario_piva\": \"\", "
        "\"tipo_documento\": \"DDT\", \"numero_documento\": \"\", \"data_documento\": \"\", "
        "\"totale_documento_dichiarato\": null, \"imponibile\": null, \"iva_importo\": null, "
        "\"totale_ivato\": null, \"data_scadenza\": null, \"riferimenti_ddt\": null, "
        "\"ddt_cieco\": false, \"ha_pagina_successiva\": false, \"righe\": [{\"codice_articolo\": \"\", "
        "\"codice_bobina\": \"\", \"descrizione\": \"\", \"unita_misura\": \"\", \"quantita\": 0, "
        "\"moltiplicatore\": 1, \"prezzo_unitario\": 0, \"sconti\": \"0\", \"prezzo_netto\": 0, "
        "\"importo_dichiarato\": null, \"aliquota_iva\": null, \"note_riga\": \"\"}]}]}. "
        "Usa sempre stringhe per fornitore e destinatario_nome. "
        "REGOLE CRITICHE DI ESTRAZIONE: "
        "1) Se un prezzo è espresso nel formato 'prezzo/moltiplicatore' (es. colonna 'Prezzo/molt': '2,374/100' o '2374,2857/1000,\\n0'), "
        "la parte a sinistra della barra '/' va in prezzo_unitario e la parte a destra (/1, /10, /100, /1000, /10000) va "
        "ESCLUSIVAMENTE in moltiplicatore come inverso del divisore (/1 -> 1.0, /10 -> 0.1, /100 -> 0.01, /1000 -> 0.001, /10000 -> 0.0001) "
        "e MAI nel campo 'sconti'. Valuta 'moltiplicatore' RIGOROSAMENTE RIGA PER RIGA. "
        "2) CAMPO 'sconti': se la colonna sconti non è popolata (vuota, null o '-'), valorizzala SEMPRE esplicitamente a '0'. "
        "Non inserire MAI nel campo 'sconti' i divisori di 'Prezzo/molt' (10, 100, 1000, 10000) né l'aliquota IVA ('C. Iva', es. 22). "
        "3) CAMPO 'codice_bobina': ad oggi il codice bobina è SOLO NUMERICO ed è univoco per ogni riga articolo. "
        "Se presente nella riga articolo oppure in una riga sottostante priva di quantità/prezzo, associalo alla riga articolo precedente. "
        "IGNORA eventuali codici imballo/collo/scatola di formato 2 lettere + numeri (NON sono codici bobina e NON vanno estratti). "
        "4) PAGINE 2+ SENZA INTESTAZIONE COLONNE: nei DDT multipagina la seconda pagina può non ripetere i nomi delle colonne; "
        "mantieni rigorosamente la stessa sequenza e posizione di colonne della pagina 1. "
        "5) Se sul documento compaiono sia totale imponibile sia totale ivato, valorizza sempre 'imponibile', "
        "'iva_importo' e 'totale_ivato' separatamente, e usa l'imponibile come 'totale_documento_dichiarato'. "
        "6) NON inserire MAI l'aliquota IVA (es. 22, 10, 4, 22%) nei campi 'prezzo_unitario', 'prezzo_netto' o 'sconti': "
        "va SOLO in 'aliquota_iva'. Se la riga non espone prezzi (DDT cieco), lascia 'prezzo_unitario' = 0 e 'prezzo_netto' = 0. "
        "7) CLASSIFICAZIONE TIPO DOCUMENTO (REVISIONE B): NON usare MAI 'DDT' come valore di fallback se sul documento "
        "mancano intestazione DDT/Bolla/Documento di Trasporto o causale di trasporto. Se è un preventivo/offerta/listino "
        "o un documento privo di riferimenti DDT, classifica come 'PREVENTIVO', 'OFFERTA' o 'DA_REVISIONARE'."
    )
    if templates_block:
        prompt = prompt + "\n\n" + templates_block

    client = genai.Client(api_key=api_key, http_options={"timeout": 45000})
    last_err: Optional[Exception] = None
    start = time.time()

    for round_idx in range(2):
        any_cooldown = False
        min_wait = 999.0
        for model_name in ordered_models:
            if _is_model_excluded_in_session(model_name):
                continue
            rem = _get_model_cooldown_remaining(model_name)
            if rem > 0:
                any_cooldown = True
                min_wait = min(min_wait, rem)
                continue

            for use_schema in (True, False):
                max_attempts = 3 if use_schema else 1
                for attempt in range(1, max_attempts + 1):
                    try:
                        cfg = types.GenerateContentConfig(
                            temperature=0.0,
                            response_mime_type="application/json",
                            response_schema=EstrazioneMultiplaV3 if use_schema else None,
                        )
                        resp = client.models.generate_content(
                            model=model_name,
                            contents=[
                                types.Part.from_bytes(data=pdf_bytes, mime_type="application/pdf"),
                                prompt,
                            ],
                            config=cfg,
                        )
                        raw_txt = getattr(resp, "text", "") or ""
                        parsed = _parse_gemini_payload(raw_txt)
                        elapsed = round(time.time() - start, 2)
                        return parsed, model_name, elapsed
                    except Exception as exc:
                        last_err = exc
                        err_s = str(exc)
                        add_log("WARN", "AI", f"Modello {model_name} (tentativo {attempt}/{max_attempts}) fallito: {err_s[:300]}")
                        if "404" in err_s or "NOT_FOUND" in err_s:
                            _mark_dead_model(model_name)
                            _prune_and_persist_dead_model(model_name, "404 NOT_FOUND")
                            break
                        if _is_daily_quota_error(err_s):
                            _mark_quota_dead_model(model_name)
                            add_log("WARN", "AI", f"Modello {model_name} messo in skip per quota giornaliera esaurita (PerDay).")
                            break
                        if _is_rate_limit_per_minute_error(err_s):
                            delay = _parse_retry_delay_seconds(err_s, default_s=20.0)
                            _set_model_cooldown(model_name, delay + 1.0)
                            any_cooldown = True
                            min_wait = min(min_wait, delay + 1.0)
                            add_log("WARN", "AI", f"Modello {model_name} in cooldown {delay + 1.0:.1f}s per rate limit (PerMinute).")
                            break
                        if _is_transient_error(err_s) and attempt < max_attempts:
                            time.sleep(min(6.0, 2.0 * attempt))
                            continue
                        break
                if _is_model_excluded_in_session(model_name) or _get_model_cooldown_remaining(model_name) > 0:
                    break

        if round_idx == 0 and any_cooldown and min_wait < 90.0:
            wait_s = min(min_wait + 1.0, 65.0)
            add_log("INFO", "AI", f"Attesa automatica di {wait_s:.1f}s per ripristino rate limit PerMinute...")
            time.sleep(wait_s)
            continue
        break

    raise RuntimeError(f"Estrazione AI fallita su tutti i modelli: {last_err}")


def propose_template_from_pdf(pdf_bytes: bytes, fornitore_hint: str = "", tipo_hint: str = "DDT") -> Tuple[Dict[str, Any], str]:
    api_key, _src = get_effective_api_key()
    if not api_key:
        raise RuntimeError("API Key Gemini non configurata.")
    cfg_models = get_configured_ai_models()
    candidates = cfg_models["flash"] + cfg_models["pro"]
    skip_models = _get_session_dead_models()
    ordered_models = [m for m in candidates if m not in skip_models] or list(candidates)

    prompt = (
        "Analizza la struttura visiva di questo documento commerciale/logistico italiano e proponi "
        "una bozza di TEMPLATE DI ESTRAZIONE che l'utente confermerà manualmente.\n"
        f"Suggerimento fornitore: '{fornitore_hint}', tipo: '{tipo_hint}'.\n"
        "Rispondi SOLO in JSON valido con questo schema:\n"
        "{\"fornitore_label\": \"...\", \"fornitore_key\": \"SIGLA_BREVE\", \"tipo_documento\": \"DDT\", "
        "\"schema_colonne\": [{\"colonna\": \"Nome intestazione reale\", \"campo\": \"codice_articolo|descrizione|codice_bobina|unita_misura|quantita|prezzo_unitario|moltiplicatore|sconti|aliquota_iva|importo_dichiarato\", \"nota\": \"...\"}], "
        "\"istruzioni_ai\": \"Istruzioni compatte sulla sequenza esatta delle colonne, eventuali a-capo, righe bobina, barcode o codici cliente da non confondere con P.IVA.\"}"
    )
    client = genai.Client(api_key=api_key, http_options={"timeout": 45000})
    last_err: Optional[Exception] = None
    for model_name in ordered_models:
        try:
            cfg = types.GenerateContentConfig(temperature=0.1, response_mime_type="application/json")
            resp = client.models.generate_content(
                model=model_name,
                contents=[types.Part.from_bytes(data=pdf_bytes, mime_type="application/pdf"), prompt],
                config=cfg,
            )
            data = _parse_json_obj_safe(getattr(resp, "text", "") or "{}")
            return data, model_name
        except Exception as exc:
            last_err = exc
            continue
    raise RuntimeError(f"Proposta template AI fallita: {last_err}")


def analyze_document_gaps_with_gemini(doc: Dict[str, Any]) -> Tuple[Dict[str, Any], str]:
    summary_payload = {
        "id": doc.get("id"),
        "tipo_documento": doc.get("tipo_documento"),
        "fornitore": doc.get("fornitore"),
        "destinatario_nome": doc.get("destinatario_nome"),
        "destinatario_piva": doc.get("destinatario_piva"),
        "numero_ddt": doc.get("numero_ddt"),
        "data_ddt": doc.get("data_ddt"),
        "totale_calcolato": doc.get("totale_calcolato"),
        "totale_dichiarato": doc.get("totale_dichiarato"),
        "squadratura": doc.get("squadratura"),
        "stato": doc.get("stato"),
        "motivo_revisione": doc.get("motivo_revisione"),
        "righe_count": len(doc.get("righe") or []),
        "righe_sample": (doc.get("righe") or [])[:20],
    }
    prompt = (
        "Sei un revisore esperto di DDT e fatture italiane. Analizza il seguente documento estratto e restituisci "
        "un'analisi MOLTO DETTAGLIATA campo per campo: lacune precise, incongruenze numeriche (prezzi, sconti, netto, quantità, totali), "
        "suggerimenti operativi passo-passo e, se utile, una regola dichiarativa applicabile subito.\n"
        "Rispondi SOLO in JSON valido con questo schema:\n"
        "{\"sintesi\": \"...\", \"lacune\": [\"...\"], \"suggerimenti\": [\"...\"], \"regola_consigliata\": \"...\", "
        "\"regola_proposta\": null oppure {\"nome\": \"...\", \"attiva\": true, \"priorita\": 50, "
        "\"ambito\": \"CLASSIFICAZIONE\", \"pattern_match\": \"...\", \"is_regex\": false, "
        "\"azione_tipo\": \"SET_TIPO_DOCUMENTO\", \"azione_valore\": \"DDT\"}}\n"
        f"DOCUMENTO:\n{json.dumps(summary_payload, ensure_ascii=False)}"
    )
    data, model_used = _generate_text_json(prompt, force_pro=True)
    reg_prop = data.get("regola_proposta")
    if not (isinstance(reg_prop, dict) and str(reg_prop.get("pattern_match") or "").strip()):
        reg_prop = None
    return {
        "sintesi": str(data.get("sintesi") or "Analisi completata."),
        "lacune": [str(x) for x in (data.get("lacune") or [])],
        "suggerimenti": [str(x) for x in (data.get("suggerimenti") or [])],
        "regola_consigliata": str(data.get("regola_consigliata") or ""),
        "regola_proposta": reg_prop,
    }, model_used


def propose_rule_with_gemini(
    user_message: str,
    doc_context: Optional[Dict[str, Any]] = None,
    history: Optional[List[Dict[str, str]]] = None,
) -> Tuple[Optional[Dict[str, Any]], str, str]:
    ctx = None
    if doc_context:
        ctx = {
            "id": doc_context.get("id"),
            "tipo_documento": doc_context.get("tipo_documento"),
            "fornitore": doc_context.get("fornitore"),
            "destinatario_nome": doc_context.get("destinatario_nome"),
            "numero_ddt": doc_context.get("numero_ddt"),
            "stato": doc_context.get("stato"),
            "motivo_revisione": doc_context.get("motivo_revisione"),
            "righe_count": len(doc_context.get("righe") or []),
        }
    hist_tail = (history or [])[-6:]
    prompt = (
        "Sei l'assistente per le regole dichiarative di Archivio Documenti Pro. "
        "NON generare mai codice Python o eval/exec. Puoi proporre al massimo una regola dichiarativa con:\n"
        "- ambito: 'CLASSIFICAZIONE' o 'VALIDAZIONE_AZIENDA'\n"
        "- azione_tipo: 'SET_TIPO_DOCUMENTO', 'SKIP_TO_REVIEW', 'CHECK_AZIENDA_ETICHETTA', 'SET_DIVISORE'\n"
        "- azione_valore: es. 'DDT', 'FATTURA', 'NOTA_CREDITO', 'BOLLA_RESO', 'OFFERTA', 'PREVENTIVO', 'DA_REVISIONARE'\n"
        "Rispondi SOLO in JSON valido:\n"
        "{\"reply\": \"spiegazione concisa in italiano\", \"proposed_rule\": null oppure "
        "{\"nome\": \"...\", \"attiva\": true, \"priorita\": 50, \"ambito\": \"CLASSIFICAZIONE\", "
        "\"pattern_match\": \"...\", \"is_regex\": false, \"azione_tipo\": \"SET_TIPO_DOCUMENTO\", \"azione_valore\": \"DDT\"}}\n"
        f"CONTESTO_DOC: {json.dumps(ctx, ensure_ascii=False)}\n"
        f"STORICO: {json.dumps(hist_tail, ensure_ascii=False)}\n"
        f"RICHIESTA_UTENTE: {user_message}"
    )
    data, model_used = _generate_text_json(prompt, force_pro=False)
    reply = str(data.get("reply") or "Analisi completata.")
    prop = data.get("proposed_rule")
    if isinstance(prop, dict) and str(prop.get("pattern_match") or "").strip():
        return prop, reply, model_used
    return None, reply, model_used