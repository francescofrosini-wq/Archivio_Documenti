"""Test di regressione MIG-09: migrazione FK obsoleta regole_versioni -> regole_classificazione."""

import sqlite3
import tempfile
import unittest
from pathlib import Path

from backend.config import DataPaths, get_paths, set_paths
from backend.domain.rules_engine import create_rule, import_rules_merge
from backend.storage.database import init_db
from backend.storage.migrations.m004_fix_regole_versioni_fk import upgrade as upgrade_m004


class MigrationRegoleVersioniFKTest(unittest.TestCase):
    def setUp(self) -> None:
        self._orig_paths = get_paths()
        self._tmp = tempfile.TemporaryDirectory(prefix="archivio_mig09_test_")
        self.tmp_root = Path(self._tmp.name)
        set_paths(DataPaths.from_root(self.tmp_root))
        init_db()

    def tearDown(self) -> None:
        set_paths(self._orig_paths)
        self._tmp.cleanup()

    def test_rebuild_obsolete_fk_and_allow_rule_create_and_merge(self) -> None:
        db_path = Path(get_paths().db_path)

        conn = sqlite3.connect(str(db_path))
        try:
            conn.execute("PRAGMA foreign_keys = OFF;")
            conn.execute("DROP TABLE IF EXISTS regole_versioni")
            conn.execute(
                """
                CREATE TABLE regole_versioni (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    regola_id INTEGER NOT NULL,
                    versione INTEGER NOT NULL,
                    snapshot_json TEXT NOT NULL,
                    motivo TEXT DEFAULT '',
                    created_at TEXT DEFAULT (datetime('now', 'localtime')),
                    FOREIGN KEY (regola_id) REFERENCES regole_classificazione(id)
                )
                """
            )
            conn.execute(
                "INSERT INTO regole_versioni (regola_id, versione, snapshot_json, motivo) VALUES (?, ?, ?, ?)",
                (99, 1, '{"campo": "descrizione"}', "storico pre-migrazione"),
            )
            conn.execute("DELETE FROM schema_migrations WHERE version = 4")
            conn.commit()
        finally:
            conn.close()

        # init_db deve eseguire la migrazione 004 e rimuovere la FK obsoleta preservando i dati
        init_db()

        conn = sqlite3.connect(str(db_path))
        try:
            fk_rows = conn.execute("PRAGMA foreign_key_list('regole_versioni')").fetchall()
            self.assertEqual(fk_rows, [])
            preserved = conn.execute(
                "SELECT regola_id, versione, motivo FROM regole_versioni WHERE regola_id = 99"
            ).fetchone()
            self.assertEqual(preserved, (99, 1, "storico pre-migrazione"))

            # Idempotenza: richiamare upgrade_m004 una seconda volta non altera i dati
            upgrade_m004(conn)
            count_rows = conn.execute("SELECT COUNT(*) FROM regole_versioni").fetchone()[0]
            self.assertEqual(count_rows, 1)
        finally:
            conn.close()

        # Verifica che create_rule e import_rules_merge funzionino senza FOREIGN KEY constraint failed
        created = create_rule(
            {
                "pattern_match": "TEST_FORN",
                "campo_target": "sconti",
                "azione": "SET_VALORE",
                "valore_azione": "0",
                "priorita": 50,
            }
        )
        self.assertGreater(created["id"], 0)

        merge_res = import_rules_merge(
            [
                {
                    "pattern_match": "SYNC_FORN",
                    "campo_target": "moltiplicatore",
                    "azione": "SET_DIVISORE",
                    "valore_azione": "100",
                    "priorita": 60,
                }
            ],
            motivo="Test merge post-migrazione MIG-09",
        )
        self.assertGreaterEqual(merge_res.get("imported", 0), 1)


if __name__ == "__main__":
    unittest.main()
