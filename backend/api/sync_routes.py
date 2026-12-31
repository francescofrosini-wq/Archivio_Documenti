"""Rotte API dedicate al Sync 2 PC cifrato Zero-Knowledge (coesiste col Sync legacy senza toccarlo)."""

from __future__ import annotations

import sqlite3
import subprocess
import sys
from pathlib import Path
from typing import Any, Dict

from fastapi import APIRouter, Depends, Query
from fastapi.responses import JSONResponse

from backend.api import sync_session as _sess
from backend.api.security import verify_local_mutation
from backend.api.sync_schemas import (  # noqa: F401
    EncExportPayload,
    EncFolderPayload,
    EncGcPayload,
    EncHistoryRestorePayload,
    EncImportPayload,
    EncInitPayload,
    EncLinkPayload,
    EncLockPayload,
    EncPickFolderPayload,
    EncRotatePayload,
    EncUnlockPayload,
)
from backend.api.sync_session import (  # noqa: F401
    _CACHE_LOCK,
    _MANUAL_LOCKED,
    _PICK_FOLDER_LOCK,
    _UNLOCK_LOCK,
    _VAULT_CACHE,
    _check_existing_vault_link,
    _clear_auto_unlock_failed,
    _clear_vault_cache,
    _invalidate_status_cache,
    _normalize_secret_for_mode,
    _parse_history_entries,
    _paths_overlap,
    _resolve_folder_and_transport,
    _set_vault_cache,
    _validate_sync_folder_path,
    get_sync_enc_folder,
)
from backend.config import APP_ID, ensure_data_dirs, get_env
from backend.storage import database as db
from backend.storage.secrets_dpapi import set_sync_vault_secret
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
    export_encrypted_snapshot,
    garbage_collect_blobs,
    import_encrypted_snapshot,
    restore_history_snapshot,
    rotate_vault_secret,
)
from backend.storage.sync.state import STATE_INCOMPATIBLE, LocalSyncState, save_local_sync_state
from backend.storage.sync.transport import TransportError
from backend.storage.sync_manager import get_device_id

router = APIRouter(prefix="/api/sync-enc", tags=["sync-encrypted"])


def get_sync_enc_summary(*, deep: bool = False, use_cache: bool = True) -> Dict[str, Any]:
    """Wrapper pubblico che inoltra unlock_vault locale per compatibilità test/mock."""
    return _sess.get_sync_enc_summary(deep=deep, use_cache=use_cache, unlock_fn=unlock_vault)


def _resolve_unlocked_key(folder: str, transport: Any, active_env: str):
    return _sess._resolve_unlocked_key(folder, transport, active_env, unlock_fn=unlock_vault)


