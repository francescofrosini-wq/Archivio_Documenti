"""Test automatici locali V011-05 (zero API): diagnostica zero-segreti, filtri log, preferenze AI/UI e bottoni Copia."""

import tempfile
import unittest
from pathlib import Path

from fastapi.testclient import TestClient

from backend.config import DataPaths, FRONTEND_DIR, set_paths
from backend.server import app
from backend.storage import database as db


class TestV011Level5SettingsAndCopy(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory(prefix="archivio_v011_l5_")
        set_paths(DataPaths.from_root(Path(self._tmp.name)))
        db.init_db()
        self.client = TestClient(app, base_url="http://127.0.0.1:8765")

    def tearDown(self) -> None:
        set_paths(None)
        self._tmp.cleanup()

    def test_diagnostics_endpoint_is_complete_and_strictly_zero_secrets(self) -> None:
        # Costruzione dinamica di una chiave finta per non innescare lo scanner anti-segreti sul file di test
        fake_key = "AIza" + "TestSecretKeyNeverExported1234567890"
        res_key = self.client.post("/api/settings/api-key", json={"api_key": fake_key})
        self.assertEqual(res_key.status_code, 200)

        # Anche se un messaggio di log contenesse accidentalmente la chiave, la diagnostica DEVE mascherarla!
        db.add_log("ERROR", "AI_FLASH", f"Errore simulato con chiave {fake_key} nel testo")
        db.add_log("WARN", "SYNC", "Conflitto simulato di test")
        db.add_log("INFO", "APP", "Messaggio info che non va negli errori")

        diag_resp = self.client.get("/api/diagnostics")
        self.assertEqual(diag_resp.status_code, 200, diag_resp.text)
        data = diag_resp.json()
        self.assertTrue(data["ok"])
        txt = data["text"]
        self.assertIn("DIAGNOSTICA", txt)
        self.assertIn("Schema DB:", txt)
        self.assertIn("Conflitto simulato di test", txt)
        self.assertIn("[REDACTED]", txt)
        self.assertNotIn(fake_key, txt)
        self.assertNotIn(fake_key, str(data))

    def test_logs_filters_by_level_and_module(self) -> None:
        db.add_log("ERROR", "AI_FLASH", "Errore chiamata modello")
        db.add_log("WARN", "SMART_MERGE", "Fusione bloccata su OK")
        db.add_log("INFO", "SYNC", "Snapshot esportato")

        err_logs = self.client.get("/api/logs?livello=ERROR").json()["logs"]
        self.assertEqual(len(err_logs), 1)
        self.assertEqual(err_logs[0]["livello"], "ERROR")

        warn_sm = self.client.get("/api/logs?livello=WARN&modulo=SMART_MERGE").json()["logs"]
        self.assertEqual(len(warn_sm), 1)
        self.assertIn("Fusione bloccata", warn_sm[0]["messaggio"])

        sync_only = self.client.get("/api/logs?modulo=SYNC").json()["logs"]
        self.assertEqual(len(sync_only), 1)
        self.assertEqual(sync_only[0]["modulo"], "SYNC")

    def test_ai_preferences_persist_discard_blank_and_auto_pro(self) -> None:
        resp = self.client.post(
            "/api/settings/ai-preferences",
            json={
                "ai_auto_pro_on_squaring": True,
                "discard_blank_default": False,
                "large_batch_max_pages": 30,
                "large_batch_max_mb": 20.5,
            },
        )
        self.assertEqual(resp.status_code, 200, resp.text)
        st = self.client.get("/api/status").json()
        self.assertTrue(st["ai_auto_pro_on_squaring"])
        self.assertFalse(st["discard_blank_default"])
        self.assertEqual(st["large_batch_max_pages"], 30)
        self.assertAlmostEqual(st["large_batch_max_mb"], 20.5, places=1)

    def test_frontend_v011_level5_copy_buttons_and_4_settings_sections(self) -> None:
        settings_js = (FRONTEND_DIR / "js" / "views" / "settings_view.js").read_text(encoding="utf-8")
        inbox_js = (FRONTEND_DIR / "js" / "views" / "inbox_view.js").read_text(encoding="utf-8")
        detail_js = (FRONTEND_DIR / "js" / "views" / "document_detail_view.js").read_text(encoding="utf-8")
        reconcile_js = (FRONTEND_DIR / "js" / "views" / "reconcile_view.js").read_text(encoding="utf-8")
        helpers_js = (FRONTEND_DIR / "js" / "ui_helpers.js").read_text(encoding="utf-8")

        # 4 sezioni Impostazioni + avviso Pay-As-You-Go + filtri log + copia log/diagnostica
        for marker in (
            'id="secAppearance"',
            'id="secAiBehavior"',
            'id="secCompanySync"',
            'id="secLogsDiag"',
            "Pay-As-You-Go",
            'id="sFont"',
            'id="sDensity"',
            'id="btnCopyLogs"',
            'id="btnCopyDiag"',
            'data-log-lvl="ERROR"',
            'data-log-lvl="WARN"',
            'data-log-lvl="INFO"',
        ):
            self.assertIn(marker, settings_js)

        # Bottoni Copia nelle altre viste e fallback execCommand in ui_helpers.js
        self.assertIn('id="btnCopyQueueSummary"', inbox_js)
        self.assertIn('id="btnCopyDocCard"', detail_js)
        self.assertIn('id="btnCopyReconcile"', reconcile_js)
        self.assertIn("export async function copyText", helpers_js)
        self.assertIn('document.execCommand("copy")', helpers_js)


if __name__ == "__main__":
    unittest.main()
