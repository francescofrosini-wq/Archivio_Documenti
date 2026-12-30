"""Gestione vault Zero-Knowledge: creazione, validazione anti-DoS, sblocco e rotazione chiave (KEK -> DEK)."""

from __future__ import annotations

import hmac
import os
import uuid
from typing import Any, Dict, Optional, Tuple

from backend.storage.sync import crypto as _c


def _wrap_and_check(
    vault_key: bytes,
    kek: bytes,
    *,
    app_id: str,
    env: str,
    vault_id: str,
    kdf_mode: str,
    kdf_params: Dict[str, int],
) -> Tuple[str, str]:
    kdf_ctx = _c._kdf_context_str(kdf_mode, kdf_params)
    wrap_salt = os.urandom(_c.FILE_SALT_LEN)
    wrap_key = _c._hkdf_sha256(kek, salt=wrap_salt, info=b"ADPS1|wrap")
    wrap_aad = _c.build_aad(app_id, env, vault_id, "vault_wrap", vault_id, kdf_context=kdf_ctx)
    wrapped = _c._encrypt_with_key(vault_key, wrap_key, wrap_aad, wrap_salt)

    chk_salt = os.urandom(_c.FILE_SALT_LEN)
    chk_key = _c.derive_file_key(vault_key, chk_salt, "key_check")
    chk_aad = _c.build_aad(app_id, env, vault_id, "key_check", vault_id, kdf_context=kdf_ctx)
    key_check = _c._encrypt_with_key(_c._KEY_CHECK_TOKEN, chk_key, chk_aad, chk_salt)
    return _c._b64e(wrapped), _c._b64e(key_check)


def create_vault(
    *,
    app_id: str,
    env: str,
    kdf_mode: str,
    secret_value: Optional[str] = None,
    kdf_params: Optional[Dict[str, Any]] = None,
) -> Tuple[Dict[str, Any], bytes, Optional[str]]:
    """Crea un nuovo vault Zero-Knowledge a 2 livelli (KEK -> DEK) e restituisce (vault, vault_key, recovery_key)."""
    if env not in _c.ALLOWED_ENVS:
        raise _c.VaultValidationError(f"Ambiente non valido: {env!r}.")
    norm_params = _c.validate_kdf_params(kdf_mode, kdf_params)
    recovery_key: Optional[str] = None
    if kdf_mode == _c.KDF_MODE_RECOVERY:
        recovery_key = _c.generate_recovery_key() if not secret_value else secret_value
        effective_secret = recovery_key
        _c.parse_recovery_key(effective_secret)
    else:
        _c.validate_passphrase_strength(secret_value or "")
        effective_secret = str(secret_value)

    vault_id = str(uuid.uuid4())
    kdf_salt = os.urandom(_c.KDF_SALT_LEN)
    vault_key = os.urandom(_c.KEY_LEN)
    kek = _c.derive_kek(effective_secret, kdf_mode, kdf_salt, norm_params)
    wrapped_b64, key_check_b64 = _wrap_and_check(
        vault_key,
        kek,
        app_id=app_id,
        env=env,
        vault_id=vault_id,
        kdf_mode=kdf_mode,
        kdf_params=norm_params,
    )
    vault: Dict[str, Any] = {
        "vault_format_version": _c.VAULT_FORMAT_VERSION,
        "app_id": app_id,
        "env": env,
        "vault_id": vault_id,
        "kdf_mode": kdf_mode,
        "kdf_salt_b64": _c._b64e(kdf_salt),
        "kdf_params": norm_params,
        "wrapped_vault_key": wrapped_b64,
        "key_check": key_check_b64,
        "created_at_utc": _c._utc_now_iso(),
    }
    return vault, vault_key, recovery_key


