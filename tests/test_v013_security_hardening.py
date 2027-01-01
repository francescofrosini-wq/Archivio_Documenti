"""Test di regressione v0.1.3 (blindatura sicurezza, Sync, Regole 1-5, coda, Cestino e API)."""

import io
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient
from pypdf import PdfWriter

from backend.config import DataPaths, get_paths, set_paths
from backend.domain.accounting import compute_squaring, recalc_lines_and_total
from backend.domain.smart_merge import merge_orphan_into_document, save_extracted_document
from backend.domain.validators import check_recipient_matches_company, enforce_no_blind_ddt_classification
from backend.pipeline import job_queue
from backend.pipeline.local_screening import IncomingFile, screen_and_sort_batch
from backend.server import app
from backend.storage import database as db
from backend.storage.file_archive import move_archived_file, safe_slug
from backend.storage.sync_manager import (
    _create_sanitized_export_db,
    check_sync_status,
    export_sync_snapshot,
    import_sync_snapshot,
)
from backend.api.security import LOCAL_SESSION_TOKEN


def _make_blank_pdf(pages: int = 1) -> bytes:
    w = PdfWriter()
    for _ in range(pages):
        w.add_blank_page(width=595, height=842)
    buf = io.BytesIO()
    w.write(buf)
    return buf.getvalue()


