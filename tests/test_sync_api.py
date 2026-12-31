"""Test automatici API Sync cifrato Zero-Knowledge, DPAPI strict, lock concorrenza e history restore."""

import io
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from fastapi.testclient import TestClient
from pypdf import PdfWriter

from backend.api import sync_routes
from backend.api.security import LOCAL_SESSION_TOKEN
from backend.config import DataPaths, get_paths, set_paths
from backend.domain.smart_merge import save_extracted_document
from backend.server import app
from backend.storage.database import get_document_detail, get_setting, init_db, set_setting
from backend.storage.file_archive import archive_document_file, resolve_archived_path
from backend.storage.secrets_dpapi import get_sync_vault_secret, set_sync_vault_secret
from backend.storage.sync.bundle import create_sanitized_db_and_hash
from backend.storage.sync.crypto import generate_recovery_key
from backend.storage.sync.manager import SYNC_OP_LOCK
from backend.storage.sync.state import STATE_ALIGNED, STATE_CONFLICT
from backend.storage.sync.transport import FolderTransport


def _blank_pdf(label: str = "API") -> bytes:
    w = PdfWriter()
    w.add_blank_page(width=595, height=842)
    w.add_metadata({"/Title": label})
    buf = io.BytesIO()
    w.write(buf)
    return buf.getvalue()


