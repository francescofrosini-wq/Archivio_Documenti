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

    def test_blocco1_security_and_resilience_fixes(self) -> None:
        from backend.storage.file_archive import compute_file_sha256
        from backend.storage.sync.bundle import create_sanitized_db_bytes
        from backend.storage.sync.crypto import SyncCryptoError
        from backend.storage.sync.manager import SYNC_OP_LOCK, _validate_strict_archive_rel_path
        from backend.storage.sync.transport import MAX_SNAPSHOT_ENC_BYTES, copy_file_atomic

        # A-M3: NTFS ADS, char vietati Win32, spazio prima del punto
        for bad_rel in (
            "DDT/2026/12/doc.pdf:hidden",
            "DDT/2026/12/CON .pdf",
            "DDT/2026/12/bad<name>.pdf",
            "DDT/2026/12/bad\x01name.pdf",
        ):
            self.assertIsNone(_validate_strict_archive_rel_path(bad_rel), f"Rel path pericoloso accettato: {bad_rel!r}")

        # A-C4: streaming compute_file_sha256 e limite max_bytes in copy_file_atomic
        src_bin = Path(self._tmp.name) / "stream_test.bin"
        payload = b"ABCD" * 300000
        src_bin.write_bytes(payload)
        import hashlib
        self.assertEqual(compute_file_sha256(src_bin), hashlib.sha256(payload).hexdigest())
        dst_bin = Path(self._tmp.name) / "stream_copy.bin"
        with self.assertRaises(TransportError):
            copy_file_atomic(src_bin, dst_bin, max_bytes=1024)
        self.assertFalse(dst_bin.exists())
        with mock.patch("backend.storage.sync.transport.MAX_SNAPSHOT_ENC_BYTES", 10):
            oversized = Path(self._tmp.name) / "big_snap.enc"
            oversized.write_bytes(b"0" * 50)
            with self.assertRaises(TransportError):
                self.transport_pc1.write_snapshot(oversized)
        self.assertGreater(MAX_SNAPSHOT_ENC_BYTES, 10)

        # A-M5: stato remoto sparito con last_revision>0, last_db_content_hash vuoto, remote_vault_id mancante
        r_gone = evaluate_alignment(
            local_state=LocalSyncState(vault_id="v1", last_snapshot_id="s1", last_revision=4, last_db_content_hash="h1"),
            local_content_hash="h1", local_schema_version=6, local_env="DEV", remote_manifest=None,
        )
        self.assertEqual(r_gone.state, STATE_PUSH_AVAILABLE)
        self.assertIn("revisione #4", r_gone.message.lower())

        r_empty_hash = evaluate_alignment(
            local_state=LocalSyncState(vault_id="v1", last_snapshot_id="s1", last_revision=1, last_db_content_hash=""),
            local_content_hash="h1", local_schema_version=6, local_env="DEV",
            remote_manifest={"env": "DEV", "vault_id": "v1", "schema_version": 6, "snapshot_id": "s1", "parent_snapshot_id": None, "revision": 1, "db_content_hash": ""},
        )
        self.assertEqual(r_empty_hash.state, STATE_PUSH_AVAILABLE)

        r_no_vid = evaluate_alignment(
            local_state=LocalSyncState(vault_id="v1", last_snapshot_id="s1", last_revision=1, last_db_content_hash="h1"),
            local_content_hash="h1", local_schema_version=6, local_env="DEV",
            remote_manifest={"env": "DEV", "vault_id": "", "schema_version": 6, "snapshot_id": "s1", "parent_snapshot_id": None, "revision": 1, "db_content_hash": "h1"},
        )
        self.assertEqual(r_no_vid.state, STATE_INCOMPATIBLE)

        # A-M1: logs, job_queue e impostazioni non in allowlist esclusi dall'export e preservati in import
        vault, vk, _rk = create_vault(app_id=APP_ID, env="DEV", kdf_mode=KDF_MODE_RECOVERY)
        self.transport_pc1.write_vault(vault)
        set_paths(self.pc1_paths)
        init_db()
        add_log("INFO", "PC1_SECRET", "percorso-locale-pc1")
        set_setting("ui_local_only_theme", "dark_pc1")
        conn = sqlite3.connect(str(self.pc1_paths.db_path))
        try:
            conn.execute(
                "INSERT INTO job_queue (batch_id, filename, stored_path, status) VALUES (?, ?, ?, ?)",
                ("b1", "pc1.pdf", r"C:\local\pc1.pdf", "IN_CODA"),
            )
            conn.commit()
        finally:
            conn.close()
        sanitized_bytes = create_sanitized_db_bytes(self.pc1_paths.db_path)
        self.assertNotIn(b"percorso-locale-pc1", sanitized_bytes)
        self.assertNotIn(b"dark_pc1", sanitized_bytes)
        self.assertNotIn(b"pc1.pdf", sanitized_bytes)
        exp1 = export_encrypted_snapshot(self.transport_pc1, vk, device_id="PC-CASA", env="DEV")
        self.assertTrue(exp1["ok"], exp1["message"])

        set_paths(self.pc2_paths)
        init_db()
        add_log("INFO", "PC2_KEEP", "log-locale-pc2")
        set_setting("ui_local_only_theme", "light_pc2")
        conn2 = sqlite3.connect(str(self.pc2_paths.db_path))
        try:
            conn2.execute(
                "INSERT INTO job_queue (batch_id, filename, stored_path, status) VALUES (?, ?, ?, ?)",
                ("b2", "pc2.pdf", r"C:\local\pc2.pdf", "IN_CODA"),
            )
            conn2.commit()
        finally:
            conn2.close()
        imp1 = import_encrypted_snapshot(self.transport_pc2, vk, device_id="PC-UFFICIO", env="DEV")
        self.assertTrue(imp1["ok"], imp1["message"])
        self.assertEqual(get_setting("ui_local_only_theme"), "light_pc2")
        conn2 = sqlite3.connect(str(self.pc2_paths.db_path))
        try:
            logs_pc2 = [r[0] for r in conn2.execute("SELECT messaggio FROM logs").fetchall()]
            jobs_pc2 = [r[0] for r in conn2.execute("SELECT filename FROM job_queue").fetchall()]
        finally:
            conn2.close()
        self.assertTrue(any("log-locale-pc2" in m for m in logs_pc2))
        self.assertFalse(any("percorso-locale-pc1" in m for m in logs_pc2))
        self.assertEqual(jobs_pc2, ["pc2.pdf"])

        # A-C2: GC bloccata su stato asimmetrico manifest/snapshot e se SYNC_OP_LOCK è occupato
        saved_manifest = (self.sync_dir / MANIFEST_FILENAME).read_bytes()
        (self.sync_dir / MANIFEST_FILENAME).unlink()
        with self.assertRaises(SyncCryptoError):
            garbage_collect_blobs(self.transport_pc1, vk, env="DEV", dry_run=True, min_age_seconds=0)
        (self.sync_dir / MANIFEST_FILENAME).write_bytes(saved_manifest)
        self.assertTrue(SYNC_OP_LOCK.acquire(blocking=False))
        try:
            with self.assertRaises(SyncCryptoError):
                garbage_collect_blobs(self.transport_pc1, vk, env="DEV", dry_run=True, min_age_seconds=0)
        finally:
            SYNC_OP_LOCK.release()

        # A-C3: rollback automatico su errore write_manifest + recupero con force_on_conflict=True
        set_paths(self.pc1_paths)
        self._add_sample_doc(self.pc1_paths, "9101", "RBEXP")
        with mock.patch.object(FolderTransport, "write_manifest", side_effect=TransportError("simula crash")):
            r_crash = export_encrypted_snapshot(self.transport_pc1, vk, device_id="PC-CASA", env="DEV")
        self.assertFalse(r_crash["ok"])
        # Grazie al rollback best-effort dello snapshot precedente, il remoto non va in deadlock!
        st_post_crash = check_encrypted_sync_status(self.transport_pc1, vk, device_id="PC-CASA", env="DEV")
        self.assertEqual(st_post_crash["state"], STATE_PUSH_AVAILABLE)
        # Simula deadlock vero (crash di corrente: snapshot sovrascritto ma manifest vecchio)
        (self.sync_dir / SNAPSHOT_FILENAME).write_bytes(b"corrupted-incomplete-upload")
        st_dead = check_encrypted_sync_status(self.transport_pc1, vk, device_id="PC-CASA", env="DEV")
        self.assertEqual(st_dead["state"], STATE_INCOMPATIBLE)
        self.assertTrue(st_dead.get("snapshot_mismatch_recoverable"))
        r_recover = export_encrypted_snapshot(self.transport_pc1, vk, device_id="PC-CASA", env="DEV", force_on_conflict=True)
        self.assertTrue(r_recover["ok"], r_recover["message"])

        # A-C1: rotate_vault_secret salva backup locale del vecchio sync_vault.json
        before_baks = set(self.pc1_paths.backup_dir.glob("sync_vault_pre_rotate_*.json"))
        rotate_vault_secret(
            self.transport_pc1, vk,
            new_kdf_mode=KDF_MODE_ARGON2ID,
            new_secret_value="nuova-passphrase-rotazione-sicura-2026",
            env="DEV",
        )
        after_baks = set(self.pc1_paths.backup_dir.glob("sync_vault_pre_rotate_*.json"))
        self.assertEqual(len(after_baks - before_baks), 1)

        # A-M4: export abortisce se il manifest remoto cambia prima della pubblicazione finale
        self._add_sample_doc(self.pc1_paths, "9102", "RACE")
        orig_read_manifest = FolderTransport.read_manifest
        calls = {"n": 0}

        def shifting_manifest(self_tr):
            m = orig_read_manifest(self_tr)
            calls["n"] += 1
            if calls["n"] >= 2 and isinstance(m, dict):
                return dict(m, snapshot_id="snap-altro-pc-concorrente")
            return m

        with mock.patch.object(FolderTransport, "read_manifest", shifting_manifest):
            r_race = export_encrypted_snapshot(self.transport_pc1, vk, device_id="PC-CASA", env="DEV")
        self.assertFalse(r_race["ok"])
        self.assertEqual(r_race["state"], STATE_CONFLICT)

        # A-M2: rollback file live se scrittura allegato fallisce a metà ciclo
        from backend.storage.sync.manager_helpers import _apply_staged_files_with_rollback
        tmp_rb = Path(self._tmp.name) / "rb_test"
        tmp_rb.mkdir(parents=True, exist_ok=True)
        f1 = tmp_rb / "f1.bin"
        f2 = tmp_rb / "f2.bin"
        f1.write_bytes(b"NUOVO-1")
        f2.write_bytes(b"NUOVO-2")
        target1 = self.pc1_paths.archive_dir / "DDT" / "2026" / "12" / "rb1.pdf"
        target1.parent.mkdir(parents=True, exist_ok=True)
        target1.write_bytes(b"ORIGINALE-1")
        from backend.storage.sync.transport import write_bytes_atomic as real_wba
        w_calls = {"n": 0}

        def flaky_wba(dest, data, device_tag="local"):
            w_calls["n"] += 1
            if w_calls["n"] == 2:
                raise TransportError("disco pieno")
            return real_wba(dest, data, device_tag=device_tag)

        with mock.patch("backend.storage.sync.manager_helpers.write_bytes_atomic", side_effect=flaky_wba):
            with self.assertRaises(TransportError):
                _apply_staged_files_with_rollback(
                    self.pc1_paths.archive_dir,
                    [("DDT/2026/12/rb1.pdf", f1), ("DDT/2026/12/rb2.pdf", f2)],
                    tmp_rb,
                    "PC-CASA",
                )
        self.assertEqual(target1.read_bytes(), b"ORIGINALE-1")

    def test_cm6_corrupt_blob_history_restore_negatives_and_snapshot_sha_mismatch(self) -> None:
        from backend.storage.sync.manager import restore_history_snapshot

        vault, vk, _rk = create_vault(app_id=APP_ID, env="DEV", kdf_mode=KDF_MODE_RECOVERY)
        self.transport_pc1.write_vault(vault)

        set_paths(self.pc1_paths)
        init_db()
        self._add_sample_doc(self.pc1_paths, "9301", "CM6BLOB")
        exp1 = export_encrypted_snapshot(self.transport_pc1, vk, device_id="PC-CASA", env="DEV")
        self.assertTrue(exp1["ok"])

        # 1) Blob corrotto (1 bit alterato) -> import fallisce come STATE_INCOMPATIBLE senza sporcare PC2
        blob_ids = sorted(self.transport_pc1.list_blobs())
        self.assertGreaterEqual(len(blob_ids), 1)
        blob_path = self.sync_dir / BLOBS_DIRNAME / f"{blob_ids[0]}.enc"
        orig_blob = blob_path.read_bytes()
        corrupt_blob = bytearray(orig_blob)
        corrupt_blob[-1] ^= 0x01
        blob_path.write_bytes(bytes(corrupt_blob))

        set_paths(self.pc2_paths)
        init_db()
        r_bad_blob = import_encrypted_snapshot(self.transport_pc2, vk, device_id="PC-UFFICIO", env="DEV")
        self.assertFalse(r_bad_blob["ok"])
        self.assertEqual(r_bad_blob["state"], STATE_INCOMPATIBLE)
        blob_path.write_bytes(orig_blob)

        # 2) restore_history_snapshot: history_id mancante, corrotto o env mismatch
        r_missing_hist = restore_history_snapshot(
            self.transport_pc1, vk, "r000099_missing", device_id="PC-CASA", env="DEV"
        )
        self.assertFalse(r_missing_hist["ok"])

        hist_ids = self.transport_pc1.list_history()
        self.assertGreaterEqual(len(hist_ids), 1)
        h_id = hist_ids[0]
        r_bad_env = restore_history_snapshot(
            self.transport_pc1, vk, h_id, device_id="PC-CASA", env="PROD"
        )
        self.assertFalse(r_bad_env["ok"])
        self.assertEqual(r_bad_env["state"], STATE_INCOMPATIBLE)

        hist_file = self.sync_dir / "history" / f"{h_id}.enc"
        orig_hist = hist_file.read_bytes()
        bad_hist = bytearray(orig_hist)
        bad_hist[-1] ^= 0xFF
        hist_file.write_bytes(bytes(bad_hist))
        r_corrupt_hist = restore_history_snapshot(
            self.transport_pc1, vk, h_id, device_id="PC-CASA", env="DEV"
        )
        self.assertFalse(r_corrupt_hist["ok"])
        self.assertEqual(r_corrupt_hist["state"], STATE_INCOMPATIBLE)
        hist_file.write_bytes(orig_hist)

        # 3) snapshot_sha256 divergente nel manifest (con MAC valido) -> STATE_INCOMPATIBLE
        from backend.storage.sync.crypto import compute_manifest_mac

        manifest = self.transport_pc1.read_manifest()
        bad_manifest = dict(manifest, snapshot_sha256="0" * 64)
        bad_manifest["manifest_mac"] = compute_manifest_mac(bad_manifest, vk)
        self.transport_pc1.write_manifest(bad_manifest)
        r_bad_sha = import_encrypted_snapshot(self.transport_pc2, vk, device_id="PC-UFFICIO", env="DEV")
        self.assertFalse(r_bad_sha["ok"])
        self.assertEqual(r_bad_sha["state"], STATE_INCOMPATIBLE)

    def test_n1_n2_n3_n4_resilience_fixes(self) -> None:
        from backend.storage.sync.state import save_local_sync_state

        vault, vk, _rk = create_vault(app_id=APP_ID, env="DEV", kdf_mode=KDF_MODE_RECOVERY)
        self.transport_pc1.write_vault(vault)

        # N4: primo export fallito tra write_snapshot e write_manifest rimuove sync_snapshot.enc orfano
        set_paths(self.pc1_paths)
        init_db()
        self._add_sample_doc(self.pc1_paths, "9401", "ORPHAN1")
        with mock.patch.object(FolderTransport, "write_manifest", side_effect=TransportError("manifest fail")):
            r_first_fail = export_encrypted_snapshot(self.transport_pc1, vk, device_id="PC-CASA", env="DEV")
        self.assertFalse(r_first_fail["ok"])
        self.assertFalse((self.sync_dir / SNAPSHOT_FILENAME).exists())
        self.assertFalse((self.sync_dir / MANIFEST_FILENAME).exists())

        # Export valido rev #1 per test successivi
        exp1 = export_encrypted_snapshot(self.transport_pc1, vk, device_id="PC-CASA", env="DEV")
        self.assertTrue(exp1["ok"], exp1["message"])

        # N1: PC appena collegato (last_revision=0) NON può marcare mismatch come recoverable
        set_paths(self.pc2_paths)
        init_db()
        save_local_sync_state(LocalSyncState(vault_id=vault["vault_id"], env="DEV", last_revision=0))
        snap_path = self.sync_dir / SNAPSHOT_FILENAME
        orig_snap_bytes = snap_path.read_bytes()
        snap_path.write_bytes(b"incomplete-upload")
        st_new_pc = check_encrypted_sync_status(self.transport_pc2, vk, device_id="PC-UFFICIO", env="DEV")
        self.assertEqual(st_new_pc["state"], STATE_INCOMPATIBLE)
        self.assertFalse(st_new_pc.get("snapshot_mismatch_recoverable"))

        # N1: anche in recovering_mismatch, se il manifest cambia durante l'upload si abortisce con STATE_CONFLICT
        set_paths(self.pc1_paths)
        orig_read_manifest = FolderTransport.read_manifest
        m_calls = {"n": 0}

        def shifting_manifest(self_tr):
            m = orig_read_manifest(self_tr)
            m_calls["n"] += 1
            if m_calls["n"] >= 2 and isinstance(m, dict):
                return dict(m, snapshot_id="snap-race-during-recover")
            return m

        with mock.patch.object(FolderTransport, "read_manifest", shifting_manifest):
            r_rec_race = export_encrypted_snapshot(
                self.transport_pc1, vk, device_id="PC-CASA", env="DEV", force_on_conflict=True
            )
        self.assertFalse(r_rec_race["ok"])
        self.assertEqual(r_rec_race["state"], STATE_CONFLICT)

        # N1: PC mai inizializzato (last_revision=0) NON bypassa mismatch nemmeno con force_on_conflict=True
        set_paths(self.pc2_paths)
        r_new_force = export_encrypted_snapshot(
            self.transport_pc2, vk, device_id="PC-UFFICIO", env="DEV", force_on_conflict=True
        )
        self.assertFalse(r_new_force["ok"])
        self.assertEqual(r_new_force["state"], STATE_INCOMPATIBLE)
        snap_path.write_bytes(orig_snap_bytes)
        set_paths(self.pc1_paths)

        # N2: errori TransportError / sqlite3.Error / prune_history OSError / save_local_sync_state gestiti senza crash
        with mock.patch.object(FolderTransport, "snapshot_exists", side_effect=TransportError("fs offline")):
            st_fs_err = check_encrypted_sync_status(self.transport_pc1, vk, device_id="PC-CASA", env="DEV")
        self.assertEqual(st_fs_err["state"], STATE_INCOMPATIBLE)
        with mock.patch("backend.storage.sync.manager.compute_db_content_hash", side_effect=sqlite3.OperationalError("locked")):
            st_db_err = check_encrypted_sync_status(self.transport_pc1, vk, device_id="PC-CASA", env="DEV")
        self.assertEqual(st_db_err["state"], STATE_INCOMPATIBLE)
        with mock.patch("backend.storage.sync.manager.create_sanitized_db_and_hash", side_effect=sqlite3.DatabaseError("corrupt")):
            r_exp_db = export_encrypted_snapshot(self.transport_pc1, vk, device_id="PC-CASA", env="DEV")
        self.assertFalse(r_exp_db["ok"])
        self.assertEqual(r_exp_db["state"], STATE_INCOMPATIBLE)

        # N2: prune_history su OSError viene wrappato in TransportError e l'export rimane ok
        orig_prune_unlink = Path.unlink
        hist_dir = self.sync_dir / "history"
        old_hist = hist_dir / "r000000_00000000-0000-0000-0000-000000000000.enc"
        old_hist.write_bytes(b"old")
        old_hist_resolved = old_hist.resolve()
        try:
            with mock.patch.object(Path, "unlink", lambda p, *a, **kw: (_ for _ in ()).throw(PermissionError("locked")) if p.resolve() == old_hist_resolved else orig_prune_unlink(p, *a, **kw)):
                with self.assertRaises(TransportError):
                    self.transport_pc1.prune_history(keep=1)
        finally:
            if old_hist.exists():
                orig_prune_unlink(old_hist)

        with mock.patch("backend.storage.sync.manager.save_local_sync_state", side_effect=sqlite3.OperationalError("db busy")):
            r_exp_state_fail = export_encrypted_snapshot(self.transport_pc1, vk, device_id="PC-CASA", env="DEV")
        self.assertFalse(r_exp_state_fail["ok"])
        self.assertTrue(r_exp_state_fail.get("published"))
        self.assertIn("già pubblicata", r_exp_state_fail["message"])

        # N2: save_local_sync_state atomico (fallimento in transazione non aggiorna parzialmente)
        from backend.storage.sync.state import load_local_sync_state

        before_state = load_local_sync_state()
        with mock.patch("backend.storage.sync.state.get_conn", side_effect=sqlite3.OperationalError("atomic fail")):
            with self.assertRaises(sqlite3.OperationalError):
                save_local_sync_state(LocalSyncState(vault_id="SHOULD-NOT-SAVE", env="DEV", last_revision=999))
        self.assertEqual(load_local_sync_state(), before_state)

        set_paths(self.pc2_paths)
        with mock.patch("backend.storage.sync.manager_import.create_db_backup", side_effect=sqlite3.OperationalError("bak fail")):
            r_imp_bak = import_encrypted_snapshot(self.transport_pc2, vk, device_id="PC-UFFICIO", env="DEV")
        self.assertFalse(r_imp_bak["ok"])
        self.assertEqual(r_imp_bak["state"], STATE_INCOMPATIBLE)

        # N3: errore post-swap in commit_staged_db_and_merge ripristina anche il DB live dal backup preventivo
        self._add_sample_doc(self.pc2_paths, "9402", "PC2KEEP")
        with mock.patch("backend.storage.sync.bundle.restore_local_only_settings", side_effect=RuntimeError("merge fail")):
            r_imp_rb = import_encrypted_snapshot(
                self.transport_pc2, vk, device_id="PC-UFFICIO", env="DEV", force_on_conflict=True
            )
        self.assertFalse(r_imp_rb["ok"])
        self.assertEqual(r_imp_rb["state"], STATE_INCOMPATIBLE)
        self.assertIn("db live ripristinati", r_imp_rb["message"].lower())
        conn2 = sqlite3.connect(str(self.pc2_paths.db_path))
        try:
            nums = [r[0] for r in conn2.execute("SELECT numero_ddt FROM documenti").fetchall()]
        finally:
            conn2.close()
        self.assertEqual(nums, ["9402"])

        # N3: se _rollback_applied_files fallisce (file PDF aperto), messaggio onesto (NON "file e DB live ripristinati")
        with mock.patch("backend.storage.sync.bundle.restore_local_only_settings", side_effect=RuntimeError("merge fail")):
            with mock.patch("backend.storage.sync.manager_import._rollback_applied_files", return_value=False):
                r_imp_pdf_locked = import_encrypted_snapshot(
                    self.transport_pc2, vk, device_id="PC-UFFICIO", env="DEV", force_on_conflict=True
                )
        self.assertFalse(r_imp_pdf_locked["ok"])
        self.assertIn("non sono stati ripristinati", r_imp_pdf_locked["message"].lower())

        # N3: branch db_swapped=True e db_restored=False avvisa esplicitamente di recuperare dal backup
        from backend.storage.sync.bundle import CommitMergeError

        with mock.patch(
            "backend.storage.sync.manager_import.commit_staged_db_and_merge",
            side_effect=CommitMergeError("swap fail", db_swapped=True, db_restored=False),
        ):
            r_imp_unrestored = import_encrypted_snapshot(
                self.transport_pc2, vk, device_id="PC-UFFICIO", env="DEV", force_on_conflict=True
            )
        self.assertFalse(r_imp_unrestored["ok"])
        self.assertIn("recupera dal backup", r_imp_unrestored["message"].lower())
