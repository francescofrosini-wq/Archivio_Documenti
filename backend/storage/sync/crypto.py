"""Nucleo crittografico Zero-Knowledge (KEK -> DEK, Argon2id, HKDF, AES-256-GCM + AAD, HMAC).

Modulo agnostico: zero import di logica di dominio, riutilizzabile multi-progetto.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import re
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Optional, Tuple

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.argon2 import Argon2id
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

from backend.storage.sync.transport import write_bytes_atomic

MAGIC = b"ADPS"
FORMAT_VERSION = 1
VAULT_FORMAT_VERSION = 1
AAD_PREFIX = "ADPS1"

FILE_SALT_LEN = 16
NONCE_LEN = 12
KEY_LEN = 32
KDF_SALT_LEN = 16
RECOVERY_RAW_LEN = 32
RECOVERY_CHECKSUM_LEN = 3  # 35 byte = 280 bit = esattamente 56 char Base32 (zero bit di padding)

KDF_MODE_RECOVERY = "RECOVERY_KEY_256"
KDF_MODE_ARGON2ID = "ARGON2ID_V1"
ALLOWED_KDF_MODES = (KDF_MODE_RECOVERY, KDF_MODE_ARGON2ID)
ALLOWED_ENVS = ("PROD", "DEV")
ALLOWED_KINDS = ("vault_wrap", "key_check", "snapshot", "blob", "history")

ARGON2_MIN_MEMORY_KIB = 65536
ARGON2_MAX_MEMORY_KIB = 262144
ARGON2_MIN_ITERATIONS = 3
ARGON2_MAX_ITERATIONS = 10
ARGON2_MIN_LANES = 1
ARGON2_MAX_LANES = 4
DEFAULT_ARGON2_PARAMS: Dict[str, int] = {
    "memory_kib": 65536,
    "iterations": 3,
    "lanes": 1,
}
MIN_PASSPHRASE_LEN = 20
MIN_PASSPHRASE_UNIQUE_CHARS = 6
MAX_APP_ID_LEN = 128
MAX_VAULT_FIELD_B64_LEN = 4096
_KEY_CHECK_TOKEN = b"ADPS1-KEY-CHECK-VALID"
_HEADER_LEN = len(MAGIC) + 1 + FILE_SALT_LEN + NONCE_LEN
_UUID_RE = re.compile(r"^[a-f0-9\-]{8,64}$", re.IGNORECASE)


class SyncCryptoError(Exception):
    """Errore generico del livello crittografico Sync."""


class VaultValidationError(SyncCryptoError):
    """Struttura o metadati di sync_vault.json non validi o incoerenti."""


class WrongKeyError(SyncCryptoError):
    """Chiave di recupero o passphrase errata oppure vault/ambiente non corrispondente."""


class IntegrityError(SyncCryptoError):
    """Errore di autenticazione GCM/HMAC o formato binario corrotto."""


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _b64e(data: bytes) -> str:
    return base64.b64encode(data).decode("ascii")


def _b64d(text: str, *, field_name: str, expected_len: Optional[int] = None) -> bytes:
    if not isinstance(text, str) or not text.strip():
        raise VaultValidationError(f"Campo base64 mancante o non valido: {field_name}.")
    try:
        raw = base64.b64decode(text.encode("ascii"), validate=True)
    except Exception as exc:
        raise VaultValidationError(f"Campo base64 corrotto: {field_name}.") from exc
    if expected_len is not None and len(raw) != expected_len:
        raise VaultValidationError(
            f"Lunghezza non valida per {field_name}: attesa {expected_len} B, trovata {len(raw)} B."
        )
    return raw


def _hkdf_sha256(ikm: bytes, *, salt: bytes, info: bytes, length: int = KEY_LEN) -> bytes:
    return HKDF(algorithm=hashes.SHA256(), length=length, salt=salt or None, info=info).derive(ikm)


def _canonical_json_bytes(payload: Dict[str, Any]) -> bytes:
    return json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def validate_kdf_params(kdf_mode: str, kdf_params: Optional[Dict[str, Any]]) -> Dict[str, int]:
    """Valida e normalizza i parametri KDF applicando limiti min/max anti-DoS."""
    if kdf_mode == KDF_MODE_RECOVERY:
        if kdf_params is not None and kdf_params != {}:
            raise VaultValidationError("kdf_params deve essere vuoto per la modalità RECOVERY_KEY_256.")
        return {}
    if kdf_mode != KDF_MODE_ARGON2ID:
        raise VaultValidationError(f"Modalità KDF non supportata: {kdf_mode!r}.")
    params = dict(DEFAULT_ARGON2_PARAMS) if kdf_params is None else dict(kdf_params)
    expected_keys = {"memory_kib", "iterations", "lanes"}
    if set(params.keys()) != expected_keys:
        raise VaultValidationError("Parametri Argon2id incompleti o contenenti campi non ammessi.")
    normalized: Dict[str, int] = {}
    for k in expected_keys:
        val = params[k]
        if isinstance(val, bool) or not isinstance(val, int):
            raise VaultValidationError(f"Parametro Argon2id {k} non è un intero valido.")
        normalized[k] = val
    if not (ARGON2_MIN_MEMORY_KIB <= normalized["memory_kib"] <= ARGON2_MAX_MEMORY_KIB):
        raise VaultValidationError(
            f"Argon2id memory_kib fuori dai limiti di sicurezza ({ARGON2_MIN_MEMORY_KIB}-{ARGON2_MAX_MEMORY_KIB})."
        )
    if not (ARGON2_MIN_ITERATIONS <= normalized["iterations"] <= ARGON2_MAX_ITERATIONS):
        raise VaultValidationError(
            f"Argon2id iterations fuori dai limiti di sicurezza ({ARGON2_MIN_ITERATIONS}-{ARGON2_MAX_ITERATIONS})."
        )
    if not (ARGON2_MIN_LANES <= normalized["lanes"] <= ARGON2_MAX_LANES):
        raise VaultValidationError(
            f"Argon2id lanes fuori dai limiti di sicurezza ({ARGON2_MIN_LANES}-{ARGON2_MAX_LANES})."
        )
    return normalized


def _kdf_context_str(kdf_mode: str, kdf_params: Dict[str, int]) -> str:
    if kdf_mode == KDF_MODE_RECOVERY:
        return kdf_mode
    return f"{kdf_mode}:{kdf_params['memory_kib']}:{kdf_params['iterations']}:{kdf_params['lanes']}"


def generate_recovery_key() -> str:
    """Genera una Recovery Key a 256-bit codificata in 56 char Base32 (14 gruppi da 4) con checksum 24-bit."""
    raw = os.urandom(RECOVERY_RAW_LEN)
    chk = hashlib.sha256(b"ADPS1|rk|" + raw).digest()[:RECOVERY_CHECKSUM_LEN]
    encoded = base64.b32encode(raw + chk).decode("ascii")
    return "-".join(encoded[i : i + 4] for i in range(0, len(encoded), 4))


def parse_recovery_key(encoded: str) -> bytes:
    """Valida e decodifica una Recovery Key Base32 controllando lunghezza esatta e checksum integrato."""
    if not isinstance(encoded, str):
        raise WrongKeyError("Recovery Key non valida.")
    compact = re.sub(r"[\s\-]+", "", encoded.strip().upper())
    if len(compact) != 56:
        raise WrongKeyError("Lunghezza Recovery Key non valida (attesi 56 caratteri Base32).")
    try:
        full = base64.b32decode(compact, casefold=False)
    except Exception as exc:
        raise WrongKeyError("Formato Recovery Key non valido (caratteri Base32 errati).") from exc
    if len(full) != RECOVERY_RAW_LEN + RECOVERY_CHECKSUM_LEN:
        raise WrongKeyError("Lunghezza Recovery Key non valida.")
    raw, got_chk = full[:RECOVERY_RAW_LEN], full[RECOVERY_RAW_LEN:]
    exp_chk = hashlib.sha256(b"ADPS1|rk|" + raw).digest()[:RECOVERY_CHECKSUM_LEN]
    if not hmac.compare_digest(got_chk, exp_chk):
        raise WrongKeyError("Checksum Recovery Key errato: verifica di averla trascritta correttamente.")
    return raw


def validate_passphrase_strength(passphrase: str) -> None:
    """Verifica i requisiti minimi della passphrase cliente (almeno 20 caratteri, senza spazi esterni, entropia minima)."""
    if not isinstance(passphrase, str):
        raise VaultValidationError("Passphrase non valida.")
    if passphrase != passphrase.strip():
        raise VaultValidationError(
            "La passphrase non può iniziare o terminare con spazi (evita errori di trascrizione o copia-incolla)."
        )
    if len(passphrase) < MIN_PASSPHRASE_LEN:
        raise VaultValidationError(
            f"Passphrase troppo corta: servono almeno {MIN_PASSPHRASE_LEN} caratteri (es. 5 parole casuali)."
        )
    if len(set(passphrase)) < MIN_PASSPHRASE_UNIQUE_CHARS:
        raise VaultValidationError(
            f"Passphrase troppo ripetitiva: usa almeno {MIN_PASSPHRASE_UNIQUE_CHARS} caratteri distinti."
        )


def derive_kek(
    secret_value: str,
    kdf_mode: str,
    kdf_salt: bytes,
    kdf_params: Optional[Dict[str, int]] = None,
) -> bytes:
    """Deriva la KEK (32 byte) dalla Recovery Key o dalla passphrase con Argon2id (una sola volta)."""
    if len(kdf_salt) != KDF_SALT_LEN:
        raise VaultValidationError("Salt KDF di lunghezza non valida.")
    norm_params = validate_kdf_params(kdf_mode, kdf_params)
    if kdf_mode == KDF_MODE_RECOVERY:
        raw_key = parse_recovery_key(secret_value)
        return _hkdf_sha256(raw_key, salt=kdf_salt, info=b"ADPS1|kek|recovery")
    if not isinstance(secret_value, str) or not secret_value:
        raise WrongKeyError("Passphrase vuota.")
    kdf = Argon2id(
        salt=kdf_salt,
        length=KEY_LEN,
        iterations=norm_params["iterations"],
        lanes=norm_params["lanes"],
        memory_cost=norm_params["memory_kib"],
    )
    return kdf.derive(secret_value.encode("utf-8"))


def derive_file_key(vault_key: bytes, file_salt: bytes, kind: str) -> bytes:
    """Deriva in microsecondi una chiave univoca per singolo file cifrato."""
    if len(vault_key) != KEY_LEN or len(file_salt) != FILE_SALT_LEN:
        raise SyncCryptoError("Chiave vault o file salt non validi.")
    return _hkdf_sha256(vault_key, salt=file_salt, info=f"ADPS1|file|{kind}".encode("utf-8"))


def derive_blob_id_key(vault_key: bytes) -> bytes:
    """Deriva la chiave HMAC per nominare i blob in modo opaco."""
    if len(vault_key) != KEY_LEN:
        raise SyncCryptoError("Chiave vault non valida.")
    return _hkdf_sha256(vault_key, salt=b"", info=b"ADPS1|blob_id")


def derive_manifest_mac_key(vault_key: bytes) -> bytes:
    """Deriva la chiave HMAC per autenticare sync_manifest.json."""
    if len(vault_key) != KEY_LEN:
        raise SyncCryptoError("Chiave vault non valida.")
    return _hkdf_sha256(vault_key, salt=b"", info=b"ADPS1|manifest_mac")


def build_aad(
    app_id: str,
    env: str,
    vault_id: str,
    kind: str,
    object_id: str,
    kdf_context: str = "",
) -> bytes:
    """Costruisce l'AAD obbligatorio per autenticare contesto, ambiente, tipo e identità oggetto."""
    if env not in ALLOWED_ENVS:
        raise VaultValidationError(f"Ambiente non valido per AAD: {env!r}.")
    if kind not in ALLOWED_KINDS:
        raise SyncCryptoError(f"Tipo oggetto non valido per AAD: {kind!r}.")
    parts = [AAD_PREFIX, app_id, env, vault_id, kind, object_id]
    if kdf_context:
        parts.append(kdf_context)
    for part in parts:
        if not part or "|" in part:
            raise SyncCryptoError(f"Componente AAD non valido: {part!r}.")
    return "|".join(parts).encode("utf-8")


