"""Stato canonico Sync: db_content_hash su allowlist esplicita, sync_meta e confronto 5 stati."""

from __future__ import annotations

import hashlib
import json
import math
import sqlite3
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from backend.storage.database import get_setting, set_setting

STATE_ALIGNED = "ALLINEATO"
STATE_PUSH_AVAILABLE = "DA_INVIARE"
STATE_PULL_AVAILABLE = "AGGIORNAMENTO_DISPONIBILE"
STATE_CONFLICT = "CONFLITTO_REALE"
STATE_INCOMPATIBLE = "INCOMPATIBILE"

SYNC_ALLOWED_COMPANY_SETTINGS = ("azienda_nome", "azienda_piva", "azienda_alias")

_DOCUMENT_COLUMNS = (
    "record_uuid",
    "ddt_key",
    "pdf_sha256",
    "fornitore",
    "destinatario_nome",
    "destinatario_piva",
    "tipo_documento",
    "numero_ddt",
    "data_ddt",
    "anno",
    "mese",
    "totale_calcolato",
    "totale_dichiarato",
    "imponibile",
    "iva_importo",
    "totale_ivato",
    "data_scadenza",
    "riferimenti_ddt",
    "squadratura",
    "stato",
    "motivo_revisione",
    "ddt_cieco",
    "modello_ai",
    "source_type",
    "source_channel",
    "extra_json",
    "azienda_id",
    "valuta",
    "area_fiscale",
    "tasso_cambio",
    "controvalore_eur",
    "qualita_scansione",
    "nota_scansione",
    "nota_a_mano",
    "template_layout_warning",
    "locked_at",
    "pagato_al_ritiro",
    "deleted_at",
)

_LINE_COLUMNS = (
    "codice_articolo",
    "codice_bobina",
    "descrizione",
    "unita_misura",
    "quantita",
    "moltiplicatore",
    "prezzo_unitario",
    "sconti",
    "prezzo_netto",
    "importo_calcolato",
    "importo_dichiarato",
    "aliquota_iva",
    "note",
    "codice_fornitore",
)

_RULE_COLUMNS = (
    "record_uuid",
    "rule_hash",
    "nome",
    "attiva",
    "priorita",
    "ambito",
    "pattern_match",
    "is_regex",
    "azione_tipo",
    "azione_valore",
    "azienda_id",
)

_TEMPLATE_COLUMNS = (
    "record_uuid",
    "azienda_id",
    "fornitore_key",
    "fornitore_label",
    "tipo_documento",
    "variante",
    "attivo",
    "area_fiscale",
    "parole_riconoscimento",
    "schema_colonne_json",
    "istruzioni_ai",
    "approvato",
    "utilizzo_count",
    "consecutive_failures",
    "layout_warning",
    "estrai_codice_metel",
    "arrotondamento_modo",
    "arrotondamento_decimali",
)


def utc_now_iso() -> str:
    """Restituisce il timestamp corrente in ISO-8601 UTC con suffisso Z."""
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def normalize_archive_rel_path(raw_path: Optional[str]) -> str:
    """Riduce pdf_path al solo percorso relativo dentro archivio_documenti/ (coerente tra 2 PC)."""
    raw = str(raw_path or "").strip()
    if not raw:
        return ""
    norm = raw.replace("\\", "/")
    marker = "/archivio_documenti/"
    lower = norm.lower()
    idx = lower.rfind(marker)
    if idx != -1:
        rel = norm[idx + len(marker) :].strip("/")
    elif lower.startswith("archivio_documenti/"):
        rel = norm[len("archivio_documenti/") :].strip("/")
    else:
        rel = norm.lstrip("/")
    parts = [seg for seg in rel.split("/") if seg and seg not in (".", "..")]
    return "/".join(parts)


def _norm_value(val: Any) -> Any:
    if val is None:
        return None
    if isinstance(val, float):
        if not math.isfinite(val):
            return None
        return round(val, 6)
    return val


