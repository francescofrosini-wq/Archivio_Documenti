"""Rotte API dedicate al Sync 2 PC cifrato Zero-Knowledge (coesisce col Sync legacy senza toccarlo)."""

from __future__ import annotations

import subprocess
import sys
import threading
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from fastapi import APIRouter, Depends, Query
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from backend.api.security import verify_local_mutation
from backend.config import APP_ID, PROJECT_ROOT, ensure_data_dirs, get_env
from backend.storage import database as db
from backend.storage.secrets_dpapi import get_sync_vault_secret, set_sync_vault_secret
from backend.storage.sync.crypto import (
    KDF_MODE_ARGON2ID,
    KDF_MODE_RECOVERY,
    SyncCryptoError,
    VaultValidationError,
    WrongKeyError,
    create_vault,
    unlock_vault,
    validate_vault_dict,
)
from backend.storage.sync.manager import (
    SYNC_OP_LOCK,
    check_encrypted_sync_status,
    export_encrypted_snapshot,
    garbage_collect_blobs,
    import_encrypted_snapshot,
    restore_history_snapshot,
    rotate_vault_secret,
)
from backend.storage.sync.state import STATE_INCOMPATIBLE, LocalSyncState, load_local_sync_state, save_local_sync_state
from backend.storage.sync.transport import FolderTransport, TransportError, history_object_id
from backend.storage.sync_manager import get_device_id, get_sync_folder

router = APIRouter(prefix="/api/sync-enc", tags=["sync-encrypted"])

_CACHE_LOCK = threading.Lock()
_UNLOCK_LOCK = threading.Lock()
_PICK_FOLDER_LOCK = threading.Lock()
_STATUS_CACHE_TTL_SECONDS = 45.0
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


class EncFolderPayload(BaseModel):
    sync_enc_folder: str = ""


class EncPickFolderPayload(BaseModel):
    initial_dir: str = ""


class EncInitPayload(BaseModel):
    kdf_mode: str = KDF_MODE_RECOVERY
    secret_value: str = ""
    confirm_secret: str = ""
    acknowledge_loss: bool = False
    remember_local: bool = True
    reset_local_link: bool = False


class EncLinkPayload(BaseModel):
    secret_value: str = ""
    acknowledge_loss: bool = False
    remember_local: bool = True
    reset_local_link: bool = False


class EncUnlockPayload(BaseModel):
    secret_value: str = ""
    remember_local: bool = True


class EncLockPayload(BaseModel):
    forget_local: bool = False


class EncExportPayload(BaseModel):
    force_on_conflict: bool = False
    keep_history: int = 10


class EncImportPayload(BaseModel):
    force_on_conflict: bool = False
    allow_rollback: bool = False


class EncRotatePayload(BaseModel):
    new_kdf_mode: str = KDF_MODE_ARGON2ID
    new_secret_value: str = ""
    confirm_secret: str = ""
    acknowledge_loss: bool = False
    remember_local: bool = True


class EncGcPayload(BaseModel):
    dry_run: bool = True
    min_age_seconds: int = 86400


class EncHistoryRestorePayload(BaseModel):
    history_id: str = ""
    confirm_rollback: bool = False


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


def _clear_vault_cache(*, clear_manual_lock: bool = True) -> None:
    with _CACHE_LOCK:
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


def _set_vault_cache(folder: str, vault_id: str, vault_key: bytes) -> None:
    with _CACHE_LOCK:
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


def _paths_overlap(a: Path, b: Path) -> bool:
    ra, rb = a.resolve(), b.resolve()
    return ra == rb or ra.is_relative_to(rb) or rb.is_relative_to(ra)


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
    try:
        vk = unlock_vault(vault, saved_secret, expected_app_id=APP_ID, expected_env=active_env)
    except (WrongKeyError, VaultValidationError, SyncCryptoError) as exc:
        reason = f"Impossibile sbloccare automaticamente il vault: {exc}"
        with _CACHE_LOCK:
            _AUTO_UNLOCK_FAILED["folder"] = folder
            _AUTO_UNLOCK_FAILED["vault_id"] = vault_id
            _AUTO_UNLOCK_FAILED["reason"] = reason
        return None, vault, reason
    _set_vault_cache(folder, vault_id, vk)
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


