"""Stato sessione RAM, lock concorrenza, risoluzione vault e riepilogo per le API Sync cifrato."""

from __future__ import annotations

import os
import threading
import time
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

from backend.config import APP_ID, PROJECT_ROOT, ensure_data_dirs, get_env
from backend.storage import database as db
from backend.storage.secrets_dpapi import get_sync_vault_secret
from backend.storage.sync.crypto import (
    KDF_MODE_RECOVERY,
    SyncCryptoError,
    VaultValidationError,
    WrongKeyError,
    unlock_vault,
    validate_vault_dict,
)
from backend.storage.sync.manager import check_encrypted_sync_status
from backend.storage.sync.state import STATE_INCOMPATIBLE, load_local_sync_state
from backend.storage.sync.transport import FolderTransport, TransportError, history_object_id
from backend.storage.sync_manager import get_device_id

_CACHE_LOCK = threading.Lock()
_UNLOCK_LOCK = threading.Lock()
_PICK_FOLDER_LOCK = threading.Lock()
_STATUS_CACHE_TTL_SECONDS = 45.0
_CACHE_EPOCH = 0

_VAULT_CACHE: Dict[str, Any] = {
    "folder": "",
    "vault_id": "",
    "vault_key": None,
}
_STATUS_CACHE: Dict[str, Any] = {
    "ts": 0.0,
    "folder": "",
    "summary": None,
}
_AUTO_UNLOCK_FAILED: Dict[str, str] = {
    "folder": "",
    "vault_id": "",
    "reason": "",
}
_MANUAL_LOCKED: Dict[str, str] = {
    "folder": "",
    "vault_id": "",
}


def get_sync_enc_folder() -> str:
    """Restituisce il percorso della cartella Sync cifrata (separata dal Sync legacy)."""
    return db.get_setting("sync_enc_folder").strip()


def _invalidate_status_cache() -> None:
    with _CACHE_LOCK:
        _STATUS_CACHE["ts"] = 0.0
        _STATUS_CACHE["folder"] = ""
        _STATUS_CACHE["summary"] = None


def _clear_auto_unlock_failed() -> None:
    with _CACHE_LOCK:
        _AUTO_UNLOCK_FAILED["folder"] = ""
        _AUTO_UNLOCK_FAILED["vault_id"] = ""
        _AUTO_UNLOCK_FAILED["reason"] = ""


def get_cache_epoch() -> int:
    """Restituisce l'epoca corrente della cache vault (incrementata da lock/cambio cartella/set)."""
    with _CACHE_LOCK:
        return _CACHE_EPOCH


def get_cached_vault_epoch(folder: str, vault_id: str) -> Optional[int]:
    """Restituisce l'epoca corrente solo se la vault_key per folder/vault_id è ancora attiva in RAM."""
    with _CACHE_LOCK:
        if (
            _VAULT_CACHE["folder"] == folder
            and _VAULT_CACHE["vault_id"] == vault_id
            and isinstance(_VAULT_CACHE["vault_key"], (bytes, bytearray))
        ):
            return _CACHE_EPOCH
        return None


def run_if_cache_unchanged(
    folder: str,
    expected_epoch: int,
    action: Callable[[], Any],
    *,
    cache_entry: Optional[Tuple[str, bytes]] = None,
) -> Tuple[bool, Any]:
    """Esegue action sotto _CACHE_LOCK solo se folder/epoca non sono cambiati (anti-race con /lock e /folder)."""
    global _CACHE_EPOCH
    with _CACHE_LOCK:
        if _CACHE_EPOCH != expected_epoch or get_sync_enc_folder() != folder:
            return False, None
        result = action()
        if cache_entry is not None:
            vault_id, vault_key = cache_entry
            _CACHE_EPOCH += 1
            _VAULT_CACHE["folder"] = folder
            _VAULT_CACHE["vault_id"] = vault_id
            _VAULT_CACHE["vault_key"] = vault_key
            _STATUS_CACHE["ts"] = 0.0
            _STATUS_CACHE["folder"] = ""
            _STATUS_CACHE["summary"] = None
            _AUTO_UNLOCK_FAILED["folder"] = ""
            _AUTO_UNLOCK_FAILED["vault_id"] = ""
            _AUTO_UNLOCK_FAILED["reason"] = ""
            _MANUAL_LOCKED["folder"] = ""
            _MANUAL_LOCKED["vault_id"] = ""
        return True, result


