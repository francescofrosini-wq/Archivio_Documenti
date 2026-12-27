"""Validatori deterministici di dominio: codice_bobina (Regola 2), classificazione no-fallback DDT (Regola 4) e azienda."""

import hashlib
import re
from typing import Any, Dict, List, Optional, Set, Tuple

from backend.storage.database import get_company_profile

ALLOWED_TIPI_DOC: Set[str] = {
    "DDT",
    "CONTO_VISIONE",
    "FATTURA",
    "NOTA_CREDITO",
    "BOLLA_RESO",
    "OFFERTA",
    "PREVENTIVO",
    "LISTINO",
    "DA_REVISIONARE",
}

_PACKAGE_CODE_RE = re.compile(r"^[A-Za-z]{2}\s*[-_]?\s*\d+[A-Za-z0-9]*$")
_DIGITS_ONLY_RE = re.compile(r"^\d+$")

_TRANSPORT_TEXT_TOKENS = (
    "d.d.t",
    "ddt",
    "documento di trasporto",
    "doc. di trasporto",
    "doc. trasporto",
    "bolla di trasporto",
    "bolla di consegna",
    "bolla di accompagnamento",
    "bolla di vendita",
    "bolla vendita",
    "causale del trasporto",
    "causale trasporto",
    "data inizio trasporto",
    "inizio trasporto",
    "aspetto esteriore dei beni",
    "aspetto dei beni",
    "trasporto a mezzo",
    "porto franco",
    "porto assegnato",
    "vettore",
    "outbound delivery",
    "delivery note",
)

_DDT_OCR_FLEX_RE = re.compile(r"\bd\s*\.\s*d\s*\.\s*t\b|\bdoc\.?\s*(?:di\s+)?trasp(?:orto|\.)\b|\bbolla\s+(?:di\s+)?vendita\b", flags=re.IGNORECASE)


def has_transport_references(text: str) -> bool:
    """Verifica se un testo contiene riferimenti chiari di trasporto / DDT (tollerando spazi OCR)."""
    low = (text or "").lower()
    if not low.strip():
        return False
    return any(tok in low for tok in _TRANSPORT_TEXT_TOKENS) or (_DDT_OCR_FLEX_RE.search(low) is not None)


def normalize_tipo_doc(val: Optional[str], fallback: str = "DA_REVISIONARE") -> str:
    """Normalizza il tipo documento senza MAI usare DDT come fallback implicito (Regola 4)."""
    safe_fallback = fallback if fallback in ALLOWED_TIPI_DOC else "DA_REVISIONARE"
    raw = str(val or "").strip().upper()
    if not raw:
        return safe_fallback

    norm = re.sub(r"[^A-Z0-9]+", "_", raw).strip("_")
    if norm in ALLOWED_TIPI_DOC:
        return norm

    ddt_aliases = (
        "DDT",
        "D_D_T",
        "BDT",
        "B_D_T",
        "BOLLA_VENDITA",
        "BOLLA_DI_VENDITA",
        "BOLLA_TRASPORTO",
        "BOLLA_DI_TRASPORTO",
        "BOLLA_CONSEGNA",
        "BOLLA_DI_CONSEGNA",
        "DOCUMENTO_DI_TRASPORTO",
        "OUTBOUND_DELIVERY",
    )
    if norm in ddt_aliases or any(a in norm for a in ("BOLLA_VENDITA", "BOLLA_DI_VENDITA", "TRASPORTO")):
        return "DDT"
    if "CONTO_VISIONE" in norm or "C_VISIONE" in norm or "CVISIONE" in norm:
        return "CONTO_VISIONE"
    if "NOTA" in norm and "CREDITO" in norm:
        return "NOTA_CREDITO"
    if "RESO" in norm:
        return "BOLLA_RESO"
    if "FATTURA" in norm:
        return "FATTURA"
    if "OFFERTA" in norm:
        return "OFFERTA"
    if "PREVENTIVO" in norm:
        return "PREVENTIVO"
    if "LISTINO" in norm:
        return "LISTINO"
    return safe_fallback


