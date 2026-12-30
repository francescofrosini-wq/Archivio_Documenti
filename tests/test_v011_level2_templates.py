"""Test automatici locali V011-02 (zero API): migrazione m003/tubi vuoti, 50+ Template a 2 velocità, cambio layout, valute UE e PRO auto."""

import io
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient
from PIL import Image, ImageDraw
from pypdf import PdfReader, PdfWriter

from backend.config import DataPaths, get_network_mode, set_paths
from backend.domain.rules_engine import create_rule
from backend.pipeline.prompts import DocumentoEstratto, EstrazioneMultipla, RigaEstratta
from backend.pipeline.template_selector import (
    match_vendor_templates_from_text,
    select_initial_templates,
)
from backend.server import app
from backend.storage import database as db
from tests.test_local_pipeline import _make_text_pdf


def _make_scan_pdf_single_page() -> bytes:
    im = Image.new("RGB", (900, 1200), (250, 250, 250))
    draw = ImageDraw.Draw(im)
    for y in range(80, 1000, 45):
        draw.rectangle([60, y, 840, y + 14], fill=(25, 25, 25))
    buf_im = io.BytesIO()
    im.save(buf_im, format="PDF")
    rd = PdfReader(io.BytesIO(buf_im.getvalue()))
    wr = PdfWriter()
    wr.add_page(rd.pages[0])
    out = io.BytesIO()
    wr.write(out)
    return out.getvalue()


