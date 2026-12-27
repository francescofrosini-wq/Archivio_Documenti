"""Selezione Template a 2 velocità (35-50+ template multi-tipo, tutti i template del fornitore e 2° giro mirato Flash)."""

import re
from typing import Any, Dict, List, Optional, Tuple

from backend.storage.database import list_templates

DEFAULT_SCAN_TOP_TEMPLATES = 10

_GENERIC_TEMPLATE_STOPWORDS = {
    "FATTURA",
    "FATTURAELETTRONICA",
    "FATTURADIVENDITA",
    "FATTURAIMMEDIATA",
    "FATTURADIFFERITA",
    "DDT",
    "DOCUMENTODITRASPORTO",
    "BOLLA",
    "BOLLAVENDITA",
    "BOLLADIVENDITA",
    "BOLLADICONSEGNA",
    "BOLLARESO",
    "NOTACREDITO",
    "NOTADICREDITO",
    "CONTOVISIONE",
    "OFFERTA",
    "PREVENTIVO",
    "LISTINO",
    "ORDINE",
    "RICEVUTA",
    "DOCUMENTO",
    "TRASPORTO",
    "IMPONIBILE",
    "TOTALE",
    "IVA",
    "EURO",
    "EUR",
    "ITALIA",
    "ITALY",
    "SRL",
    "SRLS",
    "SPA",
    "SNC",
    "SAS",
    "VIA",
    "PIAZZA",
    "DATA",
    "NUMERO",
    "PAGINA",
    "CODICE",
    "ARTICOLO",
    "PREZZO",
    "SCONTO",
    "SCONTI",
    "QUANTITA",
    "DESTINATARIO",
    "FORNITORE",
    "CLIENTE",
    "BUSINESS",
    "BUSINESSIT",
    "DEFAULT",
    "INVOICE",
    "DELIVERY",
    "DELIVERYNOTE",
}


def _norm_token(val: str) -> str:
    return re.sub(r"[^A-Z0-9]+", "", str(val or "").upper())


def sanitize_recognition_keywords(raw_keywords: str, fornitore_label: str = "") -> str:
    """Rimuove stopword generiche (es. 'Fattura', 'DDT', 'Italia') dalle parole di riconoscimento di un template."""
    parts = [p.strip() for p in re.split(r"[,;\n|]+", str(raw_keywords or "")) if p.strip()]
    cleaned: List[str] = []
    seen = set()
    for p in parts:
        nt = _norm_token(p)
        if len(nt) < 4 or nt in _GENERIC_TEMPLATE_STOPWORDS or nt in seen:
            continue
        seen.add(nt)
        cleaned.append(p)
    if not cleaned and fornitore_label.strip():
        cleaned.append(fornitore_label.strip())
    return ", ".join(cleaned)


def _extract_recognition_tokens(tpl: Dict[str, Any]) -> List[str]:
    raw = str(tpl.get("parole_riconoscimento") or "")
    parts = [p.strip() for p in re.split(r"[,;\n|]+", raw) if p.strip()]
    for extra in (tpl.get("fornitore_key"), tpl.get("fornitore_label")):
        s = str(extra or "").strip()
        if s:
            parts.append(s)
    tokens: List[str] = []
    seen = set()
    for p in parts:
        nt = _norm_token(p)
        if len(nt) < 3 or nt in _GENERIC_TEMPLATE_STOPWORDS or nt in seen:
            continue
        seen.add(nt)
        tokens.append(nt)
    return tokens


def match_vendor_templates_from_text(
    text: str,
    templates: Optional[List[Dict[str, Any]]] = None,
) -> List[Dict[str, Any]]:
    """Velocità 1 (PDF con testo): riconosce il fornitore in locale e restituisce TUTTI i suoi template attivi (DDT/Fattura/NC)."""
    all_tpls = templates if templates is not None else list_templates(only_approved=True, only_active=True)
    if not all_tpls or not (text or "").strip():
        return []

    norm_text = _norm_token(text)
    matched_vendor_keys = set()
    for tpl in all_tpls:
        if not int(tpl.get("attivo", 1)) or not int(tpl.get("approvato", 0)):
            continue
        for tok in _extract_recognition_tokens(tpl):
            if tok in norm_text:
                fk = _norm_token(tpl.get("fornitore_key") or "")
                if fk:
                    matched_vendor_keys.add(fk)
                break

    if not matched_vendor_keys:
        return []

    return [
        t
        for t in all_tpls
        if int(t.get("attivo", 1))
        and int(t.get("approvato", 0))
        and _norm_token(t.get("fornitore_key") or "") in matched_vendor_keys
    ]


