"""Test automatici locali per V01-05 (Sync sicuro tra 2 PC su reti diverse, esclusione segreti DPAPI, anti-conflitto)."""

import io
import json
import sqlite3
import tempfile
import unittest
from pathlib import Path

from pypdf import PdfWriter

from backend.config import DataPaths, SYNC_DB_FILENAME, SYNC_MANIFEST_FILENAME, get_paths, set_paths
from backend.domain.rules_engine import create_rule, list_rules
from backend.domain.smart_merge import save_extracted_document
from backend.storage.database import get_document_detail, init_db, list_documents
from backend.storage.file_archive import archive_document_file, resolve_archived_path
from backend.storage.secrets_dpapi import LOCAL_ONLY_SETTING_KEYS, get_effective_api_key, set_api_key_in_db
from backend.storage.sync_manager import (
    check_sync_status,
    export_sync_snapshot,
    import_sync_snapshot,
    set_sync_folder,
)


def _blank_pdf() -> bytes:
    w = PdfWriter()
    w.add_blank_page(width=595, height=842)
    buf = io.BytesIO()
    w.write(buf)
    return buf.getvalue()


class TestTwoPcSyncManager(unittest.TestCase):
    def setUp(self) -> None:
        self._orig_paths = get_paths()
        self._tmp = tempfile.TemporaryDirectory(prefix="archivio_sync_2pc_")
        root = Path(self._tmp.name)
        self.pc1_paths = DataPaths.from_root(root / "pc1_local")
        self.pc2_paths = DataPaths.from_root(root / "pc2_local")
        self.sync_folder = root / "cloud_sync_shared"
        self.sync_folder.mkdir(parents=True, exist_ok=True)

    def tearDown(self) -> None:
        set_paths(self._orig_paths)
        self._tmp.cleanup()

    def test_two_pc_sync_preserves_secrets_and_merges_rules(self) -> None:
        # --- PC 1: configura chiave API, salva 1 documento + 1 regola ed esporta ---
        set_paths(self.pc1_paths)
        init_db()
        set_api_key_in_db("PC1-SECRET-GEMINI-KEY")
        set_sync_folder(str(self.sync_folder))
        create_rule(
            {
                "nome": "Regola PC1",
                "pattern_match": "FORNITORE_PC1",
                "azione_tipo": "SET_TIPO_DOCUMENTO",
                "azione_valore": "FATTURA",
            }
        )
        src_pdf = self.pc1_paths.data_root / "doc_pc1.pdf"
        src_pdf.write_bytes(_blank_pdf())
        arch_pdf = archive_document_file(src_pdf, "COMOLI", "26PR900", 2026, 12, "DDT")
        doc_id, _st, _m = save_extracted_document(
            fornitore="COMOLI FERRARI",
            destinatario_nome="CLIENTE SRL",
            destinatario_piva="01234567890",
            tipo_documento="DDT",
            numero_ddt="26PR900",
            data_ddt="2026-12-15",
            pdf_path=str(arch_pdf),
            pdf_sha256="sha_pc1_900",
            totale_dichiarato=100.0,
            imponibile=100.0,
            iva_importo=22.0,
            totale_ivato=122.0,
            data_scadenza=None,
            riferimenti_ddt=None,
            ddt_cieco=False,
            modello_ai="gemini-2.5-flash",
            righe_in=[{"codice_articolo": "ART9", "quantita": 2, "prezzo_unitario": 50.0}],
            extracted_text="Documento di Trasporto 26PR900",
        )

        exp = export_sync_snapshot(include_settings=True)
        self.assertTrue(exp["ok"])
        self.assertEqual(exp["documents_count"], 1)

        # Verifica CRITICA: nello snapshot SQLite esportato in cloud NON devono esserci segreti DPAPI!
        remote_db = self.sync_folder / SYNC_DB_FILENAME
        conn = sqlite3.connect(str(remote_db))
        try:
            keys = {r[0] for r in conn.execute("SELECT chiave FROM impostazioni").fetchall()}
        finally:
            conn.close()
        for forbidden in LOCAL_ONLY_SETTING_KEYS:
            self.assertNotIn(forbidden, keys)

        # --- PC 2: ha la SUA chiave API e una SUA regola locale, poi importa da Sync ---
        set_paths(self.pc2_paths)
        init_db()
        set_api_key_in_db("PC2-OWN-SECRET-KEY")
        set_sync_folder(str(self.sync_folder))
        create_rule(
            {
                "nome": "Regola PC2",
                "pattern_match": "FORNITORE_PC2",
                "azione_tipo": "SET_TIPO_DOCUMENTO",
                "azione_valore": "PREVENTIVO",
            }
        )

        status = check_sync_status()
        self.assertTrue(status["configured"])
        self.assertTrue(status["remote_newer"])
        self.assertTrue(status["checksum_valid"])
        self.assertFalse(status["remote_schema_newer"])

        imp = import_sync_snapshot(include_settings=True)
        self.assertTrue(imp["ok"])
        self.assertEqual(imp["rules_preserved"], 1)

        # PC 2 vede il documento di PC 1 + PDF archiviato
        docs_pc2 = list_documents()
        self.assertEqual(len(docs_pc2), 1)
        detail = get_document_detail(doc_id)
        self.assertIsNotNone(detail)
        # Il PDF è stato copiato dentro archive_dir di PC 2
        rel_pdf = Path("DDT") / "2026" / "12" / "COMOLI" / "DDT_26PR900.pdf"
        self.assertIsNotNone(resolve_archived_path(str(rel_pdf)))

        # PC 2 ha conservato la PROPRIA API Key e sia la regola di PC 1 sia la regola di PC 2
        pc2_key, pc2_src = get_effective_api_key()
        self.assertEqual(pc2_key, "PC2-OWN-SECRET-KEY")
        self.assertEqual(pc2_src, "DB")
        rule_names = {r["nome"] for r in list_rules()}
        self.assertIn("Regola PC1", rule_names)
        self.assertIn("Regola PC2", rule_names)

    def test_sync_blocks_corrupted_db_and_newer_schema(self) -> None:
        set_paths(self.pc1_paths)
        init_db()
        set_sync_folder(str(self.sync_folder))
        self.assertTrue(export_sync_snapshot()["ok"])

        # 1) Simula PC remoto con versione schema più nuova -> import bloccato!
        manifest_path = self.sync_folder / SYNC_MANIFEST_FILENAME
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        manifest["schema_version"] = 999
        manifest["app_version"] = "9.9.9"
        manifest_path.write_text(json.dumps(manifest), encoding="utf-8")

        set_paths(self.pc2_paths)
        init_db()
        set_sync_folder(str(self.sync_folder))
        res_schema = import_sync_snapshot()
        self.assertFalse(res_schema["ok"])
        self.assertTrue(res_schema.get("schema_mismatch"))

        # 2) Ripristina schema ma altera il file DB remoto -> checksum SHA-256 non valido -> import bloccato!
        from backend.version import SCHEMA_VERSION
        manifest["schema_version"] = SCHEMA_VERSION
        manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
        remote_db = self.sync_folder / SYNC_DB_FILENAME
        remote_db.write_bytes(remote_db.read_bytes() + b"CORRUPT")
        res_chk = import_sync_snapshot()
        self.assertFalse(res_chk["ok"])
        self.assertTrue(res_chk.get("checksum_error"))


if __name__ == "__main__":
    unittest.main()