def get_sync_enc_summary(*, deep: bool = False, use_cache: bool = True) -> Dict[str, Any]:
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

    vk, vault, unlock_err = _resolve_unlocked_key(folder, transport, active_env)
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


@router.get("/status")
def api_sync_enc_status(deep: bool = Query(default=True)) -> Dict[str, Any]:
    return {"ok": True, **get_sync_enc_summary(deep=deep, use_cache=not deep)}


@router.post("/pick-folder", dependencies=[Depends(verify_local_mutation)])
def api_sync_enc_pick_folder(payload: EncPickFolderPayload) -> Any:
    """Apre il selettore cartelle nativo Windows in un micro-processo isolato (sicuro per Uvicorn)."""
    if not _PICK_FOLDER_LOCK.acquire(blocking=False):
        return JSONResponse(status_code=409, content={"ok": False, "detail": "Finestra di selezione cartella già aperta."})
    try:
        raw_init = str(payload.initial_dir or "").strip()
        init_dir = raw_init if (raw_init and Path(raw_init).is_dir()) else ""
        title = "Scegli la cartella dedicata per il Sync cifrato"
        script = (
            "import sys, tkinter as tk; from tkinter import filedialog; "
            "r = tk.Tk(); r.withdraw(); r.attributes('-topmost', True); r.update(); "
            "p = filedialog.askdirectory(title=sys.argv[2], initialdir=sys.argv[1] or None, mustexist=False); "
            "r.destroy(); print(p or '', end='')"
        )
        proc = subprocess.run(
            [sys.executable, "-c", script, init_dir, title],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=120,
        )
        if proc.returncode != 0:
            err_msg = (proc.stderr or proc.stdout or "").strip()
            return JSONResponse(
                status_code=400,
                content={
                    "ok": False,
                    "detail": f"Selettore cartelle non disponibile ({err_msg or 'errore grafico'}). Incolla il percorso manualmente.",
                },
            )
        chosen = (proc.stdout or "").strip()
        if not chosen:
            return {"ok": True, "path": "", "cancelled": True}
        return {"ok": True, "path": str(Path(chosen)), "cancelled": False}
    except subprocess.TimeoutExpired:
        return JSONResponse(status_code=408, content={"ok": False, "detail": "Selezione cartella scaduta. Riprova."})
    except Exception as exc:
        return JSONResponse(status_code=400, content={"ok": False, "detail": f"Impossibile aprire il selettore cartelle: {exc}"})
    finally:
        _PICK_FOLDER_LOCK.release()


@router.post("/folder", dependencies=[Depends(verify_local_mutation)])
def api_sync_enc_set_folder(payload: EncFolderPayload) -> Any:
    clean = str(payload.sync_enc_folder or "").strip()
    if clean:
        target = Path(clean)
        paths = ensure_data_dirs()
        legacy = get_sync_folder()
        try:
            if legacy and _paths_overlap(target, Path(legacy)):
                return JSONResponse(
                    status_code=400,
                    content={
                        "ok": False,
                        "detail": "Usa una cartella dedicata per il Sync cifrato (separata e non annidata nel Sync legacy in chiaro).",
                    },
                )
            if _paths_overlap(target, paths.data_root):
                return JSONResponse(
                    status_code=400,
                    content={
                        "ok": False,
                        "detail": "La cartella Sync cifrata non può coincidere con o trovarsi dentro la cartella dati locale.",
                    },
                )
            if _paths_overlap(target, PROJECT_ROOT):
                return JSONResponse(
                    status_code=400,
                    content={
                        "ok": False,
                        "detail": "La cartella Sync cifrata non può coincidere con o trovarsi dentro la cartella del codice sorgente.",
                    },
                )
        except Exception as exc:
            return JSONResponse(status_code=400, content={"ok": False, "detail": f"Percorso non valido: {exc}"})
    db.set_setting("sync_enc_folder", clean)
    _clear_vault_cache()
    return {"ok": True, "sync_enc_folder": clean, "status": get_sync_enc_summary(deep=False, use_cache=False)}


