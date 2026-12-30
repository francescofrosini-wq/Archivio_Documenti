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
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Optional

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


def _wrap_and_check(*args: Any, **kwargs: Any):
    from backend.storage.sync.crypto_vault import _wrap_and_check as _impl
    return _impl(*args, **kwargs)


def create_vault(*args: Any, **kwargs: Any):
    """Crea un nuovo vault Zero-Knowledge a 2 livelli (KEK -> DEK) e restituisce (vault, vault_key, recovery_key)."""
    from backend.storage.sync.crypto_vault import create_vault as _impl
    return _impl(*args, **kwargs)


def validate_vault_dict(*args: Any, **kwargs: Any):
    """Valida struttura, campi, ambiente e limiti anti-DoS KDF di sync_vault.json."""
    from backend.storage.sync.crypto_vault import validate_vault_dict as _impl
    return _impl(*args, **kwargs)


def unlock_vault(*args: Any, **kwargs: Any):
    """Sblocca un vault verificando KDF, wrapped_vault_key e key_check (<0.1s per Recovery Key)."""
    from backend.storage.sync.crypto_vault import unlock_vault as _impl
    return _impl(*args, **kwargs)


def rewrap_vault_key(*args: Any, **kwargs: Any):
    """Cambia metodo o passphrase ricifrando solo wrapped_vault_key/key_check (zero ricifratura blob)."""
    from backend.storage.sync.crypto_vault import rewrap_vault_key as _impl
    return _impl(*args, **kwargs)
