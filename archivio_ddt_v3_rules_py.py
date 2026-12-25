"""
Archivio Documenti Pro v3.1.6 — archivio_ddt_v3_rules.py
Motore dichiarativo delle regole (zero eval/exec) per classificazione documenti,
validazione intestatario azienda e proposte di regola assistite da chat/testo.
"""

import re
from typing import Any, Dict, List, Optional, Tuple

from archivio_ddt_v3_database import list_rules

ALLOWED_TIPI_DOC = {
    "DDT",
    "CONTO_VISIONE",
    "FATTURA",
    "NOTA_CREDITO",
    "BOLLA_RESO",
    "OFFERTA",
    "PREVENTIVO",
    "DA_REVISIONARE",
}

ALLOWED_AMBITI = {
    "CLASSIFICAZIONE",
    "VALIDAZIONE_AZIENDA",
}

ALLOWED_AZIONI = {
    "SET_TIPO_DOCUMENTO",
    "SKIP_TO_REVIEW",
    "CHECK_AZIENDA_ETICHETTA",
    "SET_DIVISORE",
}


def _rule_matches(rule: Dict[str, Any], text: str) -> bool:
    pat = str(rule.get("pattern_match") or "").strip()
    if not pat or not text:
        return False
    is_regex = bool(rule.get("is_regex"))
    if is_regex:
        try:
            return re.search(pat, text, flags=re.IGNORECASE) is not None
        except re.error:
            return False
    return pat.lower() in text.lower()


def apply_rules_to_text(
    text: str,
    current_tipo: str = "DA_REVISIONARE",
    rules: Optional[List[Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    active = rules if rules is not None else list_rules(only_active=True)
    matched: List[Dict[str, Any]] = []
    tipo_out = str(current_tipo or "DA_REVISIONARE").strip().upper()
    skip_to_review = False
    company_labels: List[str] = []
    divisore: Optional[float] = None

    for r in active:
        if not _rule_matches(r, text):
            continue
        azione = str(r.get("azione_tipo") or "").strip().upper()
        valore = str(r.get("azione_valore") or "").strip()
        matched.append({
            "id": r.get("id"),
            "nome": r.get("nome"),
            "azione_tipo": azione,
            "azione_valore": valore,
        })
        if azione == "SET_TIPO_DOCUMENTO" and valore.upper() in ALLOWED_TIPI_DOC:
            tipo_out = valore.upper()
        elif azione == "SKIP_TO_REVIEW":
            skip_to_review = True
            tipo_out = "DA_REVISIONARE"
        elif azione == "CHECK_AZIENDA_ETICHETTA" and valore:
            company_labels.append(valore)
        elif azione == "SET_DIVISORE":
            try:
                div = float(valore.replace(",", "."))
                if div > 0:
                    divisore = div
            except ValueError:
                pass

    return {
        "tipo_documento": tipo_out,
        "skip_to_review": skip_to_review,
        "company_labels": company_labels,
        "divisore": divisore,
        "matched_rules": matched,
    }


def analyze_document_for_review(
    text: str,
    fornitore: str = "",
    current_tipo: str = "DA_REVISIONARE",
) -> Dict[str, Any]:
    res = apply_rules_to_text(f"{fornitore}\n{text}", current_tipo=current_tipo)
    lacune: List[str] = []
    suggerimenti: List[str] = []
    if not text.strip():
        lacune.append("Nessun testo di dettaglio disponibile per la revisione automatica locale.")
    if res["skip_to_review"]:
        lacune.append("Una regola attiva ha contrassegnato il documento per revisione manuale.")
    if res["company_labels"]:
        lacune.append(f"Etichette azienda da verificare: {', '.join(res['company_labels'])}.")
    if current_tipo == "DA_REVISIONARE":
        suggerimenti.append("Verifica il tipo documento nel PDF affiancato e assegna il tipo corretto.")
    if not suggerimenti:
        suggerimenti.append("Controlla importi, aliquota IVA e totali rispetto al PDF originale.")
    return {
        "sintesi": f"Analisi locale completata (tipo suggerito: {res['tipo_documento']}).",
        "lacune": lacune,
        "suggerimenti": suggerimenti,
        "regola_consigliata": "",
        "regola_proposta": None,
        "matched_rules": res["matched_rules"],
    }


def propose_rule_from_chat(
    user_message: str,
    doc_context: Optional[Dict[str, Any]] = None,
    history: Optional[List[Dict[str, str]]] = None,
) -> Tuple[Optional[Dict[str, Any]], str]:
    msg = (user_message or "").strip()
    if not msg:
        return None, "Descrivi il pattern o la condizione da trasformare in regola."
    lower = msg.lower()
    m_quoted = re.search(r"['\"]([^'\"]{2,80})['\"]", msg)
    pattern = m_quoted.group(1).strip() if m_quoted else (
        str((doc_context or {}).get("fornitore") or "").strip()
    )
    if not pattern:
        return None, "Indica tra virgolette il testo da intercettare (es. \"CONTO VISIONE\")."

    azione_tipo = "SET_TIPO_DOCUMENTO"
    azione_valore = "DA_REVISIONARE"
    if "fattura" in lower:
        azione_valore = "FATTURA"
    elif "nota" in lower and "credito" in lower:
        azione_valore = "NOTA_CREDITO"
    elif "reso" in lower:
        azione_valore = "BOLLA_RESO"
    elif "offerta" in lower:
        azione_valore = "OFFERTA"
    elif "preventivo" in lower:
        azione_valore = "PREVENTIVO"
    elif "ddt" in lower or "bolla" in lower:
        azione_valore = "DDT"

    prop = {
        "nome": f"Regola automatica: {pattern[:32]}",
        "attiva": True,
        "priorita": 50,
        "ambito": "CLASSIFICAZIONE",
        "pattern_match": pattern,
        "is_regex": False,
        "azione_tipo": azione_tipo,
        "azione_valore": azione_valore,
    }
    return prop, f"Ho preparato una bozza di regola locale per '{pattern}' -> {azione_valore}."