@router.post("/init", dependencies=[Depends(verify_local_mutation)])
def api_sync_enc_init(payload: EncInitPayload) -> Any:
    if not payload.acknowledge_loss:
        return JSONResponse(
            status_code=400,
            content={"ok": False, "detail": "Conferma la spunta di consapevolezza sulla perdita della chiave prima di procedere."},
        )
    folder, transport, err = _resolve_folder_and_transport()
    if not transport:
        return JSONResponse(status_code=400, content={"ok": False, "detail": err})

    active_env = get_env(ensure_data_dirs())
    link_err = _check_existing_vault_link("__NEW_VAULT__", payload.reset_local_link)
    if link_err:
        return JSONResponse(status_code=409, content={"ok": False, "detail": link_err})

    try:
        if transport.read_vault() is not None:
            return JSONResponse(
                status_code=409,
                content={"ok": False, "detail": "Esiste già un vault cifrato in questa cartella: usa 'Collega PC esistente'."},
            )
    except TransportError as exc:
        return JSONResponse(status_code=400, content={"ok": False, "detail": str(exc)})

    kdf_mode = str(payload.kdf_mode or KDF_MODE_RECOVERY).strip().upper()
    if kdf_mode not in (KDF_MODE_RECOVERY, KDF_MODE_ARGON2ID):
        return JSONResponse(status_code=400, content={"ok": False, "detail": f"Modalità KDF non valida: {kdf_mode}."})

    secret_val = _normalize_secret_for_mode(kdf_mode, payload.secret_value)
    confirm_val = _normalize_secret_for_mode(kdf_mode, payload.confirm_secret)
    if kdf_mode == KDF_MODE_ARGON2ID:
        if not secret_val or secret_val != confirm_val:
            return JSONResponse(status_code=400, content={"ok": False, "detail": "Le due passphrase non coincidono."})
    elif (secret_val or confirm_val) and secret_val != confirm_val:
        return JSONResponse(status_code=400, content={"ok": False, "detail": "Conferma la Recovery Key manuale (i due campi non coincidono)."})

    try:
        vault, vk, generated_rk = create_vault(
            app_id=APP_ID,
            env=active_env,
            kdf_mode=kdf_mode,
            secret_value=secret_val or None,
        )
        transport.write_vault(vault)
    except (VaultValidationError, WrongKeyError, SyncCryptoError, TransportError) as exc:
        return JSONResponse(status_code=400, content={"ok": False, "detail": str(exc)})

    final_secret = generated_rk if kdf_mode == KDF_MODE_RECOVERY else secret_val
    if payload.reset_local_link:
        save_local_sync_state(LocalSyncState(vault_id=vault["vault_id"], env=active_env))
    dpapi_saved = True
    warning = ""
    try:
        if payload.remember_local and final_secret:
            set_sync_vault_secret(final_secret)
        else:
            set_sync_vault_secret("")
    except Exception as exc:
        dpapi_saved = False
        warning = (
            f"Vault creato sul cloud, ma il salvataggio locale Windows DPAPI è fallito ({exc}). "
            "Salva subito la chiave in un luogo sicuro fuori dalla cartella Sync."
        )
    _set_vault_cache(folder, vault["vault_id"], vk)
    db.add_log("INFO", "SYNC_ENC", f"Vault cifrato inizializzato ({kdf_mode}, env={active_env}).")
    return {
        "ok": True,
        "vault_id": vault["vault_id"],
        "env": active_env,
        "kdf_mode": kdf_mode,
        "recovery_key": generated_rk if kdf_mode == KDF_MODE_RECOVERY else None,
        "dpapi_saved": dpapi_saved,
        "warning": warning,
        "status": get_sync_enc_summary(deep=False, use_cache=False),
    }


