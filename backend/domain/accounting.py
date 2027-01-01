"""Calcoli contabili deterministici: moltiplicatori, guardie sconti/IVA (Regola 1), bobine (Regola 2) e squadratura (Regola 3)."""

import re
from decimal import Decimal, ROUND_HALF_UP
from typing import Any, Dict, List, Optional, Set, Tuple

from backend.config import SQUARING_TOLERANCE_EUR
from backend.domain.validators import sanitize_codice_bobina

VALID_DIVISORS = (10.0, 100.0, 1000.0, 10000.0)
VALID_MULTIPLIERS = (1.0, 0.1, 0.01, 0.001, 0.0001)


def round_half_up(val: float, decimals: int = 2) -> float:
    """Arrotondamento commerciale italiano ROUND_HALF_UP (0.005 -> 0.01) basato su Decimal."""
    quant = Decimal("1").scaleb(-max(0, int(decimals)))
    return float(Decimal(str(val)).quantize(quant, rounding=ROUND_HALF_UP))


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
    if molt in VALID_DIVISORS:
        return 1.0 / molt
    if 0.0 < molt <= 1.0:
        return molt
    return 1.0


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
    """Calcola il fattore moltiplicativo di una sequenza di sconti in cascata (es. '20+10', '-30,00 -10,00', '30/10')."""
    raw = str(sconti_str or "").strip()
    if not raw or raw in ("0", "-", "--"):
        return 1.0
    factor = 1.0
    for tok in re.split(r"[\+\s;/]+|(?<=\d)-", raw):
        tok = tok.strip().replace("%", "").replace(",", ".")
        if tok.startswith("-") and len(tok) > 1:
            tok = tok[1:]
        if not tok or tok == "-":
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
) -> Tuple[str, str, bool]:
    """Applica le guardie della Regola 1 contro sconti fantasma (divisori Prezzo/molt o aliquota IVA, anche composti)."""
    raw = str(sconti_raw if sconti_raw is not None else "").strip()
    sconti = "0" if (not raw or raw in ("-", "--")) else raw
    if sconti == "0":
        return sconti, note_str, False

    raw_tokens = [t.strip() for t in re.split(r"[\+\s;/]+|(?<=\d)-", sconti.replace("%", "")) if t.strip()]
    if len(raw_tokens) > 1:
        kept_tokens: List[str] = []
        any_removed = False
        for i, tok in enumerate(raw_tokens):
            others = [t for j, t in enumerate(raw_tokens) if j != i]
            other_factor = parse_sconti_cascata("+".join(others)) if others else 1.0
            eff_p_unit = p_unit * other_factor
            san_tok, note_str, tok_san = _sanitize_discounts(
                tok, qty, molt, eff_p_unit, p_netto, imp_dich, iva_val, note_str
            )
            if tok_san:
                any_removed = True
            elif san_tok != "0":
                kept_tokens.append(san_tok)
        final_sc = "+".join(kept_tokens) if kept_tokens else "0"
        return final_sc, note_str, any_removed

    sc_clean = sconti.replace("%", "").replace(",", ".").strip()
    try:
        sc_num: Optional[float] = float(sc_clean)
    except ValueError:
        sc_num = None
    sc_abs: Optional[float] = abs(sc_num) if sc_num is not None else None
    if sc_abs is not None and sc_abs < 1e-9:
        return "0", note_str, False

    # 1) Divisori Prezzo/molt finiti per errore nella colonna sconti (anche formattati es. '100,00' o '-100')
    is_mult_denom = (
        sc_abs is not None
        and molt < 1.0
        and abs(sc_abs - (1.0 / molt)) < 1e-4
        and (imp_dich is None or imp_dich > 0)
    )
    is_ghost_100 = (
        sc_abs is not None
        and abs(sc_abs - 100.0) < 1e-6
        and (
            molt < 1.0
            or (imp_dich is not None and imp_dich > 0)
            or (imp_dich is None and p_netto > 0)
        )
    )
    if (
        is_mult_denom
        or (sc_abs is not None and sc_abs in (1000.0, 10000.0))
        or is_ghost_100
    ):
        note_str = _append_note(
            note_str,
            f"Sconto fantasma '{sconti}' azzerato -> '0' (divisore Prezzo/molt, Regola 1).",
        )
        return "0", note_str, True

    if sc_abs is not None and abs(sc_abs - 10.0) < 1e-6 and imp_dich is not None and imp_dich > 0 and p_unit > 0 and qty > 0:
        imp_no_sc = round_half_up(qty * molt * p_unit, 2)
        imp_with_sc = round_half_up(qty * molt * p_unit * parse_sconti_cascata(sconti), 2)
        if abs(imp_dich - imp_no_sc) <= SQUARING_TOLERANCE_EUR and abs(imp_dich - imp_with_sc) > SQUARING_TOLERANCE_EUR:
            note_str = _append_note(
                note_str,
                f"Sconto fantasma '{sconti}' azzerato -> '0' (probabile divisore /10, Regola 1).",
            )
            return "0", note_str, True

    # 2) Aliquota IVA (es. 22, -22, 22,00, 10, 5, 4) finita per errore nella colonna sconti (anche se aliquota_iva e' null)
    common_iva_rates = (4.0, 5.0, 10.0, 22.0)
    matches_iva = sc_abs is not None and (
        (iva_val is not None and abs(sc_abs - iva_val) < 1e-6)
        or (iva_val is None and any(abs(sc_abs - r) < 1e-6 for r in common_iva_rates))
    )
    if matches_iva:
        no_discount_evidence = False
        if imp_dich is not None and imp_dich > 0 and p_unit > 0 and qty > 0:
            sc_factor = parse_sconti_cascata(sconti)
            for m_cand in (molt,) + tuple(m for m in VALID_MULTIPLIERS if abs(m - molt) > 1e-9):
                imp_no_sc = round_half_up(qty * m_cand * p_unit, 2)
                imp_with_sc = round_half_up(qty * m_cand * p_unit * sc_factor, 2)
                if abs(imp_dich - imp_no_sc) <= SQUARING_TOLERANCE_EUR and abs(imp_dich - imp_with_sc) > SQUARING_TOLERANCE_EUR:
                    no_discount_evidence = True
                    break
        elif p_unit > 0 and p_netto > 0 and abs(p_netto - p_unit) <= 1e-4:
            no_discount_evidence = True
        elif iva_val is not None and imp_dich is None and p_netto <= 0:
            no_discount_evidence = True

        if no_discount_evidence:
            note_str = _append_note(
                note_str,
                f"Sconto '{sconti}' azzerato -> '0' (coincide con aliquota IVA senza evidenza di sconto reale, Regola 1).",
            )
            return "0", note_str, True

    return sconti, note_str, False


