"""Motore dichiarativo delle regole utente (zero eval/exec) con versioning, rollback e backup."""

import hashlib
import json
import re
import sqlite3
import uuid
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from backend.config import DEFAULT_AZIENDA_ID, ensure_data_dirs
from backend.domain.validators import ALLOWED_TIPI_DOC
from backend.storage.database import get_conn, get_setting
from backend.version import APP_VERSION

ALLOWED_AMBITI = {
    "CLASSIFICAZIONE",
    "VALIDAZIONE_AZIENDA",
}

ALLOWED_AZIONI = {
    "SET_TIPO_DOCUMENTO",
    "SKIP_TO_REVIEW",
    "SCARTA_IN_LOCALE",
    "CHECK_AZIENDA_ETICHETTA",
    "SET_DIVISORE",
}


def compute_rule_hash(data: Dict[str, Any]) -> str:
    """Calcola un hash univoco della regola per prevenire duplicati durante import/merge."""
    raw = "|".join(
        [
            str(data.get("ambito") or "CLASSIFICAZIONE").strip().upper(),
            str(data.get("pattern_match") or "").strip().lower(),
            "1" if data.get("is_regex") else "0",
            str(data.get("azione_tipo") or "").strip().upper(),
            str(data.get("azione_valore") or "").strip().upper(),
        ]
    )
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def list_rules(only_active: bool = False) -> List[Dict[str, Any]]:
    """Elenca le regole ordinate per priorità crescente."""
    where = "WHERE attiva = 1" if only_active else ""
    with get_conn() as conn:
        rows = conn.execute(f"SELECT * FROM regole {where} ORDER BY priorita ASC, id ASC").fetchall()
    return [dict(r) for r in rows]


def _save_rule_version(conn: sqlite3.Connection, rule_row: Dict[str, Any], motivo: str) -> None:
    rid = int(rule_row["id"])
    row = conn.execute(
        "SELECT COALESCE(MAX(versione), 0) AS max_v FROM regole_versioni WHERE regola_id = ?",
        (rid,),
    ).fetchone()
    next_v = int(row["max_v"] if row else 0) + 1
    conn.execute(
        "INSERT INTO regole_versioni (regola_id, versione, snapshot_json, motivo) VALUES (?, ?, ?, ?)",
        (rid, next_v, json.dumps(rule_row, ensure_ascii=False), str(motivo or "")[:300]),
    )


