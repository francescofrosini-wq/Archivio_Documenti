"""
Archivio Documenti Pro v3.1.6 — archivio_ddt_v3_services.py
Strato applicativo per calcoli fiscali/riga, propagazione codice_bobina,
guardie anti-sconto fantasma (Prezzo/molt e C. Iva), normalizzazione chiavi
documento e salvataggio non distruttivo (Smart Merge).
"""

import hashlib
import re
from typing import Any, Dict, List, Optional, Tuple

from pypdf import PdfReader, PdfWriter

from archivio_ddt_v3_ai import check_recipient_matches_company, get_company_profile
from archivio_ddt_v3_database import add_log, get_conn, parse_ddt_date, resolve_archived_pdf_path
from archivio_ddt_v3_rules import ALLOWED_TIPI_DOC

SQUARING_TOLERANCE_EUR = 0.05


def _merge_pdf_files(prev_pdf_path: Optional[str], new_pdf_path: str, doc_id: int) -> str:
    if not prev_pdf_path:
        return new_pdf_path
    prev_resolved = resolve_archived_pdf_path(prev_pdf_path)
    new_resolved = resolve_archived_pdf_path(new_pdf_path)
    if not prev_resolved or not new_resolved:
        return new_pdf_path or str(prev_pdf_path)
    if prev_resolved.resolve() == new_resolved.resolve():
        return str(prev_resolved)
    try:
        prev_sha = hashlib.sha256(prev_resolved.read_bytes()).hexdigest()
        new_sha = hashlib.sha256(new_resolved.read_bytes()).hexdigest()
        if prev_sha == new_sha:
            return str(prev_resolved)
        writer = PdfWriter()
        for src_p in (prev_resolved, new_resolved):
            reader = PdfReader(str(src_p))
            for page in reader.pages:
                writer.add_page(page)
        merged_name = f"{prev_resolved.stem}_merged_{new_sha[:6]}.pdf"
        merged_path = prev_resolved.parent / merged_name
        with open(merged_path, "wb") as out_f:
            writer.write(out_f)
        add_log(
            "INFO",
            "SMART_MERGE",
            f"Doc #{doc_id}: PDF uniti ({prev_resolved.name} + {new_resolved.name} -> {merged_path.name}).",
            documento_id=doc_id,
        )
        return str(merged_path)
    except Exception as exc:
        add_log("WARN", "SMART_MERGE", f"Doc #{doc_id}: merge PDF fallito ({exc}), mantengo nuovo PDF.", documento_id=doc_id)
        return str(new_resolved)


def normalize_tipo_doc(val: Optional[str], fallback: str = "DDT") -> str:
    raw = str(val or "").strip().upper()
    if not raw:
        return fallback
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
    return fallback


def parse_sconti_cascata(sconti_str: Optional[str]) -> float:
    raw = str(sconti_str or "").strip()
    if not raw:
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
            factor *= (1.0 - (pct / 100.0))
    return factor


def _normalize_multiplier_candidate(molt: float) -> float:
    if molt > 1.0 and molt in (10.0, 100.0, 1000.0, 10000.0):
        return 1.0 / molt
    return molt