def validate_vault_dict(
    vault: Any,
    *,
    expected_app_id: Optional[str] = None,
    expected_env: Optional[str] = None,
) -> Dict[str, Any]:
    """Valida struttura, campi, ambiente e limiti anti-DoS KDF di sync_vault.json."""
    if not isinstance(vault, dict):
        raise _c.VaultValidationError("sync_vault.json non è un oggetto JSON valido.")
    raw_ver = vault.get("vault_format_version")
    if isinstance(raw_ver, bool) or raw_ver != _c.VAULT_FORMAT_VERSION:
        raise _c.VaultValidationError("Versione sync_vault.json non supportata.")
    app_id = vault.get("app_id")
    env = vault.get("env")
    vault_id = vault.get("vault_id")
    kdf_mode = vault.get("kdf_mode")
    if not isinstance(app_id, str) or not app_id or "|" in app_id or len(app_id) > _c.MAX_APP_ID_LEN:
        raise _c.VaultValidationError("app_id mancante o non valido in sync_vault.json.")
    if env not in _c.ALLOWED_ENVS:
        raise _c.VaultValidationError("Ambiente non valido in sync_vault.json.")
    if expected_app_id is not None and app_id != expected_app_id:
        raise _c.VaultValidationError(f"Vault appartenente a un'altra app ({app_id} != {expected_app_id}).")
    if expected_env is not None and env != expected_env:
        raise _c.VaultValidationError(f"Incrocio ambiente bloccato: vault {env} aperto da istanza {expected_env}.")
    if not isinstance(vault_id, str) or not _c._UUID_RE.fullmatch(vault_id):
        raise _c.VaultValidationError("vault_id mancante o non valido in sync_vault.json.")
    if kdf_mode not in _c.ALLOWED_KDF_MODES:
        raise _c.VaultValidationError(f"kdf_mode non supportato: {kdf_mode!r}.")
    norm_params = _c.validate_kdf_params(kdf_mode, vault.get("kdf_params"))
    wrapped_raw = vault.get("wrapped_vault_key")
    key_check_raw = vault.get("key_check")
    salt_raw = vault.get("kdf_salt_b64")
    if not isinstance(salt_raw, str) or len(salt_raw) > _c.MAX_VAULT_FIELD_B64_LEN:
        raise _c.VaultValidationError("Campo kdf_salt_b64 non valido o troppo grande.")
    if not isinstance(wrapped_raw, str) or len(wrapped_raw) > _c.MAX_VAULT_FIELD_B64_LEN:
        raise _c.VaultValidationError("Campo wrapped_vault_key non valido o troppo grande.")
    if not isinstance(key_check_raw, str) or len(key_check_raw) > _c.MAX_VAULT_FIELD_B64_LEN:
        raise _c.VaultValidationError("Campo key_check non valido o troppo grande.")
    _c._b64d(salt_raw, field_name="kdf_salt_b64", expected_len=_c.KDF_SALT_LEN)
    _c._b64d(wrapped_raw, field_name="wrapped_vault_key")
    _c._b64d(key_check_raw, field_name="key_check")
    cleaned = dict(vault)
    cleaned["kdf_params"] = norm_params
    return cleaned


def unlock_vault(
    vault: Dict[str, Any],
    secret_value: str,
    *,
    expected_app_id: str,
    expected_env: str,
) -> bytes:
    """Sblocca un vault verificando KDF, wrapped_vault_key e key_check (<0.1s per Recovery Key)."""
    v = validate_vault_dict(vault, expected_app_id=expected_app_id, expected_env=expected_env)
    kdf_mode = v["kdf_mode"]
    kdf_params = v["kdf_params"]
    kdf_salt = _c._b64d(v["kdf_salt_b64"], field_name="kdf_salt_b64", expected_len=_c.KDF_SALT_LEN)
    wrapped = _c._b64d(v["wrapped_vault_key"], field_name="wrapped_vault_key")
    key_check = _c._b64d(v["key_check"], field_name="key_check")
    kdf_ctx = _c._kdf_context_str(kdf_mode, kdf_params)

    kek = _c.derive_kek(secret_value, kdf_mode, kdf_salt, kdf_params)
    wrap_aad = _c.build_aad(v["app_id"], v["env"], v["vault_id"], "vault_wrap", v["vault_id"], kdf_context=kdf_ctx)
    try:
        vault_key = _c._decrypt_with_header(
            wrapped,
            lambda fs: _c._hkdf_sha256(kek, salt=fs, info=b"ADPS1|wrap"),
            wrap_aad,
        )
    except _c.IntegrityError as exc:
        raise _c.WrongKeyError("Chiave errata oppure sync_vault.json manomesso.") from exc
    if len(vault_key) != _c.KEY_LEN:
        raise _c.WrongKeyError("Chiave vault estratta di lunghezza non valida.")

    chk_aad = _c.build_aad(v["app_id"], v["env"], v["vault_id"], "key_check", v["vault_id"], kdf_context=kdf_ctx)
    try:
        token = _c._decrypt_with_header(
            key_check,
            lambda fs: _c.derive_file_key(vault_key, fs, "key_check"),
            chk_aad,
        )
    except _c.IntegrityError as exc:
        raise _c.WrongKeyError("Controllo key_check fallito: chiave o metadati vault non validi.") from exc
    if not hmac.compare_digest(token, _c._KEY_CHECK_TOKEN):
        raise _c.WrongKeyError("Token key_check non valido.")
    return vault_key