def create_rule(data: Dict[str, Any], motivo: str = "Creazione") -> Dict[str, Any]:
    """Crea una nuova regola dichiarativa e registra la versione iniziale."""
    pattern = str(data.get("pattern_match") or "").strip()
    if not pattern:
        raise ValueError("pattern_match obbligatorio per creare una regola.")
    r_hash = compute_rule_hash(data)
    with get_conn() as conn:
        existing = conn.execute("SELECT * FROM regole WHERE rule_hash = ?", (r_hash,)).fetchone()
        if existing:
            return dict(existing)
        ambito = str(data.get("ambito") or "CLASSIFICAZIONE").strip().upper()
        if ambito not in ALLOWED_AMBITI:
            ambito = "CLASSIFICAZIONE"
        azione_tipo = str(data.get("azione_tipo") or "SET_TIPO_DOCUMENTO").strip().upper()
        if azione_tipo not in ALLOWED_AZIONI:
            azione_tipo = "SET_TIPO_DOCUMENTO"
        rec_uuid = str(data.get("record_uuid") or uuid.uuid4())
        device_id = get_setting("device_id")
        azienda_id = str(data.get("azienda_id") or DEFAULT_AZIENDA_ID).strip() or DEFAULT_AZIENDA_ID
        cur = conn.execute(
            """
            INSERT INTO regole (
                record_uuid, azienda_id, updated_by_device,
                rule_hash, nome, attiva, priorita, ambito, pattern_match,
                is_regex, azione_tipo, azione_valore
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                rec_uuid,
                azienda_id,
                device_id,
                r_hash,
                str(data.get("nome") or "Regola senza nome").strip(),
                1 if data.get("attiva", True) else 0,
                int(data.get("priorita", 50)),
                ambito,
                pattern,
                1 if data.get("is_regex") else 0,
                azione_tipo,
                str(data.get("azione_valore") or "").strip(),
            ),
        )
        rid = int(cur.lastrowid)
        row = dict(conn.execute("SELECT * FROM regole WHERE id = ?", (rid,)).fetchone())
        _save_rule_version(conn, row, motivo)
        return row


def update_rule(rule_id: int, data: Dict[str, Any], motivo: str = "Modifica") -> Optional[Dict[str, Any]]:
    """Aggiorna una regola esistente validando i campi, la collisione rule_hash e salvando la versione."""
    with get_conn() as conn:
        cur_row = conn.execute("SELECT * FROM regole WHERE id = ?", (int(rule_id),)).fetchone()
        if not cur_row:
            return None
        merged = dict(cur_row)
        for key in ("nome", "attiva", "priorita", "ambito", "pattern_match", "is_regex", "azione_tipo", "azione_valore"):
            if key in data:
                merged[key] = data[key]
        pattern = str(merged.get("pattern_match") or "").strip()
        if not pattern:
            raise ValueError("pattern_match obbligatorio per aggiornare la regola.")
        ambito = str(merged.get("ambito") or "").strip().upper()
        if ambito not in ALLOWED_AMBITI:
            raise ValueError(f"ambito non valido: {ambito}")
        azione_tipo = str(merged.get("azione_tipo") or "").strip().upper()
        if azione_tipo not in ALLOWED_AZIONI:
            raise ValueError(f"azione_tipo non valida: {azione_tipo}")
        is_regex = 1 if merged.get("is_regex", False) else 0
        if is_regex:
            try:
                re.compile(pattern)
            except re.error as exc:
                raise ValueError(f"Regex non valida: {exc}") from exc
        azione_valore = str(merged.get("azione_valore") or "").strip()
        if azione_tipo == "SET_DIVISORE":
            try:
                div = float(azione_valore.replace(",", "."))
            except ValueError as exc:
                raise ValueError("Valore SET_DIVISORE non numerico.") from exc
            if div not in (10.0, 100.0, 1000.0, 10000.0):
                raise ValueError("SET_DIVISORE accetta solo 10, 100, 1000 o 10000.")
        merged.update(
            pattern_match=pattern, ambito=ambito, azione_tipo=azione_tipo,
            azione_valore=azione_valore, is_regex=is_regex,
            attiva=1 if merged.get("attiva", True) else 0,
            priorita=int(merged.get("priorita", 50)),
            nome=str(merged.get("nome") or "Regola senza nome").strip(),
        )
        r_hash = compute_rule_hash(merged)
        conflict = conn.execute(
            "SELECT id FROM regole WHERE rule_hash = ? AND id <> ?", (r_hash, int(rule_id))
        ).fetchone()
        if conflict:
            raise ValueError(f"Regola duplicata: esiste già una regola identica (#{conflict['id']}).")
        device_id = get_setting("device_id")
        conn.execute(
            """
            UPDATE regole
            SET rule_hash=?, nome=?, attiva=?, priorita=?, ambito=?, pattern_match=?,
                is_regex=?, azione_tipo=?, azione_valore=?, updated_by_device=?,
                updated_at=datetime('now', 'localtime')
            WHERE id=?
            """,
            (
                r_hash, merged["nome"], merged["attiva"], merged["priorita"],
                merged["ambito"], merged["pattern_match"], merged["is_regex"],
                merged["azione_tipo"], merged["azione_valore"], device_id, int(rule_id),
            ),
        )
        row = dict(conn.execute("SELECT * FROM regole WHERE id = ?", (int(rule_id),)).fetchone())
        _save_rule_version(conn, row, motivo)
        return row


def delete_rule(rule_id: int) -> bool:
    """Elimina una regola per ID."""
    with get_conn() as conn:
        cur = conn.execute("DELETE FROM regole WHERE id = ?", (int(rule_id),))
        return cur.rowcount > 0


def get_rule_versions(regola_id: Optional[int] = None) -> List[Dict[str, Any]]:
    """Restituisce la cronologia versioni di una regola o le ultime 200 globali."""
    with get_conn() as conn:
        if regola_id is not None:
            rows = conn.execute(
                "SELECT * FROM regole_versioni WHERE regola_id = ? ORDER BY id DESC",
                (int(regola_id),),
            ).fetchall()
        else:
            rows = conn.execute("SELECT * FROM regole_versioni ORDER BY id DESC LIMIT 200").fetchall()
    return [dict(r) for r in rows]


def rollback_rule(rule_id: int, version_id: int) -> Optional[Dict[str, Any]]:
    """Ripristina una regola a una versione precedente salvata."""
    with get_conn() as conn:
        vrow = conn.execute(
            "SELECT * FROM regole_versioni WHERE id = ? AND regola_id = ?",
            (int(version_id), int(rule_id)),
        ).fetchone()
        if not vrow:
            return None
        snap = json.loads(vrow["snapshot_json"])
    return update_rule(rule_id, snap, motivo=f"Rollback a versione #{version_id}")


def export_rules_snapshot_file(reason: str = "manual", keep: int = 30) -> Path:
    """Esporta uno snapshot JSON delle regole nella cartella di backup dedicata."""
    paths = ensure_data_dirs()
    ts = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
    out = paths.rules_backup_dir / f"regole_{reason}_{ts}.json"
    out.write_text(
        json.dumps({"app_version": APP_VERSION, "rules": list_rules(only_active=False)}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    files = sorted(paths.rules_backup_dir.glob("regole_*.json"), key=lambda p: p.stat().st_mtime, reverse=True)
    for old in files[max(1, int(keep)):]:
        try:
            old.unlink(missing_ok=True)
        except Exception:
            pass
    return out


def import_rules_merge(rules_list: List[Dict[str, Any]], motivo: str = "Merge") -> Dict[str, int]:
    """Importa una lista di regole evitando duplicati tramite rule_hash."""
    imported = 0
    skipped = 0
    for r in rules_list or []:
        if not isinstance(r, dict) or not str(r.get("pattern_match") or "").strip():
            skipped += 1
            continue
        r_hash = compute_rule_hash(r)
        with get_conn() as conn:
            exists = conn.execute("SELECT id FROM regole WHERE rule_hash = ?", (r_hash,)).fetchone()
        if exists:
            skipped += 1
        else:
            create_rule(r, motivo=motivo)
            imported += 1
    return {"imported": imported, "skipped": skipped}


def _rule_matches(rule: Dict[str, Any], text: str) -> bool:
    pat = str(rule.get("pattern_match") or "").strip()
    if not pat or not text:
        return False
    if bool(rule.get("is_regex")):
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
    """Applica le regole attive a un testo senza mai usare DDT come fallback predefinito (Regola 4)."""
    active = rules if rules is not None else list_rules(only_active=True)
    matched: List[Dict[str, Any]] = []
    tipo_out = str(current_tipo or "DA_REVISIONARE").strip().upper()
    if tipo_out not in ALLOWED_TIPI_DOC:
        tipo_out = "DA_REVISIONARE"
    skip_to_review = False
    discard_local = False
    discard_rule_name = ""
    company_labels: List[str] = []
    divisore: Optional[float] = None

    for r in active:
        if not _rule_matches(r, text):
            continue
        azione = str(r.get("azione_tipo") or "").strip().upper()
        valore = str(r.get("azione_valore") or "").strip()
        matched.append(
            {
                "id": r.get("id"),
                "nome": r.get("nome"),
                "azione_tipo": azione,
                "azione_valore": valore,
            }
        )
        if azione == "SET_TIPO_DOCUMENTO" and valore.upper() in ALLOWED_TIPI_DOC:
            tipo_out = valore.upper()
        elif azione == "SKIP_TO_REVIEW":
            skip_to_review = True
            tipo_out = "DA_REVISIONARE"
        elif azione == "SCARTA_IN_LOCALE":
            discard_local = True
            discard_rule_name = str(r.get("nome") or valore or "Regola utente").strip()
        elif azione == "CHECK_AZIENDA_ETICHETTA" and valore:
            company_labels.append(valore)
        elif azione == "SET_DIVISORE":
            try:
                div = float(valore.replace(",", "."))
                if div in (10.0, 100.0, 1000.0, 10000.0):
                    divisore = div
            except ValueError:
                pass

    return {
        "tipo_documento": tipo_out,
        "skip_to_review": skip_to_review,
        "discard_local": discard_local,
        "discard_rule_name": discard_rule_name,
        "company_labels": company_labels,
        "divisore": divisore,
        "matched_rules": matched,
    }


def analyze_document_for_review(
    text: str,
    fornitore: str = "",
    current_tipo: str = "DA_REVISIONARE",
) -> Dict[str, Any]:
    """Analisi locale gratuita di supporto alla revisione manuale quando Gemini non è disponibile."""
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
) -> Tuple[Optional[Dict[str, Any]], str]:
    """Propone in locale una bozza di regola dichiarativa a partire da un messaggio utente."""
    msg = (user_message or "").strip()
    if not msg:
        return None, "Descrivi il pattern o la condizione da trasformare in regola."
    lower = msg.lower()
    m_quoted = re.search(r"['\"]([^'\"]{2,80})['\"]", msg)
    pattern = m_quoted.group(1).strip() if m_quoted else str((doc_context or {}).get("fornitore") or "").strip()
    if not pattern:
        return None, "Indica tra virgolette il testo da intercettare (es. \"CONTO VISIONE\")."

    azione_tipo = "SET_TIPO_DOCUMENTO"
    azione_valore = "DA_REVISIONARE"
    if "scarta" in lower and ("locale" in lower or "non inviare" in lower or "ignora" in lower):
        azione_tipo = "SCARTA_IN_LOCALE"
        azione_valore = "SCARTATO"
    elif "fattura" in lower:
        azione_valore = "FATTURA"
    elif "nota" in lower and "credito" in lower:
        azione_valore = "NOTA_CREDITO"
    elif "reso" in lower:
        azione_valore = "BOLLA_RESO"
    elif "offerta" in lower:
        azione_valore = "OFFERTA"
    elif "preventivo" in lower:
        azione_valore = "PREVENTIVO"
    elif "listino" in lower:
        azione_valore = "LISTINO"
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
    return prop, f"Ho preparato una bozza di regola locale per '{pattern}' -> {azione_tipo} ({azione_valore})."