@router.post("/link", dependencies=[Depends(verify_local_mutation)])
def api_sync_enc_link(payload: EncLinkPayload) -> Any:
    if not payload.acknowledge_loss:
        return JSONResponse(
            status_code=400,
            content={"ok": False, "detail": "Conferma la spunta di consapevolezza sulla perdita della chiave prima di procedere."},
        )
    folder, transport, err = _resolve_folder_and_transport()
    if not transport:
        return JSONResponse(status_code=400, content={"ok": False, "detail": err})

    if not _UNLOCK_LOCK.acquire(blocking=False):
        return JSONResponse(status_code=409, content={"ok": False, "detail": "Verifica chiave già in corso. Attendi qualche secondo."})
    active_env = get_env(ensure_data_dirs())
    try:
        raw_vault = transport.read_vault()
        if raw_vault is None:
            return JSONResponse(status_code=404, content={"ok": False, "detail": "Nessun vault cifrato trovato in questa cartella."})
        vault = validate_vault_dict(raw_vault, expected_app_id=APP_ID, expected_env=active_env)
        link_err = _check_existing_vault_link(vault["vault_id"], payload.reset_local_link)
        if link_err:
            return JSONResponse(status_code=409, content={"ok": False, "detail": link_err})
        secret_val = _normalize_secret_for_mode(vault["kdf_mode"], payload.secret_value)
        vk = unlock_vault(vault, secret_val, expected_app_id=APP_ID, expected_env=active_env)
    except (VaultValidationError, WrongKeyError, SyncCryptoError, TransportError) as exc:
        return JSONResponse(status_code=400, content={"ok": False, "detail": str(exc)})
    finally:
        _UNLOCK_LOCK.release()

    if payload.reset_local_link:
        save_local_sync_state(LocalSyncState(vault_id=vault["vault_id"], env=active_env))
    dpapi_saved = True
    warning = ""
    try:
        if payload.remember_local:
            set_sync_vault_secret(secret_val)
        else:
            set_sync_vault_secret("")
    except Exception as exc:
        dpapi_saved = False
        warning = (
            f"PC collegato al vault, ma il salvataggio locale Windows DPAPI è fallito ({exc}). "
            "Dovrai reinserire la chiave al prossimo riavvio finché DPAPI non sarà disponibile."
        )
    _set_vault_cache(folder, vault["vault_id"], vk)
    db.add_log("INFO", "SYNC_ENC", f"PC collegato al vault cifrato ({vault['kdf_mode']}, env={active_env}).")
    return {
        "ok": True,
        "vault_id": vault["vault_id"],
        "dpapi_saved": dpapi_saved,
        "warning": warning,
        "status": get_sync_enc_summary(deep=False, use_cache=False),
    }


@router.post("/unlock", dependencies=[Depends(verify_local_mutation)])
def api_sync_enc_unlock(payload: EncUnlockPayload) -> Any:
    folder, transport, err = _resolve_folder_and_transport()
    if not transport:
        return JSONResponse(status_code=400, content={"ok": False, "detail": err})

    if not _UNLOCK_LOCK.acquire(blocking=False):
        return JSONResponse(status_code=409, content={"ok": False, "detail": "Verifica chiave già in corso. Attendi qualche secondo."})
    active_env = get_env(ensure_data_dirs())
    try:
        raw_vault = transport.read_vault()
        if raw_vault is None:
            return JSONResponse(status_code=404, content={"ok": False, "detail": "Nessun vault cifrato trovato."})
        vault = validate_vault_dict(raw_vault, expected_app_id=APP_ID, expected_env=active_env)
        secret_val = _normalize_secret_for_mode(vault["kdf_mode"], payload.secret_value)
        vk = unlock_vault(vault, secret_val, expected_app_id=APP_ID, expected_env=active_env)
    except (VaultValidationError, WrongKeyError, SyncCryptoError, TransportError) as exc:
        return JSONResponse(status_code=400, content={"ok": False, "detail": str(exc)})
    finally:
        _UNLOCK_LOCK.release()

    dpapi_saved = True
    warning = ""
    try:
        if payload.remember_local:
            set_sync_vault_secret(secret_val)
    except Exception as exc:
        dpapi_saved = False
        warning = (
            f"Vault sbloccato in RAM, ma il salvataggio locale Windows DPAPI è fallito ({exc}). "
            "Dovrai reinserire la chiave al prossimo riavvio."
        )
    _set_vault_cache(folder, vault["vault_id"], vk)
    return {
        "ok": True,
        "dpapi_saved": dpapi_saved,
        "warning": warning,
        "status": get_sync_enc_summary(deep=False, use_cache=False),
    }


