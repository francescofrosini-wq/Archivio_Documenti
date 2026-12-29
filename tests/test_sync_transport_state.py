"""Test automatici trasporto atomico, db_content_hash, 5 stati e Sync cifrato E2E tra 2 PC."""

import io
import json
import os
import sqlite3
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from pypdf import PdfWriter

from backend.config import APP_ID, DataPaths, get_env, get_paths, get_port, set_paths
from backend.domain.rules_engine import create_rule
from backend.domain.smart_merge import save_extracted_document
from backend.storage.database import add_log, get_document_detail, get_setting, init_db, set_setting
from backend.storage.file_archive import archive_document_file, resolve_archived_path
from backend.storage.secrets_dpapi import LOCAL_ONLY_SETTING_KEYS, get_effective_api_key, set_api_key_in_db
from backend.storage.sync.crypto import KDF_MODE_ARGON2ID, KDF_MODE_RECOVERY, create_vault, unlock_vault
from backend.storage.sync.manager import (
    check_encrypted_sync_status,
    export_encrypted_snapshot,
    garbage_collect_blobs,
    import_encrypted_snapshot,
    rotate_vault_secret,
)
from backend.storage.sync.state import (
    STATE_ALIGNED,
    STATE_CONFLICT,
    STATE_INCOMPATIBLE,
    STATE_PULL_AVAILABLE,
    STATE_PUSH_AVAILABLE,
    LocalSyncState,
    compute_db_content_hash,
    evaluate_alignment,
    normalize_archive_rel_path,
)
from backend.storage.sync.transport import (
    BLOBS_DIRNAME,
    MANIFEST_FILENAME,
    SNAPSHOT_FILENAME,
    FolderTransport,
    TransportError,
    atomic_replace_with_retry,
    format_history_id,
    history_object_id,
)


def _blank_pdf(label: str = "A") -> bytes:
    w = PdfWriter()
    w.add_blank_page(width=595, height=842)
    w.add_metadata({"/Title": label})
    buf = io.BytesIO()
    w.write(buf)
    return buf.getvalue()