def _norm_json_tree(obj: Any) -> Any:
    if isinstance(obj, dict):
        return {str(k): _norm_json_tree(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_norm_json_tree(v) for v in obj]
    return _norm_value(obj)


def _canonicalize_json_str(raw: Any, *, drop_keys: Tuple[str, ...] = ()) -> Any:
    if raw is None:
        return None
    if not isinstance(raw, str):
        return _norm_value(raw)
    stripped = raw.strip()
    if not stripped:
        return ""
    try:
        parsed = json.loads(stripped)
    except Exception:
        return raw
    if isinstance(parsed, dict) and drop_keys:
        parsed = {k: v for k, v in parsed.items() if k not in drop_keys}
    try:
        return json.dumps(
            _norm_json_tree(parsed),
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=False,
            allow_nan=False,
        )
    except ValueError:
        return raw


def _table_exists(conn: sqlite3.Connection, table: str) -> bool:
    row = conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?",
        (table,),
    ).fetchone()
    return row is not None


def _table_columns(conn: sqlite3.Connection, table: str) -> set[str]:
    return {str(r[1]) for r in conn.execute(f"PRAGMA table_info({table})").fetchall()}


def _canonical_doc_key(row_map: Dict[str, Any]) -> str:
    ruid = str(row_map.get("record_uuid") or "").strip()
    if ruid:
        return ruid
    ddt_k = str(row_map.get("ddt_key") or "").strip()
    sha = str(row_map.get("pdf_sha256") or "").strip()
    return f"FALLBACK|{ddt_k}|{sha}"


def _canonical_rule_key(row_map: Dict[str, Any]) -> str:
    ruid = str(row_map.get("record_uuid") or "").strip()
    if ruid:
        return ruid
    return f"FALLBACK|{row_map.get('rule_hash') or ''}|{row_map.get('nome') or ''}"


def _canonical_tpl_key(row_map: Dict[str, Any]) -> str:
    ruid = str(row_map.get("record_uuid") or "").strip()
    if ruid:
        return ruid
    return (
        f"FALLBACK|{row_map.get('fornitore_key') or ''}|"
        f"{row_map.get('tipo_documento') or ''}|{row_map.get('variante') or 'DEFAULT'}"
    )


