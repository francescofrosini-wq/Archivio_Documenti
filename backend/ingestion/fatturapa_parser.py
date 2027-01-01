"""Lettore locale deterministico FatturaPA XML / P7M (costo AI = 0 EUR, Regole 1-5)."""

import base64
import re
import xml.etree.ElementTree as ET
from typing import Any, Dict, List, Optional, Tuple

from backend.config import MAX_PDF_MB
from backend.domain.accounting import (
    compute_squaring,
    is_within_squaring_tolerance,
    recalc_lines_and_total,
    round_half_up,
)

# Limiti di sicurezza locali (anti-XML bomb / anti-oversize)
MAX_FATTURAPA_BYTES = MAX_PDF_MB * 1024 * 1024
_MAX_ASN1_DEPTH = 16

# OID PKCS#7 / CMS
_OID_SIGNED_DATA = bytes.fromhex("2a864886f70d010702")  # 1.2.840.113549.1.7.2
_OID_DATA = bytes.fromhex("2a864886f70d010701")  # 1.2.840.113549.1.7.1

# Mappatura deterministica TipoDocumento SDI (Regola 4: mai fallback su DDT)
_FATTURA_SDI_CODES = {"TD01", "TD02", "TD03", "TD06", "TD24", "TD25", "TD26", "TD27"}
_NOTA_CREDITO_SDI_CODES = {"TD04", "TD08"}

_FORBIDDEN_XML_DECL_RE = re.compile(rb"<!\s*(?:DOCTYPE|ENTITY)\b", flags=re.IGNORECASE)
_BOM_UTF8 = b"\xef\xbb\xbf"
_BASE64_ONLY_RE = re.compile(rb"^[A-Za-z0-9+/=\s\r\n]+$")


class FatturaPAError(ValueError):
    """Errore deterministico di estrazione o parsing FatturaPA XML/P7M."""


class FatturaPAMetadataError(FatturaPAError):
    """File di metadati SDI (FileMetadati / _MT_) informativo, non è una fattura né un errore."""


def is_fatturapa_filename(filename: str) -> bool:
    """Restituisce True se l'estensione del file è .xml o .p7m (es. .xml.p7m)."""
    low = (filename or "").strip().lower()
    return low.endswith(".xml") or low.endswith(".p7m")


# --- Decoder ASN.1 DER/BER minimale e sicuro per buste CAdES (.p7m) ---


def _read_asn1_tlv(data: bytes, pos: int, end: int) -> Tuple[int, int, int, int]:
    """Legge (tag, value_start, value_end, next_pos) supportando lunghezze definite e indefinite BER."""
    if pos >= end:
        raise FatturaPAError("Struttura P7M troncata.")
    tag = data[pos]
    pos += 1
    if (tag & 0x1F) == 0x1F:
        raise FatturaPAError("Tag ASN.1 esteso non supportato nella busta P7M.")
    if pos >= end:
        raise FatturaPAError("Lunghezza ASN.1 mancante nella busta P7M.")

    first_len = data[pos]
    pos += 1
    if first_len == 0x80:
        # Lunghezza indefinita BER (consentita solo su tag costruiti)
        if not (tag & 0x20):
            raise FatturaPAError("Lunghezza indefinita ASN.1 su tag primitivo non valida.")
        return tag, pos, -1, -1
    if first_len < 0x80:
        length = first_len
    else:
        num_octets = first_len & 0x7F
        if num_octets == 0 or num_octets > 4 or pos + num_octets > end:
            raise FatturaPAError("Lunghezza ASN.1 non valida nella busta P7M.")
        length = int.from_bytes(data[pos : pos + num_octets], "big")
        pos += num_octets

    val_end = pos + length
    if val_end > end:
        raise FatturaPAError("Elemento ASN.1 oltre i limiti del file P7M.")
    return tag, pos, val_end, val_end


