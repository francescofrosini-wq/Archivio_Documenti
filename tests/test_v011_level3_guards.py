"""Test automatici locali V011-03 (zero API): regole post-Gemini su scansioni, SET_DIVISORE, guardia molt=1.0 e correzioni visibili."""

import tempfile
import unittest
from pathlib import Path

from fastapi.testclient import TestClient

from backend.config import DataPaths, set_paths
from backend.domain.accounting import recalc_lines_and_total
from backend.domain.rules_engine import create_rule
from backend.domain.smart_merge import save_extracted_document
from backend.server import app
from backend.storage import database as db


class TestV011Level3GuardsAndRules(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory(prefix="archivio_v011_l3_")
        set_paths(DataPaths.from_root(Path(self._tmp.name)))
        db.init_db()
        self.client = TestClient(app, base_url="http://127.0.0.1:8765")

    def tearDown(self) -> None:
        set_paths(None)
        self._tmp.cleanup()

    def test_multiplier_guard_fixes_forgotten_1000_even_from_1_0_and_stays_ok(self) -> None:
        # Gemini ha dimenticato /1000 (moltiplicatore=1.0), ma importo_dichiarato=23.74 combacia con 0.001!
        doc_id, stato, _merged = save_extracted_document(
            fornitore="COMOLI FERRARI SPA",
            destinatario_nome="",
            destinatario_piva="",
            tipo_documento="DDT",
            numero_ddt="DDT-1000",
            data_ddt="2026-03-10",
            pdf_path="",
            pdf_sha256="sha_test_1000",
            totale_dichiarato=23.74,
            imponibile=23.74,
            iva_importo=None,
            totale_ivato=None,
            data_scadenza=None,
            riferimenti_ddt=None,
            ddt_cieco=False,
            modello_ai="mock-flash",
            righe_in=[
                {
                    "codice_articolo": "FG16",
                    "codice_bobina": "AB12345",  # codice imballo -> scartato (Regola 2)
                    "descrizione": "Cavo 3G2,5",
                    "unita_misura": "MT",
                    "quantita": 100.0,
                    "moltiplicatore": 1.0,  # dimenticato /1000!
                    "prezzo_unitario": 237.40,
                    "sconti": "22",  # sconto fantasma = IVA -> azzerato (Regola 1)
                    "importo_dichiarato": 23.74,
                    "aliquota_iva": 22.0,
                }
            ],
            extracted_text="",  # scansione pura!
            evidenza_trasporto="Documento di trasporto",
        )

        # Scelta A confermata: quadra al centesimo -> OK (zero falso allarme giallo!) + auto_corrections popolato!
        self.assertEqual(stato, "OK")
        det = self.client.get(f"/api/documents/{doc_id}").json()["document"]
        self.assertAlmostEqual(det["totale_calcolato"], 23.74, places=2)
        self.assertAlmostEqual(det["righe"][0]["moltiplicatore"], 0.001, places=6)
        self.assertEqual(det["righe"][0]["codice_bobina"], "")
        self.assertEqual(det["righe"][0]["sconti"], "0")
        self.assertGreaterEqual(det["auto_corrections_count"], 3)
        joined = " | ".join(det["auto_corrections"]).lower()
        self.assertIn("0.001", joined)
        self.assertIn("ab12345", joined)
        self.assertIn("iva", joined)

        # Anche in lista documenti il conteggio e' esposto per l'iconcina discreta 🔧
        docs_list = self.client.get("/api/documents").json()["documents"]
        self.assertEqual(docs_list[0]["auto_corrections_count"], det["auto_corrections_count"])

    def test_post_gemini_rules_work_on_scans_and_set_divisore_applies_safely(self) -> None:
        create_rule(
            {
                "nome": "Pancani divisore cavi",
                "pattern_match": "PANCANI_CAVI",
                "azione_tipo": "SET_DIVISORE",
                "azione_valore": "1000",
            }
        )
        create_rule(
            {
                "nome": "Conto visione scansione",
                "pattern_match": "MATERIALE IN PROVA",
                "azione_tipo": "SET_TIPO_DOCUMENTO",
                "azione_valore": "CONTO_VISIONE",
            }
        )

        # 1) Test SET_DIVISORE applicato su scansione (extracted_text="") senza importo_dichiarato
        doc_id, stato, _ = save_extracted_document(
            fornitore="PANCANI_CAVI SRL",
            destinatario_nome="",
            destinatario_piva="",
            tipo_documento="DDT",
            numero_ddt="PC-77",
            data_ddt="2026-03-11",
            pdf_path="",
            pdf_sha256="sha_pc_77",
            totale_dichiarato=50.0,
            imponibile=50.0,
            iva_importo=None,
            totale_ivato=None,
            data_scadenza=None,
            riferimenti_ddt=None,
            ddt_cieco=False,
            modello_ai="mock-flash",
            righe_in=[
                {
                    "descrizione": "Cavo unipolare",
                    "quantita": 200.0,
                    "moltiplicatore": 1.0,
                    "prezzo_unitario": 250.0,
                    "sconti": "0",
                    "importo_dichiarato": None,
                }
            ],
            extracted_text="",
            evidenza_trasporto="Documento di trasporto",
        )
        self.assertEqual(stato, "OK")
        det = db.get_document_detail(doc_id)
        self.assertAlmostEqual(det["righe"][0]["moltiplicatore"], 0.001, places=6)
        self.assertAlmostEqual(det["totale_calcolato"], 50.0, places=2)
        self.assertTrue(any("SET_DIVISORE" in c for c in det["auto_corrections"]))

        # 2) SET_DIVISORE NON deve rompere una riga che quadra gia' con molt=1.0
        corrs = []
        rows, tot = recalc_lines_and_total(
            [{"descrizione": "Interruttore PZ", "quantita": 2, "moltiplicatore": 1.0, "prezzo_unitario": 15.0, "importo_dichiarato": 30.0}],
            default_divisor=1000.0,
            collect_corrections=corrs,
        )
        self.assertAlmostEqual(rows[0]["moltiplicatore"], 1.0, places=6)
        self.assertAlmostEqual(tot, 30.0, places=2)

        # 3) Regola SET_TIPO_DOCUMENTO dopo Gemini su scansione (extracted_text="")
        doc_cv, stato_cv, _ = save_extracted_document(
            fornitore="FORNITORE X",
            destinatario_nome="",
            destinatario_piva="",
            tipo_documento="DDT",
            numero_ddt="CV-12",
            data_ddt="2026-03-12",
            pdf_path="",
            pdf_sha256="sha_cv_12",
            totale_dichiarato=None,
            imponibile=None,
            iva_importo=None,
            totale_ivato=None,
            data_scadenza=None,
            riferimenti_ddt=None,
            ddt_cieco=False,
            modello_ai="mock-flash",
            righe_in=[{"descrizione": "MATERIALE IN PROVA QUADRO", "quantita": 1, "prezzo_unitario": 10.0}],
            extracted_text="",
        )
        det_cv = db.get_document_detail(doc_cv)
        self.assertEqual(det_cv["tipo_documento"], "CONTO_VISIONE")
        self.assertEqual(stato_cv, "DA_REVISIONARE")

    def test_ddt_cieco_rilevato_deterministicamente_senza_prezzi(self) -> None:
        # Bug reale #62 Comoli / #64 Hilti: anche se Gemini lascia ddt_cieco=False,
        # un DDT con righe tutte a prezzo 0 e imponibile/totale None deve andare in DDT CIECO.
        doc_id, stato, _ = save_extracted_document(
            fornitore="COMOLI FERRARI SPA",
            destinatario_nome="AVR SRLS",
            destinatario_piva="",
            tipo_documento="DDT",
            numero_ddt="26SE199820",
            data_ddt="2026-08-14",
            pdf_path="",
            pdf_sha256="sha_cieco_62",
            totale_dichiarato=None,
            imponibile=None,
            iva_importo=None,
            totale_ivato=None,
            data_scadenza=None,
            riferimenti_ddt=None,
            ddt_cieco=False,
            modello_ai="mock-flash",
            righe_in=[
                {"codice_articolo": "CAVO1", "descrizione": "Cavo FG16", "quantita": 100.0, "prezzo_unitario": 0.0},
                {"codice_articolo": "TUBO2", "descrizione": "Tubo RK", "quantita": 20.0, "prezzo_unitario": 0.0},
            ],
            extracted_text="D.D.T. 26SE199820 documento di trasporto",
        )
        self.assertEqual(stato, "DDT CIECO")
        det = db.get_document_detail(doc_id)
        self.assertEqual(int(det["ddt_cieco"]), 1)


if __name__ == "__main__":
    unittest.main()