def compute_db_content_hash(db_path: Path) -> str:
    """Calcola SHA-256 canonico del solo contenuto aziendale sincronizzato (esclusi log/coda/chiavi locali)."""
    conn = sqlite3.connect(f"{db_path.resolve().as_uri()}?mode=ro", uri=True, timeout=10.0)
    conn.row_factory = sqlite3.Row
    try:
        payload: Dict[str, Any] = {}

        # Template (mappa id -> chiave stabile per riferimenti documenti.template_usato_id)
        tpl_id_to_key: Dict[int, str] = {}
        tpl_rows: List[Tuple[str, Dict[str, Any]]] = []
        if _table_exists(conn, "template_fornitore"):
            cols = [c for c in _TEMPLATE_COLUMNS if c in _table_columns(conn, "template_fornitore")]
            for r in conn.execute(f"SELECT id, {', '.join(cols)} FROM template_fornitore").fetchall():
                rmap = {c: _norm_value(r[c]) for c in cols}
                tkey = _canonical_tpl_key(rmap)
                tpl_id_to_key[int(r["id"])] = tkey
                tpl_rows.append((tkey, rmap))
            tpl_rows.sort(key=lambda item: item[0])
        payload["template_fornitore"] = [r for _, r in tpl_rows]

        # Documenti (pdf_path relativo + template_usato_key stabile, esclusi id e updated_by_device)
        doc_id_to_key: Dict[int, str] = {}
        doc_rows: List[Tuple[str, Dict[str, Any]]] = []
        if _table_exists(conn, "documenti"):
            avail = _table_columns(conn, "documenti")
            cols = [c for c in _DOCUMENT_COLUMNS if c in avail]
            extra_sel = [c for c in ("pdf_path", "template_usato_id") if c in avail]
            sel = ", ".join(["id"] + cols + extra_sel)
            for r in conn.execute(f"SELECT {sel} FROM documenti").fetchall():
                rmap = {c: _norm_value(r[c]) for c in cols}
                if "extra_json" in rmap:
                    rmap["extra_json"] = _canonicalize_json_str(rmap["extra_json"])
                if "pdf_path" in avail:
                    rmap["pdf_rel_path"] = normalize_archive_rel_path(r["pdf_path"])
                if "template_usato_id" in avail:
                    tid = r["template_usato_id"]
                    rmap["template_usato_key"] = tpl_id_to_key.get(int(tid), "") if tid is not None else ""
                dkey = _canonical_doc_key(rmap)
                doc_id_to_key[int(r["id"])] = dkey
                doc_rows.append((dkey, rmap))
            doc_rows.sort(key=lambda item: item[0])
        payload["documenti"] = [r for _, r in doc_rows]

        # Righe collegate tramite doc_key stabile
        line_rows: List[str] = []
        if _table_exists(conn, "righe"):
            avail = _table_columns(conn, "righe")
            cols = [c for c in _LINE_COLUMNS if c in avail]
            for r in conn.execute(f"SELECT documento_id, {', '.join(cols)} FROM righe").fetchall():
                rmap = {c: _norm_value(r[c]) for c in cols}
                rmap["doc_key"] = doc_id_to_key.get(int(r["documento_id"]), "")
                line_rows.append(
                    json.dumps(rmap, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False)
                )
            line_rows.sort()
        payload["righe"] = line_rows

        # Regole e versioni
        rule_id_to_key: Dict[int, str] = {}
        rule_rows: List[Tuple[str, Dict[str, Any]]] = []
        if _table_exists(conn, "regole"):
            avail = _table_columns(conn, "regole")
            cols = [c for c in _RULE_COLUMNS if c in avail]
            for r in conn.execute(f"SELECT id, {', '.join(cols)} FROM regole").fetchall():
                rmap = {c: _norm_value(r[c]) for c in cols}
                rkey = _canonical_rule_key(rmap)
                rule_id_to_key[int(r["id"])] = rkey
                rule_rows.append((rkey, rmap))
            rule_rows.sort(key=lambda item: item[0])
        payload["regole"] = [r for _, r in rule_rows]

        rv_rows: List[str] = []
        if _table_exists(conn, "regole_versioni"):
            for r in conn.execute(
                "SELECT regola_id, versione, snapshot_json, motivo FROM regole_versioni"
            ).fetchall():
                rmap = {
                    "rule_key": rule_id_to_key.get(int(r["regola_id"]), ""),
                    "versione": _norm_value(r["versione"]),
                    "snapshot_json": _canonicalize_json_str(
                        r["snapshot_json"], drop_keys=("id", "updated_by_device", "created_at", "updated_at")
                    ),
                    "motivo": _norm_value(r["motivo"]),
                }
                rv_rows.append(
                    json.dumps(rmap, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False)
                )
            rv_rows.sort()
        payload["regole_versioni"] = rv_rows

        # Snapshot Undo livello 2 collegati tramite doc_key
        ds_rows: List[str] = []
        if _table_exists(conn, "document_snapshots"):
            for r in conn.execute(
                "SELECT documento_id, azione, snapshot_json FROM document_snapshots"
            ).fetchall():
                rmap = {
                    "doc_key": doc_id_to_key.get(int(r["documento_id"]), ""),
                    "azione": _norm_value(r["azione"]),
                    "snapshot_json": _canonicalize_json_str(r["snapshot_json"], drop_keys=("id",)),
                }
                ds_rows.append(
                    json.dumps(rmap, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False)
                )
            ds_rows.sort()
        payload["document_snapshots"] = ds_rows

        # Solo impostazioni aziendali ammesse (mai segreti o chiavi locali Sync)
        comp_cfg: Dict[str, str] = {}
        if _table_exists(conn, "impostazioni"):
            ph = ",".join("?" for _ in SYNC_ALLOWED_COMPANY_SETTINGS)
            for r in conn.execute(
                f"SELECT chiave, valore FROM impostazioni WHERE chiave IN ({ph})",
                SYNC_ALLOWED_COMPANY_SETTINGS,
            ).fetchall():
                comp_cfg[str(r["chiave"])] = str(r["valore"] or "")
        payload["impostazioni_azienda"] = comp_cfg

        raw = json.dumps(
            payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False
        ).encode("utf-8")
        return hashlib.sha256(raw).hexdigest()
    finally:
        conn.close()


