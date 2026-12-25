"""Test automatici locali per V01-03 (scrematura, ordinamento, coda) e V01-04 (DPAPI, Gemini Flash mock)."""

import io
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from pypdf import PdfWriter

from backend.config import DataPaths, get_paths, set_paths
from backend.domain.smart_merge import save_extracted_document
from backend.pipeline.gemini_client import (
    FLASH_MODEL_CANDIDATES,
    PRO_MODEL_CANDIDATES,
    extract_prepared_group_with_flash,
)
from backend.pipeline.job_queue import (
    claim_next_pending_job,
    enqueue_screened_batch,
    get_queue_counts,
    mark_job_completed,
    mark_job_failed,
    reset_interrupted_jobs,
    retry_failed_jobs,
)
from backend.pipeline.local_screening import (
    IncomingFile,
    screen_and_sort_batch,
    validate_pdf_integrity,
)
from backend.pipeline.pdf_splitter import PreparedDocumentGroup, prepare_pdf_groups
from backend.pipeline.prompts import DocumentoEstratto, EstrazioneMultipla
from backend.storage.database import init_db
from backend.storage.file_archive import archive_document_file, compute_bytes_sha256
from backend.storage.secrets_dpapi import get_effective_api_key, protect_secret, set_api_key_in_db, unprotect_secret


def _make_blank_pdf(num_pages: int = 1, password: str = "") -> bytes:
    writer = PdfWriter()
    for _ in range(num_pages):
        writer.add_blank_page(width=595, height=842)
    if password:
        writer.encrypt(password)
    buf = io.BytesIO()
    writer.write(buf)
    return buf.getvalue()


def _make_text_pdf(text: str) -> bytes:
    """Genera un PDF valido minimale contenente testo reale estraibile da pypdf (senza librerie esterne)."""
    escaped = text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
    stream_bytes = f"BT /F1 12 Tf 50 750 Td ({escaped}) Tj ET".encode("latin-1", errors="ignore")
    objects = [
        b"1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n",
        b"2 0 obj\n<< /Type /Pages /Kids [3 0 R] /Count 1 >>\nendobj\n",
        (
            b"3 0 obj\n<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] "
            b"/Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>\nendobj\n"
        ),
        b"4 0 obj\n<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>\nendobj\n",
        (
            f"5 0 obj\n<< /Length {len(stream_bytes)} >>\nstream\n".encode("ascii")
            + stream_bytes
            + b"\nendstream\nendobj\n"
        ),
    ]
    out = bytearray(b"%PDF-1.4\n")
    offsets = [0]
    for obj in objects:
        offsets.append(len(out))
        out.extend(obj)
    xref_pos = len(out)
    out.extend(f"xref\n0 {len(offsets)}\n0000000000 65535 f \n".encode("ascii"))
    for off in offsets[1:]:
        out.extend(f"{off:010d} 00000 n \n".encode("ascii"))
    out.extend(f"trailer\n<< /Size {len(offsets)} /Root 1 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n".encode("ascii"))
    return bytes(out)


