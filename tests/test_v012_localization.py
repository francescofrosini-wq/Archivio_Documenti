"""Test automatici V012-06: Profilo localizzazione, UI preferences, font presets, export Excel localizzato e presenza PDF.js offline."""

import io
import tempfile
import unittest
from pathlib import Path

from fastapi.testclient import TestClient
from openpyxl import load_workbook

from backend.config import DataPaths, PROJECT_ROOT, set_paths
from backend.domain.smart_merge import save_extracted_document
from backend.server import app
from backend.storage import database as db


class TestV012LocalizationAndAssets(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        set_paths(DataPaths.from_root(Path(self._tmp.name)))
        db.init_db()
        db.set_company_profile("MILLE ELETTRICA SRL", "01234567890", "MILLE ELETTRICA")
        self.client = TestClient(app, base_url="http://127.0.0.1:8765")

    def tearDown(self) -> None:
        set_paths(None)
        self._tmp.cleanup()

    def test_localization_and_ui_preferences_roundtrip(self) -> None:
        r_save = self.client.post(
            "/api/settings/localization",
            json={"date_format": "DD/MM/YY", "number_format": "CH", "text_case_mode": "upper"},
        )
        self.assertEqual(r_save.status_code, 200)
        self.assertEqual(r_save.json()["date_format"], "DD/MM/YY")
        self.assertEqual(r_save.json()["number_format"], "CH")
        self.assertEqual(r_save.json()["text_case_mode"], "upper")

        r_ui = self.client.post(
            "/api/settings/ui-preferences",
            json={
                "shortcut_profile": "danea",
                "show_technical": True,
                "show_sidebar_clock": False,
                "font_family": "readable",
            },
        )
        self.assertEqual(r_ui.status_code, 200)
        ui = r_ui.json()
        self.assertEqual(ui["font_family"], "readable")
        self.assertTrue(ui["show_technical"])
        self.assertFalse(ui["show_sidebar_clock"])
        self.assertEqual(ui["shortcut_profile"], "danea")

        # Verifica che /api/status esponga le preferenze
        st = self.client.get("/api/status").json()
        self.assertEqual(st["localization"]["date_format"], "DD/MM/YY")
        self.assertEqual(st["ui_preferences"]["font_family"], "readable")

    def test_excel_export_uses_localized_date_and_uppercase_when_enabled(self) -> None:
        save_extracted_document(
            fornitore="Comoli Ferrari spa",
            destinatario_nome="MILLE ELETTRICA SRL",
            destinatario_piva="01234567890",
            tipo_documento="DDT",
            numero_ddt="999",
            data_ddt="2026-12-03",
            pdf_path="",
            pdf_sha256="sha-exp-loc",
            totale_dichiarato=25.0,
            imponibile=25.0,
            iva_importo=5.5,
            totale_ivato=30.5,
            data_scadenza=None,
            riferimenti_ddt=None,
            ddt_cieco=False,
            modello_ai="test",
            extracted_text="DDT DOCUMENTO DI TRASPORTO",
            righe_in=[],
        )
        self.client.post(
            "/api/settings/localization",
            json={"date_format": "DD/MM/YYYY", "number_format": "IT", "text_case_mode": "upper"},
        )
        resp = self.client.get("/api/export/excel")
        self.assertEqual(resp.status_code, 200)
        wb = load_workbook(io.BytesIO(resp.content))
        ws = wb["Documenti"]
        row = list(ws.iter_rows(min_row=2, max_row=2, values_only=True))[0]
        self.assertEqual(row[2], "COMOLI FERRARI SPA")
        self.assertEqual(row[4], "03/12/2026")

    def test_pdfjs_local_vendor_files_present(self) -> None:
        vendor_dir = PROJECT_ROOT / "frontend" / "vendor" / "pdfjs"
        self.assertTrue((vendor_dir / "pdf.min.mjs").exists())
        self.assertTrue((vendor_dir / "pdf.worker.min.mjs").exists())
        self.assertTrue((vendor_dir / "LICENSE").exists())
        self.assertGreater((vendor_dir / "pdf.min.mjs").stat().st_size, 100_000)

    def test_trash_route_serves_html(self) -> None:
        resp = self.client.get("/cestino")
        self.assertEqual(resp.status_code, 200)
        self.assertIn("Archivio Documenti Pro", resp.text)


if __name__ == "__main__":
    unittest.main()