def _clear_vault_cache(*, clear_manual_lock: bool = True) -> None:
    global _CACHE_EPOCH
    with _CACHE_LOCK:
        _CACHE_EPOCH += 1
        _VAULT_CACHE["folder"] = ""
        _VAULT_CACHE["vault_id"] = ""
        _VAULT_CACHE["vault_key"] = None
        _STATUS_CACHE["ts"] = 0.0
        _STATUS_CACHE["folder"] = ""
        _STATUS_CACHE["summary"] = None
        _AUTO_UNLOCK_FAILED["folder"] = ""
        _AUTO_UNLOCK_FAILED["vault_id"] = ""
        _AUTO_UNLOCK_FAILED["reason"] = ""
        if clear_manual_lock:
            _MANUAL_LOCKED["folder"] = ""
            _MANUAL_LOCKED["vault_id"] = ""


def _set_vault_cache(
    folder: str,
    vault_id: str,
    vault_key: bytes,
    *,
    expected_epoch: Optional[int] = None,
) -> bool:
    global _CACHE_EPOCH
    with _CACHE_LOCK:
        if expected_epoch is not None and _CACHE_EPOCH != expected_epoch:
            return False
        _CACHE_EPOCH += 1
        _VAULT_CACHE["folder"] = folder
        _VAULT_CACHE["vault_id"] = vault_id
        _VAULT_CACHE["vault_key"] = vault_key
        _STATUS_CACHE["ts"] = 0.0
        _STATUS_CACHE["folder"] = ""
        _STATUS_CACHE["summary"] = None
        _AUTO_UNLOCK_FAILED["folder"] = ""
        _AUTO_UNLOCK_FAILED["vault_id"] = ""
        _AUTO_UNLOCK_FAILED["reason"] = ""
        _MANUAL_LOCKED["folder"] = ""
        _MANUAL_LOCKED["vault_id"] = ""
        return True


def _paths_overlap(a: Path, b: Path) -> bool:
    ra, rb = a.resolve(), b.resolve()
    return ra == rb or ra.is_relative_to(rb) or rb.is_relative_to(ra)


def _validate_sync_folder_path(clean: str, *, mode: str) -> Optional[str]:
    """Valida il percorso di una cartella Sync (legacy o cifrata) evitando overlap, dir sistema e incroci PROD/DEV."""
    if not clean:
        return None
    if "\x00" in clean:
        return "Percorso non valido (contiene caratteri nulli)."
    target = Path(clean)
    if not target.is_absolute():
        return "Inserisci un percorso assoluto completo (es. C:\\Users\\...\\Sync)."
    try:
        if target.exists() and not target.is_dir():
            return "Il percorso indicato è un file esistente, non una cartella."
        resolved = target.resolve()
        if resolved.anchor and resolved == Path(resolved.anchor).resolve():
            return "Non puoi usare la radice intera del disco come cartella Sync."
        for env_var in ("WINDIR", "SystemRoot", "ProgramFiles", "ProgramFiles(x86)", "ProgramW6432"):
            sys_raw = (os.environ.get(env_var) or "").strip()
            if sys_raw and resolved.is_relative_to(Path(sys_raw).resolve()):
                return "La cartella Sync non può trovarsi dentro una cartella di sistema Windows."

        paths = ensure_data_dirs()
        if _paths_overlap(resolved, paths.data_root):
            return "La cartella Sync non può coincidere con o trovarsi dentro la cartella dati locale."
        if _paths_overlap(resolved, PROJECT_ROOT):
            return "La cartella Sync non può coincidere con o trovarsi dentro la cartella del codice sorgente."

        active_env = get_env(paths)
        part_names = [part.upper() for part in resolved.parts if part]
        if active_env == "PROD" and any(p in ("DEV", "TEST_DEV") or p.endswith("_DEV") for p in part_names):
            return "Incrocio bloccato: ambiente PROD su una cartella Sync di sviluppo (DEV)."
        if active_env == "DEV" and any(p == "PROD" or p.endswith("_PROD") for p in part_names):
            return "Incrocio bloccato: ambiente DEV su una cartella Sync di produzione (PROD)."

        if mode == "encrypted":
            legacy = db.get_setting("sync_folder").strip()
            if legacy and _paths_overlap(resolved, Path(legacy)):
                return "Usa una cartella dedicata per il Sync cifrato (separata e non annidata nel Sync legacy in chiaro)."
        elif mode == "legacy":
            encrypted = get_sync_enc_folder()
            if encrypted and _paths_overlap(resolved, Path(encrypted)):
                return "La cartella Sync legacy non può sovrapporsi o annidarsi nella cartella del Sync cifrato."
    except Exception as exc:
        return f"Percorso non valido: {exc}"
    return None