def _collect_octet_string(data: bytes, pos: int, end: int, depth: int = 0) -> Tuple[bytes, int]:
    """Estrae i byte di un OCTET STRING DER o BER (anche costruito/a lunghezza indefinita)."""
    if depth > _MAX_ASN1_DEPTH:
        raise FatturaPAError("Annidamento ASN.1 eccessivo nella busta P7M.")
    tag, val_start, val_end, next_pos = _read_asn1_tlv(data, pos, end)
    if tag == 0x04:
        if val_end < 0:
            raise FatturaPAError("OCTET STRING primitivo con lunghezza indefinita non valido.")
        return data[val_start:val_end], next_pos
    if tag == 0x24:
        chunks: List[bytes] = []
        cursor = val_start
        limit = end if val_end < 0 else val_end
        while cursor < limit:
            if val_end < 0 and cursor + 1 < limit and data[cursor] == 0x00 and data[cursor + 1] == 0x00:
                return b"".join(chunks), cursor + 2
            chunk, cursor = _collect_octet_string(data, cursor, limit, depth + 1)
            chunks.append(chunk)
        if val_end < 0:
            raise FatturaPAError("Chiusura EOC mancante in OCTET STRING indefinito P7M.")
        return b"".join(chunks), next_pos
    raise FatturaPAError("Contenuto incapsulato P7M non è un OCTET STRING valido.")


def _find_eoc(data: bytes, pos: int, end: int, depth: int = 0) -> int:
    """Trova la fine logica di un elemento costruito a lunghezza indefinita (0x00 0x00)."""
    if depth > _MAX_ASN1_DEPTH:
        raise FatturaPAError("Annidamento ASN.1 eccessivo durante scansione EOC.")
    cursor = pos
    while cursor < end:
        if cursor + 1 < end and data[cursor] == 0x00 and data[cursor + 1] == 0x00:
            return cursor + 2
        _, val_start, val_end, next_pos = _read_asn1_tlv(data, cursor, end)
        if val_end < 0:
            cursor = _find_eoc(data, val_start, end, depth + 1)
        else:
            cursor = next_pos
    raise FatturaPAError("Chiusura EOC mancante nella busta P7M.")


def _skip_element(data: bytes, pos: int, end: int) -> int:
    _, val_start, val_end, next_pos = _read_asn1_tlv(data, pos, end)
    if val_end < 0:
        return _find_eoc(data, val_start, end, 0)
    return next_pos


def _maybe_decode_base64_p7m(raw_bytes: bytes) -> bytes:
    """Supporta sia P7M DER binario puro sia P7M incapsulato in PEM/Base64."""
    stripped = raw_bytes.strip()
    if not stripped:
        raise FatturaPAError("File P7M vuoto.")
    if stripped[0] == 0x30:
        return stripped
    if stripped.startswith(b"-----BEGIN"):
        lines = [ln.strip() for ln in stripped.splitlines() if ln.strip() and not ln.strip().startswith(b"-----")]
        stripped = b"".join(lines)
    if _BASE64_ONLY_RE.match(stripped):
        try:
            decoded = base64.b64decode(stripped, validate=True)
        except Exception as exc:
            raise FatturaPAError(f"Decodifica Base64 del file P7M fallita: {exc}") from exc
        if decoded and decoded[0] == 0x30:
            return decoded
    return stripped


