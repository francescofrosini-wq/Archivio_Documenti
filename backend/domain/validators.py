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
    "TRASFERIMENTO_INTERNO",
    "ALLEGATO_COLLO",
    "DA_REVISIONARE",
}

_PACKAGE_CODE_RE = re.compile(r"^[A-Za-z]{2}\s*[-_]?\s*\d+[A-Za-z0-9]*$")
_DIGITS_ONLY_RE = re.compile(r"^\d+$")

_TRANSPORT_TEXT_TOKENS = (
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

_DDT_OCR_FLEX_RE = re.compile(
    r"\bd\s*\.\s*d\s*\.\s*t\b|\bddt\b|\bdoc\.?\s*(?:di\s+)?trasp(?:orto|\.)\b|\bbolla\s+(?:di\s+)?vendita\b",
    flags=re.IGNORECASE,
)
_RIF_DDT_RE = re.compile(r"\b(?:rif\.?|riferimento)\s+(?:d\s*\.\s*d\s*\.\s*t\.?|ddt)\b", flags=re.IGNORECASE)
_RESO_TOKEN_RE = re.compile(r"(?:^|_)RESO(?:_|$)")


def has_transport_references(text: str) -> bool:
    """Verifica se un testo contiene riferimenti chiari di trasporto / DDT (tollerando spazi OCR)."""
    low = (text or "").lower()
    if not low.strip():
        return False
    low = _RIF_DDT_RE.sub(" ", low)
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

    if "NOTA" in norm and "CREDITO" in norm:
        return "NOTA_CREDITO"
    if "FATTURA" in norm:
        return "FATTURA"
    if "CONTO_VISIONE" in norm or "C_VISIONE" in norm or "CVISIONE" in norm:
        return "CONTO_VISIONE"
    if _RESO_TOKEN_RE.search(norm):
        return "BOLLA_RESO"
    if "OFFERTA" in norm:
        return "OFFERTA"
    if "PREVENTIVO" in norm:
        return "PREVENTIVO"
    if "LISTINO" in norm:
        return "LISTINO"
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
    if norm in ddt_aliases or any(a in norm for a in ("BOLLA_VENDITA", "BOLLA_DI_VENDITA", "DOCUMENTO_DI_TRASPORTO")):
        return "DDT"
    return safe_fallback


def enforce_no_blind_ddt_classification(
    tipo_doc: Optional[str],
    extracted_text: str = "",
    evidenza_trasporto: str = "",
    is_scan: bool = False,
) -> Tuple[str, Optional[str]]:
    """Regola 4: nessun fallback cieco su DDT. Richiede sempre chiari riferimenti di trasporto."""
    normalized = normalize_tipo_doc(tipo_doc, fallback="DA_REVISIONARE")
    if normalized != "DDT":
        return normalized, None

    ev_ok = has_transport_references(evidenza_trasporto) if evidenza_trasporto else False
    txt_ok = has_transport_references(extracted_text) if extracted_text.strip() else False
    if ev_ok or txt_ok:
        return "DDT", None
    if is_scan:
        return (
            "DA_REVISIONARE",
            "Classificato DA_REVISIONARE: scansione priva di chiari riferimenti di trasporto/DDT (Regola 4).",
        )
    return (
        "DA_REVISIONARE",
        "Classificato DA_REVISIONARE: assenza di chiari riferimenti di trasporto/DDT nel testo (Regola 4).",
    )


_COLLO_NOTE_RE = re.compile(
    r"(?:\b(?:rif\.?\s*)?collo\s*[:#\-]?\s*[A-Za-z0-9/\-_]+)",
    flags=re.IGNORECASE,
)


def extract_collo_note_from_description(descrizione: str, note_riga: str = "") -> Tuple[str, str]:
    """Sposta eventuali riferimenti 'Collo ...' dalla descrizione alle note della riga."""
    desc = str(descrizione or "").strip()
    note = str(note_riga or "").strip()
    if not desc:
        return desc, note
    matches = _COLLO_NOTE_RE.findall(desc)
    if not matches:
        return desc, note
    cleaned = _COLLO_NOTE_RE.sub("", desc)
    cleaned = re.sub(r"\s{2,}", " ", cleaned).strip(" -|,;")
    extra = " | ".join(m.strip() for m in matches if m.strip())
    new_note = f"{note} | {extra}" if (note and extra not in note) else (note or extra)
    return cleaned, new_note


_METEL_PREFIX_RE = re.compile(r"^(?=[A-Z]{3}[A-Z0-9]{4,12}\s)(?=[A-Z0-9]*\d)([A-Z]{3}[A-Z0-9]{4,12})\s+(.+)$")


def split_metel_code_from_description(
    codice_articolo: str,
    descrizione: str,
    codice_fornitore: str = "",
    enable_metel: bool = False,
) -> Tuple[str, str, str]:
    """Regola Comoli/METEL: estrae il codice produttore AAABBBBBBBB in testa alla descrizione."""
    cod_art = str(codice_articolo or "").strip()
    cod_forn = str(codice_fornitore or "").strip()
    desc = str(descrizione or "").strip()
    if not enable_metel or not desc:
        return cod_art, desc, cod_forn
    m = _METEL_PREFIX_RE.match(desc)
    if not m:
        return cod_art, desc, cod_forn
    metel_code = m.group(1).strip()
    rest_desc = m.group(2).strip()
    if cod_art and cod_art != metel_code and not cod_forn:
        cod_forn = cod_art
    return metel_code, rest_desc, cod_forn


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

    _generic_tokens = {"SRL", "SRLS", "SPA", "SNC", "SAS", "SOC", "DITTA", "IMPRESA", "ELETTRICA", "TECNICA"}
    d_upper = (dest_nome or "").upper()
    for cand in [comp_nome] + aliases:
        c_cmp = _norm_text_cmp(cand)
        if not c_cmp or c_cmp in _generic_tokens:
            continue
        if len(c_cmp) >= 4:
            if c_cmp in d_cmp or (len(d_cmp) >= 4 and d_cmp not in _generic_tokens and d_cmp in c_cmp):
                return True, ""
        elif len(c_cmp) >= 2:
            if re.search(rf"\b{re.escape(c_cmp)}\b", d_upper):
                return True, ""

    if company_labels or comp_nome or comp_piva:
        return False, f"Intestatario '{dest_nome}' non corrisponde a '{comp_nome or 'azienda'}'{label_suffix}."
    return True, ""