def _check_existing_vault_link(target_vault_id: str, reset_local_link: bool) -> Optional[str]:
    """Blocca il cambio silenzioso verso un altro vault richiedendo reset_local_link esplicito."""
    local_state = load_local_sync_state()
    if local_state.vault_id and local_state.vault_id != target_vault_id and not reset_local_link:
        return (
            f"Questo PC è già collegato a un altro vault ({local_state.vault_id[:8]}…). "
            "Per evitare incroci accidentali, conferma esplicitamente la spunta di ricollegamento (reset collegamento locale)."
        )
    return None


def _make_transport(folder: str) -> FolderTransport:
    return FolderTransport(Path(folder), device_id=get_device_id())


def _resolve_folder_and_transport() -> Tuple[str, Optional[FolderTransport], str]:
    folder = get_sync_enc_folder()
    if not folder:
        return "", None, "Cartella Sync cifrata non ancora configurata."
    try:
        return folder, _make_transport(folder), ""
    except Exception as exc:
        return folder, None, f"Percorso cartella Sync cifrata non valido: {exc}"


def _resolve_unlocked_key(
    folder: str,
    transport: FolderTransport,
    active_env: str,
    *,
    unlock_fn: Optional[Callable[..., bytes]] = None,
) -> Tuple[Optional[bytes], Optional[Dict[str, Any]], str]:
    """Recupera la vault_key dalla cache RAM (o sblocca una sola volta col segreto DPAPI)."""
    try:
        raw_vault = transport.read_vault()
    except TransportError as exc:
        return None, None, str(exc)
    if raw_vault is None:
        return None, None, "Vault cifrato non ancora inizializzato nella cartella selezionata."
    try:
        vault = validate_vault_dict(raw_vault, expected_app_id=APP_ID, expected_env=active_env)
    except VaultValidationError as exc:
        return None, None, str(exc)

    vault_id = vault["vault_id"]
    with _CACHE_LOCK:
        if (
            _VAULT_CACHE["folder"] == folder
            and _VAULT_CACHE["vault_id"] == vault_id
            and isinstance(_VAULT_CACHE["vault_key"], (bytes, bytearray))
        ):
            return bytes(_VAULT_CACHE["vault_key"]), vault, ""

    with _CACHE_LOCK:
        if _MANUAL_LOCKED["folder"] == folder and _MANUAL_LOCKED["vault_id"] == vault_id:
            return None, vault, "Vault bloccato manualmente: inserisci la Recovery Key o la passphrase per sbloccarlo."
        if (
            _AUTO_UNLOCK_FAILED["folder"] == folder
            and _AUTO_UNLOCK_FAILED["vault_id"] == vault_id
            and _AUTO_UNLOCK_FAILED["reason"]
        ):
            return None, vault, _AUTO_UNLOCK_FAILED["reason"]

    saved_secret = get_sync_vault_secret()
    if not saved_secret:
        return None, vault, "Vault bloccato: inserisci la Recovery Key o la passphrase per sbloccarlo."
    do_unlock = unlock_fn or unlock_vault
    with _UNLOCK_LOCK:
        with _CACHE_LOCK:
            if (
                _VAULT_CACHE["folder"] == folder
                and _VAULT_CACHE["vault_id"] == vault_id
                and isinstance(_VAULT_CACHE["vault_key"], (bytes, bytearray))
            ):
                return bytes(_VAULT_CACHE["vault_key"]), vault, ""
            if _MANUAL_LOCKED["folder"] == folder and _MANUAL_LOCKED["vault_id"] == vault_id:
                return None, vault, "Vault bloccato manualmente: inserisci la Recovery Key o la passphrase per sbloccarlo."
            if (
                _AUTO_UNLOCK_FAILED["folder"] == folder
                and _AUTO_UNLOCK_FAILED["vault_id"] == vault_id
                and _AUTO_UNLOCK_FAILED["reason"]
            ):
                return None, vault, _AUTO_UNLOCK_FAILED["reason"]
            epoch_before = _CACHE_EPOCH
        # Rilegge segreto e cartella corrente dopo aver acquisito _UNLOCK_LOCK (anti-Argon2id paralleli / anti-TOCTOU)
        if get_sync_enc_folder() != folder:
            return None, vault, "Operazione annullata: cartella Sync modificata durante lo sblocco."
        saved_secret = get_sync_vault_secret()
        if not saved_secret:
            return None, vault, "Vault bloccato: inserisci la Recovery Key o la passphrase per sbloccarlo."
        try:
            vk = do_unlock(vault, saved_secret, expected_app_id=APP_ID, expected_env=active_env)
        except (WrongKeyError, VaultValidationError, SyncCryptoError) as exc:
            reason = f"Impossibile sbloccare automaticamente il vault: {exc}"
            with _CACHE_LOCK:
                if _CACHE_EPOCH == epoch_before:
                    _AUTO_UNLOCK_FAILED["folder"] = folder
                    _AUTO_UNLOCK_FAILED["vault_id"] = vault_id
                    _AUTO_UNLOCK_FAILED["reason"] = reason
            return None, vault, reason
        if get_sync_enc_folder() != folder or not _set_vault_cache(folder, vault_id, vk, expected_epoch=epoch_before):
            return None, vault, "Operazione annullata: vault bloccato o cartella modificata durante lo sblocco."
        return vk, vault, ""