def extract_xml_from_p7m(p7m_bytes: bytes) -> bytes:
    """Estrae in sicurezza il payload XML da una busta firmata CAdES / PKCS#7 (.p7m)."""
    if not p7m_bytes:
        raise FatturaPAError("File P7M vuoto (0 byte).")
    if len(p7m_bytes) > MAX_FATTURAPA_BYTES:
        raise FatturaPAError("File P7M oltre il limite massimo consentito.")

    data = _maybe_decode_base64_p7m(p7m_bytes)
    end = len(data)
    # ContentInfo ::= SEQUENCE { contentType OID, content [0] EXPLICIT ANY }
    tag, ci_start, ci_end, _ = _read_asn1_tlv(data, 0, end)
    if tag != 0x30:
        raise FatturaPAError("File P7M non valido (manca SEQUENCE ContentInfo).")
    ci_limit = end if ci_end < 0 else ci_end

    ct_tag, ct_start, ct_end, pos = _read_asn1_tlv(data, ci_start, ci_limit)
    if ct_tag != 0x06 or ct_end < 0 or data[ct_start:ct_end] != _OID_SIGNED_DATA:
        raise FatturaPAError("File P7M non valido: contentType non è PKCS#7 SignedData.")

    c0_tag, c0_start, c0_end, _ = _read_asn1_tlv(data, pos, ci_limit)
    if c0_tag != 0xA0:
        raise FatturaPAError("File P7M non valido: manca tag [0] SignedData.")
    c0_limit = ci_limit if c0_end < 0 else c0_end

    # SignedData ::= SEQUENCE { version, digestAlgorithms, encapContentInfo, ... }
    sd_tag, sd_start, sd_end, _ = _read_asn1_tlv(data, c0_start, c0_limit)
    if sd_tag != 0x30:
        raise FatturaPAError("File P7M non valido: manca SEQUENCE SignedData.")
    sd_limit = c0_limit if sd_end < 0 else sd_end

    cursor = _skip_element(data, sd_start, sd_limit)  # version
    cursor = _skip_element(data, cursor, sd_limit)  # digestAlgorithms

    # encapContentInfo ::= SEQUENCE { eContentType OID, eContent [0] EXPLICIT OCTET STRING }
    ec_tag, ec_start, ec_end, _ = _read_asn1_tlv(data, cursor, sd_limit)
    if ec_tag != 0x30:
        raise FatturaPAError("File P7M non valido: manca SEQUENCE encapContentInfo.")
    ec_limit = sd_limit if ec_end < 0 else ec_end

    ect_tag, ect_start, ect_end, ec_pos = _read_asn1_tlv(data, ec_start, ec_limit)
    if ect_tag != 0x06 or ect_end < 0 or data[ect_start:ect_end] != _OID_DATA:
        raise FatturaPAError("File P7M non valido: contenuto incapsulato non è di tipo data.")

    if ec_pos >= ec_limit:
        raise FatturaPAError("File P7M con firma staccata (privo di XML incorporato).")

    e0_tag, e0_start, e0_end, _ = _read_asn1_tlv(data, ec_pos, ec_limit)
    if e0_tag != 0xA0:
        raise FatturaPAError("File P7M non valido: manca tag [0] eContent.")
    e0_limit = ec_limit if e0_end < 0 else e0_end

    payload, _ = _collect_octet_string(data, e0_start, e0_limit)
    if not payload.strip():
        raise FatturaPAError("Payload XML estratto dal file P7M vuoto.")
    return payload


# --- Helper XML sicuri (namespace-agnostic + anti-XXE) ---


def _local_tag(tag: str) -> str:
    return tag.rsplit("}", 1)[-1] if "}" in tag else tag


def _find_child(elem: Optional[ET.Element], name: str) -> Optional[ET.Element]:
    if elem is None:
        return None
    for child in elem:
        if _local_tag(child.tag) == name:
            return child
    return None


def _find_children(elem: Optional[ET.Element], name: str) -> List[ET.Element]:
    if elem is None:
        return []
    return [child for child in elem if _local_tag(child.tag) == name]


def _child_text(elem: Optional[ET.Element], name: str) -> str:
    child = _find_child(elem, name)
    if child is None or child.text is None:
        return ""
    return child.text.strip()


def _parse_optional_decimal_str(raw: str) -> Optional[float]:
    txt = (raw or "").strip().replace(",", ".")
    if not txt:
        return None
    try:
        return float(txt)
    except ValueError:
        return None