class TestSyncEncryptedApi(unittest.TestCase):
    def setUp(self) -> None:
        self._orig_paths = get_paths()
        self._tmp = tempfile.TemporaryDirectory(prefix="archivio_sync_api_")
        root = Path(self._tmp.name)
        self.pc1_paths = DataPaths.from_root(root / "pc1_DEV")
        self.pc2_paths = DataPaths.from_root(root / "pc2_DEV")
        self.sync_dir = root / "cloud_enc_DEV"
        self.legacy_dir = root / "cloud_legacy_DEV"
        self.headers = {"X-Local-Token": LOCAL_SESSION_TOKEN, "Origin": "http://127.0.0.1:8765"}
        sync_routes._clear_vault_cache()
        self.client = TestClient(app, base_url="http://127.0.0.1:8765")

    def tearDown(self) -> None:
        sync_routes._clear_vault_cache()
        set_paths(self._orig_paths)
        self._tmp.cleanup()

    def _add_doc(self, paths: DataPaths, numero: str) -> int:
        src = paths.data_root / f"api_{numero}.pdf"
        src.write_bytes(_blank_pdf(numero))
        arch = archive_document_file(src, "COMOLI", numero, 2026, 12, "DDT")
        doc_id, _, _ = save_extracted_document(
            fornitore="COMOLI FERRARI",
            destinatario_nome="CLIENTE SRL",
            destinatario_piva="01234567890",
            tipo_documento="DDT",
            numero_ddt=numero,
            data_ddt="2026-12-20",
            pdf_path=str(arch),
            pdf_sha256=f"api_sha_{numero}",
            totale_dichiarato=100.0,
            imponibile=100.0,
            iva_importo=22.0,
            totale_ivato=122.0,
            data_scadenza=None,
            riferimenti_ddt=None,
            ddt_cieco=False,
            modello_ai="test",
            righe_in=[{"codice_articolo": "A1", "descrizione": "CAVO", "quantita": 1, "prezzo_unitario": 100.0, "importo_calcolato": 100.0}],
            extracted_text=f"DDT {numero}",
        )
        return doc_id

    def test_dpapi_strict_and_missing_db_guard(self) -> None:
        set_paths(self.pc1_paths)
        missing_db = self.pc1_paths.data_root / "nope.db"
        with self.assertRaises(RuntimeError):
            create_sanitized_db_and_hash(missing_db)

        init_db()
        set_sync_vault_secret("segreto-prova-lungo-123456")
        raw_enc = get_setting("sync_vault_secret_enc")
        expected_prefix = "dpapi:" if os.name == "nt" else "b64:"
        self.assertTrue(raw_enc.startswith(expected_prefix))
        self.assertEqual(get_sync_vault_secret(), "segreto-prova-lungo-123456")

        # Downgrade plaintext o prefisso errato deve essere rifiutato (ritorna "")
        set_setting("sync_vault_secret_enc", "segreto-in-chiaro")
        self.assertEqual(get_sync_vault_secret(), "")
        if os.name == "nt":
            set_setting("sync_vault_secret_enc", "b64:c2VncmV0bw==")
            self.assertEqual(get_sync_vault_secret(), "")

    def test_coexistence_init_link_export_import_rotate_gc_history_and_lock(self) -> None:
        # --- PC 1: setup e coesistenza col Sync legacy ---
        set_paths(self.pc1_paths)
        init_db()
        set_setting("sync_folder", str(self.legacy_dir))

        r_coll = self.client.post(
            "/api/sync-enc/folder",
            json={"sync_enc_folder": str(self.legacy_dir)},
            headers=self.headers,
        )
        self.assertEqual(r_coll.status_code, 400)

        r_fold = self.client.post(
            "/api/sync-enc/folder",
            json={"sync_enc_folder": str(self.sync_dir)},
            headers=self.headers,
        )
        self.assertEqual(r_fold.status_code, 200)

        # Poka-Yoke: init senza spunta acknowledge_loss bloccato
        r_no_ack = self.client.post(
            "/api/sync-enc/init",
            json={"kdf_mode": "RECOVERY_KEY_256", "acknowledge_loss": False},
            headers=self.headers,
        )
        self.assertEqual(r_no_ack.status_code, 400)

        r_init = self.client.post(
            "/api/sync-enc/init",
            json={"kdf_mode": "RECOVERY_KEY_256", "acknowledge_loss": True, "remember_local": True},
            headers=self.headers,
        )
        self.assertEqual(r_init.status_code, 200)
        rk = r_init.json()["recovery_key"]
        self.assertTrue(rk and "-" in rk)

        # /api/status espone stato sintetico senza mai esporre la Recovery Key o la DEK
        st_global = self.client.get("/api/status").json()
        self.assertIn("sync_enc_status", st_global)
        self.assertNotIn(rk, str(st_global))
        self.assertNotIn("vault_key", str(st_global))

        # Export rev #1 con un PDF e verifica ordine write_manifest -> prune_history
        doc1 = self._add_doc(self.pc1_paths, "8001")
        call_order = []
        orig_write_manifest = FolderTransport.write_manifest
        orig_prune_history = FolderTransport.prune_history

        def tracked_manifest(self_tr, m):
            call_order.append("manifest")
            return orig_write_manifest(self_tr, m)

        def tracked_prune(self_tr, keep=10):
            call_order.append("prune")
            return orig_prune_history(self_tr, keep=keep)

        with (
            mock.patch.object(FolderTransport, "write_manifest", tracked_manifest),
            mock.patch.object(FolderTransport, "prune_history", tracked_prune),
        ):
            r_exp1 = self.client.post("/api/sync-enc/export", json={}, headers=self.headers)
        self.assertEqual(r_exp1.status_code, 200)
        self.assertTrue(r_exp1.json()["ok"], r_exp1.json())
        self.assertEqual(call_order, ["manifest", "prune"])

        # Lock RAM + forget_local=True -> stato BLOCCATO; poi unlock
        self.client.post("/api/sync-enc/lock", json={"forget_local": True}, headers=self.headers)
        st_locked = self.client.get("/api/sync-enc/status").json()
        self.assertFalse(st_locked["unlocked"])
        self.assertEqual(st_locked["state"], "BLOCCATO")
        r_unl = self.client.post("/api/sync-enc/unlock", json={"secret_value": rk, "remember_local": True}, headers=self.headers)
        self.assertEqual(r_unl.status_code, 200)
        self.assertEqual(r_unl.json()["status"]["state"], STATE_ALIGNED)

        # --- PC 2: collegamento con chiave errata bloccato, poi chiave corretta + import ---
        sync_routes._clear_vault_cache()
        set_paths(self.pc2_paths)
        init_db()
        self.client.post("/api/sync-enc/folder", json={"sync_enc_folder": str(self.sync_dir)}, headers=self.headers)
        r_bad_link = self.client.post(
            "/api/sync-enc/link",
            json={"secret_value": "AAAA-BBBB-CCCC", "acknowledge_loss": True},
            headers=self.headers,
        )
        self.assertEqual(r_bad_link.status_code, 400)
        r_link = self.client.post(
            "/api/sync-enc/link",
            json={"secret_value": rk, "acknowledge_loss": True, "remember_local": True},
            headers=self.headers,
        )
        self.assertEqual(r_link.status_code, 200)
        r_imp1 = self.client.post("/api/sync-enc/import", json={}, headers=self.headers)
        self.assertTrue(r_imp1.json()["ok"], r_imp1.json())
        self.assertTrue(resolve_archived_path(get_document_detail(doc1)["pdf_path"]).exists())

        # Esporta rev #2 da PC2 per avere storico (rev #1 e rev #2)
        self._add_doc(self.pc2_paths, "8002")
        r_exp2 = self.client.post("/api/sync-enc/export", json={}, headers=self.headers)
        self.assertTrue(r_exp2.json()["ok"])
        self.assertEqual(r_exp2.json()["revision"], 2)

        # GC default dry_run=True
        r_gc = self.client.post("/api/sync-enc/gc", json={}, headers=self.headers)
        self.assertEqual(r_gc.status_code, 200)
        self.assertTrue(r_gc.json()["dry_run"])

        # Rotazione chiave da Recovery Key -> Argon2id passphrase
        new_pass = "nuova-passphrase-molto-sicura-2026"
        r_rot_bad = self.client.post(
            "/api/sync-enc/rotate",
            json={"new_kdf_mode": "ARGON2ID_V1", "new_secret_value": new_pass, "confirm_secret": "diversa", "acknowledge_loss": True},
            headers=self.headers,
        )
        self.assertEqual(r_rot_bad.status_code, 400)
        r_rot = self.client.post(
            "/api/sync-enc/rotate",
            json={"new_kdf_mode": "ARGON2ID_V1", "new_secret_value": new_pass, "confirm_secret": new_pass, "acknowledge_loss": True, "remember_local": True},
            headers=self.headers,
        )
        self.assertEqual(r_rot.status_code, 200)
        self.assertEqual(r_rot.json()["kdf_mode"], "ARGON2ID_V1")

        # Dopo lock della sola cache RAM, lo sblocco automatico DPAPI usa la nuova passphrase
        sync_routes._clear_vault_cache()
        st_after_rot = self.client.get("/api/sync-enc/status").json()
        self.assertTrue(st_after_rot["unlocked"])
        self.assertEqual(st_after_rot["state"], STATE_ALIGNED)

        # History + restore richiede confirm_rollback=True
        hist = self.client.get("/api/sync-enc/history").json()["items"]
        self.assertGreaterEqual(len(hist), 2)
        rev1_entry = [h for h in hist if h["revision"] == 1][0]
        r_hist_no = self.client.post(
            "/api/sync-enc/history/restore",
            json={"history_id": rev1_entry["history_id"], "confirm_rollback": False},
            headers=self.headers,
        )
        self.assertEqual(r_hist_no.status_code, 400)
        r_hist_ok = self.client.post(
            "/api/sync-enc/history/restore",
            json={"history_id": rev1_entry["history_id"], "confirm_rollback": True},
            headers=self.headers,
        )
        self.assertTrue(r_hist_ok.json()["ok"], r_hist_ok.json())
        self.assertEqual(r_hist_ok.json()["revision"], 1)
        self.assertEqual(r_hist_ok.json()["state"], "AGGIORNAMENTO_DISPONIBILE")

        # Conflitto reale via API
        self._add_doc(self.pc2_paths, "8003")
        st_conf = self.client.get("/api/sync-enc/status").json()
        self.assertEqual(st_conf["state"], STATE_CONFLICT)

        # Lock concorrenza: mentre SYNC_OP_LOCK è occupato, export/import tornano busy, gc torna 409
        self.assertTrue(SYNC_OP_LOCK.acquire(blocking=False))
        try:
            r_busy_exp = self.client.post("/api/sync-enc/export", json={}, headers=self.headers).json()
            self.assertFalse(r_busy_exp["ok"])
            self.assertTrue(r_busy_exp.get("busy"))
            r_busy_imp = self.client.post("/api/sync-enc/import", json={}, headers=self.headers).json()
            self.assertFalse(r_busy_imp["ok"])
            self.assertTrue(r_busy_imp.get("busy"))
            r_busy_gc = self.client.post("/api/sync-enc/gc", json={}, headers=self.headers)
            self.assertEqual(r_busy_gc.status_code, 409)
        finally:
            SYNC_OP_LOCK.release()

    def test_audit_b1_fixes_cache_confirm_vault_switch_folder_and_dpapi(self) -> None:
        from backend.config import PROJECT_ROOT
        from backend.storage.sync.crypto import generate_recovery_key

        set_paths(self.pc1_paths)
        init_db()
        set_setting("sync_folder", str(self.legacy_dir))

        # 1) /folder blocca sottocartelle del legacy, data_root e PROJECT_ROOT
        for bad_folder in (
            self.legacy_dir / "sottocartella",
            self.pc1_paths.data_root,
            self.pc1_paths.data_root / "sync_inside",
            PROJECT_ROOT,
            PROJECT_ROOT / "backend",
        ):
            res = self.client.post(
                "/api/sync-enc/folder",
                json={"sync_enc_folder": str(bad_folder)},
                headers=self.headers,
            )
            self.assertEqual(res.status_code, 400, f"Cartella vietata accettata: {bad_folder}")

        r_fold = self.client.post(
            "/api/sync-enc/folder",
            json={"sync_enc_folder": str(self.sync_dir)},
            headers=self.headers,
        )
        self.assertEqual(r_fold.status_code, 200)

        # 2) /init con Recovery Key manuale e confirm_secret vuoto deve fallire (400)
        manual_rk = generate_recovery_key()
        r_no_conf = self.client.post(
            "/api/sync-enc/init",
            json={
                "kdf_mode": "RECOVERY_KEY_256",
                "secret_value": manual_rk,
                "confirm_secret": "",
                "acknowledge_loss": True,
            },
            headers=self.headers,
        )
        self.assertEqual(r_no_conf.status_code, 400)

        # Init riuscito con conferma esatta
        r_init = self.client.post(
            "/api/sync-enc/init",
            json={
                "kdf_mode": "RECOVERY_KEY_256",
                "secret_value": manual_rk,
                "confirm_secret": manual_rk,
                "acknowledge_loss": True,
                "remember_local": True,
            },
            headers=self.headers,
        )
        self.assertEqual(r_init.status_code, 200)
        vault_id_a = r_init.json()["vault_id"]
        set_setting("sync_vault_id", vault_id_a)
        set_setting("sync_last_revision", "5")

        # 3) /rotate con remember_local=False deve cancellare il vecchio segreto DPAPI
        new_rk = generate_recovery_key()
        r_rot_forget = self.client.post(
            "/api/sync-enc/rotate",
            json={
                "new_kdf_mode": "RECOVERY_KEY_256",
                "new_secret_value": new_rk,
                "confirm_secret": new_rk,
                "acknowledge_loss": True,
                "remember_local": False,
            },
            headers=self.headers,
        )
        self.assertEqual(r_rot_forget.status_code, 200)
        self.assertTrue(r_rot_forget.json()["dpapi_saved"])
        self.assertEqual(get_setting("sync_vault_secret_enc"), "")

        # Errore DPAPI post-rotazione -> dpapi_saved=False + warning chiaro
        with mock.patch("backend.api.sync_routes.set_sync_vault_secret", side_effect=RuntimeError("dpapi fail")):
            r_rot_warn = self.client.post(
                "/api/sync-enc/rotate",
                json={
                    "new_kdf_mode": "RECOVERY_KEY_256",
                    "new_secret_value": manual_rk,
                    "confirm_secret": manual_rk,
                    "acknowledge_loss": True,
                    "remember_local": True,
                },
                headers=self.headers,
            )
        self.assertEqual(r_rot_warn.status_code, 200)
        self.assertFalse(r_rot_warn.json()["dpapi_saved"])
        self.assertIn("DPAPI", r_rot_warn.json()["warning"])

        # 4) Cache anti-DoS su /api/status quando auto-unlock fallisce (zero Argon2id ripetuti)
        sync_routes._clear_vault_cache()
        set_sync_vault_secret(generate_recovery_key())  # chiave errata
        with mock.patch("backend.api.sync_routes.unlock_vault", side_effect=sync_routes.WrongKeyError("bad")) as m_unl:
            st1 = self.client.get("/api/status").json()["sync_enc_status"]
            st2 = self.client.get("/api/status").json()["sync_enc_status"]
            # Anche forzando cache bypass, _AUTO_UNLOCK_FAILED impedisce rilanci ripetuti finché la chiave non cambia
            sync_routes.get_sync_enc_summary(deep=False, use_cache=False)
        self.assertEqual(st1["state"], "BLOCCATO")
        self.assertEqual(st2["state"], "BLOCCATO")
        self.assertEqual(m_unl.call_count, 1)

        # 5) Lock anti doppio clic su /unlock
        self.assertTrue(sync_routes._UNLOCK_LOCK.acquire(blocking=False))
        try:
            r_busy_unl = self.client.post("/api/sync-enc/unlock", json={"secret_value": manual_rk}, headers=self.headers)
            self.assertEqual(r_busy_unl.status_code, 409)
        finally:
            sync_routes._UNLOCK_LOCK.release()

        # 6) Cambio vault su PC già collegato: bloccato con 409 finché reset_local_link=False
        alt_dir = Path(self._tmp.name) / "cloud_enc_alt_DEV"
        self.client.post("/api/sync-enc/folder", json={"sync_enc_folder": str(alt_dir)}, headers=self.headers)
        r_switch_blocked = self.client.post(
            "/api/sync-enc/init",
            json={"kdf_mode": "RECOVERY_KEY_256", "acknowledge_loss": True},
            headers=self.headers,
        )
        self.assertEqual(r_switch_blocked.status_code, 409)
        r_switch_ok = self.client.post(
            "/api/sync-enc/init",
            json={"kdf_mode": "RECOVERY_KEY_256", "acknowledge_loss": True, "reset_local_link": True},
            headers=self.headers,
        )
        self.assertEqual(r_switch_ok.status_code, 200)
        new_vault_id = r_switch_ok.json()["vault_id"]
        self.assertNotEqual(new_vault_id, vault_id_a)
        self.assertEqual(get_setting("sync_vault_id"), new_vault_id)
        self.assertEqual(get_setting("sync_last_revision"), "0")

    def test_manual_recovery_confirm_only_rejected(self) -> None:
        set_paths(self.pc1_paths)
        init_db()
        enc_dir = Path(self._tmp.name) / "cloud_enc_confirm_DEV"
        self.client.post("/api/sync-enc/folder", json={"sync_enc_folder": str(enc_dir)}, headers=self.headers)
        rk = generate_recovery_key()

        # Su /init: primo campo vuoto ma confirm_secret compilato -> 400 (mai generazione silenziosa)
        r_init = self.client.post(
            "/api/sync-enc/init",
            json={
                "kdf_mode": "RECOVERY_KEY_256",
                "secret_value": "",
                "confirm_secret": rk,
                "acknowledge_loss": True,
            },
            headers=self.headers,
        )
        self.assertEqual(r_init.status_code, 400)
        self.assertFalse((enc_dir / "sync_vault.json").exists())

        # Inizializza correttamente poi prova lo stesso errore su /rotate
        r_ok = self.client.post(
            "/api/sync-enc/init",
            json={"kdf_mode": "RECOVERY_KEY_256", "acknowledge_loss": True},
            headers=self.headers,
        )
        self.assertEqual(r_ok.status_code, 200)
        r_rot = self.client.post(
            "/api/sync-enc/rotate",
            json={
                "new_kdf_mode": "RECOVERY_KEY_256",
                "new_secret_value": "",
                "confirm_secret": rk,
                "acknowledge_loss": True,
            },
            headers=self.headers,
        )
        self.assertEqual(r_rot.status_code, 400)

    def test_dpapi_failure_on_init_and_link_preserves_recovery_key(self) -> None:
        set_paths(self.pc1_paths)
        init_db()
        enc_dir = Path(self._tmp.name) / "cloud_enc_dpapi_warn_DEV"
        self.client.post("/api/sync-enc/folder", json={"sync_enc_folder": str(enc_dir)}, headers=self.headers)

        with mock.patch("backend.api.sync_routes.set_sync_vault_secret", side_effect=RuntimeError("dpapi init fail")):
            r_init = self.client.post(
                "/api/sync-enc/init",
                json={"kdf_mode": "RECOVERY_KEY_256", "acknowledge_loss": True, "remember_local": True},
                headers=self.headers,
            )
        self.assertEqual(r_init.status_code, 200)
        body_init = r_init.json()
        self.assertTrue(body_init["ok"])
        self.assertFalse(body_init["dpapi_saved"])
        self.assertIn("DPAPI", body_init["warning"])
        rk = body_init["recovery_key"]
        self.assertTrue(rk)

        set_paths(self.pc2_paths)
        init_db()
        self.client.post("/api/sync-enc/folder", json={"sync_enc_folder": str(enc_dir)}, headers=self.headers)
        with mock.patch("backend.api.sync_routes.set_sync_vault_secret", side_effect=RuntimeError("dpapi link fail")):
            r_link = self.client.post(
                "/api/sync-enc/link",
                json={"secret_value": rk, "acknowledge_loss": True, "remember_local": True},
                headers=self.headers,
            )
        self.assertEqual(r_link.status_code, 200)
        body_link = r_link.json()
        self.assertTrue(body_link["ok"])
        self.assertFalse(body_link["dpapi_saved"])
        self.assertIn("DPAPI", body_link["warning"])

    def test_manual_lock_stays_locked_and_unlock_dpapi_warning(self) -> None:
        set_paths(self.pc1_paths)
        init_db()
        enc_dir = Path(self._tmp.name) / "cloud_enc_lock_DEV"
        self.client.post("/api/sync-enc/folder", json={"sync_enc_folder": str(enc_dir)}, headers=self.headers)
        r_init = self.client.post(
            "/api/sync-enc/init",
            json={"kdf_mode": "RECOVERY_KEY_256", "acknowledge_loss": True, "remember_local": True},
            headers=self.headers,
        )
        self.assertEqual(r_init.status_code, 200)
        rk = r_init.json()["recovery_key"]

        # Blocca solo in RAM: deve rimanere BLOCCATO anche con DPAPI presente e senza rilanciare unlock_vault()
        with mock.patch("backend.api.sync_routes.unlock_vault") as m_unl:
            r_lock = self.client.post("/api/sync-enc/lock", json={"forget_local": False}, headers=self.headers)
            st_after_lock = self.client.get("/api/status").json()["sync_enc_status"]
        self.assertEqual(r_lock.status_code, 200)
        self.assertEqual(r_lock.json()["status"]["state"], "BLOCCATO")
        self.assertEqual(st_after_lock["state"], "BLOCCATO")
        self.assertEqual(m_unl.call_count, 0)

        # Sblocco esplicito con errore DPAPI: deve sbloccare in RAM restituendo dpapi_saved=False + warning
        with mock.patch("backend.api.sync_routes.set_sync_vault_secret", side_effect=RuntimeError("dpapi unlock fail")):
            r_unl = self.client.post(
                "/api/sync-enc/unlock",
                json={"secret_value": rk, "remember_local": True},
                headers=self.headers,
            )
        self.assertEqual(r_unl.status_code, 200)
        self.assertTrue(r_unl.json()["ok"])
        self.assertFalse(r_unl.json()["dpapi_saved"])
        self.assertIn("DPAPI", r_unl.json()["warning"])
        self.assertTrue(r_unl.json()["status"]["unlocked"])

    def test_pick_folder_returns_path_and_handles_cancel(self) -> None:
        fake_ok = mock.Mock(returncode=0, stdout=str(self.sync_dir), stderr="")
        with mock.patch("backend.api.sync_routes.subprocess.run", return_value=fake_ok) as m_run:
            r_ok = self.client.post("/api/sync-enc/pick-folder", json={"initial_dir": ""}, headers=self.headers)
        self.assertEqual(r_ok.status_code, 200)
        self.assertEqual(r_ok.json()["path"], str(self.sync_dir))
        self.assertFalse(r_ok.json()["cancelled"])
        self.assertEqual(m_run.call_count, 1)

        fake_cancel = mock.Mock(returncode=0, stdout="", stderr="")
        with mock.patch("backend.api.sync_routes.subprocess.run", return_value=fake_cancel):
            r_cancel = self.client.post("/api/sync-enc/pick-folder", json={"initial_dir": ""}, headers=self.headers)
        self.assertEqual(r_cancel.status_code, 200)
        self.assertEqual(r_cancel.json()["path"], "")
        self.assertTrue(r_cancel.json()["cancelled"])

    def test_blocco1_api_poka_yoke_locks_epoch_and_dpapi_api_key(self) -> None:
        from backend.api import sync_session
        from backend.api.sync_schemas import (
            EncGcPayload,
            EncInitPayload,
            EncLinkPayload,
            EncRotatePayload,
            EncUnlockPayload,
        )
        from backend.storage.secrets_dpapi import get_effective_api_key

        # B-M1: tutti i payload DPAPI hanno remember_local=False di default
        self.assertFalse(EncInitPayload().remember_local)
        self.assertFalse(EncLinkPayload().remember_local)
        self.assertFalse(EncUnlockPayload().remember_local)
        self.assertFalse(EncRotatePayload().remember_local)
        self.assertFalse(EncGcPayload().confirm_delete)

        set_paths(self.pc1_paths)
        init_db()
        enc_dir = Path(self._tmp.name) / "cloud_enc_blocco1_DEV"
        self.client.post("/api/sync-enc/folder", json={"sync_enc_folder": str(enc_dir)}, headers=self.headers)

        # B-M1: omettendo remember_local su /init il segreto NON viene salvato in DPAPI
        r_init = self.client.post(
            "/api/sync-enc/init",
            json={"kdf_mode": "RECOVERY_KEY_256", "acknowledge_loss": True},
            headers=self.headers,
        )
        self.assertEqual(r_init.status_code, 200)
        self.assertEqual(get_setting("sync_vault_secret_enc"), "")

        # B-M5/B-M6: /init e /rotate restituiscono 409 se _UNLOCK_LOCK è occupato
        self.assertTrue(sync_routes._UNLOCK_LOCK.acquire(blocking=False))
        try:
            r_init_busy = self.client.post(
                "/api/sync-enc/init",
                json={"kdf_mode": "RECOVERY_KEY_256", "acknowledge_loss": True},
                headers=self.headers,
            )
            self.assertEqual(r_init_busy.status_code, 409)
            r_rot_busy = self.client.post(
                "/api/sync-enc/rotate",
                json={"new_kdf_mode": "RECOVERY_KEY_256", "acknowledge_loss": True},
                headers=self.headers,
            )
            self.assertEqual(r_rot_busy.status_code, 409)
        finally:
            sync_routes._UNLOCK_LOCK.release()

        # B-M6: _CACHE_EPOCH impedisce a un _set_vault_cache stantio di ri-popolare la cache dopo lock/clear
        stale_epoch = sync_session.get_cache_epoch()
        sync_session._clear_vault_cache()
        applied = sync_session._set_vault_cache(str(enc_dir), "v-stale", b"\x01" * 32, expected_epoch=stale_epoch)
        self.assertFalse(applied)
        self.assertIsNone(sync_session._VAULT_CACHE["vault_key"])

        # Risblocca con la Recovery Key (remember_local omesso -> resta solo in RAM, DPAPI vuoto)
        rk = r_init.json()["recovery_key"]
        r_unl = self.client.post(
            "/api/sync-enc/unlock",
            json={"secret_value": rk},
            headers=self.headers,
        )
        self.assertEqual(r_unl.status_code, 200)
        self.assertEqual(get_setting("sync_vault_secret_enc"), "")

        # B-M11: /gc con dry_run=False richiede confirm_delete=True e min_age_seconds >= 3600
        r_gc_no_conf = self.client.post(
            "/api/sync-enc/gc",
            json={"dry_run": False, "min_age_seconds": 86400},
            headers=self.headers,
        )
        self.assertEqual(r_gc_no_conf.status_code, 400)
        r_gc_low_age = self.client.post(
            "/api/sync-enc/gc",
            json={"dry_run": False, "confirm_delete": True, "min_age_seconds": 10},
            headers=self.headers,
        )
        self.assertEqual(r_gc_low_age.status_code, 400)
        r_gc_ok = self.client.post(
            "/api/sync-enc/gc",
            json={"dry_run": False, "confirm_delete": True, "min_age_seconds": 3600},
            headers=self.headers,
        )
        self.assertEqual(r_gc_ok.status_code, 200)
        self.assertFalse(r_gc_ok.json()["dry_run"])

        # B-M9: get_effective_api_key rifiuta valori in chiaro (e b64: su Windows)
        with mock.patch.dict(os.environ, {"GEMINI_API_KEY": "", "GOOGLE_API_KEY": ""}, clear=False):
            set_setting("gemini_api_key_enc", "AIza-in-chiaro")
            self.assertEqual(get_effective_api_key(), ("", "NONE"))
            if os.name == "nt":
                set_setting("gemini_api_key_enc", "b64:QUl6YS10ZXN0")
                self.assertEqual(get_effective_api_key(), ("", "NONE"))

    def test_blocco2_auth_folder_overlap_alias_reasons_and_db_reset(self) -> None:
        from backend.api import sync_session
        from backend.storage.database import get_conn

        set_paths(self.pc1_paths)
        init_db()

        # C-M6: auth/token/Origin/Host HTTP negativi su /api/sync-enc/* e /api/queue/stop
        bad_origin_hdrs = {"Origin": "http://127.0.0.1:9999", "X-Local-Token": LOCAL_SESSION_TOKEN}
        bad_token_hdrs = {"Origin": "http://127.0.0.1:8765", "X-Local-Token": "wrong-token"}
        missing_token_hdrs = {"Origin": "http://127.0.0.1:8765"}
        for path, body in (
            ("/api/sync-enc/folder", {"sync_enc_folder": str(self.sync_dir)}),
            ("/api/sync-enc/lock", {"forget_local": False}),
            ("/api/queue/stop", {}),
        ):
            self.assertEqual(self.client.post(path, json=body, headers=bad_origin_hdrs).status_code, 403)
            self.assertEqual(self.client.post(path, json=body, headers=bad_token_hdrs).status_code, 401)
            self.assertEqual(self.client.post(path, json=body, headers=missing_token_hdrs).status_code, 401)
        self.assertEqual(self.client.get("/", headers={"Host": "evil.example:8765"}).status_code, 403)

        # B-M7: overlap bidirezionale legacy <-> cifrato, percorso relativo, file esistente, incrocio PROD/DEV
        self.assertEqual(
            self.client.post("/api/sync-enc/folder", json={"sync_enc_folder": "relative/folder"}, headers=self.headers).status_code,
            400,
        )
        existing_file = Path(self._tmp.name) / "not_dir.bin"
        existing_file.write_bytes(b"x")
        self.assertEqual(
            self.client.post("/api/sync-enc/folder", json={"sync_enc_folder": str(existing_file)}, headers=self.headers).status_code,
            400,
        )
        self.assertEqual(
            self.client.post("/api/sync-enc/folder", json={"sync_enc_folder": str(Path(self._tmp.name) / "PROD")}, headers=self.headers).status_code,
            400,
        )
        self.assertEqual(
            self.client.post("/api/sync-enc/folder", json={"sync_enc_folder": str(self.sync_dir)}, headers=self.headers).status_code,
            200,
        )
        # Ora legacy non può sovrapporsi né annidarsi nella cartella cifrata
        self.assertEqual(
            self.client.post("/api/settings/sync-folder", json={"sync_folder": str(self.sync_dir / "nested")}, headers=self.headers).status_code,
            400,
        )
        self.assertEqual(
            self.client.post("/api/settings/sync-folder", json={"sync_folder": str(self.legacy_dir)}, headers=self.headers).status_code,
            200,
        )

        # B-M12: add-alias rimuove solo il motivo intestatario e preserva gli altri motivi di revisione
        self.client.post(
            "/api/settings/company",
            json={"azienda_nome": "ELETTRICA ROSSI SRL", "azienda_piva": "01234567890", "azienda_alias": ""},
            headers=self.headers,
        )
        doc_id = self._add_doc(self.pc1_paths, "9901")
        with get_conn() as conn:
            conn.execute(
                "UPDATE documenti SET destinatario_nome=?, destinatario_piva=?, stato='DA_REVISIONARE', motivo_revisione=? WHERE id=?",
                (
                    "ROSSI E FIGLI",
                    "",
                    "Intestatario 'ROSSI E FIGLI' non corrisponde a 'ELETTRICA ROSSI SRL'. | Qualità scansione: sfocata.",
                    doc_id,
                ),
            )
        r_alias = self.client.post(
            "/api/settings/company/add-alias",
            json={"alias": "ROSSI E FIGLI", "doc_id": doc_id},
            headers=self.headers,
        )
        self.assertEqual(r_alias.status_code, 200)
        doc_after = r_alias.json()["document"]
        self.assertEqual(doc_after["stato"], "DA_REVISIONARE")
        self.assertNotIn("non corrisponde", doc_after["motivo_revisione"])
        self.assertIn("sfocata", doc_after["motivo_revisione"])

        # B-M13: /api/db/reset richiede confirm=True e svuota la cache vault quando include_settings=True
        sync_session._set_vault_cache(str(self.sync_dir), "vault-reset", b"\x11" * 32)
        r_reset_no = self.client.post(
            "/api/db/reset",
            json={"include_rules": False, "include_settings": True},
            headers=self.headers,
        )
        self.assertEqual(r_reset_no.status_code, 400)
        self.assertIsNotNone(sync_session._VAULT_CACHE["vault_key"])

        r_reset_ok = self.client.post(
            "/api/db/reset",
            json={"include_rules": False, "include_settings": True, "confirm": True},
            headers=self.headers,
        )
        self.assertEqual(r_reset_ok.status_code, 200)
        self.assertIsNone(sync_session._VAULT_CACHE["vault_key"])

    def test_nb2_epoch_guards_link_unlock_and_rotate(self) -> None:
        from backend.api import sync_session

        set_paths(self.pc1_paths)
        init_db()
        enc_dir = Path(self._tmp.name) / "cloud_enc_nb2_DEV"
        self.client.post("/api/sync-enc/folder", json={"sync_enc_folder": str(enc_dir)}, headers=self.headers)
        r_init = self.client.post(
            "/api/sync-enc/init",
            json={"kdf_mode": "RECOVERY_KEY_256", "acknowledge_loss": True, "remember_local": True},
            headers=self.headers,
        )
        self.assertEqual(r_init.status_code, 200)
        rk = r_init.json()["recovery_key"]
        saved_enc_before = get_setting("sync_vault_secret_enc")
        self.assertTrue(saved_enc_before)

        # /unlock: se /lock incrementa epoch durante unlock_vault -> 409 e DPAPI non riscritto
        orig_unlock = sync_routes.unlock_vault

        def lock_during_unlock(*args, **kwargs):
            vk = orig_unlock(*args, **kwargs)
            sync_session._clear_vault_cache()
            set_setting("sync_vault_secret_enc", "")
            return vk

        with mock.patch("backend.api.sync_routes.unlock_vault", side_effect=lock_during_unlock):
            r_unl = self.client.post(
                "/api/sync-enc/unlock",
                json={"secret_value": rk, "remember_local": True},
                headers=self.headers,
            )
        self.assertEqual(r_unl.status_code, 409)
        self.assertEqual(get_setting("sync_vault_secret_enc"), "")

        # /link: se /lock incrementa epoch durante unlock_vault -> 409 e local_sync_state/DPAPI invariati
        set_paths(self.pc2_paths)
        init_db()
        self.client.post("/api/sync-enc/folder", json={"sync_enc_folder": str(enc_dir)}, headers=self.headers)
        set_setting("sync_vault_id", "old-vault-keep")
        with mock.patch("backend.api.sync_routes.unlock_vault", side_effect=lock_during_unlock):
            r_link = self.client.post(
                "/api/sync-enc/link",
                json={"secret_value": rk, "acknowledge_loss": True, "remember_local": True, "reset_local_link": True},
                headers=self.headers,
            )
        self.assertEqual(r_link.status_code, 409)
        self.assertEqual(get_setting("sync_vault_id"), "old-vault-keep")
        self.assertEqual(get_setting("sync_vault_secret_enc"), "")

        # /rotate: se la cache viene svuotata subito dopo _resolve_unlocked_key -> 409 e nessuna rotazione
        set_paths(self.pc1_paths)
        sync_session._clear_vault_cache()
        self.assertEqual(
            self.client.post("/api/sync-enc/unlock", json={"secret_value": rk, "remember_local": True}, headers=self.headers).status_code,
            200,
        )
        orig_resolve = sync_routes._resolve_unlocked_key

        def clear_after_resolve(*args, **kwargs):
            res = orig_resolve(*args, **kwargs)
            sync_session._clear_vault_cache()
            return res

        vault_file = enc_dir / "sync_vault.json"
        vault_bytes_before = vault_file.read_bytes()
        with mock.patch("backend.api.sync_routes._resolve_unlocked_key", side_effect=clear_after_resolve):
            with mock.patch("backend.api.sync_routes.rotate_vault_secret") as m_rot:
                r_rot = self.client.post(
                    "/api/sync-enc/rotate",
                    json={"new_kdf_mode": "RECOVERY_KEY_256", "acknowledge_loss": True, "remember_local": True},
                    headers=self.headers,
                )
        self.assertEqual(r_rot.status_code, 409)
        self.assertEqual(m_rot.call_count, 0)
        self.assertEqual(vault_file.read_bytes(), vault_bytes_before)

        # /rotate: se /lock(forget_local=True) arriva durante rotate_vault_secret -> DPAPI non viene sovrascritto
        sync_session._clear_vault_cache()
        self.assertEqual(
            self.client.post("/api/sync-enc/unlock", json={"secret_value": rk, "remember_local": True}, headers=self.headers).status_code,
            200,
        )
        orig_rotate = sync_routes.rotate_vault_secret

        def lock_during_rotate(*args, **kwargs):
            out = orig_rotate(*args, **kwargs)
            sync_session._clear_vault_cache()
            set_setting("sync_vault_secret_enc", "")
            return out

        with mock.patch("backend.api.sync_routes.rotate_vault_secret", side_effect=lock_during_rotate):
            r_rot_race = self.client.post(
                "/api/sync-enc/rotate",
                json={"new_kdf_mode": "RECOVERY_KEY_256", "acknowledge_loss": True, "remember_local": True},
                headers=self.headers,
            )
        self.assertEqual(r_rot_race.status_code, 200)
        self.assertFalse(r_rot_race.json()["dpapi_saved"])
        self.assertIn("stato locale è cambiato", r_rot_race.json()["warning"])
        self.assertEqual(get_setting("sync_vault_secret_enc"), "")

        # /init: se save_local_sync_state fallisce o applied=False, restituisce SEMPRE recovery_key con warning
        import sqlite3

        enc_dir_init_warn = Path(self._tmp.name) / "cloud_enc_nb2_init_warn_DEV"
        self.client.post("/api/sync-enc/folder", json={"sync_enc_folder": str(enc_dir_init_warn)}, headers=self.headers)
        with mock.patch("backend.api.sync_routes.save_local_sync_state", side_effect=sqlite3.OperationalError("db busy")):
            r_init_db_err = self.client.post(
                "/api/sync-enc/init",
                json={"kdf_mode": "RECOVERY_KEY_256", "acknowledge_loss": True, "remember_local": False, "reset_local_link": True},
                headers=self.headers,
            )
        self.assertEqual(r_init_db_err.status_code, 200)
        self.assertTrue(r_init_db_err.json()["recovery_key"])
        self.assertIn("stato locale DB fallito", r_init_db_err.json()["warning"])

        enc_dir_init_epoch = Path(self._tmp.name) / "cloud_enc_nb2_init_epoch_DEV"
        self.client.post("/api/sync-enc/folder", json={"sync_enc_folder": str(enc_dir_init_epoch)}, headers=self.headers)
        with mock.patch.object(sync_session, "run_if_cache_unchanged", return_value=(False, None)):
            r_init_unapplied = self.client.post(
                "/api/sync-enc/init",
                json={"kdf_mode": "RECOVERY_KEY_256", "acknowledge_loss": True, "remember_local": True},
                headers=self.headers,
            )
        self.assertEqual(r_init_unapplied.status_code, 200)
        self.assertTrue(r_init_unapplied.json()["recovery_key"])
        self.assertFalse(r_init_unapplied.json()["dpapi_saved"])
        self.assertIn("cambiata durante l'inizializzazione", r_init_unapplied.json()["warning"])