@dataclass(frozen=True)
class LocalSyncState:
    """Ultimo stato Sync cifrato confermato dal PC locale (chiavi LOCAL_ONLY_SETTING_KEYS)."""

    vault_id: str = ""
    env: str = ""
    last_snapshot_id: str = ""
    last_parent_snapshot_id: str = ""
    last_revision: int = 0
    last_db_content_hash: str = ""
    last_utc: str = ""


@dataclass(frozen=True)
class AlignmentResult:
    """Esito deterministico della valutazione dei 5 stati di allineamento."""

    state: str
    message: str
    can_push: bool = False
    can_pull: bool = False
    conflict: bool = False
    incompatible: bool = False


def load_local_sync_state() -> LocalSyncState:
    """Legge dal DB locale l'ultimo stato Sync cifrato registrato su questo PC."""
    raw_rev = get_setting("sync_last_revision").strip()
    try:
        rev = int(raw_rev) if raw_rev else 0
    except ValueError:
        rev = 0
    return LocalSyncState(
        vault_id=get_setting("sync_vault_id").strip(),
        env=get_setting("sync_env").strip(),
        last_snapshot_id=get_setting("sync_last_snapshot_id").strip(),
        last_parent_snapshot_id=get_setting("sync_last_parent_snapshot_id").strip(),
        last_revision=rev,
        last_db_content_hash=get_setting("sync_last_db_content_hash").strip().lower(),
        last_utc=get_setting("sync_last_utc").strip(),
    )


def save_local_sync_state(state: LocalSyncState) -> None:
    """Salva sul DB locale (mai sincronizzato) l'ultimo stato Sync cifrato confermato."""
    set_setting("sync_vault_id", state.vault_id)
    set_setting("sync_env", state.env)
    set_setting("sync_last_snapshot_id", state.last_snapshot_id)
    set_setting("sync_last_parent_snapshot_id", state.last_parent_snapshot_id)
    set_setting("sync_last_revision", str(max(0, int(state.last_revision))))
    set_setting("sync_last_db_content_hash", state.last_db_content_hash.lower())
    set_setting("sync_last_utc", state.last_utc)