def _decode_xml_bytes(xml_bytes: bytes) -> str:
    cleaned = xml_bytes.lstrip()
    if cleaned.startswith(_BOM_UTF8):
        cleaned = cleaned[len(_BOM_UTF8) :]
    if _FORBIDDEN_XML_DECL_RE.search(cleaned):
        raise FatturaPAError("XML rifiutato per sicurezza: contiene dichiarazione DOCTYPE/ENTITY vietata.")
    for enc in ("utf-8", "windows-1252", "iso-8859-1"):
        try:
            return cleaned.decode(enc)
        except UnicodeDecodeError:
            continue
    raise FatturaPAError("Codifica caratteri XML non supportata.")


def _extract_party(party_elem: Optional[ET.Element]) -> Dict[str, str]:
    dati = _find_child(party_elem, "DatiAnagrafici")
    id_fisc = _find_child(dati, "IdFiscaleIVA")
    anag = _find_child(dati, "Anagrafica")
    sede = _find_child(party_elem, "Sede")

    denom = _child_text(anag, "Denominazione")
    if not denom:
        nome = _child_text(anag, "Nome")
        cognome = _child_text(anag, "Cognome")
        denom = f"{nome} {cognome}".strip()

    id_paese = _child_text(id_fisc, "IdPaese")
    id_codice = _child_text(id_fisc, "IdCodice")
    piva = f"{id_paese}{id_codice}" if id_paese and id_paese.upper() != "IT" else id_codice
    cf = _child_text(dati, "CodiceFiscale")

    indirizzo_parts = [
        _child_text(sede, "Indirizzo"),
        _child_text(sede, "NumeroCivico"),
        _child_text(sede, "CAP"),
        _child_text(sede, "Comune"),
        _child_text(sede, "Provincia"),
    ]
    indirizzo = " ".join(p for p in indirizzo_parts if p).strip()
    return {
        "nome": denom,
        "piva": piva,
        "codice_fiscale": cf,
        "indirizzo": indirizzo,
    }


def _classify_sdi_tipo(codice_td: str) -> str:
    code = (codice_td or "").strip().upper()
    if code in _FATTURA_SDI_CODES:
        return "FATTURA"
    if code in _NOTA_CREDITO_SDI_CODES:
        return "NOTA_CREDITO"
    return "DA_REVISIONARE"


def _build_sconti_string(linea: ET.Element) -> Tuple[str, List[str]]:
    """Converte i nodi ScontoMaggiorazione in stringa sconti (Regola 1: '0' se assenti)."""
    sconti_pct: List[str] = []
    note_extra: List[str] = []
    for sm in _find_children(linea, "ScontoMaggiorazione"):
        tipo = _child_text(sm, "Tipo").upper()
        pct = _child_text(sm, "Percentuale")
        imp = _child_text(sm, "Importo")
        if tipo == "SC" and pct:
            sconti_pct.append(pct.replace(".", ","))
        elif tipo == "SC" and imp:
            note_extra.append(f"Sconto importo XML: {imp}")
        elif tipo == "MG":
            val = f"{pct}%" if pct else imp
            note_extra.append(f"Maggiorazione XML: {val}")
    return ("+".join(sconti_pct) if sconti_pct else "0"), note_extra


def _extract_xml_bytes_if_p7m(raw_bytes: bytes, filename: str) -> Tuple[bytes, bool]:
    low = (filename or "").strip().lower()
    if low.endswith(".p7m"):
        return extract_xml_from_p7m(raw_bytes), True
    return raw_bytes, False