class TestV011Level2TemplatesAndSchema(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory(prefix="archivio_v011_l2_")
        set_paths(DataPaths.from_root(Path(self._tmp.name)))
        db.init_db()
        self.client = TestClient(app, base_url="http://127.0.0.1:8765")

    def tearDown(self) -> None:
        set_paths(None)
        self._tmp.cleanup()

    def test_m003_tubi_vuoti_and_network_mode(self) -> None:
        self.assertEqual(get_network_mode(), "LOCAL_SINGLE")
        rule = create_rule({"nome": "R1", "pattern_match": "TEST_UUID", "azione_tipo": "SET_TIPO_DOCUMENTO", "azione_valore": "FATTURA"})
        self.assertTrue(bool(rule.get("record_uuid")))
        self.assertEqual(rule.get("azienda_id"), "DEFAULT")

        tpls = db.list_templates()
        self.assertGreaterEqual(len(tpls), 1)
        self.assertTrue(bool(tpls[0].get("record_uuid")))
        self.assertEqual(tpls[0].get("azienda_id"), "DEFAULT")

    def test_multi_type_variants_and_local_vendor_match_sends_all_vendor_templates(self) -> None:
        # Aggiungiamo FATTURA e variante V2 per COMOLI + altri 14 fornitori (superando il vecchio limite di 12!)
        db.upsert_template(
            {
                "fornitore_key": "COMOLI",
                "fornitore_label": "Comoli, Ferrari & C. S.p.A.",
                "tipo_documento": "FATTURA",
                "variante": "DEFAULT",
                "area_fiscale": "IT",
                "parole_riconoscimento": "COMOLI, FERRARI, 00123456789",
                "istruzioni_ai": "Fattura Comoli colonne standard",
                "approvato": True,
                "attivo": True,
            }
        )
        db.upsert_template(
            {
                "fornitore_key": "COMOLI",
                "fornitore_label": "Comoli, Ferrari & C. S.p.A.",
                "tipo_documento": "DDT",
                "variante": "V2_2026",
                "area_fiscale": "IT",
                "parole_riconoscimento": "COMOLI, FERRARI",
                "istruzioni_ai": "Nuovo layout DDT Comoli 2026",
                "approvato": True,
                "attivo": True,
            }
        )
        for i in range(1, 16):
            db.upsert_template(
                {
                    "fornitore_key": f"FORN{i:02d}",
                    "fornitore_label": f"Fornitore Europeo {i:02d} GmbH",
                    "tipo_documento": "FATTURA",
                    "area_fiscale": "UE",
                    "parole_riconoscimento": f"FORN{i:02d}, DE99900{i:02d}",
                    "istruzioni_ai": f"Istruzioni fornitore {i:02d}",
                    "approvato": True,
                    "attivo": True,
                }
            )

        all_tpls = db.list_templates(only_approved=True, only_active=True)
        self.assertGreaterEqual(len(all_tpls), 18)

        # Match locale su PDF con testo COMOLI -> restituisce TUTTI e 3 i template attivi di COMOLI (DDT, FATTURA, V2_2026)
        matched = match_vendor_templates_from_text("DOCUMENTO DI TRASPORTO COMOLI FERRARI SPA", templates=all_tpls)
        self.assertEqual(len(matched), 3)
        self.assertTrue(all(m["fornitore_key"] == "COMOLI" for m in matched))

        # Toggle disattiva la variante V2 -> restano 2 template attivi
        v2 = [m for m in matched if m["variante"] == "V2_2026"][0]
        r_tog = self.client.post(f"/api/templates/{v2['id']}/toggle")
        self.assertEqual(r_tog.status_code, 200)
        matched_after = match_vendor_templates_from_text("COMOLI FERRARI")
        self.assertEqual(len(matched_after), 2)

        # Scansione pura (testo vuoto) -> top 10 piu' usati
        scan_tpls, strat = select_initial_templates("", scan_limit=10)
        self.assertEqual(strat, "SCAN_TOP_USED")
        self.assertEqual(len(scan_tpls), 10)

    def test_two_speed_scan_second_pass_and_layout_health_and_free_reprocess(self) -> None:
        # Creiamo 12 template molto usati + il 13° fornitore PANCANI con 0 usi (fuori dal top 10)
        for i in range(1, 12):
            t = db.upsert_template(
                {
                    "fornitore_key": f"TOP{i:02d}",
                    "fornitore_label": f"Top Fornitore {i:02d}",
                    "tipo_documento": "DDT",
                    "istruzioni_ai": f"Regole top {i}",
                }
            )
            for _ in range(3):
                db.record_template_outcome(t["id"], success=True)

        pancani = db.upsert_template(
            {
                "fornitore_key": "PANCANI",
                "fornitore_label": "Elettroforniture Pancani Srl",
                "tipo_documento": "DDT",
                "parole_riconoscimento": "PANCANI",
                "istruzioni_ai": "Layout speciale Pancani con divisore /1000",
            }
        )

        # 1° giro Flash (top 10 senza Pancani) -> restituisce SQUADRATURA (100 vs 200)
        bad_doc = EstrazioneMultipla(
            documenti=[
                DocumentoEstratto(
                    fornitore="Elettroforniture Pancani Srl",
                    tipo_documento="DDT",
                    numero_documento="DDT-55",
                    data_documento="2026-02-10",
                    imponibile=200.0,
                    valuta="EUR",
                    area_fiscale="IT",
                    nota_a_mano="Cantiere Rossi",
                    righe=[RigaEstratta(descrizione="Cavo", quantita=1, prezzo_unitario=100.0, importo_dichiarato=100.0)],
                )
            ]
        )
        # 2° giro mirato Flash (con template Pancani) -> quadra perfettamente!
        good_doc = EstrazioneMultipla(
            documenti=[
                DocumentoEstratto(
                    fornitore="Elettroforniture Pancani Srl",
                    tipo_documento="DDT",
                    numero_documento="DDT-55",
                    data_documento="2026-02-10",
                    imponibile=200.0,
                    valuta="EUR",
                    area_fiscale="IT",
                    nota_a_mano="Cantiere Rossi",
                    evidenza_trasporto="DDT n. DDT-55 - Causale vendita - Vettore corriere",
                    righe=[RigaEstratta(descrizione="Cavo", quantita=2, prezzo_unitario=100.0, importo_dichiarato=200.0)],
                )
            ]
        )

        scan_pdf = _make_scan_pdf_single_page()
        calls_seen = []

        def fake_flash(grp, force_pro=False, templates_block=None, free_reading=False):
            calls_seen.append({"force_pro": force_pro, "has_pancani": "PANCANI" in (templates_block or "").upper()})
            if len(calls_seen) == 1:
                return bad_doc, "mock-flash", 0.1
            return good_doc, "mock-flash", 0.1

        with patch("backend.api.upload_routes.extract_prepared_group_with_flash", side_effect=fake_flash):
            r = self.client.post(
                "/api/upload-batch?sync_mode=true&intake_mode=SINGOLO",
                files=[("files", ("scan_pancani.pdf", scan_pdf, "application/pdf"))],
            )
        self.assertEqual(r.status_code, 200)
        self.assertEqual(len(calls_seen), 2)
        self.assertFalse(calls_seen[0]["has_pancani"])
        self.assertTrue(calls_seen[1]["has_pancani"])

        doc_id = r.json()["sync_result"]["document_ids"][0]
        detail = self.client.get(f"/api/documents/{doc_id}").json()["document"]
        self.assertEqual(detail["stato"], "OK")
        self.assertEqual(detail["nota_a_mano"], "Cantiere Rossi")
        self.assertEqual(detail["template_usato_id"], pancani["id"])
        self.assertTrue(bool(detail["record_uuid"]))

        # Test salute cambio layout: 2 fallimenti consecutivi -> layout_warning=1 sul template!
        db.record_template_outcome(pancani["id"], success=False)
        db.record_template_outcome(pancani["id"], success=False)
        tpl_after = db.get_template_by_id(pancani["id"])
        self.assertEqual(tpl_after["layout_warning"], 1)

        # Test rielaborazione lettura libera (mode="free" -> free_reading=True!)
        with patch("backend.api.documents_routes.extract_pdf_with_gemini", return_value=(good_doc, "mock-flash-free", 0.1)) as mock_free:
            r_free = self.client.post(f"/api/documents/{doc_id}/reprocess", json={"mode": "free"})
        self.assertEqual(r_free.status_code, 200)
        self.assertTrue(mock_free.call_args.kwargs.get("free_reading"))

    def test_auto_pro_on_squaring_and_eu_currency_fields(self) -> None:
        # Attiviamo la spunta auto-PRO sulle SQUADRATURE
        db.set_setting("ai_auto_pro_on_squaring", "1")
        st = self.client.get("/api/status").json()
        self.assertTrue(st["ai_auto_pro_on_squaring"])

        pdf_eu = _make_text_pdf("INVOICE ACME LONDON LTD VAT GB123456 2026-03-01 TOTAL 100.00 USD")
        flash_bad = EstrazioneMultipla(
            documenti=[
                DocumentoEstratto(
                    fornitore="ACME LONDON LTD",
                    tipo_documento="FATTURA",
                    numero_documento="INV-77",
                    data_documento="2026-03-01",
                    imponibile=100.0,
                    valuta="USD",
                    area_fiscale="EXTRA_UE",
                    righe=[RigaEstratta(descrizione="Sensor", quantita=1, prezzo_unitario=80.0, importo_dichiarato=80.0)],
                )
            ]
        )
        pro_good = EstrazioneMultipla(
            documenti=[
                DocumentoEstratto(
                    fornitore="ACME LONDON LTD",
                    tipo_documento="FATTURA",
                    numero_documento="INV-77",
                    data_documento="2026-03-01",
                    imponibile=100.0,
                    valuta="USD",
                    area_fiscale="EXTRA_UE",
                    righe=[RigaEstratta(descrizione="Sensor", quantita=1, prezzo_unitario=100.0, importo_dichiarato=100.0)],
                )
            ]
        )
        pro_calls = []

        def fake_extract(grp, force_pro=False, templates_block=None, free_reading=False):
            pro_calls.append(force_pro)
            return (pro_good, "gemini-2.5-pro", 0.2) if force_pro else (flash_bad, "gemini-2.5-flash", 0.1)

        with patch("backend.api.upload_routes.extract_prepared_group_with_flash", side_effect=fake_extract):
            r = self.client.post(
                "/api/upload-batch?sync_mode=true&intake_mode=SINGOLO",
                files=[("files", ("acme_usd.pdf", pdf_eu, "application/pdf"))],
            )
        self.assertEqual(r.status_code, 200)
        self.assertEqual(pro_calls, [False, True])  # Prima Flash -> SQUADRATURA -> poi PRO automatico!

        doc_id = r.json()["sync_result"]["document_ids"][0]
        # Aggiorniamo tasso di cambio -> calcola controvalore EUR
        r_upd = self.client.put(
            f"/api/documents/{doc_id}",
            json={"valuta": "USD", "area_fiscale": "EXTRA_UE", "tasso_cambio": 0.92},
        )
        self.assertEqual(r_upd.status_code, 200)
        doc_upd = r_upd.json()["document"]
        self.assertEqual(doc_upd["valuta"], "USD")
        self.assertEqual(doc_upd["area_fiscale"], "EXTRA_UE")
        self.assertAlmostEqual(doc_upd["controvalore_eur"], 92.0, places=2)

    def test_template_stopwords_prevent_cross_vendor_false_match(self) -> None:
        from backend.pipeline.template_selector import match_vendor_templates_from_text, sanitize_recognition_keywords

        cleaned = sanitize_recognition_keywords("Amazon EU, Fattura, Italia, SRL, DDT, IVA", "Amazon EU")
        self.assertIn("Amazon EU", cleaned)
        self.assertNotIn("Fattura", cleaned)
        self.assertNotIn("Italia", cleaned)

        tpl_amazon = {
            "id": 99,
            "fornitore_key": "AMAZONEU",
            "fornitore_label": "Amazon EU S.a r.l.",
            "tipo_documento": "FATTURA",
            "parole_riconoscimento": "Amazon EU, Fattura, DDT, Italia",
            "attivo": 1,
            "approvato": 1,
        }
        # Su un DDT Comoli che contiene la parola "fattura" nel pie' di pagina NON deve fare match!
        hits_comoli = match_vendor_templates_from_text(
            "COMOLI FERRARI SPA DDT 26PR005232 seguiranno fattura Italia",
            templates=[tpl_amazon],
        )
        self.assertEqual(hits_comoli, [])
        # Su una vera fattura Amazon invece fa match!
        hits_amazon = match_vendor_templates_from_text(
            "Amazon EU S.a r.l. Fattura n. PL63LRUPAEUI",
            templates=[tpl_amazon],
        )
        self.assertEqual(len(hits_amazon), 1)


if __name__ == "__main__":
    unittest.main()