class TestV013SecurityHardening(unittest.TestCase):
    def setUp(self) -> None:
        self._orig_paths = get_paths()
        self._tmp = tempfile.TemporaryDirectory(prefix="archivio_v013_")
        self.root = Path(self._tmp.name)
        set_paths(DataPaths.from_root(self.root))
        db.init_db()
        db.set_company_profile("Elettrica Rossi SRL", "01234567890", "Elettrica Rossi, ER")
        self.client = TestClient(app, base_url="http://127.0.0.1:8765")

    def tearDown(self) -> None:
        set_paths(self._orig_paths)
        self._tmp.cleanup()

    def test_sync_export_vacuums_deleted_secrets(self) -> None:
        secret_marker = "b64:SUPERSECRET_GEMINI_KEY_987654321"
        db.set_setting("gemini_api_key_enc", secret_marker)
        out_db = self.root / "sync_clean.db"
        _create_sanitized_export_db(get_paths().db_path, out_db)
        raw_bytes = out_db.read_bytes()
        self.assertNotIn(b"SUPERSECRET_GEMINI_KEY_987654321", raw_bytes)

    def test_sync_requires_manifest_and_preserves_template_variants(self) -> None:
        sync_dir = self.root / "sync_share"
        sync_dir.mkdir(parents=True, exist_ok=True)
        db.set_setting("sync_folder", str(sync_dir))

        db.upsert_template(
            {
                "fornitore_key": "COMOLI",
                "fornitore_label": "Comoli Ferrari",
                "tipo_documento": "DDT",
                "variante": "DEFAULT",
                "approvato": True,
            }
        )
        exp = export_sync_snapshot()
        self.assertTrue(exp["ok"])

        # Rimuoviamo manifest -> l'import deve rifiutare
        manifest_path = sync_dir / "sync_manifest.json"
        manifest_bytes = manifest_path.read_bytes()
        manifest_path.unlink()
        st = check_sync_status()
        self.assertFalse(st["checksum_valid"])
        imp_fail = import_sync_snapshot(force_on_conflict=True)
        self.assertFalse(imp_fail["ok"])

        # Ripristiniamo manifest e aggiungiamo variante locale V2 -> deve sopravvivere all'import
        manifest_path.write_bytes(manifest_bytes)
        db.upsert_template(
            {
                "fornitore_key": "COMOLI",
                "fornitore_label": "Comoli Ferrari V2",
                "tipo_documento": "DDT",
                "variante": "V2",
                "approvato": True,
            }
        )
        imp_ok = import_sync_snapshot(force_on_conflict=True)
        self.assertTrue(imp_ok["ok"])
        variants = {t["variante"] for t in db.list_templates() if t["fornitore_key"] == "COMOLI"}
        self.assertIn("DEFAULT", variants)
        self.assertIn("V2", variants)

    def test_move_archived_file_prevents_overwrite_and_safe_slug_windows(self) -> None:
        self.assertTrue(safe_slug("CON").startswith("_"))
        self.assertTrue(safe_slug("NUL").startswith("_"))

        f1 = self.root / "doc1.pdf"
        f2 = self.root / "doc2.pdf"
        f1.write_bytes(b"%PDF-1.4 content ONE")
        f2.write_bytes(b"%PDF-1.4 content TWO")

        from backend.storage.file_archive import archive_document_file

        p1 = archive_document_file(f1, "FORN", "100", 2026, 12, "DDT")
        p2 = archive_document_file(f2, "FORN", "101", 2026, 12, "DDT")
        moved_p2 = Path(move_archived_file(str(p2), "FORN", "100", 2026, 12, "DDT"))
        self.assertNotEqual(p1.resolve(), moved_p2.resolve())
        self.assertEqual(p1.read_bytes(), b"%PDF-1.4 content ONE")
        self.assertEqual(moved_p2.read_bytes(), b"%PDF-1.4 content TWO")

    def test_rule1_sanitized_discount_and_omaggio_and_compound(self) -> None:
        # 1) Sconto IVA '22' azzerato deve ignorare prezzo_netto sporco (78 -> 100)
        rows, tot = recalc_lines_and_total(
            [
                {
                    "quantita": 1,
                    "moltiplicatore": 1.0,
                    "prezzo_unitario": 100.0,
                    "sconti": "22",
                    "aliquota_iva": 22,
                    "prezzo_netto": 78.0,
                    "importo_dichiarato": 100.0,
                }
            ]
        )
        self.assertEqual(rows[0]["sconti"], "0")
        self.assertEqual(tot, 100.0)

        # 2) Sconto reale 100% (omaggio) con prezzo_netto=0 e importo_dichiarato=None deve restare 0.00
        rows_om, tot_om = recalc_lines_and_total(
            [
                {
                    "quantita": 2,
                    "moltiplicatore": 1.0,
                    "prezzo_unitario": 50.0,
                    "sconti": "100",
                    "prezzo_netto": 0.0,
                    "importo_dichiarato": None,
                }
            ]
        )
        self.assertEqual(rows_om[0]["sconti"], "100")
        self.assertEqual(tot_om, 0.0)

        # 3) Sconto composto '5+22' deve rimuovere il token IVA '22' e preservare '5'
        rows_c, tot_c = recalc_lines_and_total(
            [
                {
                    "quantita": 1,
                    "moltiplicatore": 1.0,
                    "prezzo_unitario": 100.0,
                    "sconti": "5+22",
                    "aliquota_iva": 22,
                    "prezzo_netto": 0.0,
                    "importo_dichiarato": 95.0,
                }
            ]
        )
        self.assertEqual(rows_c[0]["sconti"], "5")
        self.assertEqual(tot_c, 95.0)

    def test_rule3_decimal_squaring_and_rule4_scan_no_blind_ddt(self) -> None:
        # 100.055 - 100.00 = 0.055 -> ROUND_HALF_UP => 0.06 (fuori tolleranza 0.05)
        _ref, sq = compute_squaring(100.055, None, 100.0)
        self.assertEqual(sq, 0.06)

        tipo, reason = enforce_no_blind_ddt_classification("DDT", extracted_text="", evidenza_trasporto="", is_scan=True)
        self.assertEqual(tipo, "DA_REVISIONARE")
        self.assertIsNotNone(reason)

    def test_alias_short_code_no_false_positive(self) -> None:
        ok, _msg = check_recipient_matches_company("FERRAMENTA BIANCHI SRL", "")
        self.assertFalse(ok)
        ok_exact, _ = check_recipient_matches_company("ER SNC", "")
        self.assertTrue(ok_exact)

    def test_rule5_mixed_pdf_with_noise_text_not_discarded(self) -> None:
        from pypdf import PdfReader

        pdf_bytes = _make_blank_pdf(pages=2)
        reader = PdfReader(io.BytesIO(pdf_bytes))
        with patch(
            "backend.pipeline.local_screening.validate_pdf_integrity",
            return_value={
                "ok": True,
                "reason": "Integrità PDF verificata.",
                "size_mb": 0.1,
                "total_pages": 2,
                "text_pages": 1,
                "page_texts": ["Scanned by Epson WorkForce Pro 2026", ""],
                "full_text": "Scanned by Epson WorkForce Pro 2026",
                "pdf_kind": "MISTO",
                "reader": reader,
            },
        ):
            res = screen_and_sort_batch(
                [IncomingFile(filename="plico_misto.pdf", content=pdf_bytes)],
                check_db_duplicate=False,
            )
            self.assertEqual(len(res["ordered_ready"]), 1)
            self.assertEqual(len(res["irrelevant"]), 0)

    def test_trash_partial_unique_reupload_and_soft_delete_merge_orphan(self) -> None:
        id1, _st, _m = save_extracted_document(
            fornitore="FORN TEST SRL",
            destinatario_nome="Elettrica Rossi SRL",
            destinatario_piva="01234567890",
            tipo_documento="DDT",
            numero_ddt="999",
            data_ddt="2026-12-10",
            pdf_path="",
            pdf_sha256="sha-999-a",
            totale_dichiarato=10.0,
            imponibile=10.0,
            iva_importo=2.2,
            totale_ivato=12.2,
            data_scadenza=None,
            riferimenti_ddt=None,
            ddt_cieco=False,
            modello_ai="test",
            extracted_text="DDT DOCUMENTO DI TRASPORTO",
            righe_in=[{"codice_articolo": "A1", "descrizione": "Riga 1", "quantita": 1, "prezzo_unitario": 10.0, "importo_dichiarato": 10.0}],
        )
        self.assertTrue(db.soft_delete_document(id1))

        # Ricaricare lo stesso DDT dopo soft-delete non deve dare UNIQUE constraint failed
        id2, _st2, _m2 = save_extracted_document(
            fornitore="FORN TEST SRL",
            destinatario_nome="Elettrica Rossi SRL",
            destinatario_piva="01234567890",
            tipo_documento="DDT",
            numero_ddt="999",
            data_ddt="2026-12-10",
            pdf_path="",
            pdf_sha256="sha-999-b",
            totale_dichiarato=20.0,
            imponibile=20.0,
            iva_importo=4.4,
            totale_ivato=24.4,
            data_scadenza=None,
            riferimenti_ddt=None,
            ddt_cieco=False,
            modello_ai="test",
            extracted_text="DDT DOCUMENTO DI TRASPORTO",
            righe_in=[{"codice_articolo": "A2", "descrizione": "Riga 2", "quantita": 1, "prezzo_unitario": 20.0, "importo_dichiarato": 20.0}],
        )
        self.assertNotEqual(id1, id2)

        # Ripristino silenzioso con stessa ddt_key viene bloccato (MIG-24); con force_duplicate=True riesce senza crash
        self.assertFalse(db.restore_deleted_document(id1))
        forced_res = db.restore_deleted_document_checked(id1, force_duplicate=True)
        self.assertTrue(forced_res["ok"])
        self.assertTrue(forced_res["forced_duplicate"])

        # merge_orphan_into_document deve usare soft-delete (recuperabile dal Cestino)
        id3, _s3, _m3 = save_extracted_document(
            fornitore="FORN TEST SRL",
            destinatario_nome="Elettrica Rossi SRL",
            destinatario_piva="01234567890",
            tipo_documento="DDT",
            numero_ddt="1000",
            data_ddt="2026-12-11",
            pdf_path="",
            pdf_sha256="sha-1000",
            totale_dichiarato=5.0,
            imponibile=5.0,
            iva_importo=1.1,
            totale_ivato=6.1,
            data_scadenza=None,
            riferimenti_ddt=None,
            ddt_cieco=False,
            modello_ai="test",
            extracted_text="DDT DOCUMENTO DI TRASPORTO",
            righe_in=[{"codice_articolo": "A3", "descrizione": "Riga 3", "quantita": 1, "prezzo_unitario": 5.0, "importo_dichiarato": 5.0}],
        )
        # Forziamo id2 DA_REVISIONARE per permettere il merge
        self.client.put(f"/api/documents/{id2}", json={"stato": "DA_REVISIONARE"})
        merge_orphan_into_document(id3, id2)
        trash_ids = {d["id"] for d in db.list_deleted_documents()}
        self.assertIn(id3, trash_ids)

    def test_smart_merge_deduplicates_codice_bobina_and_empty_ddt_review(self) -> None:
        id1, _s1, _m1 = save_extracted_document(
            fornitore="FORN BOB SRL",
            destinatario_nome="Elettrica Rossi SRL",
            destinatario_piva="01234567890",
            tipo_documento="DDT",
            numero_ddt="555",
            data_ddt="2026-12-10",
            pdf_path="",
            pdf_sha256="sha-b1",
            totale_dichiarato=100.0,
            imponibile=100.0,
            iva_importo=22.0,
            totale_ivato=122.0,
            data_scadenza=None,
            riferimenti_ddt=None,
            ddt_cieco=False,
            modello_ai="test",
            extracted_text="DDT DOCUMENTO DI TRASPORTO",
            righe_in=[{"codice_articolo": "C1", "codice_bobina": "12345", "descrizione": "Cavo", "quantita": 1, "prezzo_unitario": 50.0, "importo_dichiarato": 50.0}],
        )
        # Seconda pagina con stessa bobina '12345' ma qty diversa
        save_extracted_document(
            fornitore="FORN BOB SRL",
            destinatario_nome="Elettrica Rossi SRL",
            destinatario_piva="01234567890",
            tipo_documento="DDT",
            numero_ddt="555",
            data_ddt="2026-12-10",
            pdf_path="",
            pdf_sha256="sha-b2",
            totale_dichiarato=100.0,
            imponibile=100.0,
            iva_importo=22.0,
            totale_ivato=122.0,
            data_scadenza=None,
            riferimenti_ddt=None,
            ddt_cieco=False,
            modello_ai="test",
            extracted_text="DDT DOCUMENTO DI TRASPORTO",
            righe_in=[{"codice_articolo": "C1", "codice_bobina": "12345", "descrizione": "Cavo", "quantita": 2, "prezzo_unitario": 25.0, "importo_dichiarato": 50.0}],
        )
        doc = db.get_document_detail(id1)
        bobine = [r["codice_bobina"] for r in doc["righe"] if r["codice_bobina"]]
        self.assertEqual(bobine, ["12345"])

        # DDT senza righe deve essere DA_REVISIONARE
        _id_empty, st_empty, _ = save_extracted_document(
            fornitore="FORN EMPTY SRL",
            destinatario_nome="Elettrica Rossi SRL",
            destinatario_piva="01234567890",
            tipo_documento="DDT",
            numero_ddt="777",
            data_ddt="2026-12-10",
            pdf_path="",
            pdf_sha256="sha-empty",
            totale_dichiarato=0.0,
            imponibile=0.0,
            iva_importo=0.0,
            totale_ivato=0.0,
            data_scadenza=None,
            riferimenti_ddt=None,
            ddt_cieco=False,
            modello_ai="test",
            extracted_text="DDT DOCUMENTO DI TRASPORTO",
            righe_in=[],
        )
        self.assertEqual(st_empty, "DA_REVISIONARE")

    def test_security_origin_strict_and_local_token_required_for_browser(self) -> None:
        r_evil = self.client.post(
            "/api/settings/company",
            json={"nome": "Hack", "piva": "", "alias": ""},
            headers={"Origin": "http://127.0.0.1.evil.com"},
        )
        self.assertEqual(r_evil.status_code, 403)

        r_no_tok = self.client.post(
            "/api/settings/company",
            json={"nome": "Test", "piva": "", "alias": ""},
            headers={"Origin": "http://127.0.0.1:8765"},
        )
        self.assertEqual(r_no_tok.status_code, 401)

        r_ok = self.client.post(
            "/api/settings/company",
            json={"nome": "Elettrica Rossi SRL", "piva": "01234567890", "alias": "ER"},
            headers={"Origin": "http://127.0.0.1:8765", "X-Local-Token": LOCAL_SESSION_TOKEN},
        )
        self.assertEqual(r_ok.status_code, 200)

    def test_reset_interrupted_jobs_respects_max_attempts_and_discard_guard(self) -> None:
        with db.get_conn() as conn:
            conn.execute(
                "INSERT INTO job_queue (batch_id, filename, status, attempts, priority_order) "
                "VALUES ('b1', 'crash.pdf', 'IN_ELABORAZIONE', 3, 1)"
            )
            conn.execute(
                "INSERT INTO job_queue (batch_id, filename, status, attempts, priority_order) "
                "VALUES ('b1', 'ok.pdf', 'COMPLETATO', 1, 2)"
            )
            done_id = int(
                conn.execute("SELECT id FROM job_queue WHERE filename = 'ok.pdf'").fetchone()["id"]
            )
        recovered = job_queue.reset_interrupted_jobs(max_attempts=3)
        self.assertEqual(recovered, 0)
        with db.get_conn() as conn:
            st = conn.execute("SELECT status FROM job_queue WHERE filename = 'crash.pdf'").fetchone()["status"]
        self.assertEqual(st, "ERRORE")
        self.assertFalse(job_queue.discard_job_from_queue(done_id))

    def test_da_revisionare_cannot_be_forced_ok_and_excel_formula_injection_blocked(self) -> None:
        doc_id, _st, _m = save_extracted_document(
            fornitore="=HYPERLINK(\"http://evil\")",
            destinatario_nome="Elettrica Rossi SRL",
            destinatario_piva="01234567890",
            tipo_documento="DA_REVISIONARE",
            numero_ddt="888",
            data_ddt="2026-12-10",
            pdf_path="",
            pdf_sha256="sha-888",
            totale_dichiarato=10.0,
            imponibile=10.0,
            iva_importo=2.2,
            totale_ivato=12.2,
            data_scadenza=None,
            riferimenti_ddt=None,
            ddt_cieco=False,
            modello_ai="test",
            extracted_text="",
            righe_in=[{"codice_articolo": "A", "descrizione": "X", "quantita": 1, "prezzo_unitario": 10.0, "importo_dichiarato": 10.0}],
        )
        upd = self.client.put(f"/api/documents/{doc_id}", json={"tipo_documento": "DA_REVISIONARE", "stato": "OK"})
        self.assertEqual(upd.status_code, 200)
        self.assertEqual(upd.json()["document"]["stato"], "DA_REVISIONARE")

        from openpyxl import load_workbook

        xl = self.client.get("/api/export/excel")
        self.assertEqual(xl.status_code, 200)
        wb = load_workbook(io.BytesIO(xl.content))
        ws = wb.active
        forn_vals = [str(ws.cell(row=r, column=3).value or "") for r in range(2, ws.max_row + 1)]
        self.assertTrue(any(v.startswith("'=HYPERLINK") for v in forn_vals))