class TestConfigAndTransport(unittest.TestCase):
    def test_get_env_and_port_guards(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            dev_p = DataPaths.from_root(Path(td) / "ArchivioDocumentiPro_DEV")
            prod_p = DataPaths.from_root(Path(td) / "ArchivioDocumentiPro")
            with mock.patch.dict(os.environ, {"ARCHIVIO_ENV": "", "ARCHIVIO_PORT": "8766"}, clear=False):
                self.assertEqual(get_env(dev_p), "DEV")
                self.assertEqual(get_env(prod_p), "PROD")
                self.assertEqual(get_port(), 8766)
            with mock.patch.dict(os.environ, {"ARCHIVIO_ENV": "PROD"}, clear=False):
                with self.assertRaises(ValueError):
                    get_env(dev_p)
            with mock.patch.dict(os.environ, {"ARCHIVIO_ENV": "DEV"}, clear=False):
                with self.assertRaises(ValueError):
                    get_env(prod_p)
            with mock.patch.dict(os.environ, {"ARCHIVIO_PORT": "99999"}, clear=False):
                with self.assertRaises(ValueError):
                    get_port()

    def test_transport_path_traversal_and_atomic_retry(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tr = FolderTransport(Path(td) / "sync", device_id="PC-CASA")
            with self.assertRaises(TransportError):
                tr.delete_blob("../escape")
            self.assertEqual(tr.list_history(), [])
            with self.assertRaises(TransportError):
                tr.archive_snapshot_history("../escape", Path(td) / "nope.enc")

            # history/ ordinata per revisione (immune da mtime invertiti di Dropbox)
            sample = Path(td) / "s.enc"
            sample.write_bytes(b"snap")
            h1 = format_history_id(1, "snap-0001-aaaa")
            h2 = format_history_id(2, "snap-0002-bbbb")
            h3 = format_history_id(3, "snap-0003-cccc")
            tr.archive_snapshot_history(h1, sample)
            tr.archive_snapshot_history(h2, sample)
            tr.archive_snapshot_history(h3, sample)
            # Inverti mtime: h1 sembra il più nuovo su disco, ma h3 deve restare primo!
            now = time.time()
            os.utime(tr.history_dir / f"{h1}.enc", (now + 1000, now + 1000))
            os.utime(tr.history_dir / f"{h3}.enc", (now - 1000, now - 1000))
            self.assertEqual(tr.list_history(), [h3, h2, h1])
            self.assertEqual(history_object_id(h3), "snap-0003-cccc")
            pruned = tr.prune_history(keep=2)
            self.assertEqual(pruned, [h1])
            self.assertEqual(tr.list_history(), [h3, h2])
            # Verifica anche oltre 999999 revisioni (7+ cifre)
            h_big = format_history_id(1000000, "snap-1000000-zz")
            tr.archive_snapshot_history(h_big, sample)
            self.assertEqual(tr.list_history()[0], h_big)
            self.assertEqual(history_object_id(h_big), "snap-1000000-zz")

            # Retry su PermissionError transitorio Windows/Dropbox
            src = Path(td) / "a.tmp"
            dst = Path(td) / "b.bin"
            src.write_bytes(b"ok")
            calls = {"n": 0}
            real_replace = os.replace

            def flaky_replace(a: str, b: str) -> None:
                calls["n"] += 1
                if calls["n"] < 3:
                    raise PermissionError("locked by dropbox")
                real_replace(a, b)

            with mock.patch("backend.storage.sync.transport.os.replace", side_effect=flaky_replace):
                atomic_replace_with_retry(src, dst, max_attempts=5, base_delay=0.001)
            self.assertEqual(calls["n"], 3)
            self.assertEqual(dst.read_bytes(), b"ok")

            # Pulizia .tmp orfani vecchi ma non recenti
            old_tmp = tr.root_dir / ".old.PC.11111111.tmp"
            new_tmp = tr.root_dir / ".new.PC.22222222.tmp"
            tr.root_dir.mkdir(parents=True, exist_ok=True)
            old_tmp.write_bytes(b"x")
            new_tmp.write_bytes(b"y")
            old_time = time.time() - 7200
            os.utime(old_tmp, (old_time, old_time))
            removed = tr.cleanup_stale_tmp(max_age_seconds=3600)
            self.assertEqual(removed, [old_tmp.name])
            self.assertFalse(old_tmp.exists())
            self.assertTrue(new_tmp.exists())

    def test_read_vault_and_manifest_size_limits(self) -> None:
        from backend.storage.sync.transport import MAX_MANIFEST_JSON_BYTES, MAX_VAULT_JSON_BYTES, VAULT_FILENAME

        with tempfile.TemporaryDirectory() as td:
            tr = FolderTransport(Path(td) / "sync", device_id="PC-CASA")
            tr.root_dir.mkdir(parents=True, exist_ok=True)
            (tr.root_dir / VAULT_FILENAME).write_bytes(b" " * (MAX_VAULT_JSON_BYTES + 10))
            with self.assertRaises(TransportError):
                tr.read_vault()
            (tr.root_dir / MANIFEST_FILENAME).write_bytes(b" " * (MAX_MANIFEST_JSON_BYTES + 10))
            with self.assertRaises(TransportError):
                tr.read_manifest()


class TestAlignmentStates(unittest.TestCase):
    def test_five_alignment_states_and_dirty_same_snapshot(self) -> None:
        base_manifest = {
            "env": "DEV",
            "schema_version": 6,
            "snapshot_id": "snap-1",
            "parent_snapshot_id": None,
            "revision": 1,
            "db_content_hash": "h1",
        }
        # Allineato
        r1 = evaluate_alignment(
            local_state=LocalSyncState(last_snapshot_id="snap-1", last_revision=1, last_db_content_hash="h1"),
            local_content_hash="h1",
            local_schema_version=6,
            local_env="DEV",
            remote_manifest=base_manifest,
        )
        self.assertEqual(r1.state, STATE_ALIGNED)

        # Stesso snapshot_id MA modifica locale -> deve essere DA_INVIARE (non ALLINEATO!)
        r2 = evaluate_alignment(
            local_state=LocalSyncState(last_snapshot_id="snap-1", last_revision=1, last_db_content_hash="h1"),
            local_content_hash="h2-locale",
            local_schema_version=6,
            local_env="DEV",
            remote_manifest=base_manifest,
        )
        self.assertEqual(r2.state, STATE_PUSH_AVAILABLE)

        # Aggiornamento remoto pulito
        m2 = dict(base_manifest, snapshot_id="snap-2", parent_snapshot_id="snap-1", revision=2, db_content_hash="h2")
        r3 = evaluate_alignment(
            local_state=LocalSyncState(last_snapshot_id="snap-1", last_revision=1, last_db_content_hash="h1"),
            local_content_hash="h1",
            local_schema_version=6,
            local_env="DEV",
            remote_manifest=m2,
        )
        self.assertEqual(r3.state, STATE_PULL_AVAILABLE)

        # Conflitto reale (entrambi modificati)
        r4 = evaluate_alignment(
            local_state=LocalSyncState(last_snapshot_id="snap-1", last_revision=1, last_db_content_hash="h1"),
            local_content_hash="h-local",
            local_schema_version=6,
            local_env="DEV",
            remote_manifest=m2,
        )
        self.assertEqual(r4.state, STATE_CONFLICT)

        # Rollback remoto bloccato
        r5 = evaluate_alignment(
            local_state=LocalSyncState(last_snapshot_id="snap-2", last_revision=2, last_db_content_hash="h2"),
            local_content_hash="h2",
            local_schema_version=6,
            local_env="DEV",
            remote_manifest=base_manifest,
        )
        self.assertEqual(r5.state, STATE_INCOMPATIBLE)

        # Schema remoto più recente bloccato
        r6 = evaluate_alignment(
            local_state=LocalSyncState(),
            local_content_hash="h1",
            local_schema_version=6,
            local_env="DEV",
            remote_manifest=dict(base_manifest, schema_version=99),
        )
        self.assertEqual(r6.state, STATE_INCOMPATIBLE)

    def test_vault_id_mismatch_blocks_as_incompatible(self) -> None:
        for rev in (1, 99):
            res = evaluate_alignment(
                local_state=LocalSyncState(
                    vault_id="vault-AAA",
                    last_snapshot_id="snap-5",
                    last_revision=5,
                    last_db_content_hash="h5",
                ),
                local_content_hash="h5",
                local_schema_version=6,
                local_env="DEV",
                remote_manifest={
                    "env": "DEV",
                    "vault_id": "vault-BBB",
                    "schema_version": 6,
                    "snapshot_id": "snap-new",
                    "parent_snapshot_id": None,
                    "revision": rev,
                    "db_content_hash": "h-new",
                },
            )
            self.assertEqual(res.state, STATE_INCOMPATIBLE)
            self.assertIn("vault remoto", res.message.lower())

    def test_unlinked_empty_pc_requires_initial_link_and_invalid_manifest_ints_blocked(self) -> None:
        # PC2 mai agganciato (last_snapshot_id="") con hash IDENTICO al remoto (es. DB vuoto rev #1)
        res_link = evaluate_alignment(
            local_state=LocalSyncState(),
            local_content_hash="h-empty",
            local_schema_version=6,
            local_env="DEV",
            remote_manifest={
                "env": "DEV",
                "vault_id": "vault-1",
                "schema_version": 6,
                "snapshot_id": "snap-1",
                "parent_snapshot_id": None,
                "revision": 1,
                "db_content_hash": "h-empty",
            },
        )
        self.assertEqual(res_link.state, STATE_PULL_AVAILABLE)
        self.assertIn("collegamento iniziale", res_link.message.lower())

        # revision / schema_version non interi, bool o negativi -> STATE_INCOMPATIBLE senza crash
        for bad_rev in ("abc", -1, 0, True):
            r_bad = evaluate_alignment(
                local_state=LocalSyncState(),
                local_content_hash="h1",
                local_schema_version=6,
                local_env="DEV",
                remote_manifest={
                    "env": "DEV", "schema_version": 6, "snapshot_id": "s1",
                    "parent_snapshot_id": None, "revision": bad_rev, "db_content_hash": "h1",
                },
            )
            self.assertEqual(r_bad.state, STATE_INCOMPATIBLE)
        for bad_schema in ("six", 0, -2, False):
            r_bad_s = evaluate_alignment(
                local_state=LocalSyncState(),
                local_content_hash="h1",
                local_schema_version=6,
                local_env="DEV",
                remote_manifest={
                    "env": "DEV", "schema_version": bad_schema, "snapshot_id": "s1",
                    "parent_snapshot_id": None, "revision": 1, "db_content_hash": "h1",
                },
            )
            self.assertEqual(r_bad_s.state, STATE_INCOMPATIBLE)


class TestEncryptedSyncEndToEnd(unittest.TestCase):
    def setUp(self) -> None:
        self._orig_paths = get_paths()
        self._tmp = tempfile.TemporaryDirectory(prefix="archivio_enc_sync_")
        root = Path(self._tmp.name)
        self.pc1_paths = DataPaths.from_root(root / "pc1_DEV")
        self.pc2_paths = DataPaths.from_root(root / "pc2_DEV")
        self.sync_dir = root / "cloud_DEV"
        self.transport_pc1 = FolderTransport(self.sync_dir, device_id="PC-CASA")
        self.transport_pc2 = FolderTransport(self.sync_dir, device_id="PC-UFFICIO")

    def tearDown(self) -> None:
        set_paths(self._orig_paths)
        self._tmp.cleanup()

    def _add_sample_doc(self, paths: DataPaths, numero: str, label: str = "A") -> int:
        src = paths.data_root / f"doc_{numero}.pdf"
        src.write_bytes(_blank_pdf(label))
        arch = archive_document_file(src, "COMOLI", numero, 2026, 12, "DDT")
        doc_id, _, _ = save_extracted_document(
            fornitore="COMOLI FERRARI",
            destinatario_nome="CLIENTE SRL",
            destinatario_piva="01234567890",
            tipo_documento="DDT",
            numero_ddt=numero,
            data_ddt="2026-12-20",
            pdf_path=str(arch),
            pdf_sha256=f"sha_{numero}",
            totale_dichiarato=100.0,
            imponibile=100.0,
            iva_importo=22.0,
            totale_ivato=122.0,
            data_scadenza=None,
            riferimenti_ddt=None,
            ddt_cieco=False,
            modello_ai="test",
            righe_in=[{"codice_articolo": "X1", "descrizione": "CAVO", "quantita": 2, "prezzo_unitario": 50.0, "importo_calcolato": 100.0}],
            extracted_text=f"Documento di Trasporto {numero}",
        )
        return doc_id

    def test_db_content_hash_ignores_logs_local_settings_and_absolute_path(self) -> None:
        self.assertEqual(
            normalize_archive_rel_path(r"C:\Users\Casa\AppData\Local\ArchivioDocumentiPro_DEV\archivio_documenti\DDT\2026\12\A.pdf"),
            "DDT/2026/12/A.pdf",
        )
        self.assertEqual(
            normalize_archive_rel_path(r"C:\Users\Ufficio\AppData\Local\ArchivioDocumentiPro\archivio_documenti\DDT\2026\12\A.pdf"),
            "DDT/2026/12/A.pdf",
        )
        set_paths(self.pc1_paths)
        init_db()
        self._add_sample_doc(self.pc1_paths, "1001")
        h_before = compute_db_content_hash(self.pc1_paths.db_path)

        # Operazioni locali rumorose non devono alterare db_content_hash
        add_log("INFO", "TEST", "messaggio diagnostico")
        set_setting("sync_last_revision", "99")
        set_setting("gemini_api_key_enc", "dpapi:FAKE")
        h_after = compute_db_content_hash(self.pc1_paths.db_path)
        self.assertEqual(h_before, h_after)

    def test_full_two_pc_encrypted_roundtrip_anti_rollback_gc_and_rotation(self) -> None:
        vault, vk, _rk = create_vault(app_id=APP_ID, env="DEV", kdf_mode=KDF_MODE_RECOVERY)
        self.transport_pc1.write_vault(vault)

        # --- PC 1: popola dati, segreti DPAPI ed esporta revisione #1 ---
        set_paths(self.pc1_paths)
        init_db()
        set_api_key_in_db("PC1-SUPER-SECRET-KEY")
        set_setting("sync_vault_secret_enc", "dpapi:PC1-VAULT-SECRET")
        create_rule({"nome": "Regola PC1", "pattern_match": "XYZ", "azione_tipo": "SET_TIPO_DOCUMENTO", "azione_valore": "FATTURA"})
        doc_id_1 = self._add_sample_doc(self.pc1_paths, "26001", "DOC1")

        exp1 = export_encrypted_snapshot(self.transport_pc1, vk, device_id="PC-CASA", env="DEV")
        self.assertTrue(exp1["ok"], exp1["message"])
        self.assertEqual(exp1["revision"], 1)
        self.assertEqual(exp1["uploaded_blobs"], 1)

        # Nessun dato aziendale o segreto in chiaro nella cartella Sync
        manifest_txt = (self.sync_dir / MANIFEST_FILENAME).read_text(encoding="utf-8")
        self.assertNotIn("COMOLI", manifest_txt)
        self.assertNotIn("PC1-SUPER-SECRET-KEY", manifest_txt)
        snap_raw = (self.sync_dir / SNAPSHOT_FILENAME).read_bytes()
        self.assertNotIn(b"COMOLI", snap_raw)
        self.assertNotIn(b"PC1-SUPER-SECRET-KEY", snap_raw)

        # Salva copia della coppia v1 per simulare un attacco rollback più avanti
        v1_manifest = (self.sync_dir / MANIFEST_FILENAME).read_bytes()
        v1_snap = (self.sync_dir / SNAPSHOT_FILENAME).read_bytes()

        # --- PC 2: importa revisione #1 preservando propri segreti ---
        set_paths(self.pc2_paths)
        init_db()
        set_api_key_in_db("PC2-LOCAL-KEY")
        st_pc2 = check_encrypted_sync_status(self.transport_pc2, vk, device_id="PC-UFFICIO", env="DEV")
        self.assertEqual(st_pc2["state"], STATE_PULL_AVAILABLE)

        imp1 = import_encrypted_snapshot(self.transport_pc2, vk, device_id="PC-UFFICIO", env="DEV")
        self.assertTrue(imp1["ok"], imp1["message"])
        self.assertEqual(imp1["revision"], 1)
        self.assertEqual(imp1["restored_files"], 1)
        self.assertEqual(get_effective_api_key()[0], "PC2-LOCAL-KEY")
        self.assertEqual(get_setting("sync_vault_secret_enc"), "")
        doc2 = get_document_detail(doc_id_1)
        self.assertIsNotNone(doc2)
        self.assertTrue(resolve_archived_path(doc2["pdf_path"]).exists())

        # Subito dopo import, lo stato su PC2 è ALLINEATO (anche con pdf_path assoluto diverso!)
        st_aligned = check_encrypted_sync_status(self.transport_pc2, vk, device_id="PC-UFFICIO", env="DEV")
        self.assertEqual(st_aligned["state"], STATE_ALIGNED, st_aligned["message"])

        # Verifica zero chiavi LOCAL_ONLY nel DB esportato (test su backup/snapshot via ri-export)
        set_paths(self.pc2_paths)
        self._add_sample_doc(self.pc2_paths, "26002", "DOC2")
        exp2 = export_encrypted_snapshot(self.transport_pc2, vk, device_id="PC-UFFICIO", env="DEV")
        self.assertTrue(exp2["ok"], exp2["message"])
        self.assertEqual(exp2["revision"], 2)
        v2_manifest = (self.sync_dir / MANIFEST_FILENAME).read_bytes()
        v2_snap = (self.sync_dir / SNAPSHOT_FILENAME).read_bytes()

        # --- Test anti-rollback: riposiziona vecchia coppia v1 (manifest+snapshot coerenti tra loro) ---
        (self.sync_dir / MANIFEST_FILENAME).write_bytes(v1_manifest)
        (self.sync_dir / SNAPSHOT_FILENAME).write_bytes(v1_snap)
        rb_res = import_encrypted_snapshot(self.transport_pc2, vk, device_id="PC-UFFICIO", env="DEV")
        self.assertFalse(rb_res["ok"])
        self.assertEqual(rb_res["state"], STATE_INCOMPATIBLE)
        # Anche l'export resta bloccato finché la cartella remota mostra un rollback non risolto
        rb_exp = export_encrypted_snapshot(self.transport_pc2, vk, device_id="PC-UFFICIO", env="DEV", force_on_conflict=True)
        self.assertFalse(rb_exp["ok"])
        self.assertEqual(rb_exp["state"], STATE_INCOMPATIBLE)

        # Ripristina v2 valida, poi verifica export rev #3 e manomissione manifest_mac
        (self.sync_dir / MANIFEST_FILENAME).write_bytes(v2_manifest)
        (self.sync_dir / SNAPSHOT_FILENAME).write_bytes(v2_snap)
        exp3 = export_encrypted_snapshot(self.transport_pc2, vk, device_id="PC-UFFICIO", env="DEV", force_on_conflict=True)
        self.assertTrue(exp3["ok"], exp3["message"])
        self.assertEqual(exp3["revision"], 3)
        bad_m = json.loads((self.sync_dir / MANIFEST_FILENAME).read_text(encoding="utf-8"))
        bad_m["blobs_count"] = 999
        (self.sync_dir / MANIFEST_FILENAME).write_text(json.dumps(bad_m), encoding="utf-8")
        st_bad = check_encrypted_sync_status(self.transport_pc1, vk, device_id="PC-CASA", env="DEV")
        self.assertEqual(st_bad["state"], STATE_INCOMPATIBLE)

        bad_m_restore = export_encrypted_snapshot(self.transport_pc2, vk, device_id="PC-UFFICIO", env="DEV", force_on_conflict=True)
        self.assertFalse(bad_m_restore["ok"])

        # Test GC e rotazione chiave su vault pulito
        orphan_id = "f" * 64
        orphan_path = self.sync_dir / BLOBS_DIRNAME / f"{orphan_id}.enc"
        orphan_path.write_bytes(b"fake-orphan")
        # Con min_age_seconds default (24h), il blob appena creato viene saltato dalla GC
        v2_vault, vk2, _ = create_vault(app_id=APP_ID, env="DEV", kdf_mode=KDF_MODE_RECOVERY)
        tr_gc = FolderTransport(Path(self._tmp.name) / "gc_DEV", device_id="PC-CASA")
        tr_gc.write_vault(v2_vault)
        gc_res = export_encrypted_snapshot(tr_gc, vk2, device_id="PC-CASA", env="DEV", force_on_conflict=True)
        self.assertTrue(gc_res["ok"])
        gc_orphan = tr_gc.root_dir / BLOBS_DIRNAME / f"{orphan_id}.enc"
        gc_orphan.write_bytes(b"orphan")
        dry_recent = garbage_collect_blobs(tr_gc, vk2, env="DEV", dry_run=True, min_age_seconds=86400)
        self.assertEqual(dry_recent["orphans"], [])
        self.assertEqual(dry_recent["skipped_recent"], [orphan_id])

        # Invecchia l'orfano: dry_run lo elenca ma non lo cancella
        old_t = time.time() - 90000
        os.utime(gc_orphan, (old_t, old_t))
        dry_old = garbage_collect_blobs(tr_gc, vk2, env="DEV", dry_run=True, min_age_seconds=86400)
        self.assertEqual(dry_old["orphans"], [orphan_id])
        self.assertTrue(gc_orphan.exists())
        real_gc = garbage_collect_blobs(tr_gc, vk2, env="DEV", dry_run=False, min_age_seconds=86400)
        self.assertEqual(real_gc["deleted"], [orphan_id])
        self.assertFalse(gc_orphan.exists())

        # Rotazione chiave senza ricifrare i blob
        new_pass = "treno-mare-vento-pineta-stella-2026"
        rot_vault, _ = rotate_vault_secret(tr_gc, vk2, new_kdf_mode=KDF_MODE_ARGON2ID, new_secret_value=new_pass, env="DEV")
        unlocked_vk2 = unlock_vault(rot_vault, new_pass, expected_app_id=APP_ID, expected_env="DEV")
        self.assertEqual(unlocked_vk2, vk2)
        self.assertEqual(
            check_encrypted_sync_status(tr_gc, unlocked_vk2, device_id="PC-CASA", env="DEV")["state"],
            STATE_ALIGNED,
        )

    def test_sanitized_snapshot_contains_zero_local_only_keys(self) -> None:
        set_paths(self.pc1_paths)
        init_db()
        for k in LOCAL_ONLY_SETTING_KEYS:
            set_setting(k, f"VAL_{k}")
        from backend.storage.sync.bundle import create_sanitized_db_bytes

        db_bytes = create_sanitized_db_bytes(self.pc1_paths.db_path)
        tmp_db = self.pc1_paths.data_root / "check_clean.db"
        tmp_db.write_bytes(db_bytes)
        conn = sqlite3.connect(str(tmp_db))
        try:
            keys = {r[0] for r in conn.execute("SELECT chiave FROM impostazioni").fetchall()}
        finally:
            conn.close()
        for forbidden in LOCAL_ONLY_SETTING_KEYS:
            self.assertNotIn(forbidden, keys)
            self.assertNotIn(f"VAL_{forbidden}".encode("utf-8"), db_bytes)

    def test_import_with_local_rule_reports_push_available_and_missing_file_warning(self) -> None:
        vault, vk, _rk = create_vault(app_id=APP_ID, env="DEV", kdf_mode=KDF_MODE_RECOVERY)
        self.transport_pc1.write_vault(vault)

        set_paths(self.pc1_paths)
        init_db()
        doc_id = self._add_sample_doc(self.pc1_paths, "26901", "MISS")
        # Simula PDF mancante su disco locale: export deve avvisare esplicitamente nel messaggio
        conn = sqlite3.connect(str(self.pc1_paths.db_path))
        try:
            row = conn.execute("SELECT pdf_path FROM documenti WHERE id = ?", (doc_id,)).fetchone()
            Path(row[0]).unlink()
        finally:
            conn.close()
        exp = export_encrypted_snapshot(self.transport_pc1, vk, device_id="PC-CASA", env="DEV")
        self.assertTrue(exp["ok"])
        self.assertEqual(len(exp["missing_files"]), 1)
        self.assertIn("ATTENZIONE", exp["message"])

        # PC2 ha una regola locale non presente sul remoto -> dopo import lo stato deve essere DA_INVIARE
        set_paths(self.pc2_paths)
        init_db()
        create_rule({"nome": "Regola solo PC2", "pattern_match": "SOLO_PC2", "azione_tipo": "SET_TIPO_DOCUMENTO", "azione_valore": "FATTURA"})
        imp = import_encrypted_snapshot(self.transport_pc2, vk, device_id="PC-UFFICIO", env="DEV")
        self.assertTrue(imp["ok"], imp["message"])
        self.assertEqual(imp["rules_preserved"], 1)
        self.assertEqual(imp["state"], STATE_PUSH_AVAILABLE)
        self.assertIn("modifiche locali preservate", imp["message"])

    def test_allow_rollback_never_bypasses_future_schema_and_zip_dup_rejected(self) -> None:
        import zipfile
        from backend.storage.sync.bundle import BUNDLE_DB_NAME, BUNDLE_META_NAME, unpack_snapshot_bundle
        from backend.storage.sync.crypto import IntegrityError, compute_manifest_mac

        # ZIP con entry duplicate rifiutato
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, mode="w") as zf:
            zf.writestr(BUNDLE_META_NAME, "{}")
            zf.writestr(BUNDLE_DB_NAME, b"1")
            zf.writestr(BUNDLE_DB_NAME, b"2")
        with self.assertRaises(IntegrityError):
            unpack_snapshot_bundle(buf.getvalue())

        # allow_rollback=True NON deve aggirare schema_version > SCHEMA_VERSION
        vault, vk, _rk = create_vault(app_id=APP_ID, env="DEV", kdf_mode=KDF_MODE_RECOVERY)
        self.transport_pc1.write_vault(vault)
        set_paths(self.pc1_paths)
        init_db()
        set_setting("sync_last_revision", "5")
        bad_snap = self.pc1_paths.data_root / "fake.enc"
        bad_snap.write_bytes(b"fake")
        self.transport_pc1.write_snapshot(bad_snap)
        m = {
            "manifest_version": 1, "app_id": APP_ID, "app_version": "9.9.9",
            "schema_version": 99, "env": "DEV", "vault_id": vault["vault_id"],
            "device_id": "PC-X", "snapshot_id": "snap-future-1", "parent_snapshot_id": None,
            "revision": 1, "created_at_utc": "2026-12-29T00:00:00Z",
            "snapshot_sha256": "0" * 64, "db_content_hash": "0" * 64, "blobs_count": 0,
        }
        m["manifest_mac"] = compute_manifest_mac(m, vk)
        self.transport_pc1.write_manifest(m)
        res = import_encrypted_snapshot(self.transport_pc1, vk, device_id="PC-CASA", env="DEV", allow_rollback=True)
        self.assertFalse(res["ok"])
        self.assertEqual(res["state"], STATE_INCOMPATIBLE)
        self.assertIn("schema più recente", res["message"])

    def test_uri_special_chars_and_extra_json_canonicalization(self) -> None:
        special_paths = DataPaths.from_root(Path(self._tmp.name) / "pc_#1_%20_DEV")
        set_paths(special_paths)
        init_db()
        doc_id = self._add_sample_doc(special_paths, "3001", "URI")
        conn = sqlite3.connect(str(special_paths.db_path))
        try:
            conn.execute(
                "UPDATE documenti SET extra_json = ? WHERE id = ?",
                ('{"z": 2, "a": 1}', doc_id),
            )
            conn.commit()
        finally:
            conn.close()
        h1 = compute_db_content_hash(special_paths.db_path)
        conn = sqlite3.connect(str(special_paths.db_path))
        try:
            conn.execute(
                "UPDATE documenti SET extra_json = ? WHERE id = ?",
                ('{"a": 1, "z": 2}', doc_id),
            )
            conn.commit()
        finally:
            conn.close()
        h2 = compute_db_content_hash(special_paths.db_path)
        self.assertEqual(h1, h2)

    def test_import_validation_and_staging_failure_preserves_live_file(self) -> None:
        from backend.storage.sync.bundle import create_sanitized_db_and_hash, pack_snapshot_bundle
        from backend.storage.sync.crypto import compute_blob_id, compute_manifest_mac, encrypt_bytes
        from backend.version import APP_VERSION, SCHEMA_VERSION

        vault, vk, _rk = create_vault(app_id=APP_ID, env="DEV", kdf_mode=KDF_MODE_RECOVERY)
        self.transport_pc1.write_vault(vault)

        def _publish_custom(snapshot_id: str, meta_override: dict, manifest_override: dict | None = None) -> None:
            db_bytes, db_hash = create_sanitized_db_and_hash(self.pc1_paths.db_path)
            meta = {
                "app_id": APP_ID, "app_version": APP_VERSION, "schema_version": SCHEMA_VERSION,
                "env": "DEV", "vault_id": vault["vault_id"], "snapshot_id": snapshot_id,
                "parent_snapshot_id": None, "revision": 1, "db_content_hash": db_hash,
                "created_at_utc": "2026-12-29T10:00:00Z", "files": [],
            }
            meta.update(meta_override)
            enc = encrypt_bytes(
                pack_snapshot_bundle(meta, db_bytes), vk,
                app_id=APP_ID, env="DEV", vault_id=vault["vault_id"], kind="snapshot", object_id=snapshot_id,
            )
            snap_p = self.pc1_paths.data_root / f"{snapshot_id}.enc"
            snap_p.write_bytes(enc)
            self.transport_pc1.write_snapshot(snap_p)
            import hashlib
            m = {
                "manifest_version": 1, "app_id": APP_ID, "app_version": APP_VERSION,
                "schema_version": SCHEMA_VERSION, "env": "DEV", "vault_id": vault["vault_id"],
                "device_id": "PC-CASA", "snapshot_id": snapshot_id, "parent_snapshot_id": None,
                "revision": 1, "created_at_utc": "2026-12-29T10:00:00Z",
                "snapshot_sha256": hashlib.sha256(enc).hexdigest(),
                "db_content_hash": db_hash, "blobs_count": len(meta.get("files") or []),
            }
            if manifest_override:
                m.update(manifest_override)
            m["manifest_mac"] = compute_manifest_mac(m, vk)
            self.transport_pc1.write_manifest(m)

        set_paths(self.pc1_paths)
        init_db()
        set_paths(self.pc2_paths)
        init_db()

        # 1) schema_version divergente tra manifest e sync_meta -> rifiutato
        _publish_custom("snap-bad-schema-1", {"schema_version": SCHEMA_VERSION + 5})
        r_schema = import_encrypted_snapshot(self.transport_pc2, vk, device_id="PC-UFFICIO", env="DEV")
        self.assertFalse(r_schema["ok"])
        self.assertEqual(r_schema["state"], STATE_INCOMPATIBLE)

        # 2) blobs_count incoerente -> rifiutato
        _publish_custom("snap-bad-count-1", {}, {"blobs_count": 3})
        r_cnt = import_encrypted_snapshot(self.transport_pc2, vk, device_id="PC-UFFICIO", env="DEV")
        self.assertFalse(r_cnt["ok"])
        self.assertEqual(r_cnt["state"], STATE_INCOMPATIBLE)

        # 3) rel_path con '..' -> rifiutato
        fake_sha = "1" * 64
        _publish_custom(
            "snap-bad-rel-1",
            {"files": [{"rel_path": "../evil.pdf", "plaintext_sha256": fake_sha, "blob_id": compute_blob_id(vk, fake_sha), "size_bytes": 1}]},
        )
        r_rel = import_encrypted_snapshot(self.transport_pc2, vk, device_id="PC-UFFICIO", env="DEV")
        self.assertFalse(r_rel["ok"])
        self.assertEqual(r_rel["state"], STATE_INCOMPATIBLE)

        # 4) Directory in conflitto con target rel_path -> rifiutato senza crash
        conflict_dir = self.pc2_paths.archive_dir / "DDT" / "2026" / "12" / "DIRCONFLICT.pdf"
        conflict_dir.mkdir(parents=True, exist_ok=True)
        _publish_custom(
            "snap-dir-conflict-1",
            {"files": [{"rel_path": "DDT/2026/12/DIRCONFLICT.pdf", "plaintext_sha256": fake_sha, "blob_id": compute_blob_id(vk, fake_sha), "size_bytes": 1}]},
        )
        r_dir = import_encrypted_snapshot(self.transport_pc2, vk, device_id="PC-UFFICIO", env="DEV")
        self.assertFalse(r_dir["ok"])
        self.assertEqual(r_dir["state"], STATE_INCOMPATIBLE)
        self.assertIn("cartella", r_dir["message"].lower())

        # 5) Fallimento prepare_staged_db lascia intatto il file live esistente
        set_paths(self.pc1_paths)
        doc_id = self._add_sample_doc(self.pc1_paths, "4001", "NEWPDF")
        exp = export_encrypted_snapshot(self.transport_pc1, vk, device_id="PC-CASA", env="DEV", force_on_conflict=True)
        self.assertTrue(exp["ok"], exp["message"])
        doc_row = get_document_detail(doc_id)
        rel_live = normalize_archive_rel_path(doc_row["pdf_path"])

        set_paths(self.pc2_paths)
        live_target = self.pc2_paths.archive_dir / rel_live
        live_target.parent.mkdir(parents=True, exist_ok=True)
        live_target.write_bytes(b"CONTENUTO-LOCALE-ORIGINALE")
        with mock.patch("backend.storage.sync.manager.prepare_staged_db", side_effect=RuntimeError("db corrotto")):
            r_fail = import_encrypted_snapshot(self.transport_pc2, vk, device_id="PC-UFFICIO", env="DEV")
        self.assertFalse(r_fail["ok"])
        self.assertEqual(r_fail["state"], STATE_INCOMPATIBLE)
        self.assertEqual(live_target.read_bytes(), b"CONTENUTO-LOCALE-ORIGINALE")

    def test_conflict_e2e_and_valid_allow_rollback(self) -> None:
        vault, vk, _rk = create_vault(app_id=APP_ID, env="DEV", kdf_mode=KDF_MODE_RECOVERY)
        self.transport_pc1.write_vault(vault)

        set_paths(self.pc1_paths)
        init_db()
        self._add_sample_doc(self.pc1_paths, "5001", "BASE")
        exp1 = export_encrypted_snapshot(self.transport_pc1, vk, device_id="PC-CASA", env="DEV")
        self.assertTrue(exp1["ok"])
        v1_m = (self.sync_dir / MANIFEST_FILENAME).read_bytes()
        v1_s = (self.sync_dir / SNAPSHOT_FILENAME).read_bytes()

        set_paths(self.pc2_paths)
        init_db()
        imp1 = import_encrypted_snapshot(self.transport_pc2, vk, device_id="PC-UFFICIO", env="DEV")
        self.assertTrue(imp1["ok"])

        # Modifiche divergenti su PC1 (esportata) e PC2 (locale) -> CONFLITTO_REALE
        set_paths(self.pc1_paths)
        self._add_sample_doc(self.pc1_paths, "5002", "PC1CHANGE")
        exp2 = export_encrypted_snapshot(self.transport_pc1, vk, device_id="PC-CASA", env="DEV")
        self.assertTrue(exp2["ok"])
        self.assertEqual(exp2["revision"], 2)

        set_paths(self.pc2_paths)
        self._add_sample_doc(self.pc2_paths, "5003", "PC2CHANGE")
        st_conf = check_encrypted_sync_status(self.transport_pc2, vk, device_id="PC-UFFICIO", env="DEV")
        self.assertEqual(st_conf["state"], STATE_CONFLICT)

        blocked = import_encrypted_snapshot(self.transport_pc2, vk, device_id="PC-UFFICIO", env="DEV")
        self.assertFalse(blocked["ok"])
        self.assertEqual(blocked["state"], STATE_CONFLICT)

        forced = import_encrypted_snapshot(self.transport_pc2, vk, device_id="PC-UFFICIO", env="DEV", force_on_conflict=True)
        self.assertTrue(forced["ok"], forced["message"])
        self.assertIsNotNone(forced["backup"])
        self.assertEqual(forced["revision"], 2)

        # Rollback legittimo e controllato a rev #1 con allow_rollback=True
        (self.sync_dir / MANIFEST_FILENAME).write_bytes(v1_m)
        (self.sync_dir / SNAPSHOT_FILENAME).write_bytes(v1_s)
        rb_ok = import_encrypted_snapshot(self.transport_pc2, vk, device_id="PC-UFFICIO", env="DEV", allow_rollback=True)
        self.assertTrue(rb_ok["ok"], rb_ok["message"])
        self.assertEqual(rb_ok["revision"], 1)

    def test_gc_keeps_history_only_blob_and_blocks_bad_current_checksum(self) -> None:
        from backend.storage.sync.crypto import SyncCryptoError

        vault, vk, _rk = create_vault(app_id=APP_ID, env="DEV", kdf_mode=KDF_MODE_RECOVERY)
        self.transport_pc1.write_vault(vault)

        set_paths(self.pc1_paths)
        init_db()
        doc_id = self._add_sample_doc(self.pc1_paths, "6001", "HISTONLY")
        exp1 = export_encrypted_snapshot(self.transport_pc1, vk, device_id="PC-CASA", env="DEV")
        self.assertTrue(exp1["ok"])
        blobs_after_v1 = self.transport_pc1.list_blobs()
        self.assertEqual(len(blobs_after_v1), 1)
        blob_hist_only = next(iter(blobs_after_v1))

        # Rimuove il documento dal DB live ed esporta rev #2: il blob resta solo in history/
        conn = sqlite3.connect(str(self.pc1_paths.db_path))
        try:
            conn.execute("DELETE FROM documenti WHERE id = ?", (doc_id,))
            conn.commit()
        finally:
            conn.close()
        exp2 = export_encrypted_snapshot(self.transport_pc1, vk, device_id="PC-CASA", env="DEV")
        self.assertTrue(exp2["ok"])
        self.assertEqual(exp2["revision"], 2)

        gc_res = garbage_collect_blobs(self.transport_pc1, vk, env="DEV", dry_run=False, min_age_seconds=0)
        self.assertEqual(gc_res["deleted"], [])
        self.assertIn(blob_hist_only, self.transport_pc1.list_blobs())

        # Snapshot corrente corrotto -> GC bloccata esplicitamente
        snap_path = self.sync_dir / SNAPSHOT_FILENAME
        raw = bytearray(snap_path.read_bytes())
        raw[-1] ^= 0xFF
        snap_path.write_bytes(bytes(raw))
        with self.assertRaises(SyncCryptoError):
            garbage_collect_blobs(self.transport_pc1, vk, env="DEV", dry_run=True, min_age_seconds=0)

    def test_missing_blob_and_windows_reserved_rel_path_return_incompatible(self) -> None:
        from backend.storage.sync.manager import _validate_strict_archive_rel_path

        self.assertIsNone(_validate_strict_archive_rel_path("DDT/2026/12/CON.pdf"))
        self.assertIsNone(_validate_strict_archive_rel_path("DDT/2026/12/NUL.txt"))
        self.assertIsNone(_validate_strict_archive_rel_path("DDT/2026./12/a.pdf"))
        self.assertIsNone(_validate_strict_archive_rel_path("DDT/2026/12/COM1/a.pdf"))
        self.assertEqual(_validate_strict_archive_rel_path("DDT/2026/12/ok.pdf"), "DDT/2026/12/ok.pdf")

        vault, vk, _rk = create_vault(app_id=APP_ID, env="DEV", kdf_mode=KDF_MODE_RECOVERY)
        self.transport_pc1.write_vault(vault)

        set_paths(self.pc1_paths)
        init_db()
        self._add_sample_doc(self.pc1_paths, "7001", "MISSBLOB")
        exp = export_encrypted_snapshot(self.transport_pc1, vk, device_id="PC-CASA", env="DEV")
        self.assertTrue(exp["ok"])
        for blob_id in self.transport_pc1.list_blobs():
            self.transport_pc1.delete_blob(blob_id)

        set_paths(self.pc2_paths)
        init_db()
        res = import_encrypted_snapshot(self.transport_pc2, vk, device_id="PC-UFFICIO", env="DEV")
        self.assertFalse(res["ok"])
        self.assertEqual(res["state"], STATE_INCOMPATIBLE)
        self.assertIn("allegato", res["message"].lower())