def evaluate_alignment(
    *,
    local_state: LocalSyncState,
    local_content_hash: str,
    local_schema_version: int,
    local_env: str,
    remote_manifest: Optional[Dict[str, Any]],
    remote_valid: bool = True,
    invalid_reason: str = "",
) -> AlignmentResult:
    """Determina uno dei 5 stati canonici senza basarsi mai su mtime o orologi locali."""
    if not remote_valid:
        return AlignmentResult(
            state=STATE_INCOMPATIBLE,
            message=invalid_reason or "Snapshot remoto non valido o ancora in trasferimento cloud.",
            incompatible=True,
        )
    if remote_manifest is None:
        return AlignmentResult(
            state=STATE_PUSH_AVAILABLE,
            message="Nessuno snapshot remoto presente: pronto per il primo invio cifrato.",
            can_push=True,
        )

    remote_env = str(remote_manifest.get("env") or "")
    raw_schema = remote_manifest.get("schema_version")
    raw_rev = remote_manifest.get("revision")
    if isinstance(raw_schema, bool) or not isinstance(raw_schema, int) or raw_schema < 1:
        return AlignmentResult(
            state=STATE_INCOMPATIBLE,
            message="schema_version remoto mancante o non valido. Operazione bloccata.",
            incompatible=True,
        )
    if isinstance(raw_rev, bool) or not isinstance(raw_rev, int) or raw_rev < 1:
        return AlignmentResult(
            state=STATE_INCOMPATIBLE,
            message="Numero revisione remoto mancante o non valido. Operazione bloccata.",
            incompatible=True,
        )
    remote_schema = raw_schema
    remote_id = str(remote_manifest.get("snapshot_id") or "")
    remote_parent = str(remote_manifest.get("parent_snapshot_id") or "")
    remote_rev = raw_rev
    remote_hash = str(remote_manifest.get("db_content_hash") or "").strip().lower()
    local_hash = (local_content_hash or "").strip().lower()

    if remote_env != local_env:
        return AlignmentResult(
            state=STATE_INCOMPATIBLE,
            message=f"Ambiente remoto incoerente ({remote_env} != {local_env}). Operazione bloccata.",
            incompatible=True,
        )
    remote_vault_id = str(remote_manifest.get("vault_id") or "").strip()
    if local_state.vault_id and remote_vault_id and local_state.vault_id != remote_vault_id:
        return AlignmentResult(
            state=STATE_INCOMPATIBLE,
            message=(
                "Il vault remoto ha un identificativo diverso da quello collegato a questo PC. "
                "Verifica la cartella Sync o ricollega esplicitamente il nuovo vault."
            ),
            incompatible=True,
        )
    if remote_schema > local_schema_version:
        return AlignmentResult(
            state=STATE_INCOMPATIBLE,
            message=(
                f"Il PC remoto usa uno schema più recente ({remote_schema} > {local_schema_version}). "
                "Aggiorna prima questa installazione."
            ),
            incompatible=True,
        )
    if local_state.last_revision > 0 and remote_rev < local_state.last_revision:
        return AlignmentResult(
            state=STATE_INCOMPATIBLE,
            message=(
                f"Possibile rollback remoto rilevato (revisione remota #{remote_rev} < locale "
                f"#{local_state.last_revision}). Operazione bloccata per sicurezza."
            ),
            incompatible=True,
        )

    # PC mai agganciato prima: forza il collegamento iniziale anche se il contenuto coincide (es. DB vuoto)
    if not local_state.last_snapshot_id:
        return AlignmentResult(
            state=STATE_PULL_AVAILABLE,
            message=(
                f"Collegamento iniziale disponibile (revisione #{remote_rev}): "
                "esegui 'Ricevi aggiornamenti' per agganciare questo PC al vault."
            ),
            can_pull=True,
        )

    local_dirty = bool(local_state.last_db_content_hash and local_hash != local_state.last_db_content_hash)

    # Identità esatta senza modifiche locali, oppure stesso identico contenuto aziendale canonico
    if (local_hash and remote_hash and local_hash == remote_hash) or (
        local_state.last_snapshot_id == remote_id and not local_dirty
    ):
        return AlignmentResult(
            state=STATE_ALIGNED,
            message=f"Archivio allineato (revisione #{remote_rev}).",
        )

    # PC locale ancora sul medesimo snapshot remoto, ma con modifiche locali non ancora inviate
    if remote_id == local_state.last_snapshot_id and local_dirty:
        return AlignmentResult(
            state=STATE_PUSH_AVAILABLE,
            message="Modifiche locali pronte da inviare (cifrate).",
            can_push=True,
        )

    # Il remoto discende esattamente dall'ultimo snapshot conosciuto dal PC locale
    if remote_parent == local_state.last_snapshot_id and not local_dirty:
        return AlignmentResult(
            state=STATE_PULL_AVAILABLE,
            message=f"Aggiornamento disponibile (revisione #{remote_rev}).",
            can_pull=True,
        )

    # Entrambi modificati rispetto allo stesso antenato (o genealogia divergente)
    return AlignmentResult(
        state=STATE_CONFLICT,
        message=(
            "Conflitto reale: rilevati cambiamenti sia su questo PC sia sul PC remoto. "
            "Scegli esplicitamente quale versione mantenere (backup preventivo automatico)."
        ),
        conflict=True,
    )
