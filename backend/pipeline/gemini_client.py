"""Client Gemini Flash/Pro con modelli ufficiali reali, gestione adattiva 429/404 e gate locale obbligatorio."""

import json
import re
import threading
import time
from typing import Any, Dict, List, Optional, Set, Tuple

from google import genai
from google.genai import types

from backend.pipeline.pdf_splitter import PreparedDocumentGroup
from backend.pipeline.prompts import (
    EstrazioneMultipla,
    build_extraction_prompt,
    parse_gemini_payload,
    parse_json_obj_safe,
)
from backend.storage.database import add_log, get_setting, set_setting
from backend.storage.secrets_dpapi import get_effective_api_key

FLASH_MODEL_CANDIDATES: List[str] = [
    "gemini-2.5-flash",
    "gemini-2.5-flash-lite",
    "gemini-2.0-flash",
]

PRO_MODEL_CANDIDATES: List[str] = [
    "gemini-2.5-pro",
    "gemini-2.5-flash",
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
        return max(0.0, _MODEL_COOLDOWN_UNTIL.get(model_name, 0.0) - time.time())


def clear_session_model_caches() -> None:
    """Pulisce le cache di sessione dei modelli (es. dopo cambio API Key o cambio elenco modelli)."""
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
    return _parse_retry_delay_seconds(err_s, default_s=0.0) > 65.0


def _is_rate_limit_per_minute_error(err_s: str) -> bool:
    u = (err_s or "").upper()
    if "429" not in u and "RESOURCE_EXHAUSTED" not in u:
        return False
    if _is_daily_quota_error(err_s):
        return False
    return any(tok in u for tok in ("PERMINUTE", "PER MINUTE", "RETRYDELAY", "RETRY IN ", "EXCEEDED YOUR CURRENT QUOTA"))


def _is_transient_error(err_s: str) -> bool:
    u = (err_s or "").upper()
    return any(tok in u for tok in ("503", "UNAVAILABLE", "504", "DEADLINE_EXCEEDED", "429", "RESOURCE_EXHAUSTED"))


_UNSUITABLE_MODEL_TOKENS = (
    "embedding",
    "imagen",
    "image",
    "veo",
    "tts",
    "audio",
    "live",
    "aqa",
    "omni",
    "robotics",
    "computer-use",
    "deep-research",
)


def _is_suitable_doc_model(name: str) -> bool:
    low = (name or "").strip().lower()
    if not low.startswith("gemini-"):
        return False
    return not any(tok in low for tok in _UNSUITABLE_MODEL_TOKENS)


def _model_sort_key(name: str) -> Tuple[int, int, Tuple[int, ...], str]:
    """Ordina prima i modelli stabili (no preview/exp), poi versione numerica decrescente, poi standard prima di lite."""
    low = (name or "").strip().lower()
    is_stable = 1 if ("preview" not in low and "exp" not in low) else 0
    is_not_lite = 1 if "lite" not in low else 0
    m = re.search(r"gemini-(\d+)(?:\.(\d+))?", low)
    ver = (int(m.group(1)), int(m.group(2) or 0)) if m else (0, 0)
    return (is_stable, ver[0], (ver[1], is_not_lite), low)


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
        if not _is_suitable_doc_model(item):
            continue
        if low not in seen:
            seen.add(low)
            out.append(item)
    return out or list(fallback)


def get_configured_ai_models() -> Dict[str, List[str]]:
    """Restituisce l'elenco ordinato dei modelli Gemini Flash e Pro configurati."""
    raw_flash = get_setting("ai_models_flash")
    raw_pro = get_setting("ai_models_pro")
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
    """Salva gli elenchi dei modelli Flash/Pro e azzera la cache di sessione."""
    flash_list = _parse_models_list(flash_models, FLASH_MODEL_CANDIDATES)
    pro_list = _parse_models_list(pro_models, PRO_MODEL_CANDIDATES)
    set_setting("ai_models_flash", json.dumps(flash_list, ensure_ascii=False))
    set_setting("ai_models_pro", json.dumps(pro_list, ensure_ascii=False))
    clear_session_model_caches()
    return {"flash": flash_list, "pro": pro_list}


def _prune_and_persist_dead_model(model_name: str, reason: str = "404 NOT_FOUND") -> None:
    target = (model_name or "").strip().lower()
    if not target:
        return
    cfg = get_configured_ai_models()
    orig_flash, orig_pro = list(cfg["flash"]), list(cfg["pro"])
    new_flash = [m for m in orig_flash if m.strip().lower() != target]
    new_pro = [m for m in orig_pro if m.strip().lower() != target]
    if len(new_flash) == len(orig_flash) and len(new_pro) == len(orig_pro):
        return
    final_flash = new_flash or list(FLASH_MODEL_CANDIDATES)
    final_pro = new_pro or list(PRO_MODEL_CANDIDATES)
    set_setting("ai_models_flash", json.dumps(final_flash, ensure_ascii=False))
    set_setting("ai_models_pro", json.dumps(final_pro, ensure_ascii=False))
    add_log("WARN", "AI_MODELS", f"Rimosso modello non disponibile '{model_name}' ({reason}).")


def discover_google_models() -> Dict[str, List[str]]:
    """Interroga l'API Google Gemini per rilevare i modelli Flash e Pro realmente attivi sull'account."""
    api_key, _src = get_effective_api_key()
    if not api_key:
        raise RuntimeError("API Key Gemini non configurata.")
    client = genai.Client(api_key=api_key, http_options={"timeout": 20000})
    found: List[str] = []
    for m in client.models.list():
        name = str(getattr(m, "name", "") or "").replace("models/", "").strip()
        if not _is_suitable_doc_model(name):
            continue
        found.append(name)
    unique_found = _parse_models_list(sorted(set(found), key=_model_sort_key, reverse=True), [])
    flash_found = [m for m in unique_found if "flash" in m.lower()]
    pro_found = [m for m in unique_found if "pro" in m.lower()] or list(flash_found)
    return {
        "all": unique_found,
        "flash": flash_found[:6] if flash_found else list(FLASH_MODEL_CANDIDATES),
        "pro": pro_found[:4] if pro_found else list(PRO_MODEL_CANDIDATES),
    }


def _generate_text_json(prompt: str, force_pro: bool = False) -> Tuple[Dict[str, Any], str]:
    api_key, _src = get_effective_api_key()
    if not api_key:
        raise RuntimeError("API Key Gemini non configurata.")
    cfg_models = get_configured_ai_models()
    candidates = cfg_models["pro"] if force_pro else cfg_models["flash"]
    skip_models = _get_session_dead_models()
    ordered_models = [m for m in candidates if m not in skip_models]
    if not ordered_models:
        raise RuntimeError(
            "Tutti i modelli Gemini configurati risultano temporaneamente esauriti o non disponibili in questa sessione."
        )
    client = genai.Client(api_key=api_key, http_options={"timeout": 45000})
    last_err: Optional[Exception] = None
    any_cooldown = False

    for model_name in ordered_models:
        rem = _get_model_cooldown_remaining(model_name)
        if rem > 0 and len(ordered_models) > 1:
            any_cooldown = True
            continue
        if rem > 0:
            time.sleep(min(rem + 1.0, 65.0))
        try:
            cfg = types.GenerateContentConfig(temperature=0.1, response_mime_type="application/json")
            resp = client.models.generate_content(model=model_name, contents=[prompt], config=cfg)
            return parse_json_obj_safe(getattr(resp, "text", "") or "{}"), model_name
        except Exception as exc:
            last_err = exc
            err_s = str(exc)
            if "404" in err_s or "NOT_FOUND" in err_s:
                _mark_dead_model(model_name)
                _prune_and_persist_dead_model(model_name, "404 NOT_FOUND")
            elif _is_daily_quota_error(err_s):
                _mark_quota_dead_model(model_name)
            elif _is_rate_limit_per_minute_error(err_s):
                _set_model_cooldown(model_name, _parse_retry_delay_seconds(err_s, 20.0) + 1.0)
    if last_err is None and any_cooldown:
        raise RuntimeError("Tutti i modelli Gemini sono in pausa temporanea per limite al minuto. Riprova tra poco.")
    raise RuntimeError(f"Chiamata Gemini JSON fallita: {last_err}")


def is_auto_pro_on_squaring_enabled() -> bool:
    """Indica se l'utente ha attivato nelle Impostazioni il passaggio automatico a Gemini PRO sulle SQUADRATURE."""
    val = get_setting("ai_auto_pro_on_squaring", "0").strip().lower()
    return val in ("1", "true", "yes", "si", "on")


def extract_pdf_with_gemini(
    pdf_bytes: bytes,
    force_pro: bool = False,
    templates_block: Optional[str] = None,
    free_reading: bool = False,
) -> Tuple[EstrazioneMultipla, str, float]:
    """Invia un PDF a Gemini Flash (o Pro) con prompt template mirato o lettura libera e fallback automatico."""
    api_key, _src = get_effective_api_key()
    if not api_key:
        raise RuntimeError("API Key Gemini non configurata. Apri Impostazioni e inserisci la chiave.")

    cfg_models = get_configured_ai_models()
    candidates = list(cfg_models["pro"] if force_pro else cfg_models["flash"])
    skip_models = _get_session_dead_models()
    ordered_models = [m for m in candidates if m not in skip_models]
    if not ordered_models:
        raise RuntimeError(
            "Quota esaurita o modelli Gemini non disponibili in questa sessione. Riprova più tardi o verifica Impostazioni AI."
        )
    prompt = build_extraction_prompt(templates_block=templates_block, free_reading=free_reading)
    client = genai.Client(api_key=api_key, http_options={"timeout": 45000})

    last_err: Optional[Exception] = None
    start = time.time()
    tried_auto_discovery = False

    for round_idx in range(2):
        any_cooldown = False
        min_wait = 999.0
        all_404 = True

        for model_name in ordered_models:
            if _is_model_excluded_in_session(model_name):
                continue
            rem = _get_model_cooldown_remaining(model_name)
            if rem > 0:
                any_cooldown = True
                min_wait = min(min_wait, rem)
                all_404 = False
                continue

            for use_schema in (True, False):
                max_attempts = 2 if use_schema else 1
                for attempt in range(1, max_attempts + 1):
                    try:
                        cfg = types.GenerateContentConfig(
                            temperature=0.0,
                            response_mime_type="application/json",
                            response_schema=EstrazioneMultipla if use_schema else None,
                        )
                        resp = client.models.generate_content(
                            model=model_name,
                            contents=[types.Part.from_bytes(data=pdf_bytes, mime_type="application/pdf"), prompt],
                            config=cfg,
                        )
                        parsed = parse_gemini_payload(getattr(resp, "text", "") or "")
                        return parsed, model_name, round(time.time() - start, 2)
                    except Exception as exc:
                        last_err = exc
                        err_s = str(exc)
                        add_log("WARN", "AI", f"Modello {model_name} (tentativo {attempt}/{max_attempts}) fallito: {err_s[:280]}")
                        if "404" in err_s or "NOT_FOUND" in err_s:
                            _mark_dead_model(model_name)
                            _prune_and_persist_dead_model(model_name, "404 NOT_FOUND")
                            break
                        all_404 = False
                        if _is_daily_quota_error(err_s):
                            _mark_quota_dead_model(model_name)
                            break
                        if _is_rate_limit_per_minute_error(err_s):
                            delay = _parse_retry_delay_seconds(err_s, 20.0) + 1.0
                            _set_model_cooldown(model_name, delay)
                            any_cooldown = True
                            min_wait = min(min_wait, delay)
                            break
                        if _is_transient_error(err_s) and attempt < max_attempts:
                            time.sleep(min(2.5, 1.5 * attempt))
                            continue
                        break
                if _is_model_excluded_in_session(model_name) or _get_model_cooldown_remaining(model_name) > 0:
                    break

        if round_idx == 0 and all_404 and not tried_auto_discovery:
            tried_auto_discovery = True
            try:
                discovered = discover_google_models()
                fresh = discovered["pro"] if force_pro else discovered["flash"]
                fresh_alive = [m for m in fresh if not _is_model_excluded_in_session(m)]
                if fresh_alive:
                    set_configured_ai_models(discovered["flash"], discovered["pro"])
                    ordered_models = fresh_alive
                    add_log("INFO", "AI_MODELS", f"Auto-discovery attivato dopo 404: nuovi candidati {ordered_models}.")
                    continue
            except Exception as exc:
                add_log("WARN", "AI_MODELS", f"Auto-discovery modelli fallito: {exc}")

        if round_idx == 0 and any_cooldown and min_wait < 90.0:
            wait_s = min(min_wait + 1.0, 65.0)
            add_log("INFO", "AI", f"Attesa automatica di {wait_s:.1f}s per rate limit PerMinute...")
            time.sleep(wait_s)
            continue
        break

    raise RuntimeError(f"Estrazione AI fallita su tutti i modelli: {last_err}")


def extract_prepared_group_with_flash(
    group: PreparedDocumentGroup,
    force_pro: bool = False,
    templates_block: Optional[str] = None,
    free_reading: bool = False,
) -> Tuple[EstrazioneMultipla, str, float]:
    """Gate obbligatorio (Regola 5): invia a Gemini Flash SOLO gruppi che hanno superato la scrematura locale."""
    if group.is_duplicate:
        raise ValueError(f"Invio AI bloccato: gruppo duplicato (SHA-256 {group.sha256[:12]}).")
    if not group.needs_ai:
        raise ValueError(f"Invio AI bloccato: gruppo marcato needs_ai=False ({group.note}).")
    if not group.pdf_bytes:
        raise ValueError("Invio AI bloccato: contenuto PDF vuoto.")
    return extract_pdf_with_gemini(
        group.pdf_bytes,
        force_pro=force_pro,
        templates_block=templates_block,
        free_reading=free_reading,
    )


def propose_template_from_pdf(pdf_bytes: bytes, fornitore_hint: str = "", tipo_hint: str = "DDT") -> Tuple[Dict[str, Any], str]:
    """Propone una bozza leggibile e strutturata di template colonne a partire da un PDF campione."""
    api_key, _src = get_effective_api_key()
    if not api_key:
        raise RuntimeError("API Key Gemini non configurata.")
    cfg_models = get_configured_ai_models()
    ordered_models = [m for m in (cfg_models["flash"] + cfg_models["pro"]) if not _is_model_excluded_in_session(m)]
    prompt = (
        "Analizza la struttura visiva di questo documento (italiano o europeo) e proponi una bozza di TEMPLATE DI ESTRAZIONE.\n"
        f"Suggerimento fornitore: '{fornitore_hint}', tipo: '{tipo_hint}'.\n"
        "IMPORTANTE: in 'parole_riconoscimento' inserisci SOLO parole univoche del fornitore (ragione sociale, marchio, P.IVA o dominio web) — "
        "NON inserire MAI parole generiche come Fattura, DDT, Bolla, Italia, SRL, SPA, IVA, Totale, Ordine.\n"
        "Rispondi SOLO in JSON valido: "
        "{\"fornitore_label\": \"...\", \"fornitore_key\": \"SIGLA\", \"tipo_documento\": \"DDT\", "
        "\"variante\": \"DEFAULT\", \"area_fiscale\": \"IT\", \"parole_riconoscimento\": \"NOME_FORNITORE, PIVA\", "
        "\"schema_colonne\": [{\"colonna\": \"...\", \"campo\": \"...\", \"nota\": \"...\"}], \"istruzioni_ai\": \"...\"}"
    )
    from backend.pipeline.template_selector import sanitize_recognition_keywords

    client = genai.Client(api_key=api_key, http_options={"timeout": 45000})
    last_err: Optional[Exception] = None
    for model_name in ordered_models or FLASH_MODEL_CANDIDATES:
        rem = _get_model_cooldown_remaining(model_name)
        if rem > 0 and len(ordered_models) > 1:
            continue
        try:
            cfg = types.GenerateContentConfig(temperature=0.1, response_mime_type="application/json")
            resp = client.models.generate_content(
                model=model_name,
                contents=[types.Part.from_bytes(data=pdf_bytes, mime_type="application/pdf"), prompt],
                config=cfg,
            )
            parsed = parse_json_obj_safe(getattr(resp, "text", "") or "{}")
            if isinstance(parsed, dict) and "parole_riconoscimento" in parsed:
                parsed["parole_riconoscimento"] = sanitize_recognition_keywords(
                    str(parsed.get("parole_riconoscimento") or ""),
                    fornitore_label=str(parsed.get("fornitore_label") or fornitore_hint or ""),
                )
            return parsed, model_name
        except Exception as exc:
            last_err = exc
            err_s = str(exc)
            if "404" in err_s or "NOT_FOUND" in err_s:
                _mark_dead_model(model_name)
                _prune_and_persist_dead_model(model_name, "404 NOT_FOUND")
            elif _is_daily_quota_error(err_s):
                _mark_quota_dead_model(model_name)
            elif _is_rate_limit_per_minute_error(err_s):
                _set_model_cooldown(model_name, _parse_retry_delay_seconds(err_s, 20.0) + 1.0)
    raise RuntimeError(f"Proposta template AI fallita: {last_err}")


def analyze_document_gaps_with_gemini(doc: Dict[str, Any]) -> Tuple[Dict[str, Any], str]:
    """Analizza con Gemini Pro lacune e squadrature di un documento già archiviato."""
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
        "imponibile": doc.get("imponibile"),
        "squadratura": doc.get("squadratura"),
        "stato": doc.get("stato"),
        "motivo_revisione": doc.get("motivo_revisione"),
        "righe_sample": (doc.get("righe") or [])[:20],
    }
    prompt = (
        "Sei un revisore esperto di DDT e fatture italiane. Analizza il documento e restituisci SOLO JSON valido:\n"
        "{\"sintesi\": \"...\", \"lacune\": [\"...\"], \"suggerimenti\": [\"...\"], \"regola_consigliata\": \"...\", "
        "\"regola_proposta\": null oppure {\"nome\": \"...\", \"attiva\": true, \"priorita\": 50, "
        "\"ambito\": \"CLASSIFICAZIONE\", \"pattern_match\": \"...\", \"is_regex\": false, "
        "\"azione_tipo\": \"SET_TIPO_DOCUMENTO\", \"azione_valore\": \"DA_REVISIONARE\"}}\n"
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
    """Assistente regole dichiarative via Gemini Flash (zero codice/eval)."""
    ctx = None
    if doc_context:
        ctx = {
            "id": doc_context.get("id"),
            "tipo_documento": doc_context.get("tipo_documento"),
            "fornitore": doc_context.get("fornitore"),
            "numero_ddt": doc_context.get("numero_ddt"),
            "stato": doc_context.get("stato"),
            "motivo_revisione": doc_context.get("motivo_revisione"),
        }
    prompt = (
        "Sei l'assistente per le regole dichiarative di Archivio Documenti Pro. NON generare mai codice Python.\n"
        "Rispondi SOLO in JSON valido: {\"reply\": \"...\", \"proposed_rule\": null oppure "
        "{\"nome\": \"...\", \"attiva\": true, \"priorita\": 50, \"ambito\": \"CLASSIFICAZIONE\", "
        "\"pattern_match\": \"...\", \"is_regex\": false, \"azione_tipo\": \"SET_TIPO_DOCUMENTO\", \"azione_valore\": \"...\"}}\n"
        f"CONTESTO: {json.dumps(ctx, ensure_ascii=False)}\n"
        f"STORICO: {json.dumps((history or [])[-6:], ensure_ascii=False)}\n"
        f"RICHIESTA: {user_message}"
    )
    data, model_used = _generate_text_json(prompt, force_pro=False)
    reply = str(data.get("reply") or "Analisi completata.")
    prop = data.get("proposed_rule")
    if isinstance(prop, dict) and str(prop.get("pattern_match") or "").strip():
        return prop, reply, model_used
    return None, reply, model_used
