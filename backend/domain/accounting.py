"""Calcoli contabili deterministici: moltiplicatori, guardie sconti/IVA (Regola 1), bobine (Regola 2) e squadratura (Regola 3)."""

import re
from typing import Any, Dict, List, Optional, Set, Tuple

from backend.config import SQUARING_TOLERANCE_EUR
from backend.domain.validators import sanitize_codice_bobina

VALID_DIVISORS = (10.0, 100.0, 1000.0, 10000.0)
VALID_MULTIPLIERS = (1.0, 0.1, 0.01, 0.001, 0.0001)


def _to_float(val: Any, default: float = 0.0) -> float:
    if val is None or val == "":
        return default
    if isinstance(val, (int, float)):
        return float(val)
    s = str(val).strip().replace("€", "").replace("%", "").replace(" ", "")
    if "," in s and "." in s:
        s = s.replace(".", "").replace(",", ".")
    else:
        s = s.replace(",", ".")
    m = re.search(r"-?\d+(?:\.\d+)?", s)
    return float(m.group(0)) if m else default


def _to_optional_float(val: Any) -> Optional[float]:
    if val is None or val == "":
        return None
    if isinstance(val, (int, float)):
        return float(val)
    s = str(val).strip().replace("€", "").replace("%", "").replace(" ", "")
    if "," in s and "." in s:
        s = s.replace(".", "").replace(",", ".")
    else:
        s = s.replace(",", ".")
    m = re.search(r"-?\d+(?:\.\d+)?", s)
    return float(m.group(0)) if m else None


def normalize_multiplier_candidate(molt: float) -> float:
    """Converte divisori positivi (/10, /100, /1000, /10000) nel relativo inverso (Regola 1)."""
    if molt > 1.0 and molt in VALID_DIVISORS:
        return 1.0 / molt
    return molt if molt > 0 else 1.0


def parse_price_and_multiplier(prezzo_raw: Any, molt_raw: Any) -> Tuple[float, float]:
    """Estrae prezzo unitario e moltiplicatore anche da stringhe composte come '2,374/100' o '2374,28/1000,0'."""
    molt = normalize_multiplier_candidate(_to_float(molt_raw, 1.0))
    if isinstance(prezzo_raw, str) and "/" in prezzo_raw:
        left, right = prezzo_raw.split("/", 1)
        p_unit = _to_float(left, 0.0)
        div_val = _to_float(right, 1.0)
        if div_val in VALID_DIVISORS:
            molt = 1.0 / div_val
        elif div_val in VALID_MULTIPLIERS:
            molt = div_val
        return p_unit, molt
    return _to_float(prezzo_raw, 0.0), molt


def parse_sconti_cascata(sconti_str: Optional[str]) -> float:
    """Calcola il fattore moltiplicativo di una sequenza di sconti in cascata (es. '20+10' -> 0.72)."""
    raw = str(sconti_str or "").strip()
    if not raw or raw in ("0", "-"):
        return 1.0
    factor = 1.0
    for tok in re.split(r"[\+\s;]+", raw):
        tok = tok.strip().replace("%", "").replace(",", ".")
        if not tok:
            continue
        try:
            pct = float(tok)
        except ValueError:
            continue
        if 0.0 <= pct <= 100.0:
            factor *= 1.0 - (pct / 100.0)
    return factor


def _append_note(base: str, extra: str) -> str:
    return f"{base} | {extra}" if base else extra


def _sanitize_discounts(
    sconti_raw: Any,
    qty: float,
    molt: float,
    p_unit: float,
    p_netto: float,
    imp_dich: Optional[float],
    iva_val: Optional[float],
    note_str: str,
) -> Tuple[str, str]:
    """Applica le guardie della Regola 1 contro sconti fantasma (divisori Prezzo/molt o aliquota IVA)."""
    raw = str(sconti_raw if sconti_raw is not None else "").strip()
    sconti = "0" if (not raw or raw in ("-", "--")) else raw
    if sconti == "0":
        return sconti, note_str

    sc_clean = sconti.replace("%", "").replace(",", ".").strip()

    # 1) Divisori Prezzo/molt finiti per errore nella colonna sconti
    if sc_clean in ("1000", "10000") or (sc_clean == "100" and (imp_dich is None or imp_dich > 0)):
        note_str = _append_note(
            note_str,
            f"Sconto fantasma '{sconti}' azzerato -> '0' (divisore Prezzo/molt, Regola 1).",
        )
        return "0", note_str

    if sc_clean == "10" and imp_dich is not None and imp_dich > 0 and p_unit > 0 and qty > 0:
        imp_no_sc = round(qty * molt * p_unit, 2)
        imp_with_sc = round(qty * molt * p_unit * parse_sconti_cascata(sconti), 2)
        if abs(imp_dich - imp_no_sc) <= SQUARING_TOLERANCE_EUR and abs(imp_dich - imp_with_sc) > SQUARING_TOLERANCE_EUR:
            note_str = _append_note(
                note_str,
                f"Sconto fantasma '{sconti}' azzerato -> '0' (probabile divisore /10, Regola 1).",
            )
            return "0", note_str

    # 2) Aliquota IVA (es. 22, 10, 4) finita per errore nella colonna sconti
    if iva_val is not None:
        try:
            sc_num = float(sc_clean)
        except ValueError:
            sc_num = None
        if sc_num is not None and abs(sc_num - iva_val) < 1e-6:
            no_discount_evidence = False
            if imp_dich is not None and imp_dich > 0 and p_unit > 0 and qty > 0:
                imp_no_sc = round(qty * molt * p_unit, 2)
                imp_with_sc = round(qty * molt * p_unit * parse_sconti_cascata(sconti), 2)
                if abs(imp_dich - imp_no_sc) <= SQUARING_TOLERANCE_EUR and abs(imp_dich - imp_with_sc) > SQUARING_TOLERANCE_EUR:
                    no_discount_evidence = True
            elif p_unit > 0 and p_netto > 0 and abs(p_netto - p_unit) <= 1e-6:
                no_discount_evidence = True
            elif imp_dich is None and p_netto <= 0:
                no_discount_evidence = True

            if no_discount_evidence:
                note_str = _append_note(
                    note_str,
                    f"Sconto '{sconti}' azzerato -> '0' (coincide con aliquota IVA senza evidenza di sconto reale, Regola 1).",
                )
                return "0", note_str

    return sconti, note_str


