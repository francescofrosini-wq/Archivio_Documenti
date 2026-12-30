"""Protezione locale dei segreti (API Key Gemini, credenziali Email/PEC) con Windows DPAPI."""

import base64
import ctypes
import os
from typing import Tuple

from backend.storage.database import add_log, get_setting, set_setting

SECRET_SETTING_KEYS = (
    "gemini_api_key_enc",
    "email_pec_password_enc",
    "imap_password_enc",
    "sync_vault_secret_enc",
)

LOCAL_ONLY_SETTING_KEYS = SECRET_SETTING_KEYS + (
    "sync_folder",
    "sync_enc_folder",
    "device_id",
    "last_sync_epoch",
    "sync_vault_id",
    "sync_env",
    "sync_last_snapshot_id",
    "sync_last_parent_snapshot_id",
    "sync_last_revision",
    "sync_last_db_content_hash",
    "sync_last_utc",
)


class _DATA_BLOB(ctypes.Structure):
    _fields_ = [("cbData", ctypes.c_uint32), ("pbData", ctypes.POINTER(ctypes.c_ubyte))]


def _get_win_dpapi_funcs():
    crypt32 = ctypes.windll.crypt32
    kernel32 = ctypes.windll.kernel32
    crypt32.CryptProtectData.argtypes = [
        ctypes.POINTER(_DATA_BLOB),
        ctypes.c_wchar_p,
        ctypes.POINTER(_DATA_BLOB),
        ctypes.c_void_p,
        ctypes.c_void_p,
        ctypes.c_uint32,
        ctypes.POINTER(_DATA_BLOB),
    ]
    crypt32.CryptProtectData.restype = ctypes.c_int
    crypt32.CryptUnprotectData.argtypes = [
        ctypes.POINTER(_DATA_BLOB),
        ctypes.POINTER(ctypes.c_wchar_p),
        ctypes.POINTER(_DATA_BLOB),
        ctypes.c_void_p,
        ctypes.c_void_p,
        ctypes.c_uint32,
        ctypes.POINTER(_DATA_BLOB),
    ]
    crypt32.CryptUnprotectData.restype = ctypes.c_int
    kernel32.LocalFree.argtypes = [ctypes.c_void_p]
    kernel32.LocalFree.restype = ctypes.c_void_p
    return crypt32, kernel32


def protect_secret(plain: str) -> str:
    """Cifra una stringa sensibile usando Windows DPAPI (su Windows rifiuta downgrade silenzioso a b64)."""
    data = (plain or "").encode("utf-8")
    if not data:
        return ""
    if os.name == "nt":
        try:
            crypt32, kernel32 = _get_win_dpapi_funcs()
            in_buf = (ctypes.c_ubyte * len(data)).from_buffer_copy(data)
            blob_in = _DATA_BLOB(len(data), in_buf)
            blob_out = _DATA_BLOB()
            ok = crypt32.CryptProtectData(
                ctypes.byref(blob_in),
                "ArchivioDocumentiPro",
                None,
                None,
                None,
                0,
                ctypes.byref(blob_out),
            )
            if ok:
                try:
                    raw_out = ctypes.string_at(blob_out.pbData, blob_out.cbData)
                    return "dpapi:" + base64.b64encode(raw_out).decode("ascii")
                finally:
                    kernel32.LocalFree(blob_out.pbData)
            raise RuntimeError("Windows DPAPI ha restituito esito negativo durante la cifratura.")
        except Exception as exc:
            add_log("ERROR", "DPAPI", f"Cifratura DPAPI fallita: {exc}")
            raise RuntimeError("Impossibile proteggere il segreto con la protezione locale di Windows.") from exc
    add_log("WARN", "DPAPI", "Segreto salvato in fallback b64 (ambiente non Windows).")
    return "b64:" + base64.b64encode(data).decode("ascii")


def unprotect_secret(enc: str) -> str:
    """Decifra un segreto protetto con DPAPI (o fallback b64) sul PC locale."""
    if not enc:
        return ""
    if enc.startswith("dpapi:") and os.name == "nt":
        try:
            crypt32, kernel32 = _get_win_dpapi_funcs()
            raw = base64.b64decode(enc[6:].encode("ascii"))
            in_buf = (ctypes.c_ubyte * len(raw)).from_buffer_copy(raw)
            blob_in = _DATA_BLOB(len(raw), in_buf)
            blob_out = _DATA_BLOB()
            ok = crypt32.CryptUnprotectData(
                ctypes.byref(blob_in),
                None,
                None,
                None,
                None,
                0,
                ctypes.byref(blob_out),
            )
            if ok:
                try:
                    return ctypes.string_at(blob_out.pbData, blob_out.cbData).decode("utf-8")
                finally:
                    kernel32.LocalFree(blob_out.pbData)
        except Exception:
            return ""
    if enc.startswith("b64:"):
        try:
            return base64.b64decode(enc[4:].encode("utf-8")).decode("utf-8")
        except Exception:
            return ""
    return enc


def set_api_key_in_db(api_key: str) -> None:
    """Salva la chiave API Gemini cifrata localmente nel database del singolo PC."""
    clean = (api_key or "").strip()
    set_setting("gemini_api_key_enc", protect_secret(clean) if clean else "")


def _expected_protection_prefix() -> str:
    return "dpapi:" if os.name == "nt" else "b64:"


def get_effective_api_key() -> Tuple[str, str]:
    """Recupera la chiave API attiva (DB cifrato locale con verifica prefisso DPAPI, poi variabili d'ambiente)."""
    enc = get_setting("gemini_api_key_enc")
    if enc:
        if not enc.startswith(_expected_protection_prefix()):
            add_log(
                "WARN",
                "DPAPI",
                "gemini_api_key_enc ignorato: formato di protezione locale non valido o non cifrato.",
            )
        else:
            dec = unprotect_secret(enc).strip()
            if dec:
                return dec, "DB"
    for env_name in ("GEMINI_API_KEY", "GOOGLE_API_KEY"):
        val = (os.environ.get(env_name) or "").strip()
        if val:
            return val, f"ENV:{env_name}"
    return "", "NONE"


def set_sync_vault_secret(secret: str) -> None:
    """Salva Recovery Key o Passphrase del vault cifrato protetta localmente (DPAPI su Windows)."""
    if not secret:
        set_setting("sync_vault_secret_enc", "")
        return
    set_setting("sync_vault_secret_enc", protect_secret(secret))


def get_sync_vault_secret() -> str:
    """Legge il segreto Sync cifrato rifiutando rigorosamente qualsiasi valore non cifrato/downgradato."""
    enc = get_setting("sync_vault_secret_enc")
    if not enc:
        return ""
    if not enc.startswith(_expected_protection_prefix()):
        add_log(
            "WARN",
            "DPAPI",
            "sync_vault_secret_enc ignorato: formato di protezione locale non valido o non cifrato.",
        )
        return ""
    return unprotect_secret(enc)
