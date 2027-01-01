"""Riconciliazione mensile tra DDT e Fatture (riferimenti incrociati e DDT scoperti)."""

import re
from typing import Any, Dict, List, Optional

from backend.domain.validators import norm_vendor_key
from backend.storage.database import list_documents


def _norm_num(val: str) -> str:
    return re.sub(r"[^A-Z0-9]", "", str(val or "").upper())


def reconcile_month(anno: Optional[int] = None, mese: Optional[int] = None) -> Dict[str, Any]:
    """Confronta DDT e Fatture del periodo abbinando per fornitore + numero (senza spezzare '/')."""
    docs = list_documents(anno=anno, mese=mese)
    ddt_list = [
        d for d in docs
        if str(d.get("tipo_documento") or "").upper() == "DDT"
        and str(d.get("stato") or "").upper() != "SCARTATO"
    ]
    fat_list = [
        d for d in docs
        if str(d.get("tipo_documento") or "").upper() == "FATTURA"
        and str(d.get("stato") or "").upper() != "SCARTATO"
    ]

    ddt_by_key = {
        (norm_vendor_key(d.get("fornitore") or ""), _norm_num(d.get("numero_ddt") or "")): d
        for d in ddt_list
        if _norm_num(d.get("numero_ddt") or "")
    }
    matched_ddt_keys = set()
    matches: List[Dict[str, Any]] = []

    for f in fat_list:
        rif = str(f.get("riferimenti_ddt") or "")
        vkey = norm_vendor_key(f.get("fornitore") or "")
        tokens = [t for t in re.split(r"[,;\s]+", rif) if len(_norm_num(t)) >= 2]
        found_nums = []
        for t in tokens:
            dk = (vkey, _norm_num(t))
            if dk in ddt_by_key:
                matched_ddt_keys.add(dk)
                found_nums.append(ddt_by_key[dk].get("numero_ddt"))
        if found_nums:
            matches.append(
                {
                    "fattura_id": f.get("id"),
                    "fattura_numero": f.get("numero_ddt"),
                    "fornitore": f.get("fornitore"),
                    "data_fattura": f.get("data_ddt"),
                    "totale_fattura": f.get("imponibile") or f.get("totale_calcolato"),
                    "ddt_collegati": found_nums,
                }
            )

    unmatched_ddt = [
        {
            "id": d.get("id"),
            "fornitore": d.get("fornitore"),
            "numero_ddt": d.get("numero_ddt"),
            "data_ddt": d.get("data_ddt"),
            "totale_calcolato": d.get("totale_calcolato"),
            "stato": d.get("stato"),
        }
        for k, d in ddt_by_key.items()
        if k not in matched_ddt_keys
    ]

    return {
        "anno": anno,
        "mese": mese,
        "totale_ddt": len(ddt_list),
        "totale_fatture": len(fat_list),
        "abbinamenti": matches,
        "ddt_senza_fattura": unmatched_ddt,
    }
