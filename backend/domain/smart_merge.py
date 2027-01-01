"""Salvataggio non distruttivo documenti (Smart Merge) con applicazione rigorosa delle Regole 1–4."""

import json
import uuid
from typing import Any, Dict, List, Optional, Tuple

from backend.config import DEFAULT_AZIENDA_ID, SQUARING_TOLERANCE_EUR
from backend.domain.accounting import compute_squaring, recalc_lines_and_total, round_half_up
from backend.domain.rules_engine import apply_rules_to_text, list_rules
from backend.domain.validators import (
    check_recipient_matches_company,
    compute_ddt_key,
    enforce_no_blind_ddt_classification,
    norm_doc_num_key,
    norm_vendor_key,
    split_metel_code_from_description,
)
from backend.storage.database import (
    add_log,
    get_company_profile,
    get_conn,
    get_setting,
    get_template_by_id,
)
from backend.storage.file_archive import merge_pdf_files, parse_doc_date


def _row_dedup_key(row: Dict[str, Any]) -> Tuple[str, str, str, float, float]:
    return (
        str(row.get("codice_articolo") or "").strip().upper(),
        str(row.get("codice_bobina") or "").strip().upper(),
        str(row.get("descrizione") or "").strip().upper()[:60],
        round(float(row.get("quantita") or 0.0), 3),
        round(float(row.get("importo_calcolato") or 0.0), 2),
    )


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
    extracted_text: str = "",
    source_type: str = "PDF",
    source_channel: str = "UPLOAD",
    replace_existing: bool = False,
    target_doc_id: Optional[int] = None,
    valuta: str = "EUR",
    area_fiscale: str = "IT",
    tasso_cambio: Optional[float] = None,
    controvalore_eur: Optional[float] = None,
    qualita_scansione: str = "",
    nota_scansione: str = "",
    nota_a_mano: str = "",
    template_usato_id: Optional[int] = None,
    template_layout_warning: str = "",
    evidenza_trasporto: str = "",
    is_scan: bool = False,
    batch_id: str = "",
    azienda_id: str = DEFAULT_AZIENDA_ID,
) -> Tuple[int, str, bool]:
    """Salva o unisce (Smart Merge) un documento applicando regole contabili, regole post-Gemini (anche su scansioni) e tracciamento correzioni."""
    anno, mese, data_norm = parse_doc_date(data_ddt)
    tipo_norm, ddt_guard_reason = enforce_no_blind_ddt_classification(
        tipo_documento,
        extracted_text=extracted_text,
        evidenza_trasporto=evidenza_trasporto,
        is_scan=is_scan,
    )

    # Regole utente eseguite ANCHE dopo Gemini (così funzionano al 100% sulle scansioni prive di testo locale!)
    active_rules = list_rules(only_active=True)
    auto_corrections: List[str] = []
    rows_text = "\n".join(
        f"{r.get('codice_articolo', '')} {r.get('descrizione', '')} {r.get('note', '')} {r.get('note_riga', '')}"
        for r in (righe_in or [])
    )
    post_ai_text = "\n".join(
        p
        for p in (
            extracted_text,
            fornitore,
            destinatario_nome,
            destinatario_piva,
            tipo_norm,
            numero_ddt,
            nota_a_mano,
            motivo_extra,
            rows_text,
        )
        if str(p or "").strip()
    )
    post_rules = apply_rules_to_text(post_ai_text, current_tipo=tipo_norm, rules=active_rules)
    rule_divisore = post_rules.get("divisore")
    if post_rules.get("matched_rules"):
        for mr in post_rules["matched_rules"]:
            az = mr.get("azione_tipo")
            if az in ("SET_TIPO_DOCUMENTO", "SKIP_TO_REVIEW", "SET_DIVISORE"):
                auto_corrections.append(
                    f"Regola '{mr.get('nome')}' applicata ({az}: {mr.get('azione_valore')})."
                )
        if post_rules.get("skip_to_review"):
            tipo_norm = "DA_REVISIONARE"
        elif post_rules.get("tipo_documento") and post_rules["tipo_documento"] != tipo_norm:
            tipo_norm = post_rules["tipo_documento"]

    if template_usato_id:
        tpl_info = get_template_by_id(template_usato_id)
        if tpl_info and int(tpl_info.get("estrai_codice_metel") or 0) == 1:
            metel_rows = []
            for r in righe_in or []:
                rc = dict(r)
                ca, de, cf = split_metel_code_from_description(
                    str(rc.get("codice_articolo") or ""),
                    str(rc.get("descrizione") or ""),
                    str(rc.get("codice_fornitore") or ""),
                    enable_metel=True,
                )
                rc["codice_articolo"] = ca
                rc["descrizione"] = de
                rc["codice_fornitore"] = cf
                metel_rows.append(rc)
            righe_in = metel_rows

    righe_norm, tot_calc = recalc_lines_and_total(
        righe_in,
        default_divisor=rule_divisore,
        collect_corrections=auto_corrections,
    )
    has_doc_num = bool(norm_doc_num_key(numero_ddt))
    ddt_key = compute_ddt_key(fornitore, numero_ddt, tipo_norm) if has_doc_num else ""
    merged = False
    righe_to_insert = righe_norm
    final_pdf_path = pdf_path
    pending_logs: List[Tuple[str, str, str, Optional[int]]] = []
    merge_src_pdf = ""
    with get_conn() as conn:
        existing = None
        if replace_existing and target_doc_id is not None:
            existing = conn.execute(
                "SELECT id, stato, pdf_path, locked_at FROM documenti WHERE id = ? AND COALESCE(deleted_at, '') = ''",
                (int(target_doc_id),),
            ).fetchone()
            if existing:
                if str(existing["locked_at"] or "").strip():
                    raise ValueError(f"Documento #{existing['id']} chiuso con lucchetto: sbloccalo prima di sovrascriverlo.")
                if ddt_key:
                    conflict = conn.execute(
                        "SELECT id FROM documenti WHERE ddt_key = ? AND id <> ? AND COALESCE(deleted_at, '') = ''",
                        (ddt_key, int(existing["id"])),
                    ).fetchone()
                    if conflict:
                        pending_logs.append(("WARN", "AI_PRO", f"Doc #{existing['id']}: ddt_key {ddt_key[:12]} già su #{conflict['id']}, aggiorno #{existing['id']}.", int(existing["id"])))
        if existing is None and ddt_key:
            existing = conn.execute(
                "SELECT id, stato, pdf_path, locked_at, extra_json FROM documenti WHERE ddt_key = ? AND COALESCE(deleted_at, '') = ''",
                (ddt_key,),
            ).fetchone()

        if existing and replace_existing:
            if str(existing["locked_at"] or "").strip():
                raise ValueError(f"Documento #{existing['id']} chiuso con lucchetto: sbloccalo prima di sovrascriverlo.")
            doc_id = int(existing["id"])
            merged = False
            final_pdf_path = existing["pdf_path"] or pdf_path
            righe_to_insert = righe_norm
            pending_logs.append(("INFO", "AI_PRO", f"Doc #{doc_id} ({ddt_key[:12]}): sostituzione integrale righe ({len(righe_to_insert)}) senza Smart Merge.", doc_id))
        elif existing:
            doc_id = int(existing["id"])
            existing_locked = str(existing["locked_at"] or "").strip() if "locked_at" in existing.keys() else ""
            if existing_locked:
                add_log("WARN", "SMART_MERGE", f"Doc #{doc_id} ({ddt_key[:12]}) chiuso con lucchetto ({existing_locked}): fusione automatica bloccata.", documento_id=doc_id)
                return doc_id, str(existing["stato"] or "OK"), False
            if str(existing["stato"] or "").upper() == "OK":
                existing_batch_id = ""
                if "extra_json" in existing.keys() and existing["extra_json"]:
                    try:
                        ex_obj = json.loads(existing["extra_json"])
                        if isinstance(ex_obj, dict):
                            existing_batch_id = str(ex_obj.get("batch_id") or "").strip()
                    except Exception:
                        existing_batch_id = ""
                incoming_batch_id = str(batch_id or "").strip()
                if not (incoming_batch_id and existing_batch_id == incoming_batch_id):
                    add_log("WARN", "SMART_MERGE", f"Doc #{doc_id} ({ddt_key[:12]}) già confermato OK: fusione automatica bloccata per sicurezza.", documento_id=doc_id)
                    return doc_id, "OK", False
                pending_logs.append(("INFO", "SMART_MERGE", f"Doc #{doc_id} ({ddt_key[:12]}): fusione intra-plico consentita ({incoming_batch_id}).", doc_id))

            merged = True
            merge_src_pdf = str(existing["pdf_path"] or "")
            final_pdf_path = merge_src_pdf or pdf_path
            prev_rows = [
                dict(r)
                for r in conn.execute(
                    "SELECT codice_articolo, codice_fornitore, codice_bobina, descrizione, unita_misura, quantita, moltiplicatore, "
                    "prezzo_unitario, sconti, prezzo_netto, importo_calcolato, importo_dichiarato, "
                    "aliquota_iva, note FROM righe WHERE documento_id = ? ORDER BY id ASC",
                    (doc_id,),
                ).fetchall()
            ]
            seen_keys = {_row_dedup_key(r) for r in prev_rows}
            seen_bobine = {
                str(r.get("codice_bobina") or "").strip()
                for r in prev_rows
                if str(r.get("codice_bobina") or "").strip()
            }
            combined_rows = list(prev_rows)
            added_rows = 0
            skipped_rows = 0
            for nr in righe_norm:
                rk = _row_dedup_key(nr)
                if rk not in seen_keys:
                    seen_keys.add(rk)
                    bob = str(nr.get("codice_bobina") or "").strip()
                    if bob:
                        if bob in seen_bobine:
                            nr = dict(nr)
                            nr["codice_bobina"] = ""
                            prev_note = str(nr.get("note") or "").strip()
                            dup_msg = f"Codice bobina duplicato '{bob}' rimosso in Smart Merge (Regola 2)."
                            nr["note"] = f"{prev_note} | {dup_msg}" if prev_note else dup_msg
                        else:
                            seen_bobine.add(bob)
                    combined_rows.append(nr)
                    added_rows += 1
                else:
                    skipped_rows += 1
            if skipped_rows > 0 or added_rows > 0:
                pending_logs.append(("INFO", "SMART_MERGE", f"Doc #{doc_id} ({ddt_key[:12]}): aggiunte={added_rows}, duplicate={skipped_rows}, tot={len(combined_rows)}.", doc_id))
            righe_to_insert = combined_rows
            tot_calc = round_half_up(sum(float(r.get("importo_calcolato") or 0.0) for r in righe_to_insert), 2)

        tot_confronto, squad = compute_squaring(imponibile, totale_dichiarato, tot_calc)
        prof = get_company_profile()
        ok_comp, comp_reason = check_recipient_matches_company(
            destinatario_nome, destinatario_piva, profile=prof, active_rules=active_rules
        )

        motivi: List[str] = []
        if ddt_guard_reason:
            motivi.append(ddt_guard_reason)
        if comp_reason:
            motivi.append(comp_reason)
        if motivo_extra:
            motivi.append(motivo_extra)

        comp_key = norm_vendor_key(prof.get("nome") or "")
        forn_key = norm_vendor_key(fornitore or "")
        is_self_emitted = bool(comp_key and forn_key and (comp_key in forn_key or forn_key in comp_key))
        if is_self_emitted and tipo_norm not in ("BOLLA_RESO",):
            motivi.append("Documento emesso dalla propria azienda (possibile preventivo/offerta in uscita).")

        # Rilevazione deterministica DDT CIECO: anche se Gemini ha lasciato ddt_cieco=False,
        # un DDT con righe tutte a prezzo 0 e imponibile/totale dichiarato nulli o 0.0 e' un DDT CIECO.
        if (
            not ddt_cieco
            and tipo_norm == "DDT"
            and len(righe_to_insert) > 0
            and tot_calc == 0.0
            and (imponibile is None or float(imponibile) == 0.0)
            and (totale_dichiarato is None or float(totale_dichiarato) == 0.0)
            and all(
                float(r.get("prezzo_unitario") or 0.0) == 0.0
                and float(r.get("prezzo_netto") or 0.0) == 0.0
                and (r.get("importo_dichiarato") is None or float(r.get("importo_dichiarato") or 0.0) == 0.0)
                for r in righe_to_insert
            )
        ):
            ddt_cieco = True

        if tipo_norm == "DA_REVISIONARE":
            stato = "DA_REVISIONARE"
            if not motivi:
                motivi.append("Tipo documento non classificato con certezza: richiesta revisione manuale.")
        elif tipo_norm == "DDT" and len(righe_to_insert) == 0:
            stato = "DA_REVISIONARE"
            motivi.append("DDT privo di righe articolo estratte: richiesta verifica manuale.")
        elif not ok_comp or (is_self_emitted and tipo_norm not in ("BOLLA_RESO",)):
            stato = "DA_REVISIONARE"
        elif tipo_norm == "CONTO_VISIONE":
            stato = "DA_REVISIONARE"
            motivi.append("Documento in CONTO VISIONE: etichettato automaticamente DA_REVISIONARE.")
        elif ddt_cieco:
            stato = "DDT CIECO"
        elif squad is not None and squad > SQUARING_TOLERANCE_EUR and tipo_norm not in ("OFFERTA", "PREVENTIVO", "LISTINO"):
            stato = "SQUADRATURA"
            nota_iva = ""
            if tot_calc > 0 and tot_confronto is not None and abs((tot_calc * 1.22) - float(tot_confronto)) <= 0.10:
                nota_iva = " — Probabile totale ivato al 22% letto come imponibile."
            motivi.append(
                f"Squadratura di {squad:.2f} € (calc={tot_calc:.2f}, rif={float(tot_confronto):.2f}){nota_iva}."
            )
        else:
            stato = "OK"

        motivo_revisione = " | ".join(m for m in motivi if m)
        valuta_norm = (str(valuta or "EUR").strip().upper() or "EUR")[:8]
        area_norm = str(area_fiscale or "IT").strip().upper()
        if area_norm not in ("IT", "UE", "EXTRA_UE"):
            area_norm = "IT"
        device_id = get_setting("device_id")
        az_norm = str(azienda_id or DEFAULT_AZIENDA_ID).strip() or DEFAULT_AZIENDA_ID

        extra_obj: Dict[str, Any] = {}
        if existing:
            prev_extra_row = conn.execute("SELECT extra_json FROM documenti WHERE id = ?", (doc_id,)).fetchone()
            if prev_extra_row and prev_extra_row["extra_json"]:
                try:
                    loaded = json.loads(prev_extra_row["extra_json"])
                    if isinstance(loaded, dict):
                        extra_obj = loaded
                except Exception:
                    extra_obj = {}
        if merged and isinstance(extra_obj.get("auto_corrections"), list):
            seen_corr = set(extra_obj["auto_corrections"])
            combined_corr = list(extra_obj["auto_corrections"])
            for c_msg in auto_corrections:
                if c_msg not in seen_corr:
                    seen_corr.add(c_msg)
                    combined_corr.append(c_msg)
            extra_obj["auto_corrections"] = combined_corr
        else:
            extra_obj["auto_corrections"] = auto_corrections
        batch_clean = str(batch_id or "").strip()
        if batch_clean and not extra_obj.get("batch_id"):
            extra_obj["batch_id"] = batch_clean
        elif batch_clean and not existing:
            extra_obj["batch_id"] = batch_clean
        # Normalizzazione automatica Destinatario quando corrisponde alla propria azienda (V012-02)
        comp_official_name = str(prof.get("nome") or "").strip()
        if ok_comp and comp_official_name and destinatario_nome and destinatario_nome.strip() != comp_official_name:
            extra_obj["destinatario_originale"] = destinatario_nome.strip()
            destinatario_nome = comp_official_name
        extra_json_str = json.dumps(extra_obj, ensure_ascii=False)

        if existing:
            key_to_store = ddt_key
            if replace_existing:
                conflict = conn.execute(
                    "SELECT id FROM documenti WHERE ddt_key = ? AND id <> ? AND COALESCE(deleted_at, '') = ''",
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
                    ddt_cieco=?, modello_ai=?, source_type=?, source_channel=?,
                    valuta=?, area_fiscale=?, tasso_cambio=?, controvalore_eur=?,
                    qualita_scansione=?, nota_scansione=?, nota_a_mano=?,
                    template_usato_id=?, template_layout_warning=?, extra_json=?,
                    updated_by_device=?, updated_at=datetime('now', 'localtime')
                WHERE id=?
                """,
                (
                    key_to_store, fornitore, numero_ddt, data_norm, anno, mese, tipo_norm,
                    pdf_sha256, destinatario_nome, destinatario_piva, final_pdf_path,
                    tot_calc, totale_dichiarato, imponibile, iva_importo, totale_ivato,
                    data_scadenza, riferimenti_ddt, squad, stato, motivo_revisione,
                    1 if ddt_cieco else 0, modello_ai, source_type, source_channel,
                    valuta_norm, area_norm, tasso_cambio, controvalore_eur,
                    str(qualita_scansione or ""), str(nota_scansione or ""), str(nota_a_mano or ""),
                    template_usato_id, str(template_layout_warning or ""), extra_json_str,
                    device_id, doc_id,
                ),
            )
            conn.execute("DELETE FROM righe WHERE documento_id = ?", (doc_id,))
        else:
            rec_uuid = str(uuid.uuid4())
            cur = conn.execute(
                """
                INSERT INTO documenti (
                    record_uuid, azienda_id, updated_by_device, updated_at,
                    ddt_key, pdf_sha256, fornitore, destinatario_nome, destinatario_piva,
                    tipo_documento, numero_ddt, data_ddt, anno, mese, pdf_path,
                    totale_calcolato, totale_dichiarato, imponibile, iva_importo, totale_ivato,
                    data_scadenza, riferimenti_ddt, squadratura, stato, motivo_revisione,
                    ddt_cieco, modello_ai, source_type, source_channel,
                    valuta, area_fiscale, tasso_cambio, controvalore_eur,
                    qualita_scansione, nota_scansione, nota_a_mano,
                    template_usato_id, template_layout_warning, extra_json
                ) VALUES (
                    ?, ?, ?, datetime('now', 'localtime'),
                    ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?,
                    ?, ?, ?, ?, ?, ?, ?, ?, ?, ?
                )
                """,
                (
                    rec_uuid, az_norm, device_id,
                    ddt_key, pdf_sha256, fornitore, destinatario_nome, destinatario_piva,
                    tipo_norm, numero_ddt, data_norm, anno, mese, final_pdf_path,
                    tot_calc, totale_dichiarato, imponibile, iva_importo, totale_ivato,
                    data_scadenza, riferimenti_ddt, squad, stato, motivo_revisione,
                    1 if ddt_cieco else 0, modello_ai, source_type, source_channel,
                    valuta_norm, area_norm, tasso_cambio, controvalore_eur,
                    str(qualita_scansione or ""), str(nota_scansione or ""), str(nota_a_mano or ""),
                    template_usato_id, str(template_layout_warning or ""), extra_json_str,
                ),
            )
            doc_id = int(cur.lastrowid)

        for r in righe_to_insert:
            conn.execute(
                """
                INSERT INTO righe (
                    documento_id, codice_articolo, codice_fornitore, codice_bobina, descrizione, unita_misura,
                    quantita, moltiplicatore, prezzo_unitario, sconti, prezzo_netto,
                    importo_calcolato, importo_dichiarato, aliquota_iva, note
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    doc_id, r["codice_articolo"], r.get("codice_fornitore", ""), r.get("codice_bobina", ""),
                    r["descrizione"], r["unita_misura"],
                    r["quantita"], r["moltiplicatore"], r["prezzo_unitario"], r["sconti"], r["prezzo_netto"],
                    r["importo_calcolato"], r["importo_dichiarato"], r["aliquota_iva"], r["note"],
                ),
            )

    if merged and merge_src_pdf and pdf_path and merge_src_pdf != pdf_path:
        merged_pdf = merge_pdf_files(merge_src_pdf, pdf_path, doc_id)
        if merged_pdf != final_pdf_path:
            with get_conn() as conn:
                conn.execute("UPDATE documenti SET pdf_path = ? WHERE id = ?", (merged_pdf, doc_id))
    for lvl, mod, msg, log_doc_id in pending_logs:
        add_log(lvl, mod, msg, documento_id=log_doc_id)
    return doc_id, stato, merged


