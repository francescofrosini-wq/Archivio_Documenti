"""Test dedicati per dev/migrate_legacy_sync.py (--dry-run default, guardie env/percorsi e --write cifrato)."""

import json
import shutil
import tempfile
import unittest
from pathlib import Path

from backend.config import APP_ID, SYNC_DB_FILENAME, SYNC_MANIFEST_FILENAME, DataPaths, ensure_data_dirs, get_paths, set_paths
from backend.storage import database as db
from backend.storage.file_archive import compute_file_sha256
from backend.storage.sync.crypto import unlock_vault
from backend.storage.sync.manager import check_encrypted_sync_status
from backend.storage.sync.state import STATE_PULL_AVAILABLE
from backend.storage.sync.transport import FolderTransport
from dev.migrate_legacy_sync import MigrationError, run_migration


class TestMigrateLegacySync(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self._root = Path(self._tmp.name)
        self._prev_paths = get_paths()

        self.legacy_dir = self._root / "legacy_TEST_DEV"
        self.target_dir = self._root / "SyncApps_DEV" / "DEV"
        self.live_data = self._root / "ArchivioDocumentiPro_DEV"
        ensure_data_dirs(DataPaths.from_root(self.live_data))
        set_paths(DataPaths.from_root(self.live_data))
        db.init_db()

        # Prepara una cartella legacy realistica (DB + PDF + manifest SHA-256)
        (self.legacy_dir / "archivio_documenti" / "2026" / "12").mkdir(parents=True, exist_ok=True)
        pdf_path = self.legacy_dir / "archivio_documenti" / "2026" / "12" / "doc_test.pdf"
        pdf_path.write_bytes(b"%PDF-1.4\n% legacy sample\n")

        with db.get_conn() as conn:
            conn.execute(
                """
                INSERT INTO documenti (fornitore, tipo_documento, numero_ddt, data_ddt, anno, mese, pdf_path, stato)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                ("Fornitore Test Srl", "DDT", "101", "2026-12-01", 2026, 12, "2026/12/doc_test.pdf", "OK"),
            )
        legacy_db = self.legacy_dir / SYNC_DB_FILENAME
        shutil.copy2(DataPaths.from_root(self.live_data).db_path, legacy_db)
        manifest = {"db_sha256": compute_file_sha256(legacy_db)}
        (self.legacy_dir / SYNC_MANIFEST_FILENAME).write_text(json.dumps(manifest), encoding="utf-8")

        # Pulisce il DB live locale per verificare che la migrazione non lo tocchi né lo colleghi
        with db.get_conn() as conn:
            conn.execute("DELETE FROM documenti")

    def tearDown(self) -> None:
        set_paths(self._prev_paths)
        self._tmp.cleanup()

    def test_dry_run_is_default_and_writes_nothing(self) -> None:
        res = run_migration(self.legacy_dir, self.target_dir, env="DEV", write=False)
        self.assertEqual(res["mode"], "DRY_RUN")
        self.assertEqual(res["documents_count"], 1)
        self.assertEqual(res["archive_files_count"], 1)
        self.assertTrue(res["integrity_ok"])
        self.assertTrue(res["manifest_checksum_ok"])
        self.assertFalse(res["target_has_vault"])
        self.assertFalse(self.target_dir.exists())

    def test_blocks_overlapping_paths_and_env_mismatch(self) -> None:
        with self.assertRaises(MigrationError):
            run_migration(self.legacy_dir, self.legacy_dir / "nested", env="DEV", write=False)
        with self.assertRaises(MigrationError):
            run_migration(self.legacy_dir, self.live_data / "enc", env="DEV", write=False)
        with self.assertRaises(MigrationError):
            run_migration(self.legacy_dir, self._root / "SyncApps" / "PROD", env="PROD", write=False)
        with self.assertRaises(MigrationError):
            run_migration(self.legacy_dir, self._root / "SyncApps" / "DEV", env="PROD", write=False)

    def test_blocks_corrupted_legacy_checksum(self) -> None:
        (self.legacy_dir / SYNC_MANIFEST_FILENAME).write_text(json.dumps({"db_sha256": "0" * 64}), encoding="utf-8")
        with self.assertRaises(MigrationError):
            run_migration(self.legacy_dir, self.target_dir, env="DEV", write=False)

    def test_write_creates_encrypted_vault_without_touching_source_or_live_db(self) -> None:
        res = run_migration(
            self.legacy_dir,
            self.target_dir,
            env="DEV",
            kdf_mode="RECOVERY_KEY_256",
            write=True,
        )
        self.assertTrue(res["ok"])
        self.assertTrue(res["recovery_key"])
        self.assertEqual(res["revision"], 1)
        self.assertTrue((self.target_dir / "sync_vault.json").exists())
        self.assertTrue((self.target_dir / "sync_manifest.json").exists())
        self.assertTrue((self.target_dir / "sync_snapshot.enc").exists())

        # Il DB live locale non è stato toccato
        with db.get_conn() as conn:
            live_docs = int(conn.execute("SELECT COUNT(*) FROM documenti").fetchone()[0])
        self.assertEqual(live_docs, 0)
        self.assertEqual(db.get_setting("sync_vault_id"), "")

        # Il vault generato è leggibile e verificabile col nuovo motore Sync cifrato
        transport = FolderTransport(self.target_dir, device_id="PC-TEST-CHECK")
        vault = transport.read_vault()
        vk = unlock_vault(vault, res["recovery_key"], expected_app_id=APP_ID, expected_env="DEV")
        st = check_encrypted_sync_status(transport, vk, device_id="PC-TEST-CHECK", app_id=APP_ID, env="DEV", deep=True)
        self.assertEqual(st["state"], STATE_PULL_AVAILABLE)
        self.assertEqual(st["remote_revision"], 1)

        # Un secondo --write sulla stessa cartella target è bloccato
        with self.assertRaises(MigrationError):
            run_migration(self.legacy_dir, self.target_dir, env="DEV", write=True)

    def test_dry_run_reports_missing_archive_refs_and_write_blocks_dirty_target(self) -> None:
        # Rimuove il PDF fisico lasciando il riferimento nel DB legacy
        (self.legacy_dir / "archivio_documenti" / "2026" / "12" / "doc_test.pdf").unlink()
        res = run_migration(self.legacy_dir, self.target_dir, env="DEV", write=False)
        self.assertEqual(res["archive_files_count"], 0)
        self.assertEqual(len(res["missing_archive_refs"]), 1)

        # Target con residuo spurio (sync_manifest.json senza sync_vault.json) -> bloccato su --write
        dirty_target = self._root / "SyncApps_Dirty" / "DEV"
        dirty_target.mkdir(parents=True, exist_ok=True)
        (dirty_target / "sync_manifest.json").write_text("{}", encoding="utf-8")
        res_dirty_dry = run_migration(self.legacy_dir, dirty_target, env="DEV", write=False)
        self.assertIn("sync_manifest.json", res_dirty_dry["target_existing_artifacts"])
        with self.assertRaises(MigrationError):
            run_migration(self.legacy_dir, dirty_target, env="DEV", write=True)

    def test_blocks_wal_sidecar_and_non_empty_unrelated_target(self) -> None:
        # Target non vuoto con file personale qualsiasi -> bloccato su --write
        misc_target = self._root / "Documents_Not_Empty"
        misc_target.mkdir(parents=True, exist_ok=True)
        (misc_target / "appunti.txt").write_text("non toccare", encoding="utf-8")
        res_dry = run_migration(self.legacy_dir, misc_target, env="DEV", write=False)
        self.assertFalse(res_dry["target_is_empty"])
        with self.assertRaises(MigrationError):
            run_migration(self.legacy_dir, misc_target, env="DEV", write=True)

        # File -wal non consolidato in sorgente legacy -> bloccato anche in --dry-run
        wal_path = self.legacy_dir / f"{SYNC_DB_FILENAME}-wal"
        wal_path.write_bytes(b"pending-wal-data")
        with self.assertRaises(MigrationError):
            run_migration(self.legacy_dir, self.target_dir, env="DEV", write=False)

    def test_target_file_rejected_with_dedicated_message(self) -> None:
        target_file = self._root / "not_a_dir.txt"
        target_file.write_text("ciao", encoding="utf-8")
        with self.assertRaises(MigrationError) as ctx:
            run_migration(self.legacy_dir, target_file, env="DEV", write=False)
        self.assertIn("file", str(ctx.exception).lower())

    def test_removes_orphan_vault_on_failed_export_and_prints_export_missing_files(self) -> None:
        from unittest import mock

        orphan_target = self._root / "SyncApps_Orphan" / "DEV"
        with mock.patch(
            "dev.migrate_legacy_sync.export_encrypted_snapshot",
            return_value={"ok": False, "message": "errore simulato"},
        ):
            with self.assertRaises(MigrationError):
                run_migration(self.legacy_dir, orphan_target, env="DEV", write=True)
        self.assertFalse((orphan_target / "sync_vault.json").exists())

        import io
        from contextlib import redirect_stdout

        from dev.migrate_legacy_sync import main as migrate_main

        ok_target = self._root / "SyncApps_MissingPrint" / "DEV"
        fake_res = {
            "mode": "WRITE",
            "env": "DEV",
            "kdf_mode": "RECOVERY_KEY_256",
            "source_dir": str(self.legacy_dir),
            "target_dir": str(ok_target),
            "db_size_bytes": 100,
            "integrity_ok": True,
            "documents_count": 1,
            "archive_files_count": 0,
            "archive_total_bytes": 0,
            "missing_archive_refs": [],
            "manifest_present": False,
            "manifest_checksum_ok": None,
            "target_existing_artifacts": [],
            "vault_id": "v-1",
            "revision": 1,
            "uploaded_blobs": 0,
            "export_missing_files": ["2026/12/mancante.pdf"],
            "recovery_key": None,
        }
        buf = io.StringIO()
        with mock.patch("dev.migrate_legacy_sync.run_migration", return_value=fake_res), redirect_stdout(buf):
            rc = migrate_main(
                ["--source", str(self.legacy_dir), "--target", str(ok_target), "--env", "DEV", "--write"]
            )
        self.assertEqual(rc, 0)
        self.assertIn("mancante.pdf", buf.getvalue())


if __name__ == "__main__":
    unittest.main()
