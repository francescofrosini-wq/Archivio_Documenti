"""Test automatici crittografia Sync Zero-Knowledge (KEK->DEK, Argon2id, AAD, HMAC, anti-DoS)."""

import hashlib
import unittest

from backend.storage.sync.crypto import (
    KDF_MODE_ARGON2ID,
    KDF_MODE_RECOVERY,
    MAGIC,
    IntegrityError,
    VaultValidationError,
    WrongKeyError,
    compute_blob_id,
    compute_manifest_mac,
    create_vault,
    decrypt_bytes,
    encrypt_bytes,
    generate_recovery_key,
    parse_recovery_key,
    rewrap_vault_key,
    unlock_vault,
    validate_vault_dict,
    verify_manifest_mac,
)


class TestSyncCrypto(unittest.TestCase):
    APP_ID = "archivio_documenti_pro"

    def test_recovery_key_format_and_checksum(self) -> None:
        rk = generate_recovery_key()
        self.assertIn("-", rk)
        raw1 = parse_recovery_key(rk)
        self.assertEqual(len(raw1), 32)
        # Accetta minuscole e spazi senza trattini
        raw2 = parse_recovery_key(rk.lower().replace("-", " "))
        self.assertEqual(raw1, raw2)
        # Qualsiasi singolo carattere alterato in ogni posizione deve fallire il checksum (zero padding bits)
        compact = rk.replace("-", "")
        self.assertEqual(len(compact), 56)
        for idx, ch in enumerate(compact):
            bad_char = "A" if ch != "A" else "B"
            tampered = compact[:idx] + bad_char + compact[idx + 1 :]
            with self.assertRaises(WrongKeyError, msg=f"Posizione {idx} non rilevata!"):
                parse_recovery_key(tampered)

    def test_vault_roundtrip_recovery_key_and_wrong_key(self) -> None:
        vault, vk, rk = create_vault(app_id=self.APP_ID, env="DEV", kdf_mode=KDF_MODE_RECOVERY)
        self.assertIsNotNone(rk)
        unlocked = unlock_vault(vault, rk, expected_app_id=self.APP_ID, expected_env="DEV")
        self.assertEqual(unlocked, vk)

        other_rk = generate_recovery_key()
        with self.assertRaises(WrongKeyError):
            unlock_vault(vault, other_rk, expected_app_id=self.APP_ID, expected_env="DEV")

    def test_vault_roundtrip_argon2id_and_short_passphrase_rejected(self) -> None:
        with self.assertRaises(VaultValidationError):
            create_vault(app_id=self.APP_ID, env="DEV", kdf_mode=KDF_MODE_ARGON2ID, secret_value="troppo-corta")

        passphrase = "faro-nuvola-tavolo-libro-strada-2026"
        vault, vk, rk = create_vault(app_id=self.APP_ID, env="DEV", kdf_mode=KDF_MODE_ARGON2ID, secret_value=passphrase)
        self.assertIsNone(rk)
        self.assertEqual(vault["kdf_params"]["memory_kib"], 65536)
        self.assertEqual(unlock_vault(vault, passphrase, expected_app_id=self.APP_ID, expected_env="DEV"), vk)
        with self.assertRaises(WrongKeyError):
            unlock_vault(vault, passphrase + "x", expected_app_id=self.APP_ID, expected_env="DEV")

    def test_kdf_anti_dos_limits_and_aad_downgrade_blocked(self) -> None:
        passphrase = "albero-cielo-ponte-fiume-notte-2026"
        vault, _vk, _ = create_vault(app_id=self.APP_ID, env="DEV", kdf_mode=KDF_MODE_ARGON2ID, secret_value=passphrase)

        for bad_params in (
            {"memory_kib": 100 * 1024 * 1024, "iterations": 3, "lanes": 1},
            {"memory_kib": 1024, "iterations": 3, "lanes": 1},
            {"memory_kib": 65536, "iterations": 2, "lanes": 1},
            {"memory_kib": 65536, "iterations": 99, "lanes": 1},
            {"memory_kib": 65536, "iterations": 3, "lanes": 8},
        ):
            tampered = dict(vault)
            tampered["kdf_params"] = bad_params
            with self.assertRaises(VaultValidationError):
                validate_vault_dict(tampered, expected_app_id=self.APP_ID, expected_env="DEV")

        # Anche restando dentro i limiti leciti, cambiare kdf_params invalida l'AAD
        downgraded = dict(vault)
        downgraded["kdf_params"] = {"memory_kib": 65536, "iterations": 4, "lanes": 1}
        with self.assertRaises(WrongKeyError):
            unlock_vault(downgraded, passphrase, expected_app_id=self.APP_ID, expected_env="DEV")

    def test_env_and_app_mismatch_blocked(self) -> None:
        vault, _vk, rk = create_vault(app_id=self.APP_ID, env="DEV", kdf_mode=KDF_MODE_RECOVERY)
        with self.assertRaises(VaultValidationError):
            unlock_vault(vault, rk, expected_app_id=self.APP_ID, expected_env="PROD")
        with self.assertRaises(VaultValidationError):
            unlock_vault(vault, rk, expected_app_id="altra_app", expected_env="DEV")

    def test_encrypt_decrypt_aad_swap_and_magic_protection(self) -> None:
        vault, vk, _rk = create_vault(app_id=self.APP_ID, env="DEV", kdf_mode=KDF_MODE_RECOVERY)
        vid = vault["vault_id"]
        plain = b"Contenuto PDF fattura riservata 12345"
        enc = encrypt_bytes(plain, vk, app_id=self.APP_ID, env="DEV", vault_id=vid, kind="blob", object_id="b1")
        self.assertTrue(enc.startswith(MAGIC))
        self.assertNotIn(b"riservata", enc)
        self.assertEqual(
            decrypt_bytes(enc, vk, app_id=self.APP_ID, env="DEV", vault_id=vid, kind="blob", object_id="b1"),
            plain,
        )

        # Swap object_id, kind o env deve fallire
        with self.assertRaises(IntegrityError):
            decrypt_bytes(enc, vk, app_id=self.APP_ID, env="DEV", vault_id=vid, kind="blob", object_id="b2")
        with self.assertRaises(IntegrityError):
            decrypt_bytes(enc, vk, app_id=self.APP_ID, env="DEV", vault_id=vid, kind="snapshot", object_id="b1")
        with self.assertRaises(IntegrityError):
            decrypt_bytes(enc, vk, app_id=self.APP_ID, env="PROD", vault_id=vid, kind="blob", object_id="b1")

        # Flip di un solo byte nel ciphertext
        corrupted = bytearray(enc)
        corrupted[-1] ^= 0x01
        with self.assertRaises(IntegrityError):
            decrypt_bytes(bytes(corrupted), vk, app_id=self.APP_ID, env="DEV", vault_id=vid, kind="blob", object_id="b1")

    def test_blob_id_opaque_and_manifest_mac(self) -> None:
        _, vk1, _ = create_vault(app_id=self.APP_ID, env="DEV", kdf_mode=KDF_MODE_RECOVERY)
        _, vk2, _ = create_vault(app_id=self.APP_ID, env="DEV", kdf_mode=KDF_MODE_RECOVERY)
        plain_sha = hashlib.sha256(b"fattura-nota").hexdigest()
        b1 = compute_blob_id(vk1, plain_sha)
        b2 = compute_blob_id(vk2, plain_sha)
        self.assertEqual(len(b1), 64)
        self.assertNotEqual(b1, plain_sha)
        self.assertNotEqual(b1, b2)

        manifest = {"manifest_version": 1, "revision": 3, "env": "DEV", "snapshot_sha256": "a" * 64}
        manifest["manifest_mac"] = compute_manifest_mac(manifest, vk1)
        self.assertTrue(verify_manifest_mac(manifest, vk1))
        self.assertFalse(verify_manifest_mac(manifest, vk2))
        tampered = dict(manifest, revision=2)
        self.assertFalse(verify_manifest_mac(tampered, vk1))

    def test_rotation_keeps_existing_blobs_readable(self) -> None:
        vault, vk, rk = create_vault(app_id=self.APP_ID, env="DEV", kdf_mode=KDF_MODE_RECOVERY)
        vid = vault["vault_id"]
        enc_blob = encrypt_bytes(b"allegato-storico", vk, app_id=self.APP_ID, env="DEV", vault_id=vid, kind="blob", object_id="b0")

        new_pass = "porta-sole-carta-penna-monte-2026"
        rotated, new_rk = rewrap_vault_key(vault, vk, new_kdf_mode=KDF_MODE_ARGON2ID, new_secret_value=new_pass)
        self.assertIsNone(new_rk)
        unlocked_after = unlock_vault(rotated, new_pass, expected_app_id=self.APP_ID, expected_env="DEV")
        self.assertEqual(unlocked_after, vk)
        self.assertEqual(
            decrypt_bytes(enc_blob, unlocked_after, app_id=self.APP_ID, env="DEV", vault_id=vid, kind="blob", object_id="b0"),
            b"allegato-storico",
        )
        # La vecchia Recovery Key non funziona più come passphrase
        with self.assertRaises(WrongKeyError):
            unlock_vault(rotated, rk, expected_app_id=self.APP_ID, expected_env="DEV")

    def test_passphrase_spaces_entropy_and_unicode(self) -> None:
        for bad in (
            " faro-nuvola-tavolo-libro-strada",
            "faro-nuvola-tavolo-libro-strada ",
            "a" * 24,
            "12" * 12,
            "abcde" * 5,
        ):
            with self.assertRaises(VaultValidationError, msg=f"Passphrase debole accettata: {bad!r}"):
                create_vault(app_id=self.APP_ID, env="DEV", kdf_mode=KDF_MODE_ARGON2ID, secret_value=bad)

        uni = "città-fiume-nuvola-albero-virtù-2026"
        vault, vk, _ = create_vault(app_id=self.APP_ID, env="DEV", kdf_mode=KDF_MODE_ARGON2ID, secret_value=uni)
        self.assertEqual(unlock_vault(vault, uni, expected_app_id=self.APP_ID, expected_env="DEV"), vk)

    def test_recovery_kdf_params_tamper_and_oversized_fields(self) -> None:
        vault, _vk, _rk = create_vault(app_id=self.APP_ID, env="DEV", kdf_mode=KDF_MODE_RECOVERY)
        bad_params = dict(vault, kdf_params={"memory_kib": 65536})
        with self.assertRaises(VaultValidationError):
            validate_vault_dict(bad_params, expected_app_id=self.APP_ID, expected_env="DEV")

        bad_wrap = dict(vault, wrapped_vault_key="A" * 5000)
        with self.assertRaises(VaultValidationError):
            validate_vault_dict(bad_wrap, expected_app_id=self.APP_ID, expected_env="DEV")

        bad_chk = dict(vault, key_check="A" * 5000)
        with self.assertRaises(VaultValidationError):
            validate_vault_dict(bad_chk, expected_app_id=self.APP_ID, expected_env="DEV")

        bad_app = dict(vault, app_id="x" * 200)
        with self.assertRaises(VaultValidationError):
            validate_vault_dict(bad_app, expected_env="DEV")

    def test_rewrap_rejects_wrong_current_vault_key_and_bool_version(self) -> None:
        vault, _vk, _rk = create_vault(app_id=self.APP_ID, env="DEV", kdf_mode=KDF_MODE_RECOVERY)
        wrong_vk = b"\x42" * 32
        with self.assertRaises(WrongKeyError):
            rewrap_vault_key(
                vault,
                wrong_vk,
                new_kdf_mode=KDF_MODE_ARGON2ID,
                new_secret_value="faro-nuvola-tavolo-libro-strada-2026",
            )
        bool_ver = dict(vault, vault_format_version=True)
        with self.assertRaises(VaultValidationError):
            validate_vault_dict(bool_ver, expected_app_id=self.APP_ID, expected_env="DEV")
        huge_salt = dict(vault, kdf_salt_b64="A" * 5000)
        with self.assertRaises(VaultValidationError):
            validate_vault_dict(huge_salt, expected_app_id=self.APP_ID, expected_env="DEV")

    def test_decrypt_truncated_magic_nonce_vault_swap_and_malformed_mac(self) -> None:
        vault, vk, _rk = create_vault(app_id=self.APP_ID, env="DEV", kdf_mode=KDF_MODE_RECOVERY)
        vid = vault["vault_id"]
        enc = bytearray(encrypt_bytes(b"dati", vk, app_id=self.APP_ID, env="DEV", vault_id=vid, kind="blob", object_id="o1"))

        for bad_blob in (b"", b"ADPS", bytes(enc[:20])):
            with self.assertRaises(IntegrityError):
                decrypt_bytes(bad_blob, vk, app_id=self.APP_ID, env="DEV", vault_id=vid, kind="blob", object_id="o1")

        bad_magic = bytearray(enc)
        bad_magic[0] ^= 0x01
        with self.assertRaises(IntegrityError):
            decrypt_bytes(bytes(bad_magic), vk, app_id=self.APP_ID, env="DEV", vault_id=vid, kind="blob", object_id="o1")

        bad_nonce = bytearray(enc)
        bad_nonce[25] ^= 0x01
        with self.assertRaises(IntegrityError):
            decrypt_bytes(bytes(bad_nonce), vk, app_id=self.APP_ID, env="DEV", vault_id=vid, kind="blob", object_id="o1")

        with self.assertRaises(IntegrityError):
            decrypt_bytes(bytes(enc), vk, app_id=self.APP_ID, env="DEV", vault_id="altro-vault", kind="blob", object_id="o1")
        with self.assertRaises(IntegrityError):
            decrypt_bytes(bytes(enc), vk, app_id="altra-app", env="DEV", vault_id=vid, kind="blob", object_id="o1")

        with self.assertRaises(WrongKeyError):
            parse_recovery_key("CORTO")
        with self.assertRaises(WrongKeyError):
            parse_recovery_key("0" * 56)

        self.assertFalse(verify_manifest_mac({"revision": 1}, vk))
        self.assertFalse(verify_manifest_mac({"revision": 1, "manifest_mac": "zz" * 32}, vk))