def parse_fatturapa_bytes(raw_bytes: bytes, filename: str = "fattura.xml") -> Dict[str, Any]:
    """Estrae (da .xml o .xml.p7m) e normalizza una FatturaPA applicando le Regole 1-4."""
    if not raw_bytes:
        raise FatturaPAError(f"{filename}: file vuoto (0 byte).")
    if len(raw_bytes) > MAX_FATTURAPA_BYTES:
        raise FatturaPAError(f"{filename}: file oltre il limite massimo ({MAX_PDF_MB} MB).")

    xml_bytes, is_p7m = _extract_xml_bytes_if_p7m(raw_bytes, filename)
    xml_text = _decode_xml_bytes(xml_bytes)

    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError as exc:
        raise FatturaPAError(f"{filename}: XML non valido o corrotto ({exc}).") from exc

    root_tag = _local_tag(root.tag)
    if root_tag == "FileMetadati" or "FileMetadati" in root_tag:
        raise FatturaPAMetadataError(
            f"{filename}: file metadati SDI (FileMetadati) — ignorato automaticamente in locale."
        )
    if "FatturaElettronica" not in root_tag:
        raise FatturaPAError(f"{filename}: file XML non riconosciuto come FatturaPA (root '{root_tag}').")

    header = _find_child(root, "FatturaElettronicaHeader")
    body = _find_child(root, "FatturaElettronicaBody")
    if header is None or body is None:
        raise FatturaPAError(f"{filename}: struttura FatturaPA incompleta (manca Header o Body).")

    fornitore = _extract_party(_find_child(header, "CedentePrestatore"))
    acquirente = _extract_party(_find_child(header, "CessionarioCommittente"))

    dati_gen = _find_child(body, "DatiGenerali")
    dati_doc = _find_child(dati_gen, "DatiGeneraliDocumento")
    tipo_sdi = _child_text(dati_doc, "TipoDocumento")
    tipo_doc = _classify_sdi_tipo(tipo_sdi)

    numero_doc = _child_text(dati_doc, "Numero")
    data_doc = _child_text(dati_doc, "Data")[:10]
    divisa = _child_text(dati_doc, "Divisa") or "EUR"
    totale_dichiarato = _parse_optional_decimal_str(_child_text(dati_doc, "ImportoTotaleDocumento"))

    # Riferimenti DDT (DatiDDT) per futura riconciliazione v0.3.0
    ddt_refs: List[Dict[str, Any]] = []
    for ddt_el in _find_children(dati_gen, "DatiDDT"):
        rif_linee = [
            int(ch.text.strip())
            for ch in _find_children(ddt_el, "RiferimentoNumeroLinea")
            if ch.text and ch.text.strip().isdigit()
        ]
        ddt_refs.append(
            {
                "numero_ddt": _child_text(ddt_el, "NumeroDDT"),
                "data_ddt": _child_text(ddt_el, "DataDDT")[:10],
                "righe": rif_linee,
            }
        )

    # Riepilogo IVA e imponibile totale
    dati_beni = _find_child(body, "DatiBeniServizi")
    riepiloghi: List[Dict[str, Any]] = []
    imponibile_tot = 0.0
    imposta_tot = 0.0
    has_riepilogo = False
    for riep in _find_children(dati_beni, "DatiRiepilogo"):
        has_riepilogo = True
        imp_r = _parse_optional_decimal_str(_child_text(riep, "ImponibileImporto")) or 0.0
        iva_r = _parse_optional_decimal_str(_child_text(riep, "Imposta")) or 0.0
        imponibile_tot = round_half_up(imponibile_tot + imp_r, 2)
        imposta_tot = round_half_up(imposta_tot + iva_r, 2)
        riepiloghi.append(
            {
                "aliquota_iva": _parse_optional_decimal_str(_child_text(riep, "AliquotaIVA")),
                "natura": _child_text(riep, "Natura"),
                "imponibile": imp_r,
                "imposta": iva_r,
                "riferimento_normativo": _child_text(riep, "RiferimentoNormativo"),
            }
        )

    # Righe articolo (DettaglioLinee)
    raw_lines: List[Dict[str, Any]] = []
    for linea in _find_children(dati_beni, "DettaglioLinee"):
        cod_art = ""
        cod_forn = ""
        for cod_el in _find_children(linea, "CodiceArticolo"):
            c_tipo = _child_text(cod_el, "CodiceTipo").upper()
            c_val = _child_text(cod_el, "CodiceValore")
            if not c_val:
                continue
            if not cod_art:
                cod_art = c_val
            elif not cod_forn and c_val != cod_art:
                cod_forn = c_val
            elif c_tipo in ("FOR", "FORNITORE") and not cod_forn:
                cod_forn = c_val

        sconti_str, note_extra = _build_sconti_string(linea)
        natura_linea = _child_text(linea, "Natura")
        if natura_linea:
            note_extra.append(f"Natura IVA: {natura_linea}")

        raw_lines.append(
            {
                "numero_linea": _child_text(linea, "NumeroLinea"),
                "codice_articolo": cod_art,
                "codice_fornitore": cod_forn,
                "codice_bobina": "",
                "descrizione": _child_text(linea, "Descrizione"),
                "unita_misura": _child_text(linea, "UnitaMisura"),
                "quantita": _parse_optional_decimal_str(_child_text(linea, "Quantita")) or 0.0,
                "moltiplicatore": 1.0,
                "prezzo_unitario": _parse_optional_decimal_str(_child_text(linea, "PrezzoUnitario")) or 0.0,
                "sconti": sconti_str,
                "prezzo_netto": 0.0,
                "importo_dichiarato": _parse_optional_decimal_str(_child_text(linea, "PrezzoTotale")),
                "aliquota_iva": _parse_optional_decimal_str(_child_text(linea, "AliquotaIVA")),
                "note": " | ".join(note_extra),
            }
        )

    corrections: List[str] = []
    righe, totale_calcolato = recalc_lines_and_total(raw_lines, collect_corrections=corrections)

    imponibile_ref = imponibile_tot if has_riepilogo else None
    tot_confronto, squadratura = compute_squaring(imponibile_ref, totale_dichiarato, totale_calcolato)
    stato_squadratura = is_within_squaring_tolerance(squadratura)

    # Pagamenti / scadenze
    pagamenti: List[Dict[str, Any]] = []
    for dp in _find_children(body, "DatiPagamento"):
        for det in _find_children(dp, "DettaglioPagamento"):
            pagamenti.append(
                {
                    "modalita": _child_text(det, "ModalitaPagamento"),
                    "scadenza": _child_text(det, "DataScadenzaPagamento")[:10],
                    "importo": _parse_optional_decimal_str(_child_text(det, "ImportoPagamento")),
                }
            )

    if tipo_doc == "DA_REVISIONARE":
        note_doc = f"TipoDocumento SDI non mappato ('{tipo_sdi or 'assente'}'): classificato DA_REVISIONARE (Regola 4)."
    elif not stato_squadratura:
        note_doc = (
            f"Squadratura {squadratura:.2f} EUR oltre tolleranza 0.05 EUR "
            f"(calcolato {totale_calcolato:.2f} vs riferimento {tot_confronto:.2f})."
        )
    else:
        note_doc = f"FatturaPA {tipo_sdi} letta in locale a costo AI zero."

    return {
        "source_format": "FATTURAPA_P7M" if is_p7m else "FATTURAPA_XML",
        "tipo_documento_sdi": tipo_sdi,
        "tipo_documento": tipo_doc,
        "fornitore": fornitore["nome"],
        "fornitore_piva": fornitore["piva"],
        "fornitore_cf": fornitore["codice_fiscale"],
        "fornitore_indirizzo": fornitore["indirizzo"],
        "acquirente_nome": acquirente["nome"],
        "acquirente_piva": acquirente["piva"],
        "numero_documento": numero_doc,
        "data_documento": data_doc,
        "divisa": divisa,
        "imponibile": imponibile_ref,
        "imposta": imposta_tot if has_riepilogo else None,
        "totale_dichiarato": totale_dichiarato,
        "totale_calcolato": totale_calcolato,
        "totale_confronto": tot_confronto,
        "squadratura": squadratura,
        "squadratura_ok": stato_squadratura,
        "righe": righe,
        "riepilogo_iva": riepiloghi,
        "riferimenti_ddt": ddt_refs,
        "pagamenti": pagamenti,
        "correzioni_regole": corrections,
        "note": note_doc,
        "xml_bytes": xml_bytes,
    }
