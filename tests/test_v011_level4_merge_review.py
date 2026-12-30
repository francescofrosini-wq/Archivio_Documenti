"""Test automatici locali V011-04 (zero API): protezione Smart Merge su OK, unione orfani (righe+PDF), navigazione e alias 1-clic."""

import tempfile
import unittest
from pathlib import Path

from fastapi.testclient import TestClient
from pypdf import PdfReader

from backend.config import DataPaths, get_paths, set_paths
from backend.domain.smart_merge import save_extracted_document
from backend.server import app
from backend.storage import database as db
from tests.test_local_pipeline import _make_text_pdf


def _write_single_page_pdf(dest: Path, label: str) -> Path:
    dest.write_bytes(_make_text_pdf(label))
    return dest


class TestV011Level4MergeAndReview(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory(prefix="archivio_v011_l4_")
        set_paths(DataPaths.from_root(Path(self._tmp.name)))
        db.init_db()
        self.client = TestClient(app, base_url="http://127.0.0.1:8765")

    def tearDown(self) -> None:
        set_paths(None)
        self._tmp.cleanup()

    def test_smart_merge_blocks_silent_merge_on_confirmed_ok_document(self) -> None:
        doc_id, stato, merged = save_extracted_document(
            fornitore="COMOLI FERRARI SPA",
            destinatario_nome="",
            destinatario_piva="",
            tipo_documento="DDT",
            numero_ddt="DDT-OK-1",
            data_ddt="2026-04-01",
            pdf_path="",
            pdf_sha256="sha_ok_1",
            totale_dichiarato=100.0,
            imponibile=100.0,
            iva_importo=None,
            totale_ivato=None,
            data_scadenza=None,
            riferimenti_ddt=None,
            ddt_cieco=False,
            modello_ai="mock-flash",
            righe_in=[{"codice_articolo": "A1", "descrizione": "Interruttore", "quantita": 1, "prezzo_unitario": 100.0}],
            extracted_text="Documento di trasporto DDT-OK-1",
        )
        self.assertEqual(stato, "OK")
        self.assertFalse(merged)

        # Arriva un duplicato/riscansione con lo stesso numero: su un documento gia' OK NON deve fondere righe!
        doc_id_2, stato_2, merged_2 = save_extracted_document(
            fornitore="COMOLI FERRARI SPA",
            destinatario_nome="",
            destinatario_piva="",
            tipo_documento="DDT",
            numero_ddt="DDT-OK-1",
            data_ddt="2026-04-01",
            pdf_path="",
            pdf_sha256="sha_ok_1_bis",
            totale_dichiarato=150.0,
            imponibile=150.0,
            iva_importo=None,
            totale_ivato=None,
            data_scadenza=None,
            riferimenti_ddt=None,
            ddt_cieco=False,
            modello_ai="mock-flash",
            righe_in=[{"codice_articolo": "B2", "descrizione": "Riga intrusa", "quantita": 1, "prezzo_unitario": 50.0}],
            extracted_text="Documento di trasporto DDT-OK-1",
        )
        self.assertEqual(doc_id_2, doc_id)
        self.assertEqual(stato_2, "OK")
        self.assertFalse(merged_2)

        det = db.get_document_detail(doc_id)
        self.assertEqual(len(det["righe"]), 1)
        self.assertAlmostEqual(det["totale_calcolato"], 100.0, places=2)
        logs = db.list_logs(livello="WARN")
        self.assertTrue(any("SMART_MERGE" in str(lg.get("modulo")) for lg in logs))

    def test_orphan_merge_candidates_and_merge_into_merges_rows_and_pdf_then_deletes_orphan(self) -> None:
        arch = get_paths().archive_dir
        arch.mkdir(parents=True, exist_ok=True)
        pdf_mother = _write_single_page_pdf(arch / "madre.pdf", "PANCANI DDT-500 PAGINA 1")
        pdf_orphan = _write_single_page_pdf(arch / "orfano.pdf", "PANCANI DDT-500 PAGINA 2 ORFANO")

        # Altro fornitore (deve finire sotto al documento madre nei candidati)
        other_id, _, _ = save_extracted_document(
            fornitore="ALTRO FORNITORE SRL",
            destinatario_nome="",
            destinatario_piva="",
            tipo_documento="FATTURA",
            numero_ddt="FAT-99",
            data_ddt="2026-01-05",
            pdf_path="",
            pdf_sha256="sha_other",
            totale_dichiarato=20.0,
            imponibile=20.0,
            iva_importo=None,
            totale_ivato=None,
            data_scadenza=None,
            riferimenti_ddt=None,
            ddt_cieco=False,
            modello_ai="mock-flash",
            righe_in=[{"codice_articolo": "Z1", "descrizione": "Altro", "quantita": 1, "prezzo_unitario": 20.0}],
            extracted_text="Fattura FAT-99",
        )

        # Documento madre: totale dichiarato 150 €, ma ha solo la prima pagina da 100 € -> SQUADRATURA
        mother_id, mother_stato, _ = save_extracted_document(
            fornitore="PANCANI MATERIALE ELETTRICO",
            destinatario_nome="",
            destinatario_piva="",
            tipo_documento="DDT",
            numero_ddt="DDT-500",
            data_ddt="2026-04-10",
            pdf_path=str(pdf_mother),
            pdf_sha256="sha_mother_500",
            totale_dichiarato=150.0,
            imponibile=150.0,
            iva_importo=None,
            totale_ivato=None,
            data_scadenza=None,
            riferimenti_ddt=None,
            ddt_cieco=False,
            modello_ai="mock-flash",
            righe_in=[{"codice_articolo": "P1", "descrizione": "Cavo pagina 1", "quantita": 1, "prezzo_unitario": 100.0}],
            extracted_text="Documento di trasporto DDT-500",
        )
        self.assertEqual(mother_stato, "SQUADRATURA")

        # Documento orfano (pagina 2 separata): ha 1 riga duplicata + 1 riga nuova da 50 €
        orphan_id, _, _ = save_extracted_document(
            fornitore="PANCANI MATERIALE ELETTRICO",
            destinatario_nome="",
            destinatario_piva="",
            tipo_documento="DA_REVISIONARE",
            numero_ddt="ORFANO-P2",
            data_ddt="2026-04-10",
            pdf_path=str(pdf_orphan),
            pdf_sha256="sha_orphan_p2",
            totale_dichiarato=None,
            imponibile=None,
            iva_importo=None,
            totale_ivato=None,
            data_scadenza=None,
            riferimenti_ddt=None,
            ddt_cieco=False,
            modello_ai="mock-flash",
            righe_in=[
                {"codice_articolo": "P1", "descrizione": "Cavo pagina 1", "quantita": 1, "prezzo_unitario": 100.0},
                {"codice_articolo": "P2", "descrizione": "Morsetti pagina 2", "quantita": 2, "prezzo_unitario": 25.0},
            ],
            extracted_text="",
        )

        # 1) I candidati devono mettere mother_id in cima (stesso fornitore + stessa data + SQUADRATURA)
        cand_resp = self.client.get(f"/api/documents/{orphan_id}/merge-candidates")
        self.assertEqual(cand_resp.status_code, 200)
        cands = cand_resp.json()["candidates"]
        self.assertGreaterEqual(len(cands), 2)
        self.assertEqual(cands[0]["id"], mother_id)
        self.assertIn(other_id, [c["id"] for c in cands])

        # 2) Fusione guidata: unisce righe (dedup), accoda il PDF a 2 pagine, ricalcola -> OK, elimina l'orfano!
        merge_resp = self.client.post(f"/api/documents/{orphan_id}/merge-into", json={"target_doc_id": mother_id})
        self.assertEqual(merge_resp.status_code, 200, merge_resp.text)
        mdata = merge_resp.json()
        self.assertEqual(mdata["added_rows"], 1)
        self.assertEqual(mdata["skipped_rows"], 1)
        self.assertAlmostEqual(mdata["totale_calcolato"], 150.0, places=2)
        self.assertEqual(mdata["stato"], "OK")

        # Verifica che l'orfano sia stato spostato nel Cestino (soft-delete Undo Livello 3)
        orphan_detail = self.client.get(f"/api/documents/{orphan_id}").json()["document"]
        self.assertTrue(orphan_detail["is_deleted"])
        active_ids = {d["id"] for d in self.client.get("/api/documents").json()["documents"]}
        self.assertNotIn(orphan_id, active_ids)

        # Verifica il documento madre aggiornato e il PDF unito da 2 pagine
        updated = mdata["document"]
        self.assertEqual(len(updated["righe"]), 2)
        self.assertTrue(any(f"#{orphan_id}" in c for c in updated["auto_corrections"]))
        merged_pdf = Path(updated["pdf_path"])
        self.assertTrue(merged_pdf.exists())
        self.assertEqual(len(PdfReader(str(merged_pdf)).pages), 2)

    def test_neighbors_navigation_and_review_counter(self) -> None:
        id1, _, _ = save_extracted_document(
            fornitore="F1", destinatario_nome="", destinatario_piva="", tipo_documento="DDT",
            numero_ddt="1", data_ddt="2026-04-01", pdf_path="", pdf_sha256="s1",
            totale_dichiarato=10.0, imponibile=10.0, iva_importo=None, totale_ivato=None,
            data_scadenza=None, riferimenti_ddt=None, ddt_cieco=False, modello_ai="mock",
            righe_in=[{"descrizione": "R1", "quantita": 1, "prezzo_unitario": 10.0}],
            extracted_text="DDT 1",
        )
        id2, _, _ = save_extracted_document(
            fornitore="F2", destinatario_nome="", destinatario_piva="", tipo_documento="DA_REVISIONARE",
            numero_ddt="2", data_ddt="2026-04-02", pdf_path="", pdf_sha256="s2",
            totale_dichiarato=None, imponibile=None, iva_importo=None, totale_ivato=None,
            data_scadenza=None, riferimenti_ddt=None, ddt_cieco=False, modello_ai="mock",
            righe_in=[{"descrizione": "R2", "quantita": 1, "prezzo_unitario": 10.0}],
            extracted_text="",
        )
        id3, _, _ = save_extracted_document(
            fornitore="F3", destinatario_nome="", destinatario_piva="", tipo_documento="DDT",
            numero_ddt="3", data_ddt="2026-04-03", pdf_path="", pdf_sha256="s3",
            totale_dichiarato=99.0, imponibile=99.0, iva_importo=None, totale_ivato=None,
            data_scadenza=None, riferimenti_ddt=None, ddt_cieco=False, modello_ai="mock",
            righe_in=[{"descrizione": "R3", "quantita": 1, "prezzo_unitario": 10.0}],
            extracted_text="DDT 3",
        )

        # v0.1.2: navigazione ◀ Prec. decrementa ID, Succ. ▶ incrementa ID -> [id1, id2, id3]
        nb3 = self.client.get(f"/api/documents/{id3}/neighbors").json()
        self.assertEqual(nb3["prev_id"], id2)
        self.assertIsNone(nb3["next_id"])
        self.assertEqual(nb3["next_review_id"], id2)
        self.assertEqual(nb3["remaining_review_count"], 1)

        nb2 = self.client.get(f"/api/documents/{id2}/neighbors").json()
        self.assertEqual(nb2["prev_id"], id1)
        self.assertEqual(nb2["next_id"], id3)
        self.assertEqual(nb2["next_review_id"], id3)
        self.assertEqual(nb2["remaining_review_count"], 1)

    def test_add_company_alias_1click_appends_without_duplicates_and_promotes_doc_to_ok(self) -> None:
        db.set_company_profile("ELETTRICA ROSSI SRL", "01234567890", "ROSSI IMPIANTI")

        doc_id, stato, _ = save_extracted_document(
            fornitore="COMOLI FERRARI SPA",
            destinatario_nome="DITTA FRANCESCO ROSSI",
            destinatario_piva="",
            tipo_documento="DDT",
            numero_ddt="DDT-ALIAS-1",
            data_ddt="2026-04-12",
            pdf_path="",
            pdf_sha256="sha_alias_1",
            totale_dichiarato=40.0,
            imponibile=40.0,
            iva_importo=None,
            totale_ivato=None,
            data_scadenza=None,
            riferimenti_ddt=None,
            ddt_cieco=False,
            modello_ai="mock-flash",
            righe_in=[{"descrizione": "Presa", "quantita": 4, "prezzo_unitario": 10.0}],
            extracted_text="Documento di trasporto DDT-ALIAS-1",
        )
        self.assertEqual(stato, "DA_REVISIONARE")

        resp = self.client.post(
            "/api/settings/company/add-alias",
            json={"alias": "DITTA FRANCESCO ROSSI", "doc_id": doc_id},
        )
        self.assertEqual(resp.status_code, 200, resp.text)
        data = resp.json()
        self.assertIn("DITTA FRANCESCO ROSSI", data["company_profile"]["alias"])
        self.assertEqual(data["document"]["stato"], "OK")
        self.assertEqual(data["document"]["motivo_revisione"], "")

        # Chiamata ripetuta sullo stesso alias (case-insensitive): non deve creare duplicati
        resp2 = self.client.post(
            "/api/settings/company/add-alias",
            json={"alias": "ditta francesco rossi", "doc_id": doc_id},
        )
        self.assertEqual(resp2.status_code, 200)
        aliases = [a.strip() for a in resp2.json()["company_profile"]["alias"].split(",") if a.strip()]
        self.assertEqual(len(aliases), 2)


if __name__ == "__main__":
    unittest.main()
