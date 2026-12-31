"""Stato canonico Sync: sync_meta locale e confronto deterministico a 5 stati."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Dict, Optional

from backend.storage.database import get_conn, get_setting
from backend.storage.sync.state_hash import (  # noqa: F401
    SYNC_ALLOWED_COMPANY_SETTINGS,
    compute_db_content_hash,
    normalize_archive_rel_path,
)

STATE_ALIGNED = "ALLINEATO"
STATE_PUSH_AVAILABLE = "DA_INVIARE"
STATE_PULL_AVAILABLE = "AGGIORNAMENTO_DISPONIBILE"
STATE_CONFLICT = "CONFLITTO_REALE"
STATE_INCOMPATIBLE = "INCOMPATIBILE"


def utc_now_iso() -> str:
    """Restituisce il timestamp corrente in ISO-8601 UTC con suffisso Z."""
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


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
    """Salva in modo atomico sul DB locale (mai sincronizzato) l'ultimo stato Sync cifrato confermato."""
    rows = [
        ("sync_vault_id", str(state.vault_id)),
        ("sync_env", str(state.env)),
        ("sync_last_snapshot_id", str(state.last_snapshot_id)),
        ("sync_last_parent_snapshot_id", str(state.last_parent_snapshot_id)),
        ("sync_last_revision", str(max(0, int(state.last_revision)))),
        ("sync_last_db_content_hash", str(state.last_db_content_hash).lower()),
        ("sync_last_utc", str(state.last_utc)),
    ]
    with get_conn() as conn:
        conn.executemany(
            "INSERT INTO impostazioni (chiave, valore) VALUES (?, ?) "
            "ON CONFLICT(chiave) DO UPDATE SET valore = excluded.valore",
            rows,
        )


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
        if local_state.last_revision > 0:
            return AlignmentResult(
                state=STATE_PUSH_AVAILABLE,
                message=(
                    f"Attenzione: nessuno snapshot remoto trovato nella cartella Sync, ma questo PC risultava "
                    f"alla revisione #{local_state.last_revision}. Verifica la cartella cloud prima di reinviare."
                ),
                can_push=True,
            )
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
    if local_state.vault_id and (not remote_vault_id or local_state.vault_id != remote_vault_id):
        return AlignmentResult(
            state=STATE_INCOMPATIBLE,
            message=(
                "Il vault remoto ha un identificativo mancante o diverso da quello collegato a questo PC. "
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

    local_dirty = (not local_state.last_db_content_hash) or (local_hash != local_state.last_db_content_hash)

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