@router.post("/lock", dependencies=[Depends(verify_local_mutation)])
def api_sync_enc_lock(payload: EncLockPayload) -> Dict[str, Any]:
    folder, transport, _err = _resolve_folder_and_transport()
    cached_folder = ""
    cached_vault_id = ""
    with _CACHE_LOCK:
        cached_folder = str(_VAULT_CACHE["folder"] or "")
        cached_vault_id = str(_VAULT_CACHE["vault_id"] or "")
    target_vault_id = cached_vault_id if cached_folder == folder else ""
    if not target_vault_id and transport is not None:
        try:
            raw_v = transport.read_vault()
            if isinstance(raw_v, dict):
                target_vault_id = str(raw_v.get("vault_id") or "")
        except TransportError:
            target_vault_id = ""
    _clear_vault_cache(clear_manual_lock=bool(payload.forget_local))
    if payload.forget_local:
        set_sync_vault_secret("")
    elif folder and target_vault_id:
        with _CACHE_LOCK:
            _MANUAL_LOCKED["folder"] = folder
            _MANUAL_LOCKED["vault_id"] = target_vault_id
    return {"ok": True, "status": get_sync_enc_summary(deep=False, use_cache=False)}


@router.post("/export", dependencies=[Depends(verify_local_mutation)])
def api_sync_enc_export(payload: EncExportPayload) -> Dict[str, Any]:
    folder, transport, err = _resolve_folder_and_transport()
    if not transport:
        return {"ok": False, "state": STATE_INCOMPATIBLE, "message": err}
    active_env = get_env(ensure_data_dirs())
    vk, _vault, unlock_err = _resolve_unlocked_key(folder, transport, active_env)
    if vk is None:
        return {"ok": False, "state": "BLOCCATO", "message": unlock_err}
    res = export_encrypted_snapshot(
        transport,
        vk,
        device_id=get_device_id(),
        app_id=APP_ID,
        env=active_env,
        keep_history=max(1, min(int(payload.keep_history or 10), 50)),
        force_on_conflict=payload.force_on_conflict,
    )
    _invalidate_status_cache()
    return res


@router.post("/import", dependencies=[Depends(verify_local_mutation)])
def api_sync_enc_import(payload: EncImportPayload) -> Dict[str, Any]:
    folder, transport, err = _resolve_folder_and_transport()
    if not transport:
        return {"ok": False, "state": STATE_INCOMPATIBLE, "message": err}
    active_env = get_env(ensure_data_dirs())
    vk, _vault, unlock_err = _resolve_unlocked_key(folder, transport, active_env)
    if vk is None:
        return {"ok": False, "state": "BLOCCATO", "message": unlock_err}
    res = import_encrypted_snapshot(
        transport,
        vk,
        device_id=get_device_id(),
        app_id=APP_ID,
        env=active_env,
        force_on_conflict=payload.force_on_conflict,
        allow_rollback=payload.allow_rollback,
    )
    _invalidate_status_cache()
    return res


@router.post("/rotate", dependencies=[Depends(verify_local_mutation)])
def api_sync_enc_rotate(payload: EncRotatePayload) -> Any:
    if not payload.acknowledge_loss:
        return JSONResponse(
            status_code=400,
            content={"ok": False, "detail": "Conferma la spunta di consapevolezza sulla perdita della nuova chiave."},
        )
    folder, transport, err = _resolve_folder_and_transport()
    if not transport:
        return JSONResponse(status_code=400, content={"ok": False, "detail": err})
    active_env = get_env(ensure_data_dirs())
    vk, _vault, unlock_err = _resolve_unlocked_key(folder, transport, active_env)
    if vk is None:
        return JSONResponse(status_code=400, content={"ok": False, "detail": unlock_err})

    new_mode = str(payload.new_kdf_mode or KDF_MODE_ARGON2ID).strip().upper()
    new_secret = _normalize_secret_for_mode(new_mode, payload.new_secret_value)
    confirm_val = _normalize_secret_for_mode(new_mode, payload.confirm_secret)
    if new_mode == KDF_MODE_ARGON2ID:
        if not new_secret or new_secret != confirm_val:
            return JSONResponse(status_code=400, content={"ok": False, "detail": "Le due nuove passphrase non coincidono."})
    elif (new_secret or confirm_val) and new_secret != confirm_val:
        return JSONResponse(status_code=400, content={"ok": False, "detail": "Conferma la nuova Recovery Key manuale (i due campi non coincidono)."})

    if not SYNC_OP_LOCK.acquire(blocking=False):
        return JSONResponse(status_code=409, content={"ok": False, "detail": "Un'altra operazione Sync è già in corso."})
    try:
        updated, new_rk = rotate_vault_secret(
            transport,
            vk,
            new_kdf_mode=new_mode,
            new_secret_value=new_secret or None,
            app_id=APP_ID,
            env=active_env,
        )
    except (VaultValidationError, WrongKeyError, SyncCryptoError, TransportError) as exc:
        return JSONResponse(status_code=400, content={"ok": False, "detail": str(exc)})
    finally:
        SYNC_OP_LOCK.release()

    final_secret = new_rk if new_mode == KDF_MODE_RECOVERY else new_secret
    dpapi_saved = True
    warning = ""
    try:
        if payload.remember_local and final_secret:
            set_sync_vault_secret(final_secret)
        else:
            set_sync_vault_secret("")
    except Exception as exc:
        dpapi_saved = False
        warning = (
            f"La nuova chiave è già attiva sul cloud, ma il salvataggio locale Windows DPAPI è fallito ({exc}). "
            "Salva subito la nuova chiave in un luogo sicuro."
        )
    _clear_auto_unlock_failed()
    _invalidate_status_cache()
    db.add_log("INFO", "SYNC_ENC", f"Chiave vault ruotata ({new_mode}) senza ricifrare i blob.")
    return {
        "ok": True,
        "kdf_mode": updated["kdf_mode"],
        "recovery_key": new_rk if new_mode == KDF_MODE_RECOVERY else None,
        "dpapi_saved": dpapi_saved,
        "warning": warning,
        "status": get_sync_enc_summary(deep=False, use_cache=False),
    }


