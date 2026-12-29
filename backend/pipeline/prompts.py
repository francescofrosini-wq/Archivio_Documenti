"""Schemi Pydantic resilienti, prompt strutturati e parser JSON per l'estrazione Gemini."""

import json
import re
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field, field_validator

from backend.storage.database import list_templates


class RigaEstratta(BaseModel):
    """Singola riga articolo restituita da Gemini."""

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
        s = s.replace(".", "").replace(",", ".") if ("," in s and "." in s) else s.replace(",", ".")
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
        s = s.replace(".", "").replace(",", ".") if ("," in s and "." in s) else s.replace(",", ".")
        m = re.search(r"-?\d+(?:\.\d+)?", s)
        return float(m.group(0)) if m else None


class DocumentoEstratto(BaseModel):
    """Documento estratto da Gemini (Regola 4: nessun fallback automatico su DDT)."""

    fornitore: str = Field(default="NON SPECIFICATO")
    destinatario_nome: str = Field(default="")
    destinatario_piva: str = Field(default="")
    tipo_documento: str = Field(default="DA_REVISIONARE")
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
    valuta: str = Field(default="EUR")
    area_fiscale: str = Field(default="IT")
    qualita_scansione: str = Field(default="BUONA")
    nota_scansione: str = Field(default="")
    nota_a_mano: str = Field(default="")
    evidenza_trasporto: str = Field(default="")
    righe: List[RigaEstratta] = Field(default_factory=list)

    @field_validator(
        "fornitore", "destinatario_nome", "destinatario_piva", "tipo_documento",
        "numero_documento", "data_documento", "valuta", "area_fiscale",
        "qualita_scansione", "nota_scansione", "nota_a_mano", "evidenza_trasporto",
        mode="before",
    )
    @classmethod
    def _coerce_doc_str(cls, v: Any, info: Any) -> str:
        fallback = {
            "fornitore": "NON SPECIFICATO",
            "numero_documento": "NON SPECIFICATO",
            "data_documento": "NON SPECIFICATO",
            "tipo_documento": "DA_REVISIONARE",
            "valuta": "EUR",
            "area_fiscale": "IT",
            "qualita_scansione": "BUONA",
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
        s = s.replace(".", "").replace(",", ".") if ("," in s and "." in s) else s.replace(",", ".")
        m = re.search(r"-?\d+(?:\.\d+)?", s)
        return float(m.group(0)) if m else None


class EstrazioneMultipla(BaseModel):
    """Contenitore di uno o più documenti estratti dallo stesso PDF."""

    documenti: List[DocumentoEstratto] = Field(default_factory=list)


def build_templates_prompt_block(selected_templates: Optional[List[Dict[str, Any]]] = None) -> str:
    """Costruisce il blocco testuale con i template selezionati (o attivi/approvati senza vecchio limite fisso a 12)."""
    try:
        tpls = selected_templates if selected_templates is not None else list_templates(only_approved=True, only_active=True)
    except Exception:
        return ""
    if not tpls:
        return ""
    lines = ["TEMPLATE FORNITORI APPROVATI (applica quello corrispondente al documento):"]
    for t in tpls:
        label = str(t.get("fornitore_label") or t.get("fornitore_key") or "").strip()
        tipo = str(t.get("tipo_documento") or "DDT").strip()
        variante = str(t.get("variante") or "DEFAULT").strip()
        instr = str(t.get("istruzioni_ai") or "").strip()
        if label and instr:
            var_tag = f" | {variante}" if variante and variante != "DEFAULT" else ""
            lines.append(f"- [{label} | {tipo}{var_tag}]: {instr}")
    return "\n".join(lines) if len(lines) > 1 else ""


def build_extraction_prompt(templates_block: Optional[str] = None, free_reading: bool = False) -> str:
    """Costruisce il prompt di estrazione allineato alle Regole inviolabili 1–4 + campi UE/qualità/note a mano."""
    tpl = "" if free_reading else (templates_block if templates_block is not None else build_templates_prompt_block())
    prompt = (
        "Estrai tutti i documenti fiscali/logistici presenti in questo PDF in formato JSON conforme a "
        "{\"documenti\": [{\"fornitore\": \"\", \"destinatario_nome\": \"\", \"destinatario_piva\": \"\", "
        "\"tipo_documento\": \"DA_REVISIONARE\", \"numero_documento\": \"\", \"data_documento\": \"\", "
        "\"totale_documento_dichiarato\": null, \"imponibile\": null, \"iva_importo\": null, "
        "\"totale_ivato\": null, \"data_scadenza\": null, \"riferimenti_ddt\": null, "
        "\"ddt_cieco\": false, \"ha_pagina_successiva\": false, \"valuta\": \"EUR\", \"area_fiscale\": \"IT\", "
        "\"qualita_scansione\": \"BUONA\", \"nota_scansione\": \"\", \"nota_a_mano\": \"\", \"evidenza_trasporto\": \"\", "
        "\"righe\": [{\"codice_articolo\": \"\", \"codice_bobina\": \"\", \"descrizione\": \"\", "
        "\"unita_misura\": \"\", \"quantita\": 0, \"moltiplicatore\": 1, \"prezzo_unitario\": 0, "
        "\"sconti\": \"0\", \"prezzo_netto\": 0, \"importo_dichiarato\": null, \"aliquota_iva\": null, "
        "\"note_riga\": \"\"}]}]}. "
        "Usa sempre stringhe per fornitore e destinatario_nome. "
        "REGOLE CRITICHE DI ESTRAZIONE: "
        "1) Se un prezzo è nel formato 'prezzo/moltiplicatore' (es. '2,374/100' o '2374,2857/1000,0'), "
        "la parte sinistra va in prezzo_unitario e il divisore (/10->0.1, /100->0.01, /1000->0.001, /10000->0.0001) "
        "va ESCLUSIVAMENTE in moltiplicatore e MAI in 'sconti'. Valuta moltiplicatore RIGA PER RIGA. "
        "2) CAMPO 'sconti': se vuoto, null o '-', valorizzalo SEMPRE a '0'. Mai mettere in 'sconti' i divisori "
        "Prezzo/molt né l'aliquota IVA ('C. Iva', es. 22). "
        "3) CAMPO 'codice_bobina': SOLO NUMERICO e univoco per riga articolo. IGNORA codici imballo/collo/scatola "
        "di formato 2 lettere + numeri (es. AB12345). "
        "4) PAGINE 2+ SENZA INTESTAZIONE COLONNE: mantieni rigorosamente la stessa sequenza di colonne della pagina 1. "
        "5) Valorizza 'imponibile', 'iva_importo' e 'totale_ivato' separatamente e usa l'imponibile come riferimento. "
        "6) NON inserire MAI l'aliquota IVA in prezzo_unitario, prezzo_netto o sconti. "
        "7) CLASSIFICAZIONE TIPO DOCUMENTO: NON usare MAI 'DDT' come fallback in assenza di chiari riferimenti di trasporto. "
        "In caso di dubbio usa 'DA_REVISIONARE' (o 'FATTURA', 'NOTA_CREDITO', 'BOLLA_RESO', 'CONTO_VISIONE', 'OFFERTA', 'PREVENTIVO', 'LISTINO'). "
        "8) VALUTA E AREA FISCALE: rileva la valuta (EUR, USD, GBP, CHF...) e l'area fiscale del fornitore (IT, UE, EXTRA_UE). "
        "9) QUALITÀ E NOTE A MANO: valuta qualita_scansione (BUONA, SCARSA, ILLEGGIBILE) con eventuale nota_scansione, "
        "e se sul bordo del foglio ci sono scritte a matita/penna (es. nome cliente/cantiere) riportale in nota_a_mano. "
        "10) COMPLETEZZA RIGHE (OBBLIGATORIO): estrai SEMPRE tutte le righe articolo di ogni documento dalla prima all'ultima "
        "senza mai omettere, tagliare, raggruppare o riassumere righe, verificando che la somma torni con imponibile/totale."
    )
    if free_reading:
        return prompt + "\n\nLETTURA LIBERA: analizza il layout visivo da zero senza assumere uno schema colonne preesistente."
    return f"{prompt}\n\n{tpl}" if tpl else prompt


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


def parse_gemini_payload(raw_text: str) -> EstrazioneMultipla:
    """Converte la risposta testuale/JSON di Gemini in oggetti tipizzati resilienti."""
    cleaned = (raw_text or "").strip()
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```[a-zA-Z]*\s*", "", cleaned)
        cleaned = re.sub(r"\s*```$", "", cleaned).strip()
    try:
        return EstrazioneMultipla.model_validate_json(cleaned)
    except Exception:
        data = json.loads(cleaned)
        if isinstance(data, dict) and "documenti" in data:
            docs = [_normalize_doc_dict(x) for x in (data.get("documenti") or []) if isinstance(x, dict)]
            return EstrazioneMultipla.model_validate({"documenti": docs})
        if isinstance(data, list):
            docs = [_normalize_doc_dict(x) for x in data if isinstance(x, dict)]
            return EstrazioneMultipla(documenti=[DocumentoEstratto.model_validate(x) for x in docs])
        if isinstance(data, dict):
            return EstrazioneMultipla(documenti=[DocumentoEstratto.model_validate(_normalize_doc_dict(data))])
        raise


def parse_json_obj_safe(raw_text: str) -> Dict[str, Any]:
    """Estrae in modo sicuro un dizionario JSON da una risposta testuale Gemini."""
    cleaned = (raw_text or "").strip()
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```[a-zA-Z]*\s*", "", cleaned)
        cleaned = re.sub(r"\s*```$", "", cleaned).strip()
    data = json.loads(cleaned)
    return data if isinstance(data, dict) else {"reply": cleaned}
