"""
Archivio Documenti Pro v3.1.6 — archivio_ddt_v3_reconcile.py
Riconciliazione mensile tra DDT e Fatture (riferimenti incrociati e totali).
"""

import re
from typing import Any, Dict, List, Optional

from archivio_ddt_v3_database import list_documents


def _norm_num(val: str) -> str:
    return re.sub(r"[^A-Z0-9]", "", str(val or "").upper())


def reconcile_month(anno: Optional[int] = None, mese: Optional[int] = None) -> Dict[str, Any]:
    docs = list_documents(anno=anno, mese=mese)
    ddt_list = [d for d in docs if str(d.get("tipo_documento") or "").upper() == "DDT" and str(d.get("stato") or "").upper() != "SCARTATO"]
    fat_list = [d for d in docs if str(d.get("tipo_documento") or "").upper() == "FATTURA" and str(d.get("stato") or "").upper() != "SCARTATO"]

    ddt_by_num = {_norm_num(d.get("numero_ddt") or ""): d for d in ddt_list if _norm_num(d.get("numero_ddt") or "")}
    matched_ddt_nums = set()
    matches: List[Dict[str, Any]] = []

    for f in fat_list:
        rif = str(f.get("riferimenti_ddt") or "")
        tokens = [t for t in re.split(r"[,;\s/]+", rif) if len(_norm_num(t)) >= 2]
        found_nums = []
        for t in tokens:
            nt = _norm_num(t)
            if nt in ddt_by_num:
                matched_ddt_nums.add(nt)
                found_nums.append(ddt_by_num[nt].get("numero_ddt"))
        if found_nums:
            matches.append({
                "fattura_id": f.get("id"),
                "fattura_numero": f.get("numero_ddt"),
                "fornitore": f.get("fornitore"),
                "ddt_collegati": found_nums,
            })

    unmatched_ddt = [
        {
            "id": d.get("id"),
            "fornitore": d.get("fornitore"),
            "numero_ddt": d.get("numero_ddt"),
            "data_ddt": d.get("data_ddt"),
            "totale_calcolato": d.get("totale_calcolato"),
        }
        for k, d in ddt_by_num.items()
        if k not in matched_ddt_nums
    ]

    return {
        "anno": anno,
        "mese": mese,
        "totale_ddt": len(ddt_list),
        "totale_fatture": len(fat_list),
        "abbinamenti": matches,
        "ddt_senza_fattura": unmatched_ddt,
    }