def recalc_lines_and_total(righe_in: List[Dict[str, Any]]) -> Tuple[List[Dict[str, Any]], float]:
    out: List[Dict[str, Any]] = []
    tot_calc = 0.0
    for r in righe_in or []:
        qty = float(r.get("quantita") or 0.0)
        raw_molt = float(r.get("moltiplicatore") if r.get("moltiplicatore") not in (None, "") else 1.0)
        molt = _normalize_multiplier_candidate(raw_molt)
        p_unit = float(r.get("prezzo_unitario") or 0.0)
        p_netto = float(r.get("prezzo_netto") or 0.0)
        sconti_raw = str(r.get("sconti") if r.get("sconti") is not None else "").strip()
        sconti = "0" if (not sconti_raw or sconti_raw == "-") else sconti_raw
        note_str = str(r.get("note") or r.get("note_riga") or "")
        imp_dich_raw = r.get("importo_dichiarato")
        iva_raw = r.get("aliquota_iva")

        if sconti in ("10", "100", "1000", "10000") and imp_dich_raw not in (None, ""):
            try:
                if float(imp_dich_raw) > 0:
                    note_str = (note_str + " | " if note_str else "") + f"Sconto fantasma '{sconti}' ignorato -> '0' (probabile divisore Prezzo/molt)."
                    sconti = "0"
            except (TypeError, ValueError):
                pass

        if sconti not in ("", "0") and iva_raw not in (None, "") and imp_dich_raw not in (None, "") and p_unit > 0 and qty > 0:
            try:
                sc_num = float(sconti.replace("%", "").replace(",", "."))
                iva_num = float(iva_raw)
                imp_dich_val = float(imp_dich_raw)
                if abs(sc_num - iva_num) < 1e-6 and imp_dich_val > 0:
                    imp_no_sc = round(qty * molt * p_unit, 2)
                    imp_with_sc = round(qty * molt * p_unit * parse_sconti_cascata(sconti), 2)
                    if abs(imp_dich_val - imp_no_sc) <= 0.05 and abs(imp_dich_val - imp_with_sc) > 0.05:
                        note_str = (note_str + " | " if note_str else "") + f"Sconto '{sconti}' rimosso -> '0' (coincide con aliquota IVA)."
                        sconti = "0"
            except (TypeError, ValueError):
                pass

        unit_eff = p_netto if p_netto > 0 else (p_unit * parse_sconti_cascata(sconti))

        if imp_dich_raw not in (None, "") and abs(molt - 1.0) > 1e-9 and qty > 0 and unit_eff > 0:
            try:
                imp_dich_val = float(imp_dich_raw)
                imp_with_molt = round(qty * molt * unit_eff, 2)
                imp_no_molt = round(qty * unit_eff, 2)
                if abs(imp_dich_val - imp_no_molt) <= 0.05 and abs(imp_dich_val - imp_with_molt) > 0.05:
                    note_str = (note_str + " | " if note_str else "") + f"Molt. corretto automaticamente {molt} -> 1.0 (coerente con importo dichiarato)."
                    molt = 1.0
                else:
                    for candidate in (1.0, 0.1, 0.01, 0.001, 0.0001):
                        if abs(candidate - molt) <= 1e-9:
                            continue
                        if abs(imp_dich_val - round(qty * candidate * unit_eff, 2)) <= 0.05:
                            note_str = (note_str + " | " if note_str else "") + f"Molt. riallineato {molt} -> {candidate} (coerente con importo dichiarato)."
                            molt = candidate
                            break
            except (TypeError, ValueError):
                pass

        imp = round(qty * molt * unit_eff, 2)
        tot_calc += imp
        out.append({
            "codice_articolo": str(r.get("codice_articolo") or ""),
            "codice_bobina": str(r.get("codice_bobina") or ""),
            "descrizione": str(r.get("descrizione") or ""),
            "unita_misura": str(r.get("unita_misura") or ""),
            "quantita": qty,
            "moltiplicatore": molt,
            "prezzo_unitario": p_unit,
            "sconti": sconti,
            "prezzo_netto": unit_eff,
            "importo_calcolato": imp,
            "importo_dichiarato": r.get("importo_dichiarato"),
            "aliquota_iva": r.get("aliquota_iva"),
            "note": note_str,
        })
    return out, round(tot_calc, 2)


def norm_vendor_key(val: str) -> str:
    s = re.sub(r"[^A-Z0-9]", "", (val or "").upper())
    for suffix in ("SRLS", "SRL", "SPA", "SNC", "SAS", "SOC"):
        if s.endswith(suffix) and len(s) > len(suffix) + 2:
            s = s[: -len(suffix)]
            break
    return s


def norm_doc_num_key(val: str) -> str:
    return re.sub(r"[^A-Z0-9]", "", (val or "").upper())


def compute_ddt_key(fornitore: str, numero_ddt: str, tipo_documento: str) -> str:
    tipo_norm = normalize_tipo_doc(tipo_documento, "DDT")
    return hashlib.sha256(
        f"{norm_vendor_key(fornitore)}|{norm_doc_num_key(numero_ddt)}|{tipo_norm}".encode("utf-8")
    ).hexdigest()


def compute_squaring(
    imponibile: Optional[float],
    totale_dichiarato: Optional[float],
    totale_calcolato: float,
) -> Tuple[Optional[float], Optional[float]]:
    tot_confronto = imponibile if imponibile is not None else totale_dichiarato
    if tot_confronto is None:
        return None, None
    squad = round(abs(float(tot_confronto) - float(totale_calcolato)), 2)
    return float(tot_confronto), squad