def _encrypt_with_key(plaintext: bytes, key: bytes, aad: bytes, file_salt: bytes) -> bytes:
    nonce = os.urandom(NONCE_LEN)
    ct = AESGCM(key).encrypt(nonce, plaintext, aad)
    return MAGIC + bytes([FORMAT_VERSION]) + file_salt + nonce + ct


def _decrypt_with_header(blob: bytes, derive_key_fn, aad: bytes) -> bytes:
    if len(blob) < _HEADER_LEN + 16:
        raise IntegrityError("File cifrato troncato o troppo corto.")
    if blob[: len(MAGIC)] != MAGIC:
        raise IntegrityError("Intestazione magic ADPS mancante o non valida.")
    ver = blob[len(MAGIC)]
    if ver != FORMAT_VERSION:
        raise IntegrityError(f"Versione formato cifrato non supportata: {ver}.")
    off = len(MAGIC) + 1
    file_salt = blob[off : off + FILE_SALT_LEN]
    off += FILE_SALT_LEN
    nonce = blob[off : off + NONCE_LEN]
    ct = blob[off + NONCE_LEN :]
    key = derive_key_fn(file_salt)
    try:
        return AESGCM(key).decrypt(nonce, ct, aad)
    except InvalidTag as exc:
        raise IntegrityError("Verifica integrità/AAD fallita: file alterato, spostato o chiave errata.") from exc