def _save_secret_with_warning(remember: bool, secret: str, fail_msg: str) -> tuple[bool, str]:
    try:
        set_sync_vault_secret(secret if (remember and secret) else "")
        return True, ""
    except Exception as exc:
        return False, fail_msg.format(exc=exc)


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
            capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120,
        )
        if proc.returncode != 0:
            err_msg = (proc.stderr or proc.stdout or "").strip()
            return JSONResponse(
                status_code=400,
                content={"ok": False, "detail": f"Selettore cartelle non disponibile ({err_msg or 'errore grafico'}). Incolla il percorso manualmente."},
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
        err = _validate_sync_folder_path(clean, mode="encrypted")
        if err:
            return JSONResponse(status_code=400, content={"ok": False, "detail": err})
    db.set_setting("sync_enc_folder", clean)
    _clear_vault_cache()
    return {"ok": True, "sync_enc_folder": clean, "status": get_sync_enc_summary(deep=False, use_cache=False)}


@router.post("/init", dependencies=[Depends(verify_local_mutation)])
def api_sync_enc_init(payload: EncInitPayload) -> Any:
    if not payload.acknowledge_loss:
        return JSONResponse(status_code=400, content={"ok": False, "detail": "Conferma la spunta di consapevolezza sulla perdita della chiave prima di procedere."})
    if not _UNLOCK_LOCK.acquire(blocking=False):
        return JSONResponse(status_code=409, content={"ok": False, "detail": "Operazione vault già in corso. Attendi qualche secondo."})
    if not SYNC_OP_LOCK.acquire(blocking=False):
        _UNLOCK_LOCK.release()
        return JSONResponse(status_code=409, content={"ok": False, "detail": "Un'altra operazione Sync è già in corso."})
    try:
        folder, transport, err = _resolve_folder_and_transport()
        if not transport:
            return JSONResponse(status_code=400, content={"ok": False, "detail": err})
        epoch = _sess.get_cache_epoch()

        active_env = get_env(ensure_data_dirs())
        link_err = _check_existing_vault_link("__NEW_VAULT__", payload.reset_local_link)
        if link_err:
            return JSONResponse(status_code=409, content={"ok": False, "detail": link_err})
        try:
            if transport.read_vault() is not None:
                return JSONResponse(status_code=409, content={"ok": False, "detail": "Esiste già un vault cifrato in questa cartella: usa 'Collega PC esistente'."})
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
            vault, vk, generated_rk = create_vault(app_id=APP_ID, env=active_env, kdf_mode=kdf_mode, secret_value=secret_val or None)
            if get_sync_enc_folder() != folder or _sess.get_cache_epoch() != epoch:
                return JSONResponse(status_code=409, content={"ok": False, "detail": "Cartella o stato vault modificato durante l'inizializzazione. Riprova."})
            transport.write_vault(vault)
        except (VaultValidationError, WrongKeyError, SyncCryptoError, TransportError) as exc:
            return JSONResponse(status_code=400, content={"ok": False, "detail": str(exc)})

        final_secret = generated_rk if kdf_mode == KDF_MODE_RECOVERY else secret_val

        def _persist_init() -> tuple[bool, str]:
            state_warning = ""
            if payload.reset_local_link:
                try:
                    save_local_sync_state(LocalSyncState(vault_id=vault["vault_id"], env=active_env))
                except (sqlite3.Error, OSError, ValueError) as exc:
                    state_warning = (
                        f"Vault creato sul cloud, ma aggiornamento stato locale DB fallito ({exc}). "
                        "Salva subito la chiave in un luogo sicuro e riprova 'Verifica ora'."
                    )
            dpapi_ok, dpapi_warn = _save_secret_with_warning(
                payload.remember_local,
                final_secret or "",
                "Vault creato sul cloud, ma il salvataggio locale Windows DPAPI è fallito ({exc}). Salva subito la chiave in un luogo sicuro fuori dalla cartella Sync.",
            )
            combined = " ".join(part for part in (state_warning, dpapi_warn) if part).strip()
            return dpapi_ok, combined

        applied, init_res = _sess.run_if_cache_unchanged(
            folder, epoch, _persist_init, cache_entry=(vault["vault_id"], vk)
        )
        if not applied:
            dpapi_saved = False
            warning = "Vault creato sul cloud, ma lo stato locale o la cartella è cambiata durante l'inizializzazione: salva subito la chiave e ricollega il PC."
        else:
            dpapi_saved, warning = init_res
        db.add_log("INFO", "SYNC_ENC", f"Vault cifrato inizializzato ({kdf_mode}, env={active_env}).")
        return {
            "ok": True, "vault_id": vault["vault_id"], "env": active_env, "kdf_mode": kdf_mode,
            "recovery_key": generated_rk if kdf_mode == KDF_MODE_RECOVERY else None,
            "dpapi_saved": dpapi_saved, "warning": warning,
            "status": get_sync_enc_summary(deep=False, use_cache=False),
        }
    finally:
        SYNC_OP_LOCK.release()
        _UNLOCK_LOCK.release()


@router.post("/link", dependencies=[Depends(verify_local_mutation)])
def api_sync_enc_link(payload: EncLinkPayload) -> Any:
    if not payload.acknowledge_loss:
        return JSONResponse(status_code=400, content={"ok": False, "detail": "Conferma la spunta di consapevolezza sulla perdita della chiave prima di procedere."})
    folder, transport, err = _resolve_folder_and_transport()
    if not transport:
        return JSONResponse(status_code=400, content={"ok": False, "detail": err})
    if not _UNLOCK_LOCK.acquire(blocking=False):
        return JSONResponse(status_code=409, content={"ok": False, "detail": "Verifica chiave già in corso. Attendi qualche secondo."})
    active_env = get_env(ensure_data_dirs())
    epoch = _sess.get_cache_epoch()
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

        def _persist_link() -> tuple[bool, str]:
            if payload.reset_local_link:
                save_local_sync_state(LocalSyncState(vault_id=vault["vault_id"], env=active_env))
            return _save_secret_with_warning(
                payload.remember_local,
                secret_val,
                "PC collegato al vault, ma il salvataggio locale Windows DPAPI è fallito ({exc}). Dovrai reinserire la chiave al prossimo riavvio finché DPAPI non sarà disponibile.",
            )

        applied, link_res = _sess.run_if_cache_unchanged(
            folder, epoch, _persist_link, cache_entry=(vault["vault_id"], vk)
        )
        if not applied:
            return JSONResponse(status_code=409, content={"ok": False, "detail": "Operazione annullata: vault bloccato o cartella modificata durante il collegamento."})
        dpapi_saved, warning = link_res
    except (sqlite3.Error, OSError, ValueError) as exc:
        return JSONResponse(
            status_code=500,
            content={"ok": False, "detail": f"Collegamento annullato: impossibile salvare lo stato locale ({exc})."},
        )
    except (VaultValidationError, WrongKeyError, SyncCryptoError, TransportError) as exc:
        return JSONResponse(status_code=400, content={"ok": False, "detail": str(exc)})
    finally:
        _UNLOCK_LOCK.release()

    db.add_log("INFO", "SYNC_ENC", f"PC collegato al vault cifrato ({vault['kdf_mode']}, env={active_env}).")
    return {
        "ok": True, "vault_id": vault["vault_id"], "dpapi_saved": dpapi_saved, "warning": warning,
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
    epoch = _sess.get_cache_epoch()
    try:
        raw_vault = transport.read_vault()
        if raw_vault is None:
            return JSONResponse(status_code=404, content={"ok": False, "detail": "Nessun vault cifrato trovato."})
        vault = validate_vault_dict(raw_vault, expected_app_id=APP_ID, expected_env=active_env)
        secret_val = _normalize_secret_for_mode(vault["kdf_mode"], payload.secret_value)
        vk = unlock_vault(vault, secret_val, expected_app_id=APP_ID, expected_env=active_env)

        def _persist_unlock() -> tuple[bool, str]:
            if not payload.remember_local:
                return True, ""
            try:
                set_sync_vault_secret(secret_val)
                return True, ""
            except Exception as exc:
                return False, f"Vault sbloccato in RAM, ma il salvataggio locale Windows DPAPI è fallito ({exc}). Dovrai reinserire la chiave al prossimo riavvio."

        applied, unlock_res = _sess.run_if_cache_unchanged(
            folder, epoch, _persist_unlock, cache_entry=(vault["vault_id"], vk)
        )
        if not applied:
            return JSONResponse(status_code=409, content={"ok": False, "detail": "Operazione annullata: vault bloccato o cartella modificata durante lo sblocco."})
        dpapi_saved, warning = unlock_res
    except (VaultValidationError, WrongKeyError, SyncCryptoError, TransportError) as exc:
        return JSONResponse(status_code=400, content={"ok": False, "detail": str(exc)})
    finally:
        _UNLOCK_LOCK.release()

    return {"ok": True, "dpapi_saved": dpapi_saved, "warning": warning, "status": get_sync_enc_summary(deep=False, use_cache=False)}


@router.post("/lock", dependencies=[Depends(verify_local_mutation)])
def api_sync_enc_lock(payload: EncLockPayload) -> Dict[str, Any]:
    folder, transport, _err = _resolve_folder_and_transport()
    with _CACHE_LOCK:
        target_vault_id = str(_VAULT_CACHE["vault_id"] or "") if _VAULT_CACHE["folder"] == folder else ""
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
        transport, vk, device_id=get_device_id(), app_id=APP_ID, env=active_env,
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
        transport, vk, device_id=get_device_id(), app_id=APP_ID, env=active_env,
        force_on_conflict=payload.force_on_conflict, allow_rollback=payload.allow_rollback,
    )
    _invalidate_status_cache()
    return res


@router.post("/rotate", dependencies=[Depends(verify_local_mutation)])
def api_sync_enc_rotate(payload: EncRotatePayload) -> Any:
    if not payload.acknowledge_loss:
        return JSONResponse(status_code=400, content={"ok": False, "detail": "Conferma la spunta di consapevolezza sulla perdita della nuova chiave."})
    folder, transport, err = _resolve_folder_and_transport()
    if not transport:
        return JSONResponse(status_code=400, content={"ok": False, "detail": err})
    active_env = get_env(ensure_data_dirs())
    _epoch_before_resolve = _sess.get_cache_epoch()
    vk, vault_obj, unlock_err = _resolve_unlocked_key(folder, transport, active_env)
    if vk is None:
        return JSONResponse(status_code=400, content={"ok": False, "detail": unlock_err})
    vault_id = str(vault_obj.get("vault_id") or "") if isinstance(vault_obj, dict) else ""
    epoch = _sess.get_cached_vault_epoch(folder, vault_id) if vault_id else _epoch_before_resolve
    if epoch is None:
        return JSONResponse(status_code=409, content={"ok": False, "detail": "Operazione annullata: vault bloccato o cartella modificata durante la rotazione."})

    new_mode = str(payload.new_kdf_mode or KDF_MODE_ARGON2ID).strip().upper()
    new_secret = _normalize_secret_for_mode(new_mode, payload.new_secret_value)
    confirm_val = _normalize_secret_for_mode(new_mode, payload.confirm_secret)
    if new_mode == KDF_MODE_ARGON2ID:
        if not new_secret or new_secret != confirm_val:
            return JSONResponse(status_code=400, content={"ok": False, "detail": "Le due nuove passphrase non coincidono."})
    elif (new_secret or confirm_val) and new_secret != confirm_val:
        return JSONResponse(status_code=400, content={"ok": False, "detail": "Conferma la nuova Recovery Key manuale (i due campi non coincidono)."})

    if not _UNLOCK_LOCK.acquire(blocking=False):
        return JSONResponse(status_code=409, content={"ok": False, "detail": "Verifica o rotazione chiave già in corso. Attendi qualche secondo."})
    if not SYNC_OP_LOCK.acquire(blocking=False):
        _UNLOCK_LOCK.release()
        return JSONResponse(status_code=409, content={"ok": False, "detail": "Un'altra operazione Sync è già in corso."})
    try:
        if get_sync_enc_folder() != folder or _sess.get_cache_epoch() != epoch:
            return JSONResponse(status_code=409, content={"ok": False, "detail": "Cartella o stato vault modificato durante la rotazione. Riprova."})
        updated, new_rk = rotate_vault_secret(
            transport, vk, new_kdf_mode=new_mode, new_secret_value=new_secret or None,
            app_id=APP_ID, env=active_env, lock_already_held=True,
        )
        final_secret = new_rk if new_mode == KDF_MODE_RECOVERY else new_secret
        applied, rot_res = _sess.run_if_cache_unchanged(
            folder,
            epoch,
            lambda: _save_secret_with_warning(
                payload.remember_local,
                final_secret or "",
                "La nuova chiave è già attiva sul cloud, ma il salvataggio locale Windows DPAPI è fallito ({exc}). Salva subito la nuova chiave in un luogo sicuro.",
            ),
        )
    except (VaultValidationError, WrongKeyError, SyncCryptoError, TransportError) as exc:
        return JSONResponse(status_code=400, content={"ok": False, "detail": str(exc)})
    finally:
        SYNC_OP_LOCK.release()
        _UNLOCK_LOCK.release()

    if not applied:
        dpapi_saved = False
        warning = "La nuova chiave è già attiva sul cloud, ma lo stato locale è cambiato durante la rotazione: salvala subito e reinseriscila allo sblocco."
    else:
        dpapi_saved, warning = rot_res
        _clear_auto_unlock_failed()
    _invalidate_status_cache()
    return {
        "ok": True, "kdf_mode": updated["kdf_mode"],
        "recovery_key": new_rk if new_mode == KDF_MODE_RECOVERY else None,
        "dpapi_saved": dpapi_saved, "warning": warning,
        "status": get_sync_enc_summary(deep=False, use_cache=False),
    }


@router.post("/gc", dependencies=[Depends(verify_local_mutation)])
def api_sync_enc_gc(payload: EncGcPayload) -> Any:
    if not payload.dry_run:
        if not payload.confirm_delete:
            return JSONResponse(
                status_code=400,
                content={"ok": False, "detail": "Per eliminare definitivamente i blob orfani devi confermare esplicitamente (confirm_delete)."},
            )
        if int(payload.min_age_seconds) < 3600:
            return JSONResponse(
                status_code=400,
                content={"ok": False, "detail": "Età minima di sicurezza non rispettata: per la rimozione definitiva servono almeno 3600 secondi (1 ora)."},
            )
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
                transport, vk, app_id=APP_ID, env=active_env,
                dry_run=payload.dry_run, min_age_seconds=max(0, int(payload.min_age_seconds)),
                lock_already_held=True,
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
        return JSONResponse(status_code=400, content={"ok": False, "detail": "Conferma esplicitamente il rollback allo snapshot storico selezionato."})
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
        transport, vk, payload.history_id.strip(), device_id=get_device_id(), app_id=APP_ID, env=active_env
    )
    _invalidate_status_cache()
    return res