@router.post("/gc", dependencies=[Depends(verify_local_mutation)])
def api_sync_enc_gc(payload: EncGcPayload) -> Any:
    folder, transport, err = _resolve_folder_and_transport()
    if not transport:
        return JSONResponse(status_code=400, content={"ok": False, "detail": err})
    active_env = get_env(ensure_data_dirs())
    vk, _vault, unlock_err = _resolve_unlocked_key(folder, transport, active_env)
    if vk is None:
        return JSONResponse(status_code=400, content={"ok": False, "detail": unlock_err})
    if not SYNC_OP_LOCK.acquire(blocking=False):
        return JSONResponse(status_code=409, content={"ok": False, "detail": "Un'altra operazione Sync è già in corso."})
    try:
        return {
            "ok": True,
            **garbage_collect_blobs(
                transport,
                vk,
                app_id=APP_ID,
                env=active_env,
                dry_run=payload.dry_run,
                min_age_seconds=max(0, int(payload.min_age_seconds)),
            ),
        }
    except (VaultValidationError, SyncCryptoError, TransportError) as exc:
        return JSONResponse(status_code=400, content={"ok": False, "detail": str(exc)})
    finally:
        SYNC_OP_LOCK.release()


@router.get("/history")
def api_sync_enc_history() -> Dict[str, Any]:
    _folder, transport, err = _resolve_folder_and_transport()
    if not transport:
        return {"ok": False, "items": [], "message": err}
    try:
        return {"ok": True, "items": _parse_history_entries(transport.list_history())}
    except TransportError as exc:
        return {"ok": False, "items": [], "message": str(exc)}


@router.post("/history/restore", dependencies=[Depends(verify_local_mutation)])
def api_sync_enc_history_restore(payload: EncHistoryRestorePayload) -> Any:
    if not payload.confirm_rollback:
        return JSONResponse(
            status_code=400,
            content={"ok": False, "detail": "Conferma esplicitamente il rollback allo snapshot storico selezionato."},
        )
    if not payload.history_id.strip():
        return JSONResponse(status_code=400, content={"ok": False, "detail": "Seleziona uno snapshot storico valido."})
    folder, transport, err = _resolve_folder_and_transport()
    if not transport:
        return JSONResponse(status_code=400, content={"ok": False, "detail": err})
    active_env = get_env(ensure_data_dirs())
    vk, _vault, unlock_err = _resolve_unlocked_key(folder, transport, active_env)
    if vk is None:
        return JSONResponse(status_code=400, content={"ok": False, "detail": unlock_err})
    res = restore_history_snapshot(
        transport,
        vk,
        payload.history_id.strip(),
        device_id=get_device_id(),
        app_id=APP_ID,
        env=active_env,
    )
    _invalidate_status_cache()
    return res