def enforce_no_blind_ddt_classification(tipo_doc: Optional[str], extracted_text: str = "") -> Tuple[str, Optional[str]]:
    """Se il testo è disponibile e il tipo è DDT ma mancano riferimenti di trasporto, declassa a DA_REVISIONARE."""
    normalized = normalize_tipo_doc(tipo_doc, fallback="DA_REVISIONARE")
    if normalized == "DDT" and extracted_text.strip() and not has_transport_references(extracted_text):
        return (
            "DA_REVISIONARE",
            "Classificato DA_REVISIONARE: assenza di chiari riferimenti di trasporto/DDT nel testo (Regola 4).",
        )
    return normalized, None


def sanitize_codice_bobina(raw_val: Any) -> Tuple[str, Optional[str]]:
    """Applica Regola 2: codice_bobina solo numerico; scarta codici collo/imballo (2 lettere + numeri) o non numerici."""
    if raw_val is None:
        return "", None
    s = str(raw_val).strip()
    if not s or s in ("-", "--", "N/D", "ND", "0"):
        return "", None
    if _PACKAGE_CODE_RE.match(s):
        return "", f"Codice imballo/collo '{s}' scartato da codice_bobina (Regola 2)."
    if not _DIGITS_ONLY_RE.match(s):
        return "", f"Codice bobina non numerico '{s}' scartato (Regola 2)."
    return s, None


def norm_vendor_key(val: str) -> str:
    """Normalizza la ragione sociale del fornitore rimuovendo suffissi societari e punteggiatura."""
    s = re.sub(r"[^A-Z0-9]", "", (val or "").upper())
    for suffix in ("SRLS", "SRL", "SPA", "SNC", "SAS", "SOC"):
        if s.endswith(suffix) and len(s) > len(suffix) + 2:
            s = s[: -len(suffix)]
            break
    return s


def norm_doc_num_key(val: str) -> str:
    """Normalizza il numero documento conservando solo lettere e cifre maiuscole."""
    return re.sub(r"[^A-Z0-9]", "", (val or "").upper())


def compute_ddt_key(fornitore: str, numero_ddt: str, tipo_documento: str) -> str:
    """Calcola la chiave univoca deterministica del documento."""
    tipo_norm = normalize_tipo_doc(tipo_documento, fallback="DA_REVISIONARE")
    raw = f"{norm_vendor_key(fornitore)}|{norm_doc_num_key(numero_ddt)}|{tipo_norm}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def generate_company_aliases(nome: str) -> List[str]:
    """Genera varianti e sigle plausibili della ragione sociale aziendale."""
    base = (nome or "").strip()
    if not base:
        return []
    aliases: List[str] = [base]
    cleaned = re.sub(
        r"\b(S\.?R\.?L\.?S?|S\.?R\.?L\.?|S\.?P\.?A\.?|S\.?N\.?C\.?|S\.?A\.?S\.?)\b",
        "",
        base,
        flags=re.IGNORECASE,
    )
    cleaned = re.sub(r"\s+", " ", cleaned).strip(" ,.-")
    if cleaned and cleaned.lower() != base.lower():
        aliases.append(cleaned)
    tokens = re.findall(r"[A-Za-z0-9]{2,}", cleaned or base)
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


def check_recipient_matches_company(
    dest_nome: str,
    dest_piva: str,
    profile: Optional[Dict[str, str]] = None,
    active_rules: Optional[List[Dict[str, Any]]] = None,
) -> Tuple[bool, str]:
    """Verifica se il destinatario del documento coincide con il profilo aziendale configurato."""
    prof = profile if profile is not None else get_company_profile()
    comp_nome = (prof.get("nome") or "").strip()
    comp_piva = _norm_digits(prof.get("piva") or "")
    aliases = [a.strip() for a in (prof.get("alias") or "").split(",") if a.strip()]

    company_labels = [
        str(r.get("azione_valore") or "Errore intestatario").strip()
        for r in (active_rules or [])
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

    for cand in [comp_nome] + aliases:
        c_cmp = _norm_text_cmp(cand)
        if c_cmp and (c_cmp in d_cmp or d_cmp in c_cmp):
            return True, ""

    if company_labels or comp_nome or comp_piva:
        return False, f"Intestatario '{dest_nome}' non corrisponde a '{comp_nome or 'azienda'}'{label_suffix}."
    return True, ""