def encrypt_bytes(
    plaintext: bytes,
    vault_key: bytes,
    *,
    app_id: str,
    env: str,
    vault_id: str,
    kind: str,
    object_id: str,
) -> bytes:
    """Cifra bytes con formato ADPS v1, salt/nonce casuali nuovi e AAD obbligatorio."""
    file_salt = os.urandom(FILE_SALT_LEN)
    file_key = derive_file_key(vault_key, file_salt, kind)
    aad = build_aad(app_id, env, vault_id, kind, object_id)
    return _encrypt_with_key(plaintext, file_key, aad, file_salt)


def decrypt_bytes(
    blob: bytes,
    vault_key: bytes,
    *,
    app_id: str,
    env: str,
    vault_id: str,
    kind: str,
    object_id: str,
) -> bytes:
    """Decifra bytes verificando magic, versione, tag GCM e AAD."""
    aad = build_aad(app_id, env, vault_id, kind, object_id)
    return _decrypt_with_header(blob, lambda fs: derive_file_key(vault_key, fs, kind), aad)


def encrypt_file(
    src_path: Path,
    dst_path: Path,
    vault_key: bytes,
    *,
    app_id: str,
    env: str,
    vault_id: str,
    kind: str,
    object_id: str,
) -> bytes:
    """Cifra un file su disco restituendo i byte cifrati scritti in dst_path."""
    enc = encrypt_bytes(
        src_path.read_bytes(),
        vault_key,
        app_id=app_id,
        env=env,
        vault_id=vault_id,
        kind=kind,
        object_id=object_id,
    )
    write_bytes_atomic(dst_path, enc)
    return enc