def select_top_templates_for_scan(
    templates: Optional[List[Dict[str, Any]]] = None,
    limit: int = DEFAULT_SCAN_TOP_TEMPLATES,
) -> List[Dict[str, Any]]:
    """Velocità 2 (Scansioni pure, 1° giro): restituisce gli 8-10 template attivi/approvati più usati."""
    all_tpls = templates if templates is not None else list_templates(only_approved=True, only_active=True)
    active = [t for t in all_tpls if int(t.get("attivo", 1)) and int(t.get("approvato", 0))]
    ordered = sorted(active, key=lambda t: (-int(t.get("utilizzo_count") or 0), int(t.get("id") or 0)))
    return ordered[: max(1, int(limit))]


def find_targeted_templates_for_vendor(
    fornitore: str,
    tipo_documento: str = "",
    templates: Optional[List[Dict[str, Any]]] = None,
) -> List[Dict[str, Any]]:
    """Trova tutti i template attivi/approvati di un fornitore estratto (mettendo per primo lo stesso tipo_documento)."""
    f_norm = _norm_token(fornitore)
    if len(f_norm) < 3:
        return []
    all_tpls = templates if templates is not None else list_templates(only_approved=True, only_active=True)
    matched: List[Dict[str, Any]] = []
    for t in all_tpls:
        if not int(t.get("attivo", 1)) or not int(t.get("approvato", 0)):
            continue
        tokens = _extract_recognition_tokens(t)
        if any((tok in f_norm or f_norm in tok) for tok in tokens):
            matched.append(t)

    t_norm = str(tipo_documento or "").strip().upper()
    matched.sort(
        key=lambda x: (
            0 if (t_norm and str(x.get("tipo_documento") or "").upper() == t_norm) else 1,
            -int(x.get("utilizzo_count") or 0),
            int(x.get("id") or 0),
        )
    )
    return matched


def select_initial_templates(
    extracted_text: str,
    templates: Optional[List[Dict[str, Any]]] = None,
    scan_limit: int = DEFAULT_SCAN_TOP_TEMPLATES,
) -> Tuple[List[Dict[str, Any]], str]:
    """Seleziona i template per il 1° passaggio: match locale fornitore (tutti i suoi tipi) oppure top N per scansioni."""
    all_tpls = templates if templates is not None else list_templates(only_approved=True, only_active=True)
    if (extracted_text or "").strip():
        vendor_matches = match_vendor_templates_from_text(extracted_text, templates=all_tpls)
        if vendor_matches:
            return vendor_matches, "LOCAL_VENDOR_MATCH"
    return select_top_templates_for_scan(templates=all_tpls, limit=scan_limit), "SCAN_TOP_USED"


def format_templates_block(templates: List[Dict[str, Any]]) -> str:
    """Costruisce il blocco testuale del prompt a partire dai template selezionati (nessun limite rigido a 12)."""
    if not templates:
        return ""
    lines = ["TEMPLATE FORNITORI APPROVATI (applica quello corrispondente a fornitore e tipo documento):"]
    for t in templates:
        label = str(t.get("fornitore_label") or t.get("fornitore_key") or "").strip()
        tipo = str(t.get("tipo_documento") or "DDT").strip()
        variante = str(t.get("variante") or "DEFAULT").strip()
        area = str(t.get("area_fiscale") or "IT").strip()
        instr = str(t.get("istruzioni_ai") or "").strip()
        if label and instr:
            var_tag = f" | {variante}" if variante and variante != "DEFAULT" else ""
            lines.append(f"- [{label} | {tipo}{var_tag} | {area}]: {instr}")
    return "\n".join(lines) if len(lines) > 1 else ""