def _parse_history_entries(history_ids: List[str]) -> List[Dict[str, Any]]:
    items: List[Dict[str, Any]] = []
    for hid in history_ids:
        rev: Optional[int] = None
        if hid.startswith("r") and "_" in hid:
            prefix = hid[1 : hid.index("_")]
            if prefix.isdigit():
                rev = int(prefix)
        items.append({"history_id": hid, "snapshot_id": history_object_id(hid), "revision": rev})
    return items


def _normalize_secret_for_mode(kdf_mode: str, raw: str) -> str:
    return raw.strip() if kdf_mode == KDF_MODE_RECOVERY else raw


def get_sync_enc_summary(
    *,
    deep: bool = False,
    use_cache: bool = True,
    unlock_fn: Optional[Callable[..., bytes]] = None,
) -> Dict[str, Any]:
    """Riepilogo rapido e sicuro per /api/status (mai chiavi/segreti; TTL cache e zero SHA-256 pesanti su polling)."""
    paths = ensure_data_dirs()
    active_env = get_env(paths)
    folder, transport, err = _resolve_folder_and_transport()
    if not transport:
        return {
            "configured": False,
            "folder": folder,
            "env": active_env,
            "vault_present": False,
            "unlocked": False,
            "state": "NON_CONFIGURATO",
            "message": err,
        }
    if use_cache and not deep:
        with _CACHE_LOCK:
            cached = _STATUS_CACHE["summary"]
            if (
                cached is not None
                and _STATUS_CACHE["folder"] == folder
                and (time.monotonic() - float(_STATUS_CACHE["ts"] or 0.0)) < _STATUS_CACHE_TTL_SECONDS
            ):
                return dict(cached)

    vk, vault, unlock_err = _resolve_unlocked_key(folder, transport, active_env, unlock_fn=unlock_fn)
    if vault is None:
        summary: Dict[str, Any] = {
            "configured": True,
            "folder": folder,
            "env": active_env,
            "vault_present": False,
            "unlocked": False,
            "state": STATE_INCOMPATIBLE if "non valida" in unlock_err.lower() or "incrocio" in unlock_err.lower() else "DA_INIZIALIZZARE",
            "message": unlock_err,
        }
    elif vk is None:
        summary = {
            "configured": True,
            "folder": folder,
            "env": active_env,
            "vault_present": True,
            "vault_id": vault["vault_id"],
            "kdf_mode": vault["kdf_mode"],
            "unlocked": False,
            "state": "BLOCCATO",
            "message": unlock_err,
        }
    else:
        status = check_encrypted_sync_status(
            transport, vk, device_id=get_device_id(), app_id=APP_ID, env=active_env, deep=deep
        )
        summary = {
            **status,
            "folder": folder,
            "kdf_mode": vault["kdf_mode"],
            "unlocked": True,
            "has_saved_secret": bool(get_sync_vault_secret()),
        }
    with _CACHE_LOCK:
        _STATUS_CACHE["ts"] = time.monotonic()
        _STATUS_CACHE["folder"] = folder
        _STATUS_CACHE["summary"] = dict(summary)
    return summary