def rewrap_vault_key(
    vault: Dict[str, Any],
    current_vault_key: bytes,
    *,
    new_kdf_mode: str,
    new_secret_value: Optional[str] = None,
    new_kdf_params: Optional[Dict[str, Any]] = None,
) -> Tuple[Dict[str, Any], Optional[str]]:
    """Cambia metodo o passphrase ricifrando solo wrapped_vault_key/key_check (zero ricifratura blob)."""
    v = validate_vault_dict(vault)
    if len(current_vault_key) != _c.KEY_LEN:
        raise _c.SyncCryptoError("Chiave vault corrente non valida.")
    # Verifica obbligatoria contro key_check esistente: impedisce corruzione permanente con chiave errata da 32B
    cur_kdf_ctx = _c._kdf_context_str(v["kdf_mode"], v["kdf_params"])
    cur_key_check = _c._b64d(v["key_check"], field_name="key_check")
    cur_chk_aad = _c.build_aad(
        v["app_id"], v["env"], v["vault_id"], "key_check", v["vault_id"], kdf_context=cur_kdf_ctx
    )
    try:
        token = _c._decrypt_with_header(
            cur_key_check,
            lambda fs: _c.derive_file_key(current_vault_key, fs, "key_check"),
            cur_chk_aad,
        )
    except _c.IntegrityError as exc:
        raise _c.WrongKeyError("Chiave vault corrente non valida: verifica key_check fallita.") from exc
    if not hmac.compare_digest(token, _c._KEY_CHECK_TOKEN):
        raise _c.WrongKeyError("Chiave vault corrente non valida: token key_check non corrispondente.")
    norm_params = _c.validate_kdf_params(new_kdf_mode, new_kdf_params)
    recovery_key: Optional[str] = None
    if new_kdf_mode == _c.KDF_MODE_RECOVERY:
        recovery_key = _c.generate_recovery_key() if not new_secret_value else new_secret_value
        effective_secret = recovery_key
        _c.parse_recovery_key(effective_secret)
    else:
        _c.validate_passphrase_strength(new_secret_value or "")
        effective_secret = str(new_secret_value)

    new_salt = os.urandom(_c.KDF_SALT_LEN)
    new_kek = _c.derive_kek(effective_secret, new_kdf_mode, new_salt, norm_params)
    wrapped_b64, key_check_b64 = _wrap_and_check(
        current_vault_key,
        new_kek,
        app_id=v["app_id"],
        env=v["env"],
        vault_id=v["vault_id"],
        kdf_mode=new_kdf_mode,
        kdf_params=norm_params,
    )
    updated = dict(v)
    updated.update(
        {
            "kdf_mode": new_kdf_mode,
            "kdf_salt_b64": _c._b64e(new_salt),
            "kdf_params": norm_params,
            "wrapped_vault_key": wrapped_b64,
            "key_check": key_check_b64,
            "rotated_at_utc": _c._utc_now_iso(),
        }
    )
    return updated, recovery_key