def recalc_lines_and_total(righe_in: List[Dict[str, Any]]) -> Tuple[List[Dict[str, Any]], float]:
    """Normalizza e ricalcola tutte le righe articolo applicando le Regole 1 e 2."""
    out: List[Dict[str, Any]] = []
    tot_calc = 0.0
    seen_bobine: Set[str] = set()

    for r in righe_in or []:
        qty = _to_float(r.get("quantita"), 0.0)
        p_unit, molt = parse_price_and_multiplier(r.get("prezzo_unitario"), r.get("moltiplicatore"))
        p_netto = _to_float(r.get("prezzo_netto"), 0.0)
        note_str = str(r.get("note") or r.get("note_riga") or "").strip()
        imp_dich = _to_optional_float(r.get("importo_dichiarato"))
        iva_val = _to_optional_float(r.get("aliquota_iva"))

        # Regola 1: sconti puliti e guardie anti-divisore / anti-IVA
        sconti, note_str = _sanitize_discounts(
            r.get("sconti"), qty, molt, p_unit, p_netto, imp_dich, iva_val, note_str
        )

        # Regola 2: codice bobina solo numerico e univoco per riga articolo
        bobina, bobina_note = sanitize_codice_bobina(r.get("codice_bobina"))
        if bobina_note:
            note_str = _append_note(note_str, bobina_note)
        if bobina:
            if bobina in seen_bobine:
                note_str = _append_note(
                    note_str,
                    f"Codice bobina duplicato '{bobina}' rimosso da questa riga (univoco per riga, Regola 2).",
                )
                bobina = ""
            else:
                seen_bobine.add(bobina)

        unit_eff = p_netto if p_netto > 0 else (p_unit * parse_sconti_cascata(sconti))

        # Riallineamento automatico moltiplicatore se coerente con importo dichiarato di riga
        if imp_dich is not None and abs(molt - 1.0) > 1e-9 and qty > 0 and unit_eff > 0:
            imp_with_molt = round(qty * molt * unit_eff, 2)
            imp_no_molt = round(qty * unit_eff, 2)
            if abs(imp_dich - imp_no_molt) <= SQUARING_TOLERANCE_EUR and abs(imp_dich - imp_with_molt) > SQUARING_TOLERANCE_EUR:
                note_str = _append_note(
                    note_str,
                    f"Molt. corretto automaticamente {molt} -> 1.0 (coerente con importo dichiarato).",
                )
                molt = 1.0
            elif abs(imp_dich - imp_with_molt) > SQUARING_TOLERANCE_EUR:
                for candidate in VALID_MULTIPLIERS:
                    if abs(candidate - molt) <= 1e-9:
                        continue
                    if abs(imp_dich - round(qty * candidate * unit_eff, 2)) <= SQUARING_TOLERANCE_EUR:
                        note_str = _append_note(
                            note_str,
                            f"Molt. riallineato {molt} -> {candidate} (coerente con importo dichiarato).",
                        )
                        molt = candidate
                        break

        imp = round(qty * molt * unit_eff, 2)
        tot_calc += imp
        out.append(
            {
                "codice_articolo": str(r.get("codice_articolo") or "").strip(),
                "codice_bobina": bobina,
                "descrizione": str(r.get("descrizione") or "").strip(),
                "unita_misura": str(r.get("unita_misura") or "").strip(),
                "quantita": qty,
                "moltiplicatore": molt,
                "prezzo_unitario": p_unit,
                "sconti": sconti,
                "prezzo_netto": round(unit_eff, 6),
                "importo_calcolato": imp,
                "importo_dichiarato": imp_dich,
                "aliquota_iva": iva_val,
                "note": note_str,
            }
        )

    return out, round(tot_calc, 2)


def compute_squaring(
    imponibile: Optional[float],
    totale_dichiarato: Optional[float],
    totale_calcolato: float,
) -> Tuple[Optional[float], Optional[float]]:
    """Applica Regola 3: precedenza rigorosa di imponibile su totale_dichiarato e calcolo squadratura."""
    tot_confronto = imponibile if imponibile is not None else totale_dichiarato
    if tot_confronto is None:
        return None, None
    squad = round(abs(float(tot_confronto) - float(totale_calcolato)), 2)
    return float(tot_confronto), squad


def is_within_squaring_tolerance(squadratura: Optional[float]) -> bool:
    """Restituisce True se la squadratura rientra nella tolleranza inviolabile di 0.05 EUR."""
    if squadratura is None:
        return True
    return abs(float(squadratura)) <= SQUARING_TOLERANCE_EUR