def decrypt_file(
    src_path: Path,
    dst_path: Path,
    vault_key: bytes,
    *,
    app_id: str,
    env: str,
    vault_id: str,
    kind: str,
    object_id: str,
) -> bytes:
    """Decifra un file cifrato su disco verificando integrità e AAD."""
    plain = decrypt_bytes(
        src_path.read_bytes(),
        vault_key,
        app_id=app_id,
        env=env,
        vault_id=vault_id,
        kind=kind,
        object_id=object_id,
    )
    write_bytes_atomic(dst_path, plain)
    return plain


def compute_blob_id(vault_key: bytes, plaintext_sha256: str | bytes) -> str:
    """Calcola un blob_id opaco HMAC-SHA256 che non rivela la presenza di file noti."""
    digest_bytes = bytes.fromhex(plaintext_sha256) if isinstance(plaintext_sha256, str) else plaintext_sha256
    if len(digest_bytes) != 32:
        raise SyncCryptoError("SHA-256 plaintext non valido (attesi 32 byte).")
    key = derive_blob_id_key(vault_key)
    return hmac.new(key, digest_bytes, hashlib.sha256).hexdigest()


def compute_manifest_mac(manifest_without_mac: Dict[str, Any], vault_key: bytes) -> str:
    """Calcola l'HMAC-SHA256 canonico del manifest privo del campo manifest_mac."""
    clean = {k: v for k, v in manifest_without_mac.items() if k != "manifest_mac"}
    key = derive_manifest_mac_key(vault_key)
    return hmac.new(key, _canonical_json_bytes(clean), hashlib.sha256).hexdigest()


