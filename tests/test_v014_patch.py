"""Test automatici patch v0.1.4: Reset snapshot, Sync path multi-PC, API key mancante/rilancio, codice plico e Smart Merge intra-plico."""

import io
import re
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient
from pypdf import PdfWriter

from backend.api.security import LOCAL_SESSION_TOKEN
from backend.api import upload_routes
from backend.config import DataPaths, get_paths, set_paths
from backend.domain.smart_merge import save_extracted_document
from backend.pipeline import gemini_client, job_queue, prompts
from backend.pipeline.local_screening import IncomingFile, screen_and_sort_batch
from backend.pipeline.pdf_splitter import prepare_pdf_groups
from backend.pipeline.scan_quality import split_pdf_into_chunks
from backend.server import app
from backend.storage import database as db
from backend.storage.file_archive import resolve_archived_path
from backend.version import APP_VERSION


def _make_pdf_bytes(pages: int = 1) -> bytes:
    writer = PdfWriter()
    for _ in range(pages):
        writer.add_blank_page(width=595, height=842)
    buf = io.BytesIO()
    writer.write(buf)
    return buf.getvalue()


class TestV014Patch(unittest.TestCase):
    def setUp(self) -> None:
        self._orig_paths = get_paths()
        self._tmp = tempfile.TemporaryDirectory(prefix="archivio_v014_")
        self.root = Path(self._tmp.name)
        set_paths(DataPaths.from_root(self.root))
        db.init_db()
        db.set_company_profile("AVR S.R.L.S.", "02072970474", "AVR S.R.L.S, AVR")
        self.client = TestClient(app, base_url="http://127.0.0.1:8765")
        self.headers = {"X-Local-Token": LOCAL_SESSION_TOKEN}

    def tearDown(self) -> None:
        gemini_client.clear_session_model_caches()
        set_paths(self._orig_paths)
        self._tmp.cleanup()

    def test_version_is_014(self) -> None:
        parts = tuple(int(p) for p in APP_VERSION.split("."))
        self.assertGreaterEqual(parts, (0, 1, 4))

    def test_reset_database_clears_document_snapshots_and_mentions_files_intact(self) -> None:
        pdf_path = get_paths().archive_dir / "DDT" / "2026" / "12" / "FORN" / "DDT_1.pdf"
        pdf_path.parent.mkdir(parents=True, exist_ok=True)
        pdf_path.write_bytes(_make_pdf_bytes(1))

        doc_id, _stato, _merged = save_extracted_document(
            fornitore="FORN SPA",
            destinatario_nome="AVR S.R.L.S.",
            destinatario_piva="02072970474",
            tipo_documento="DDT",
            numero_ddt="1",
            data_ddt="2026-12-01",
            pdf_path=str(pdf_path),
            pdf_sha256="a" * 64,
            totale_dichiarato=10.0,
            imponibile=10.0,
            iva_importo=None,
            totale_ivato=None,
            data_scadenza=None,
            riferimenti_ddt=None,
            ddt_cieco=False,
            modello_ai="TEST",
            righe_in=[{
                "codice_articolo": "ART1",
                "descrizione": "Articolo test",
                "unita_misura": "PZ",
                "quantita": 1,
                "moltiplicatore": 1,
                "prezzo_unitario": 10.0,
                "sconti": "0",
                "importo_dichiarato": 10.0,
            }],
            extracted_text="Documento di trasporto DDT n. 1 causale vendita",
        )
        db.create_document_snapshot(doc_id, azione="SALVA")
        self.assertEqual(len(db.list_document_snapshots(doc_id)), 1)

        res = db.reset_database(include_rules=False, include_settings=False)
        self.assertTrue(res["ok"])
        self.assertIn("PDF su disco", res["message"])
        self.assertIn("Sync", res["message"])
        with db.get_conn() as conn:
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM document_snapshots").fetchone()[0], 0)
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM documenti").fetchone()[0], 0)
        self.assertTrue(pdf_path.exists())

    def test_resolve_archived_path_rewrites_other_pc_path_and_blocks_traversal(self) -> None:
        local_pdf = get_paths().archive_dir / "DDT" / "2026" / "11" / "COMOLI" / "DDT_42.pdf"
        local_pdf.parent.mkdir(parents=True, exist_ok=True)
        local_pdf.write_bytes(_make_pdf_bytes(1))

        # Percorso Windows da un altro utente/PC (Casa -> Ufficio)
        other_pc_win = r"C:\Users\AltroUtente\AppData\Local\ArchivioDocumentiPro\archivio_documenti\DDT\2026\11\COMOLI\DDT_42.pdf"
        resolved = resolve_archived_path(other_pc_win)
        self.assertIsNotNone(resolved)
        self.assertEqual(resolved.resolve(), local_pdf.resolve())

        # Percorso con barre normali e cartella nidificata archivio_documenti (prende l'ultima occorrenza)
        nested = "/altro/archivio_documenti/copia/archivio_documenti/DDT/2026/11/COMOLI/DDT_42.pdf"
        self.assertEqual(resolve_archived_path(nested).resolve(), local_pdf.resolve())

        # Anti path-traversal sempre attivo
        outside = self.root / "segreto.pdf"
        outside.write_bytes(_make_pdf_bytes(1))
        traversal = r"C:\Users\Altro\archivio_documenti\..\..\segreto.pdf"
        self.assertIsNone(resolve_archived_path(traversal))

    def test_batch_id_format_and_propagated_to_document_extra_json(self) -> None:
        bid = job_queue.create_batch_id()
        self.assertRegex(bid, r"^PL-\d{8}-\d{4}-[0-9A-F]{4}$")

        pdf_path = get_paths().archive_dir / "DDT" / "2026" / "12" / "PANCANI" / "DDT_99.pdf"
        pdf_path.parent.mkdir(parents=True, exist_ok=True)
        pdf_path.write_bytes(_make_pdf_bytes(1))

        doc_id, _stato, _merged = save_extracted_document(
            fornitore="PANCANI S.R.L.",
            destinatario_nome="AVR S.R.L.S.",
            destinatario_piva="02072970474",
            tipo_documento="DDT",
            numero_ddt="26/99",
            data_ddt="2026-12-01",
            pdf_path=str(pdf_path),
            pdf_sha256="b" * 64,
            totale_dichiarato=20.0,
            imponibile=20.0,
            iva_importo=None,
            totale_ivato=None,
            data_scadenza=None,
            riferimenti_ddt=None,
            ddt_cieco=False,
            modello_ai="TEST",
            righe_in=[{
                "codice_articolo": "X1",
                "descrizione": "Riga",
                "unita_misura": "PZ",
                "quantita": 2,
                "moltiplicatore": 1,
                "prezzo_unitario": 10.0,
                "sconti": "0",
                "importo_dichiarato": 20.0,
            }],
            extracted_text="DDT documento di trasporto n. 26/99",
            batch_id=bid,
        )
        detail = db.get_document_detail(doc_id)
        self.assertEqual(detail.get("batch_id"), bid)

    def test_smart_merge_allows_same_batch_even_if_page1_is_ok_and_blocks_other_batch_or_locked(self) -> None:
        pdf1 = get_paths().archive_dir / "DDT" / "2026" / "07" / "COMOLI" / "DDT_P1.pdf"
        pdf2 = get_paths().archive_dir / "DDT" / "2026" / "07" / "COMOLI" / "DDT_P2.pdf"
        pdf3 = get_paths().archive_dir / "DDT" / "2026" / "07" / "COMOLI" / "DDT_P3.pdf"
        pdf1.parent.mkdir(parents=True, exist_ok=True)
        pdf1.write_bytes(_make_pdf_bytes(1))
        pdf2.write_bytes(_make_pdf_bytes(1))
        pdf3.write_bytes(_make_pdf_bytes(1))

        bid_same = "PL-20261229-1000-ABCD"
        bid_other = "PL-20261229-1100-EF12"

        # Pagina 1 entra e risulta subito OK (nessun totale dichiarato in conflitto)
        doc_id, stato1, merged1 = save_extracted_document(
            fornitore="Comoli, Ferrari & C. S.p.A.",
            destinatario_nome="AVR S.R.L.S.",
            destinatario_piva="02072970474",
            tipo_documento="DDT",
            numero_ddt="26SE199708",
            data_ddt="2026-07-06",
            pdf_path=str(pdf1),
            pdf_sha256="1" * 64,
            totale_dichiarato=None,
            imponibile=None,
            iva_importo=None,
            totale_ivato=None,
            data_scadenza=None,
            riferimenti_ddt=None,
            ddt_cieco=False,
            modello_ai="TEST",
            righe_in=[{
                "codice_articolo": "A1",
                "descrizione": "Riga pagina 1",
                "unita_misura": "PZ",
                "quantita": 1,
                "moltiplicatore": 1,
                "prezzo_unitario": 10.0,
                "sconti": "0",
                "importo_dichiarato": 10.0,
            }],
            extracted_text="DDT documento di trasporto n. 26SE199708",
            batch_id=bid_same,
        )
        self.assertEqual(stato1, "OK")
        self.assertFalse(merged1)

        # Pagina 2 dello STESSO plico DEVE fondersi anche se pag. 1 è OK
        doc_id2, stato2, merged2 = save_extracted_document(
            fornitore="Comoli, Ferrari & C. S.p.A.",
            destinatario_nome="AVR S.R.L.S.",
            destinatario_piva="02072970474",
            tipo_documento="DDT",
            numero_ddt="26SE199708",
            data_ddt="2026-07-06",
            pdf_path=str(pdf2),
            pdf_sha256="2" * 64,
            totale_dichiarato=None,
            imponibile=None,
            iva_importo=None,
            totale_ivato=None,
            data_scadenza=None,
            riferimenti_ddt=None,
            ddt_cieco=False,
            modello_ai="TEST",
            righe_in=[{
                "codice_articolo": "A2",
                "descrizione": "Riga pagina 2",
                "unita_misura": "PZ",
                "quantita": 2,
                "moltiplicatore": 1,
                "prezzo_unitario": 15.0,
                "sconti": "0",
                "importo_dichiarato": 30.0,
            }],
            extracted_text="DDT documento di trasporto n. 26SE199708",
            batch_id=bid_same,
        )
        self.assertEqual(doc_id2, doc_id)
        self.assertEqual(stato2, "OK")
        self.assertTrue(merged2)
        self.assertEqual(len(db.get_document_detail(doc_id)["righe"]), 2)

        # Un ALTRO plico con stesso numero su documento già OK deve restare bloccato
        doc_id3, _stato3, merged3 = save_extracted_document(
            fornitore="Comoli, Ferrari & C. S.p.A.",
            destinatario_nome="AVR S.R.L.S.",
            destinatario_piva="02072970474",
            tipo_documento="DDT",
            numero_ddt="26SE199708",
            data_ddt="2026-07-06",
            pdf_path=str(pdf3),
            pdf_sha256="3" * 64,
            totale_dichiarato=None,
            imponibile=None,
            iva_importo=None,
            totale_ivato=None,
            data_scadenza=None,
            riferimenti_ddt=None,
            ddt_cieco=False,
            modello_ai="TEST",
            righe_in=[{
                "codice_articolo": "A3",
                "descrizione": "Riga altro plico",
                "unita_misura": "PZ",
                "quantita": 1,
                "moltiplicatore": 1,
                "prezzo_unitario": 99.0,
                "sconti": "0",
                "importo_dichiarato": 99.0,
            }],
            extracted_text="DDT documento di trasporto n. 26SE199708",
            batch_id=bid_other,
        )
        self.assertEqual(doc_id3, doc_id)
        self.assertFalse(merged3)
        self.assertEqual(len(db.get_document_detail(doc_id)["righe"]), 2)

        # Anche dentro lo STESSO plico, un documento chiuso con lucchetto resta bloccato
        with db.get_conn() as conn:
            conn.execute("UPDATE documenti SET locked_at = '2026-12-29 10:00:00' WHERE id = ?", (doc_id,))
        _doc_id4, _stato4, merged4 = save_extracted_document(
            fornitore="Comoli, Ferrari & C. S.p.A.",
            destinatario_nome="AVR S.R.L.S.",
            destinatario_piva="02072970474",
            tipo_documento="DDT",
            numero_ddt="26SE199708",
            data_ddt="2026-07-06",
            pdf_path=str(pdf3),
            pdf_sha256="4" * 64,
            totale_dichiarato=None,
            imponibile=None,
            iva_importo=None,
            totale_ivato=None,
            data_scadenza=None,
            riferimenti_ddt=None,
            ddt_cieco=False,
            modello_ai="TEST",
            righe_in=[{
                "codice_articolo": "A4",
                "descrizione": "Riga dopo lucchetto",
                "unita_misura": "PZ",
                "quantita": 1,
                "moltiplicatore": 1,
                "prezzo_unitario": 5.0,
                "sconti": "0",
                "importo_dichiarato": 5.0,
            }],
            extracted_text="DDT documento di trasporto n. 26SE199708",
            batch_id=bid_same,
        )
        self.assertFalse(merged4)
        self.assertEqual(len(db.get_document_detail(doc_id)["righe"]), 2)

    def test_save_api_key_clears_model_cache_and_start_ready_retries_only_missing_key(self) -> None:
        gemini_client._mark_dead_model("gemini-stale-model")
        self.assertIn("gemini-stale-model", gemini_client._get_session_dead_models())

        with patch("backend.api.settings_routes.set_api_key_in_db"), patch(
            "backend.api.settings_routes.get_effective_api_key", return_value=("fake-key", "DB")
        ):
            r = self.client.post("/api/settings/api-key", json={"api_key": "fake-key"}, headers=self.headers)
            self.assertEqual(r.status_code, 200)
        self.assertEqual(gemini_client._get_session_dead_models(), set())

        # Crea 3 job: 1 IN_CODA, 1 ERRORE per chiave mancante, 1 ERRORE diverso (503/corrotto)
        batch_res = screen_and_sort_batch(
            [
                IncomingFile("p1.pdf", _make_pdf_bytes(1)),
                IncomingFile("p2.pdf", _make_pdf_bytes(1)),
                IncomingFile("p3.pdf", _make_pdf_bytes(1)),
            ],
            check_db_duplicate=False,
        )
        enq = job_queue.enqueue_screened_batch(batch_res)
        # Se deduplicati per stesso hash, inseriamoli direttamente come job distinti per il test
        with db.get_conn() as conn:
            conn.execute("DELETE FROM job_queue")
            conn.execute(
                "INSERT INTO job_queue (batch_id, filename, status, error_message) VALUES (?, ?, ?, ?)",
                (enq["batch_id"], "coda.pdf", job_queue.JOB_STATUS_PENDING, ""),
            )
            conn.execute(
                "INSERT INTO job_queue (batch_id, filename, status, error_message) VALUES (?, ?, ?, ?)",
                (enq["batch_id"], "no_key.pdf", job_queue.JOB_STATUS_ERROR, "API Key Gemini non configurata. Apri Impostazioni."),
            )
            conn.execute(
                "INSERT INTO job_queue (batch_id, filename, status, error_message) VALUES (?, ?, ?, ?)",
                (enq["batch_id"], "corrotto.pdf", job_queue.JOB_STATUS_ERROR, "PDF corrotto non leggibile."),
            )

        with patch("backend.api.upload_routes.get_effective_api_key", return_value=("fake-key", "DB")), patch(
            "backend.api.upload_routes.start_queue_worker_if_needed", return_value=True
        ) as mock_start:
            res = self.client.post("/api/queue/start-ready", headers=self.headers)
            self.assertEqual(res.status_code, 200)
            body = res.json()
            self.assertTrue(body["ok"])
            self.assertTrue(body["started"])
            self.assertEqual(body["retried_missing_key"], 1)
            self.assertEqual(body["pending_count"], 2)
            mock_start.assert_called_once()

        statuses = {j["filename"]: j["status"] for j in job_queue.list_jobs(limit=10)}
        self.assertEqual(statuses["coda.pdf"], job_queue.JOB_STATUS_PENDING)
        self.assertEqual(statuses["no_key.pdf"], job_queue.JOB_STATUS_PENDING)
        self.assertEqual(statuses["corrotto.pdf"], job_queue.JOB_STATUS_ERROR)

    def test_upload_batch_without_api_key_keeps_jobs_pending_with_clear_message(self) -> None:
        pdf_bytes = _make_pdf_bytes(1)
        with patch("backend.api.upload_routes.get_effective_api_key", return_value=("", "NONE")), patch(
            "backend.api.upload_routes.start_queue_worker_if_needed"
        ) as mock_start:
            res = self.client.post(
                "/api/upload-batch",
                files=[("files", ("attesa.pdf", pdf_bytes, "application/pdf"))],
                headers=self.headers,
            )
        self.assertEqual(res.status_code, 200)
        body = res.json()
        self.assertTrue(body["missing_api_key"])
        self.assertTrue(re.match(r"^PL-\d{8}-\d{4}-[0-9A-F]{4}$", body["batch_id"]))
        self.assertIn("chiave Gemini AI", body["message"])
        mock_start.assert_not_called()
        jobs = job_queue.list_jobs(batch_id=body["batch_id"])
        self.assertEqual(len(jobs), 1)
        self.assertEqual(jobs[0]["status"], job_queue.JOB_STATUS_PENDING)

    def test_template_matching_is_per_document_not_per_bundle(self) -> None:
        tpl_row = db.upsert_template({
            "fornitore_key": "COMOLI",
            "fornitore_label": "Comoli, Ferrari & C. S.p.A.",
            "tipo_documento": "DDT",
            "parole_riconoscimento": "COMOLI, Comoli, Ferrari & C. S.p.A.",
            "istruzioni_ai": "Usa 9 colonne Comoli.",
            "approvato": 1,
            "attivo": 1,
        })
        tpl_id = int(tpl_row["id"])
        all_tpls = db.list_templates(only_approved=True, only_active=True)
        applied_ids = {tpl_id}

        doc_comoli = prompts.DocumentoEstratto(fornitore="Comoli, Ferrari & C. S.p.A.", tipo_documento="DDT")
        doc_pancani = prompts.DocumentoEstratto(fornitore="PANCANI S.R.L.", tipo_documento="DDT")
        doc_hilti = prompts.DocumentoEstratto(fornitore="HILTI", tipo_documento="DA_REVISIONARE")

        tid_c, lbl_c = upload_routes._resolve_template_for_doc(doc_comoli, all_tpls, applied_ids)
        tid_p, lbl_p = upload_routes._resolve_template_for_doc(doc_pancani, all_tpls, applied_ids)
        tid_h, lbl_h = upload_routes._resolve_template_for_doc(doc_hilti, all_tpls, applied_ids)

        self.assertEqual(tid_c, tpl_id)
        self.assertIn("Comoli", lbl_c)
        self.assertIsNone(tid_p)
        self.assertEqual(lbl_p, "")
        self.assertIsNone(tid_h)
        self.assertEqual(lbl_h, "")

        # Verifica che la stessa chiamata multi-doc in _process_single_job non contamini Pancani
        pdf_file = self.root / "plico_misto.pdf"
        pdf_file.write_bytes(_make_pdf_bytes(1))
        fake_extracted = prompts.EstrazioneMultipla(documenti=[
            prompts.DocumentoEstratto(
                fornitore="PANCANI S.R.L.",
                tipo_documento="DDT",
                numero_documento="26/10254",
                data_documento="2026-12-05",
                totale_documento_dichiarato=679.26,
                evidenza_trasporto="DDT causale vendita",
                righe=[prompts.RigaEstratta(codice_articolo="JW4003", descrizione="Deviatore", quantita=1, prezzo_unitario=3.41, importo_dichiarato=3.41)],
            ),
            prompts.DocumentoEstratto(
                fornitore="Comoli, Ferrari & C. S.p.A.",
                tipo_documento="DDT",
                numero_documento="26PR005232",
                data_documento="2026-11-10",
                totale_documento_dichiarato=10.0,
                evidenza_trasporto="DDT causale vendita",
                righe=[prompts.RigaEstratta(codice_articolo="A066291", descrizione="Curva", quantita=1, prezzo_unitario=10.0, importo_dichiarato=10.0)],
            ),
        ])
        with patch("backend.api.upload_routes._extract_group_two_speed", return_value=(fake_extracted, "TEST", 0.1, all_tpls, applied_ids)):
            ids = upload_routes._process_single_job(
                {"id": 1, "filename": "plico_misto.pdf", "stored_path": str(pdf_file), "batch_id": "PL-20261229-1200-AAAA"},
                intake_mode="SINGOLO",
                discard_blank=False,
            )
        self.assertEqual(len(ids), 2)
        d_pancani = db.get_document_detail(ids[0])
        d_comoli = db.get_document_detail(ids[1])
        self.assertIsNone(d_pancani["template_usato_id"])
        self.assertEqual(d_pancani["template_layout_warning"], "")
        self.assertEqual(d_comoli["template_usato_id"], tpl_id)

        # Il template Comoli deve risultare usato 1 sola volta (OK) e con 0 fallimenti
        tpl_after = [t for t in db.list_templates(only_approved=False, only_active=False) if t["id"] == tpl_id][0]
        self.assertEqual(tpl_after["utilizzo_count"], 1)
        self.assertEqual(tpl_after["consecutive_failures"], 0)
        self.assertEqual(tpl_after["layout_warning"], 0)

    def test_prompt_completeness_rule_and_readable_chunk_filename(self) -> None:
        prompt_txt = prompts.build_extraction_prompt(templates_block="", free_reading=False)
        self.assertIn("COMPLETEZZA RIGHE", prompt_txt)
        self.assertIn("senza mai omettere", prompt_txt)

        parts, _rep = split_pdf_into_chunks(
            _make_pdf_bytes(4),
            base_filename="plico_test.pdf",
            max_pages_per_chunk=2,
            discard_blank=False,
            intake_mode="PLICO",
        )
        self.assertEqual(len(parts), 2)
        self.assertEqual(parts[0].filename, "plico_test - Parte 1 di 2 (pag. 1-2).pdf")
        self.assertEqual(parts[1].filename, "plico_test - Parte 2 di 2 (pag. 3-4).pdf")

    def test_prepare_pdf_groups_splits_mixed_bundle_in_auto_mode(self) -> None:
        fake_report = type("Rep", (), {
            "pdf_kind": "MISTO",
            "blank_pages": [],
            "pages": [
                type("P", (), {"page_number": i, "quality": "BUONA", "warning": "", "orientation_warning": ""})()
                for i in (1, 2, 3)
            ],
        })()
        with patch("backend.pipeline.pdf_splitter.analyze_pdf_quality", return_value=fake_report):
            groups = prepare_pdf_groups(
                _make_pdf_bytes(3),
                filename="misto_auto.pdf",
                split_scanned_per_page=True,
                check_db_duplicates=False,
                intake_mode="AUTO",
                discard_blank_pages=False,
            )
        self.assertEqual(len(groups), 3)
        self.assertEqual([g.page_numbers for g in groups], [[1], [2], [3]])


if __name__ == "__main__":
    unittest.main()