class TestLocalPipelineAndGemini(unittest.TestCase):
    def setUp(self) -> None:
        self._orig_paths = get_paths()
        self._tmp = tempfile.TemporaryDirectory(prefix="archivio_pipe_test_")
        self.tmp_root = Path(self._tmp.name)
        set_paths(DataPaths.from_root(self.tmp_root))
        init_db()

    def tearDown(self) -> None:
        set_paths(self._orig_paths)
        self._tmp.cleanup()

    def test_pdf_integrity_rejects_bad_files(self) -> None:
        self.assertFalse(validate_pdf_integrity(b"", "vuoto.pdf")["ok"])
        self.assertFalse(validate_pdf_integrity(b"NON_UN_PDF", "finto.pdf")["ok"])
        self.assertFalse(validate_pdf_integrity(b"%PDF-1.4 corrotto %%%", "rotto.pdf")["ok"])
        enc_pdf = _make_blank_pdf(1, password="segreto")
        res_enc = validate_pdf_integrity(enc_pdf, "cifrato.pdf")
        self.assertFalse(res_enc["ok"])
        self.assertIn("password", res_enc["reason"].lower())

    def test_screening_dedup_relevance_scans_and_chronological_sort(self) -> None:
        # 1) Pre-archivia un PDF nel DB per verificare deduplicazione contro DB
        already_in_db_bytes = _make_text_pdf("Documento di Trasporto n. 100 del 01/02/2026 P.IVA 01234567890 Imponibile 50,00")
        already_sha = compute_bytes_sha256(already_in_db_bytes)
        p_existing = self.tmp_root / "exist.pdf"
        p_existing.write_bytes(already_in_db_bytes)
        arch = archive_document_file(p_existing, "FORN", "100", 2026, 2, "DDT")
        save_extracted_document(
            fornitore="FORN",
            destinatario_nome="CLI",
            destinatario_piva="",
            tipo_documento="DDT",
            numero_ddt="100",
            data_ddt="2026-02-01",
            pdf_path=str(arch),
            pdf_sha256=already_sha,
            totale_dichiarato=50.0,
            imponibile=50.0,
            iva_importo=11.0,
            totale_ivato=61.0,
            data_scadenza=None,
            riferimenti_ddt=None,
            ddt_cieco=False,
            modello_ai="TEST",
            righe_in=[{"codice_articolo": "X1", "quantita": 1, "prezzo_unitario": 50.0}],
            extracted_text="Documento di Trasporto n. 100",
        )

        pdf_dec = _make_text_pdf("Fattura n. 99 del 20/12/2026 Partita IVA 01234567890 Imponibile 200,00 Euro")
        pdf_mar = _make_text_pdf("Documento di Trasporto DDT 12 del 05/03/2026 causale vendita Q.ta 10 Prezzo 5,00")
        pdf_jul = _make_text_pdf("Preventivo offerta materiali elettrici del 14/07/2026 totale 350,00 Euro")
        pdf_scan_undated = _make_blank_pdf(1)  # Scansione senza testo: NON deve essere scartata!
        pdf_irrelevant = _make_text_pdf(
            "Newsletter aziendale estiva: orari di chiusura ferragosto e auguri di buone vacanze a tutti i collaboratori."
        )

        batch = screen_and_sort_batch(
            [
                IncomingFile("corrotto.pdf", b"%PDF-1.4 rotto"),
                IncomingFile("gia_in_db.pdf", already_in_db_bytes),
                IncomingFile("fattura_dic.pdf", pdf_dec),
                IncomingFile("fattura_dic_copia.pdf", pdf_dec),  # duplicato intra-lotto!
                IncomingFile("newsletter.pdf", pdf_irrelevant),
                IncomingFile("scansione_senza_data.pdf", pdf_scan_undated),
                IncomingFile("ddt_marzo.pdf", pdf_mar),
                IncomingFile("preventivo_luglio.pdf", pdf_jul),
            ]
        )

        summary = batch["summary"]
        self.assertEqual(summary["total_received"], 8)
        self.assertEqual(summary["invalid_rejected"], 1)
        self.assertEqual(summary["duplicates_skipped"], 2)  # 1 DB + 1 intra-lotto
        self.assertEqual(summary["irrelevant_filtered"], 1)
        self.assertEqual(summary["ready_for_processing"], 4)

        # Verifica ordine cronologico rigoroso: marzo -> luglio -> dicembre -> scansione senza data
        ordered_names = [x.filename for x in batch["ordered_ready"]]
        self.assertEqual(
            ordered_names,
            ["ddt_marzo.pdf", "preventivo_luglio.pdf", "fattura_dic.pdf", "scansione_senza_data.pdf"],
        )
        self.assertTrue(batch["ordered_ready"][-1].is_scanned)
        self.assertTrue(batch["ordered_ready"][-1].needs_ai)
        self.assertEqual(batch["ordered_ready"][-1].tipo_locale, "DA_REVISIONARE")

        # Verifica coda persistente SQLite
        enq = enqueue_screened_batch(batch)
        counts = get_queue_counts(enq["batch_id"])
        self.assertEqual(counts["in_coda"], 4)
        self.assertEqual(counts["duplicati"], 2)
        self.assertEqual(counts["scartati_locali"], 2)  # 1 invalido + 1 non pertinente

        j1 = claim_next_pending_job(enq["batch_id"])
        self.assertEqual(j1["filename"], "ddt_marzo.pdf")
        mark_job_completed(j1["id"], [101])

        j2 = claim_next_pending_job(enq["batch_id"])
        self.assertEqual(j2["filename"], "preventivo_luglio.pdf")
        mark_job_failed(j2["id"], "Errore rete simulato")
        self.assertEqual(retry_failed_jobs(enq["batch_id"]), 1)

        j2_retry = claim_next_pending_job(enq["batch_id"])
        self.assertEqual(j2_retry["id"], j2["id"])
        # Simula riavvio server mentre j2_retry era IN_ELABORAZIONE
        self.assertEqual(reset_interrupted_jobs(), 1)
        j2_recovered = claim_next_pending_job(enq["batch_id"])
        self.assertEqual(j2_recovered["id"], j2["id"])

    def test_pdf_splitter_deduplicates_scanned_subgroups(self) -> None:
        two_identical_blank_pages = _make_blank_pdf(2)
        groups = prepare_pdf_groups(two_identical_blank_pages, filename="plico.pdf", split_scanned_per_page=True)
        self.assertEqual(len(groups), 2)
        self.assertEqual(groups[0].tipo_locale, "DA_REVISIONARE")
        self.assertTrue(groups[0].needs_ai)
        self.assertFalse(groups[0].is_duplicate)
        # Seconda pagina identica -> duplicata nello stesso plico, non deve chiamare AI!
        self.assertTrue(groups[1].is_duplicate)
        self.assertFalse(groups[1].needs_ai)

    def test_dpapi_roundtrip_and_gemini_gate(self) -> None:
        secret = "AIzaSy-TEST-KEY-12345"
        enc = protect_secret(secret)
        if os.name == "nt":
            self.assertTrue(enc.startswith("dpapi:"))
        self.assertEqual(unprotect_secret(enc), secret)

        set_api_key_in_db(secret)
        eff_key, src = get_effective_api_key()
        self.assertEqual(eff_key, secret)
        self.assertEqual(src, "DB")

        # Modelli ufficiali reali e nessun fallback DDT in DocumentoEstratto
        self.assertIn("gemini-2.5-flash", FLASH_MODEL_CANDIDATES)
        self.assertIn("gemini-2.5-pro", PRO_MODEL_CANDIDATES)
        self.assertEqual(DocumentoEstratto().tipo_documento, "DA_REVISIONARE")

        # Gate obbligatorio: blocca duplicati e needs_ai=False prima di toccare Gemini
        dup_grp = PreparedDocumentGroup(pdf_bytes=b"%PDF-1.4", page_numbers=[1], sha256="abc", needs_ai=True, is_duplicate=True)
        with self.assertRaises(ValueError):
            extract_prepared_group_with_flash(dup_grp)

        skip_grp = PreparedDocumentGroup(pdf_bytes=b"%PDF-1.4", page_numbers=[1], sha256="def", needs_ai=False, is_duplicate=False)
        with self.assertRaises(ValueError):
            extract_prepared_group_with_flash(skip_grp)

        # Gruppo valido -> inoltra a extract_pdf_with_gemini (mockato, zero chiamate reali)
        ok_grp = PreparedDocumentGroup(pdf_bytes=_make_blank_pdf(1), page_numbers=[1], sha256="ghi", needs_ai=True, is_duplicate=False)
        fake_res = (EstrazioneMultipla(documenti=[DocumentoEstratto(fornitore="TEST", tipo_documento="FATTURA")]), "gemini-2.5-flash", 0.12)
        with patch("backend.pipeline.gemini_client.extract_pdf_with_gemini", return_value=fake_res) as mocked:
            parsed, model, _elapsed = extract_prepared_group_with_flash(ok_grp)
            mocked.assert_called_once()
            self.assertEqual(model, "gemini-2.5-flash")
            self.assertEqual(parsed.documenti[0].tipo_documento, "FATTURA")


if __name__ == "__main__":
    unittest.main()