def verify_manifest_mac(manifest: Dict[str, Any], vault_key: bytes) -> bool:
    """Verifica in tempo costante l'autenticità del manifest tramite manifest_mac."""
    if not isinstance(manifest, dict):
        return False
    got_mac = manifest.get("manifest_mac")
    if not isinstance(got_mac, str) or not re.fullmatch(r"[a-f0-9]{64}", got_mac.lower()):
        return False
    expected = compute_manifest_mac(manifest, vault_key)
    return hmac.compare_digest(got_mac.lower(), expected.lower())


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
    kdf_ctx = _kdf_context_str(kdf_mode, kdf_params)
    wrap_salt = os.urandom(FILE_SALT_LEN)
    wrap_key = _hkdf_sha256(kek, salt=wrap_salt, info=b"ADPS1|wrap")
    wrap_aad = build_aad(app_id, env, vault_id, "vault_wrap", vault_id, kdf_context=kdf_ctx)
    wrapped = _encrypt_with_key(vault_key, wrap_key, wrap_aad, wrap_salt)

    chk_salt = os.urandom(FILE_SALT_LEN)
    chk_key = derive_file_key(vault_key, chk_salt, "key_check")
    chk_aad = build_aad(app_id, env, vault_id, "key_check", vault_id, kdf_context=kdf_ctx)
    key_check = _encrypt_with_key(_KEY_CHECK_TOKEN, chk_key, chk_aad, chk_salt)
    return _b64e(wrapped), _b64e(key_check)