def save_extracted_document(
    *,
    fornitore: str,
    destinatario_nome: str,
    destinatario_piva: str,
    tipo_documento: str,
    numero_ddt: str,
    data_ddt: str,
    pdf_path: str,
    pdf_sha256: str,
    totale_dichiarato: Optional[float],
    imponibile: Optional[float],
    iva_importo: Optional[float],
    totale_ivato: Optional[float],
    data_scadenza: Optional[str],
    riferimenti_ddt: Optional[str],
    ddt_cieco: bool,
    modello_ai: str,
    righe_in: List[Dict[str, Any]],
    motivo_extra: str = "",
    replace_existing: bool = False,
    target_doc_id: Optional[int] = None,
) -> Tuple[int, str, bool]:
    anno, mese, data_norm = parse_ddt_date(data_ddt)
    tipo_norm = normalize_tipo_doc(tipo_documento, "DDT")
    righe_norm, tot_calc = recalc_lines_and_total(righe_in)
    ddt_key = compute_ddt_key(fornitore, numero_ddt, tipo_norm)

    merged = False
    righe_to_insert = righe_norm
    final_pdf_path = pdf_path
    with get_conn() as conn:
        existing = None
        if replace_existing and target_doc_id is not None:
            existing = conn.execute("SELECT id, stato, pdf_path FROM documenti WHERE id = ?", (int(target_doc_id),)).fetchone()
            if existing:
                conflict = conn.execute(
                    "SELECT id FROM documenti WHERE ddt_key = ? AND id <> ?",
                    (ddt_key, int(existing["id"])),
                ).fetchone()
                if conflict:
                    add_log(
                        "WARN",
                        "AI_PRO",
                        f"Doc #{existing['id']}: ddt_key {ddt_key[:12]} già presente su #{conflict['id']}, mantengo aggiornamento su #{existing['id']}.",
                        documento_id=int(existing["id"]),
                    )
        if existing is None:
            existing = conn.execute("SELECT id, stato, pdf_path FROM documenti WHERE ddt_key = ?", (ddt_key,)).fetchone()

        if existing and replace_existing:
            doc_id = int(existing["id"])
            merged = False
            final_pdf_path = existing["pdf_path"] or pdf_path
            righe_to_insert = righe_norm
            add_log(
                "INFO",
                "AI_PRO",
                f"Doc #{doc_id} ({ddt_key[:12]}): sostituzione integrale righe ({len(righe_to_insert)}) e anagrafica senza Smart Merge.",
                documento_id=doc_id,
            )
        elif existing:
            doc_id = int(existing["id"])
            merged = True
            final_pdf_path = _merge_pdf_files(existing["pdf_path"], pdf_path, doc_id)
            prev_rows = [
                dict(r)
                for r in conn.execute(
                    "SELECT codice_articolo, codice_bobina, descrizione, unita_misura, quantita, moltiplicatore, "
                    "prezzo_unitario, sconti, prezzo_netto, importo_calcolato, importo_dichiarato, "
                    "aliquota_iva, note FROM righe WHERE documento_id = ? ORDER BY id ASC",
                    (doc_id,),
                ).fetchall()
            ]
            seen_keys = {
                (
                    str(r.get("codice_articolo") or "").strip().upper(),
                    str(r.get("codice_bobina") or "").strip().upper(),
                    str(r.get("descrizione") or "").strip().upper()[:60],
                    round(float(r.get("quantita") or 0.0), 3),
                    round(float(r.get("importo_calcolato") or 0.0), 2),
                )
                for r in prev_rows
            }
            combined_rows = list(prev_rows)
            skipped_rows = 0
            added_rows = 0
            for nr in righe_norm:
                rk = (
                    str(nr.get("codice_articolo") or "").strip().upper(),
                    str(nr.get("codice_bobina") or "").strip().upper(),
                    str(nr.get("descrizione") or "").strip().upper()[:60],
                    round(float(nr.get("quantita") or 0.0), 3),
                    round(float(nr.get("importo_calcolato") or 0.0), 2),
                )
                if rk not in seen_keys:
                    seen_keys.add(rk)
                    combined_rows.append(nr)
                    added_rows += 1
                else:
                    skipped_rows += 1
            if skipped_rows > 0 or added_rows > 0:
                add_log(
                    "INFO",
                    "SMART_MERGE",
                    f"Doc #{doc_id} ({ddt_key[:12]}): righe aggiunte={added_rows}, righe duplicate/saltate={skipped_rows} (tot={len(combined_rows)}).",
                    documento_id=doc_id,
                )
            righe_to_insert = combined_rows
            tot_calc = round(sum(float(r.get("importo_calcolato") or 0.0) for r in righe_to_insert), 2)

        tot_confronto, squad = compute_squaring(imponibile, totale_dichiarato, tot_calc)
        ok_comp, comp_reason = check_recipient_matches_company(destinatario_nome, destinatario_piva)
        motivi: List[str] = []
        if comp_reason:
            motivi.append(comp_reason)
        if motivo_extra:
            motivi.append(motivo_extra)

        prof = get_company_profile()
        comp_key = norm_vendor_key(prof.get("nome") or "")
        forn_key = norm_vendor_key(fornitore or "")
        is_self_emitted = bool(comp_key and forn_key and (comp_key in forn_key or forn_key in comp_key))
        if is_self_emitted and tipo_norm not in ("BOLLA_RESO",):
            motivi.append("Documento emesso dalla propria azienda (possibile preventivo/offerta in uscita).")

        if not ok_comp or (is_self_emitted and tipo_norm not in ("BOLLA_RESO",)):
            stato = "DA_REVISIONARE"
        elif tipo_norm == "CONTO_VISIONE":
            stato = "DA_REVISIONARE"
            motivi.append("Documento in CONTO VISIONE: etichettato automaticamente DA_REVISIONARE.")
        elif ddt_cieco:
            stato = "DDT CIECO"
        elif squad is not None and squad > SQUARING_TOLERANCE_EUR and tipo_norm not in ("OFFERTA", "PREVENTIVO"):
            stato = "SQUADRATURA"
            nota_iva = ""
            if tot_calc > 0 and tot_confronto is not None and abs((tot_calc * 1.22) - float(tot_confronto)) <= 0.10:
                nota_iva = " — Probabile totale ivato al 22% letto come imponibile."
            motivi.append(f"Squadratura di {squad:.2f} € (calc={tot_calc:.2f}, dich={float(tot_confronto):.2f}){nota_iva}.")
        else:
            stato = "OK"

        motivo_revisione = " | ".join(m for m in motivi if m)

        if existing:
            key_to_store = ddt_key
            if replace_existing:
                conflict = conn.execute(
                    "SELECT id FROM documenti WHERE ddt_key = ? AND id <> ?",
                    (ddt_key, doc_id),
                ).fetchone()
                if conflict:
                    cur_key_row = conn.execute("SELECT ddt_key FROM documenti WHERE id = ?", (doc_id,)).fetchone()
                    key_to_store = str(cur_key_row["ddt_key"] or ddt_key) if cur_key_row else ddt_key
            conn.execute(
                """
                UPDATE documenti
                SET ddt_key=?, fornitore=?, numero_ddt=?, data_ddt=?, anno=?, mese=?, tipo_documento=?,
                    pdf_sha256=?, destinatario_nome=?, destinatario_piva=?, pdf_path=?,
                    totale_calcolato=?, totale_dichiarato=?, imponibile=?, iva_importo=?, totale_ivato=?,
                    data_scadenza=?, riferimenti_ddt=?, squadratura=?, stato=?, motivo_revisione=?,
                    ddt_cieco=?, modello_ai=?
                WHERE id=?
                """,
                (
                    key_to_store, fornitore, numero_ddt, data_norm, anno, mese, tipo_norm,
                    pdf_sha256, destinatario_nome, destinatario_piva, final_pdf_path,
                    tot_calc, totale_dichiarato, imponibile, iva_importo, totale_ivato,
                    data_scadenza, riferimenti_ddt, squad, stato, motivo_revisione,
                    1 if ddt_cieco else 0, modello_ai, doc_id,
                ),
            )
            conn.execute("DELETE FROM righe WHERE documento_id = ?", (doc_id,))
        else:
            cur = conn.execute(
                """
                INSERT INTO documenti (
                    ddt_key, pdf_sha256, fornitore, destinatario_nome, destinatario_piva,
                    tipo_documento, numero_ddt, data_ddt, anno, mese, pdf_path,
                    totale_calcolato, totale_dichiarato, imponibile, iva_importo, totale_ivato,
                    data_scadenza, riferimenti_ddt, squadratura, stato, motivo_revisione,
                    ddt_cieco, modello_ai
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    ddt_key, pdf_sha256, fornitore, destinatario_nome, destinatario_piva,
                    tipo_norm, numero_ddt, data_norm, anno, mese, pdf_path,
                    tot_calc, totale_dichiarato, imponibile, iva_importo, totale_ivato,
                    data_scadenza, riferimenti_ddt, squad, stato, motivo_revisione,
                    1 if ddt_cieco else 0, modello_ai,
                ),
            )
            doc_id = int(cur.lastrowid)

        for r in righe_to_insert:
            conn.execute(
                """
                INSERT INTO righe (
                    documento_id, codice_articolo, codice_bobina, descrizione, unita_misura,
                    quantita, moltiplicatore, prezzo_unitario, sconti, prezzo_netto,
                    importo_calcolato, importo_dichiarato, aliquota_iva, note
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    doc_id, r["codice_articolo"], r.get("codice_bobina", ""), r["descrizione"], r["unita_misura"],
                    r["quantita"], r["moltiplicatore"], r["prezzo_unitario"], r["sconti"], r["prezzo_netto"],
                    r["importo_calcolato"], r["importo_dichiarato"], r["aliquota_iva"], r["note"],
                ),
            )
    return doc_id, stato, merged