def merge_orphan_into_document(source_doc_id: int, target_doc_id: int) -> Dict[str, Any]:
    """Unisce righe e PDF di un documento orfano (source) dentro il documento madre (target) ed elimina l'orfano."""
    src_id = int(source_doc_id)
    tgt_id = int(target_doc_id)
    if src_id == tgt_id:
        raise ValueError("Impossibile unire un documento con sé stesso.")

    with get_conn() as conn:
        src_doc = conn.execute(
            "SELECT * FROM documenti WHERE id = ? AND COALESCE(deleted_at, '') = ''", (src_id,)
        ).fetchone()
        tgt_doc = conn.execute(
            "SELECT * FROM documenti WHERE id = ? AND COALESCE(deleted_at, '') = ''", (tgt_id,)
        ).fetchone()
        if not src_doc:
            raise LookupError(f"Documento orfano #{src_id} non trovato.")
        if not tgt_doc:
            raise LookupError(f"Documento destinazione #{tgt_id} non trovato.")
        if str(tgt_doc["locked_at"] or "").strip():
            raise ValueError(f"Il documento destinazione #{tgt_id} è chiuso con lucchetto: sbloccalo prima di unire.")
        if str(src_doc["locked_at"] or "").strip():
            raise ValueError(f"Il documento #{src_id} è chiuso con lucchetto: sbloccalo prima di unire.")

        row_cols = (
            "codice_articolo, codice_fornitore, codice_bobina, descrizione, unita_misura, quantita, moltiplicatore, "
            "prezzo_unitario, sconti, prezzo_netto, importo_calcolato, importo_dichiarato, "
            "aliquota_iva, note"
        )
        tgt_rows = [
            dict(r)
            for r in conn.execute(f"SELECT {row_cols} FROM righe WHERE documento_id = ? ORDER BY id ASC", (tgt_id,)).fetchall()
        ]
        src_rows = [
            dict(r)
            for r in conn.execute(f"SELECT {row_cols} FROM righe WHERE documento_id = ? ORDER BY id ASC", (src_id,)).fetchall()
        ]

        seen_keys = {_row_dedup_key(r) for r in tgt_rows}
        combined_rows = list(tgt_rows)
        added_rows = 0
        skipped_rows = 0
        for r in src_rows:
            rk = _row_dedup_key(r)
            if rk not in seen_keys:
                seen_keys.add(rk)
                combined_rows.append(r)
                added_rows += 1
            else:
                skipped_rows += 1

        recalc_corrs: List[str] = []
        righe_final, tot_calc = recalc_lines_and_total(combined_rows, collect_corrections=recalc_corrs)
        imponibile = tgt_doc["imponibile"] if tgt_doc["imponibile"] is not None else src_doc["imponibile"]
        tot_dich = tgt_doc["totale_dichiarato"] if tgt_doc["totale_dichiarato"] is not None else src_doc["totale_dichiarato"]
        tot_ref, squad = compute_squaring(imponibile, tot_dich, tot_calc)

        merged_pdf_path = merge_pdf_files(tgt_doc["pdf_path"], src_doc["pdf_path"], tgt_id)
        tipo_norm = str(tgt_doc["tipo_documento"] or "DA_REVISIONARE").strip().upper()
        cur_stato = str(tgt_doc["stato"] or "DA_REVISIONARE").strip().upper()
        cur_motivo = str(tgt_doc["motivo_revisione"] or "").strip()

        if tipo_norm == "DA_REVISIONARE":
            new_stato = "DA_REVISIONARE"
        elif squad is not None and squad > SQUARING_TOLERANCE_EUR and tipo_norm not in ("OFFERTA", "PREVENTIVO", "LISTINO"):
            new_stato = "SQUADRATURA"
            cur_motivo = f"Squadratura di {squad:.2f} € (calc={tot_calc:.2f}, rif={float(tot_ref or 0.0):.2f})."
        elif cur_stato in ("SQUADRATURA", "DA_REVISIONARE") and (squad is None or squad <= SQUARING_TOLERANCE_EUR):
            new_stato = "OK"
            cur_motivo = ""
        else:
            new_stato = cur_stato

        extra_obj: Dict[str, Any] = {}
        if tgt_doc["extra_json"]:
            try:
                parsed = json.loads(tgt_doc["extra_json"])
                if isinstance(parsed, dict):
                    extra_obj = parsed
            except Exception:
                extra_obj = {}
        corrs = list(extra_obj.get("auto_corrections") or []) if isinstance(extra_obj.get("auto_corrections"), list) else []
        corrs.append(f"Unito manualmente documento orfano #{src_id} (+{added_rows} righe, {skipped_rows} duplicate saltate, PDF unito).")
        corrs.extend(recalc_corrs)
        extra_obj["auto_corrections"] = corrs

        conn.execute(
            """
            UPDATE documenti
            SET pdf_path = ?, imponibile = ?, totale_dichiarato = ?, totale_calcolato = ?,
                squadratura = ?, stato = ?, motivo_revisione = ?, extra_json = ?,
                updated_by_device = ?, updated_at = datetime('now', 'localtime')
            WHERE id = ?
            """,
            (
                merged_pdf_path,
                imponibile,
                tot_dich,
                tot_calc,
                squad,
                new_stato,
                cur_motivo,
                json.dumps(extra_obj, ensure_ascii=False),
                get_setting("device_id"),
                tgt_id,
            ),
        )
        conn.execute("DELETE FROM righe WHERE documento_id = ?", (tgt_id,))
        for r in righe_final:
            conn.execute(
                """
                INSERT INTO righe (
                    documento_id, codice_articolo, codice_fornitore, codice_bobina, descrizione, unita_misura,
                    quantita, moltiplicatore, prezzo_unitario, sconti, prezzo_netto,
                    importo_calcolato, importo_dichiarato, aliquota_iva, note
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    tgt_id, r["codice_articolo"], r.get("codice_fornitore", ""), r.get("codice_bobina", ""),
                    r["descrizione"], r["unita_misura"],
                    r["quantita"], r["moltiplicatore"], r["prezzo_unitario"], r["sconti"], r["prezzo_netto"],
                    r["importo_calcolato"], r["importo_dichiarato"], r["aliquota_iva"], r["note"],
                ),
            )
        # Soft-delete dell'orfano così resta recuperabile dal Cestino (Undo Livello 3)
        conn.execute(
            "UPDATE documenti SET deleted_at = datetime('now', 'localtime'), "
            "updated_at = datetime('now', 'localtime') WHERE id = ?",
            (src_id,),
        )

    add_log(
        "INFO",
        "MERGE_ORPHAN",
        f"Unito documento orfano #{src_id} in #{tgt_id} (+{added_rows} righe, tot={tot_calc:.2f}, stato={new_stato}).",
        documento_id=tgt_id,
    )
    return {
        "target_doc_id": tgt_id,
        "deleted_orphan_id": src_id,
        "added_rows": added_rows,
        "skipped_rows": skipped_rows,
        "totale_calcolato": tot_calc,
        "stato": new_stato,
    }