def create_vault(
    *,
    app_id: str,
    env: str,
    kdf_mode: str,
    secret_value: Optional[str] = None,
    kdf_params: Optional[Dict[str, Any]] = None,
) -> Tuple[Dict[str, Any], bytes, Optional[str]]:
    """Crea un nuovo vault Zero-Knowledge a 2 livelli (KEK -> DEK) e restituisce (vault, vault_key, recovery_key)."""
    if env not in ALLOWED_ENVS:
        raise VaultValidationError(f"Ambiente non valido: {env!r}.")
    norm_params = validate_kdf_params(kdf_mode, kdf_params)
    recovery_key: Optional[str] = None
    if kdf_mode == KDF_MODE_RECOVERY:
        recovery_key = generate_recovery_key() if not secret_value else secret_value
        effective_secret = recovery_key
        parse_recovery_key(effective_secret)
    else:
        validate_passphrase_strength(secret_value or "")
        effective_secret = str(secret_value)

    vault_id = str(uuid.uuid4())
    kdf_salt = os.urandom(KDF_SALT_LEN)
    vault_key = os.urandom(KEY_LEN)
    kek = derive_kek(effective_secret, kdf_mode, kdf_salt, norm_params)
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
        "vault_format_version": VAULT_FORMAT_VERSION,
        "app_id": app_id,
        "env": env,
        "vault_id": vault_id,
        "kdf_mode": kdf_mode,
        "kdf_salt_b64": _b64e(kdf_salt),
        "kdf_params": norm_params,
        "wrapped_vault_key": wrapped_b64,
        "key_check": key_check_b64,
        "created_at_utc": _utc_now_iso(),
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
        raise VaultValidationError("sync_vault.json non è un oggetto JSON valido.")
    if vault.get("vault_format_version") != VAULT_FORMAT_VERSION:
        raise VaultValidationError("Versione sync_vault.json non supportata.")
    app_id = vault.get("app_id")
    env = vault.get("env")
    vault_id = vault.get("vault_id")
    kdf_mode = vault.get("kdf_mode")
    if not isinstance(app_id, str) or not app_id or "|" in app_id or len(app_id) > MAX_APP_ID_LEN:
        raise VaultValidationError("app_id mancante o non valido in sync_vault.json.")
    if env not in ALLOWED_ENVS:
        raise VaultValidationError("Ambiente non valido in sync_vault.json.")
    if expected_app_id is not None and app_id != expected_app_id:
        raise VaultValidationError(f"Vault appartenente a un'altra app ({app_id} != {expected_app_id}).")
    if expected_env is not None and env != expected_env:
        raise VaultValidationError(f"Incrocio ambiente bloccato: vault {env} aperto da istanza {expected_env}.")
    if not isinstance(vault_id, str) or not _UUID_RE.fullmatch(vault_id):
        raise VaultValidationError("vault_id mancante o non valido in sync_vault.json.")
    if kdf_mode not in ALLOWED_KDF_MODES:
        raise VaultValidationError(f"kdf_mode non supportato: {kdf_mode!r}.")
    norm_params = validate_kdf_params(kdf_mode, vault.get("kdf_params"))
    wrapped_raw = vault.get("wrapped_vault_key")
    key_check_raw = vault.get("key_check")
    if not isinstance(wrapped_raw, str) or len(wrapped_raw) > MAX_VAULT_FIELD_B64_LEN:
        raise VaultValidationError("Campo wrapped_vault_key non valido o troppo grande.")
    if not isinstance(key_check_raw, str) or len(key_check_raw) > MAX_VAULT_FIELD_B64_LEN:
        raise VaultValidationError("Campo key_check non valido o troppo grande.")
    _b64d(vault.get("kdf_salt_b64"), field_name="kdf_salt_b64", expected_len=KDF_SALT_LEN)
    _b64d(wrapped_raw, field_name="wrapped_vault_key")
    _b64d(key_check_raw, field_name="key_check")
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
    kdf_salt = _b64d(v["kdf_salt_b64"], field_name="kdf_salt_b64", expected_len=KDF_SALT_LEN)
    wrapped = _b64d(v["wrapped_vault_key"], field_name="wrapped_vault_key")
    key_check = _b64d(v["key_check"], field_name="key_check")
    kdf_ctx = _kdf_context_str(kdf_mode, kdf_params)

    kek = derive_kek(secret_value, kdf_mode, kdf_salt, kdf_params)
    wrap_aad = build_aad(v["app_id"], v["env"], v["vault_id"], "vault_wrap", v["vault_id"], kdf_context=kdf_ctx)
    try:
        vault_key = _decrypt_with_header(
            wrapped,
            lambda fs: _hkdf_sha256(kek, salt=fs, info=b"ADPS1|wrap"),
            wrap_aad,
        )
    except IntegrityError as exc:
        raise WrongKeyError("Chiave errata oppure sync_vault.json manomesso.") from exc
    if len(vault_key) != KEY_LEN:
        raise WrongKeyError("Chiave vault estratta di lunghezza non valida.")

    chk_aad = build_aad(v["app_id"], v["env"], v["vault_id"], "key_check", v["vault_id"], kdf_context=kdf_ctx)
    try:
        token = _decrypt_with_header(
            key_check,
            lambda fs: derive_file_key(vault_key, fs, "key_check"),
            chk_aad,
        )
    except IntegrityError as exc:
        raise WrongKeyError("Controllo key_check fallito: chiave o metadati vault non validi.") from exc
    if not hmac.compare_digest(token, _KEY_CHECK_TOKEN):
        raise WrongKeyError("Token key_check non valido.")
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
    if len(current_vault_key) != KEY_LEN:
        raise SyncCryptoError("Chiave vault corrente non valida.")
    norm_params = validate_kdf_params(new_kdf_mode, new_kdf_params)
    recovery_key: Optional[str] = None
    if new_kdf_mode == KDF_MODE_RECOVERY:
        recovery_key = generate_recovery_key() if not new_secret_value else new_secret_value
        effective_secret = recovery_key
        parse_recovery_key(effective_secret)
    else:
        validate_passphrase_strength(new_secret_value or "")
        effective_secret = str(new_secret_value)

    new_salt = os.urandom(KDF_SALT_LEN)
    new_kek = derive_kek(effective_secret, new_kdf_mode, new_salt, norm_params)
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
            "kdf_salt_b64": _b64e(new_salt),
            "kdf_params": norm_params,
            "wrapped_vault_key": wrapped_b64,
            "key_check": key_check_b64,
            "rotated_at_utc": _utc_now_iso(),
        }
    )
    return updated, recovery_key