def recalc_lines_and_total(
    righe_in: List[Dict[str, Any]],
    default_divisor: Optional[float] = None,
    collect_corrections: Optional[List[str]] = None,
) -> Tuple[List[Dict[str, Any]], float]:
    """Normalizza e ricalcola tutte le righe applicando Regole 1-2, SET_DIVISORE e guardia moltiplicatore anche su 1.0."""
    out: List[Dict[str, Any]] = []
    tot_calc = 0.0
    seen_bobine: Set[str] = set()
    rule_mult: Optional[float] = None
    if default_divisor is not None and default_divisor > 0:
        rule_mult = normalize_multiplier_candidate(float(default_divisor))

    for idx, r in enumerate(righe_in or [], start=1):
        qty = _to_float(r.get("quantita"), 0.0)
        p_unit, molt = parse_price_and_multiplier(r.get("prezzo_unitario"), r.get("moltiplicatore"))
        p_netto = _to_float(r.get("prezzo_netto"), 0.0)
        orig_note = str(r.get("note") or r.get("note_riga") or "").strip()
        note_str = orig_note
        imp_dich = _to_optional_float(r.get("importo_dichiarato"))
        iva_val = _to_optional_float(r.get("aliquota_iva"))

        # Regola 1: sconti puliti e guardie anti-divisore / anti-IVA
        note_before = note_str
        sconti, note_str, discount_sanitized = _sanitize_discounts(
            r.get("sconti"), qty, molt, p_unit, p_netto, imp_dich, iva_val, note_str
        )
        if collect_corrections is not None and note_str != note_before:
            added = note_str[len(note_before) :].lstrip(" |")
            if added:
                collect_corrections.append(f"Riga {idx}: {added}")

        # Regola 2: codice bobina solo numerico e univoco per riga articolo
        bobina, bobina_note = sanitize_codice_bobina(r.get("codice_bobina"))
        if bobina_note:
            note_str = _append_note(note_str, bobina_note)
            if collect_corrections is not None:
                collect_corrections.append(f"Riga {idx}: {bobina_note}")
        if bobina:
            if bobina in seen_bobine:
                dup_msg = f"Codice bobina duplicato '{bobina}' rimosso da questa riga (univoco per riga, Regola 2)."
                note_str = _append_note(note_str, dup_msg)
                if collect_corrections is not None:
                    collect_corrections.append(f"Riga {idx}: {dup_msg}")
                bobina = ""
            else:
                seen_bobine.add(bobina)

        sc_factor = parse_sconti_cascata(sconti)
        unit_from_list = p_unit * sc_factor

        # Evita doppia applicazione del moltiplicatore: se Gemini ha messo in prezzo_netto un valore
        # gia' diviso per /10../10000 (es. p_unit=8847.36, molt=0.001, p_netto=8.84736), usa la scala
        # di prezzo_unitario (8847.36) preservando molt=0.001 cosi' backend e UI live coincidono al centesimo!
        p_netto_prescaled = False
        if p_unit > 0 and p_netto > 0:
            if molt < 1.0 and abs(p_netto - (unit_from_list * molt)) <= max(0.02, abs(unit_from_list * molt) * 0.02):
                p_netto_prescaled = True
            elif (
                molt < 1.0
                and imp_dich is not None
                and qty > 0
                and abs(imp_dich - round(qty * molt * unit_from_list, 2)) <= SQUARING_TOLERANCE_EUR
                and abs(imp_dich - round(qty * molt * p_netto, 2)) > SQUARING_TOLERANCE_EUR
            ):
                p_netto_prescaled = True

        # Se sconti reali sono presenti ma Gemini aveva copiato p_unit in p_netto senza applicarli (es. '-30,00 -10,00'),
        # preferisci p_unit * sc_factor quando quadra meglio con importo_dichiarato.
        use_list_calc = (
            p_netto <= 0
            or p_netto_prescaled
            or (discount_sanitized and p_unit > 0)
            or (
                p_unit > 0
                and sc_factor < 0.999999
                and abs(p_netto - p_unit) <= 1e-4
                and (
                    imp_dich is None
                    or abs(imp_dich - round_half_up(qty * molt * unit_from_list, 2))
                    < abs(imp_dich - round_half_up(qty * molt * p_netto, 2))
                )
            )
        )
        # Se era un vero sconto 100% (omaggio), preserva unit_eff = 0.0
        if not discount_sanitized and sc_factor <= 1e-9 and p_unit > 0:
            unit_eff = 0.0
        else:
            unit_eff = unit_from_list if use_list_calc else p_netto

        # Applicazione regola utente SET_DIVISORE se la riga non ha un moltiplicatore esplicito (< 1.0)
        if rule_mult is not None and abs(rule_mult - 1.0) > 1e-9 and abs(molt - 1.0) <= 1e-9:
            apply_rule_div = True
            if imp_dich is not None and qty > 0 and unit_eff > 0:
                imp_as_is = round(qty * unit_eff, 2)
                imp_with_rule = round(qty * rule_mult * unit_eff, 2)
                # Non forzare il divisore se la riga quadrava gia' esattamente con 1.0
                if abs(imp_dich - imp_as_is) <= SQUARING_TOLERANCE_EUR and abs(imp_dich - imp_with_rule) > SQUARING_TOLERANCE_EUR:
                    apply_rule_div = False
            if apply_rule_div:
                molt = rule_mult
                div_msg = f"Applicato divisore da regola utente SET_DIVISORE (molt={molt})."
                note_str = _append_note(note_str, div_msg)
                if collect_corrections is not None:
                    collect_corrections.append(f"Riga {idx}: {div_msg}")

        # Riallineamento automatico moltiplicatore (anche quando Gemini ha lasciato 1.0 dimenticando /10../10000!)
        if imp_dich is not None and qty > 0 and unit_eff > 0:
            imp_curr = round(qty * molt * unit_eff, 2)
            if abs(imp_dich - imp_curr) > SQUARING_TOLERANCE_EUR:
                for candidate in VALID_MULTIPLIERS:
                    if abs(candidate - molt) <= 1e-9:
                        continue
                    if abs(imp_dich - round(qty * candidate * unit_eff, 2)) <= SQUARING_TOLERANCE_EUR:
                        molt_msg = (
                            f"Molt. riallineato automaticamente {molt} -> {candidate} "
                            f"(coerente con importo dichiarato {imp_dich:.2f})."
                        )
                        note_str = _append_note(note_str, molt_msg)
                        if collect_corrections is not None:
                            collect_corrections.append(f"Riga {idx}: {molt_msg}")
                        molt = candidate
                        break

        imp = round_half_up(qty * molt * unit_eff, 2)
        tot_calc = round_half_up(tot_calc + imp, 2)
        out.append(
            {
                "codice_articolo": str(r.get("codice_articolo") or "").strip(),
                "codice_fornitore": str(r.get("codice_fornitore") or "").strip(),
                "codice_bobina": bobina,
                "descrizione": str(r.get("descrizione") or "").strip(),
                "unita_misura": str(r.get("unita_misura") or "").strip(),
                "quantita": qty,
                "moltiplicatore": molt,
                "prezzo_unitario": p_unit,
                "sconti": sconti,
                "prezzo_netto": round_half_up(unit_eff, 6),
                "importo_calcolato": imp,
                "importo_dichiarato": imp_dich,
                "aliquota_iva": iva_val,
                "note": note_str,
            }
        )

    return out, round_half_up(tot_calc, 2)


def compute_squaring(
    imponibile: Optional[float],
    totale_dichiarato: Optional[float],
    totale_calcolato: float,
) -> Tuple[Optional[float], Optional[float]]:
    """Applica Regola 3: precedenza rigorosa di imponibile su totale_dichiarato e calcolo squadratura in Decimal."""
    tot_confronto = imponibile if imponibile is not None else totale_dichiarato
    if tot_confronto is None:
        return None, None
    d_rif = Decimal(str(tot_confronto))
    d_calc = Decimal(str(totale_calcolato))
    squad = float(abs(d_rif - d_calc).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))
    return float(tot_confronto), squad


def is_within_squaring_tolerance(squadratura: Optional[float]) -> bool:
    """Restituisce True se la squadratura rientra nella tolleranza inviolabile di 0.05 EUR."""
    if squadratura is None:
        return True
    return abs(float(squadratura)) <= SQUARING_TOLERANCE_EUR
