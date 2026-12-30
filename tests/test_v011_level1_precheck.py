"""Test automatici locali V011-01 (zero consumo API): qualità scansioni Pillow, blocchi grandi, SCARTA_IN_LOCALE e Forza invio."""

import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient
from PIL import Image, ImageDraw
from pypdf import PdfReader, PdfWriter

from backend.config import DataPaths, set_paths
from backend.domain.rules_engine import create_rule
from backend.pipeline.local_screening import IncomingFile, evaluate_local_relevance, extract_local_date, screen_and_sort_batch
from backend.pipeline.pdf_splitter import prepare_pdf_groups
from backend.pipeline.prompts import DocumentoEstratto, EstrazioneMultipla, RigaEstratta
from backend.pipeline.scan_quality import analyze_pdf_quality, split_pdf_into_chunks
from backend.server import app
from backend.storage.database import init_db


from tests.test_local_pipeline import _make_text_pdf


def _make_text_pdf_bytes(text: str, pages: int = 1, creation_date: str = "") -> bytes:
    """Genera un PDF testuale valido (con xref completo) contenente testo estraibile da pypdf."""
    single_rd = PdfReader(io.BytesIO(_make_text_pdf(text)))
    writer = PdfWriter()
    for _ in range(pages):
        writer.add_page(single_rd.pages[0])
    if creation_date:
        writer.add_metadata({"/CreationDate": creation_date})
    buf = io.BytesIO()
    writer.write(buf)
    return buf.getvalue()


def _pil_image_to_pdf_page(im: Image.Image) -> PdfReader:
    buf = io.BytesIO()
    im.convert("RGB").save(buf, format="PDF")
    return PdfReader(io.BytesIO(buf.getvalue()))


def _make_scan_pdf_from_images(images: list[Image.Image], creation_date: str = "", rotate_first: int = 0) -> bytes:
    writer = PdfWriter()
    for idx, im in enumerate(images):
        rd = _pil_image_to_pdf_page(im)
        page = rd.pages[0]
        if idx == 0 and rotate_first:
            page.rotate(rotate_first)
        writer.add_page(page)
    if creation_date:
        writer.add_metadata({"/CreationDate": creation_date})
    buf = io.BytesIO()
    writer.write(buf)
    return buf.getvalue()


def _img_good_scan(w: int = 900, h: int = 1200) -> Image.Image:
    im = Image.new("RGB", (w, h), (250, 250, 250))
    draw = ImageDraw.Draw(im)
    for y in range(60, h - 60, 35):
        draw.rectangle([50, y, w - 50, y + 12], fill=(20, 20, 20))
    return im


def _img_blank_page(w: int = 900, h: int = 1200) -> Image.Image:
    return Image.new("RGB", (w, h), (254, 254, 254))


def _img_dark_scan(w: int = 900, h: int = 1200) -> Image.Image:
    return Image.new("RGB", (w, h), (10, 10, 10))


def _img_low_res_scan(w: int = 400, h: int = 550) -> Image.Image:
    return _img_good_scan(w=w, h=h)


class TestV011Level1Precheck(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory(prefix="archivio_v011_l1_")
        set_paths(DataPaths.from_root(Path(self._tmp.name)))
        init_db()
        self.client = TestClient(app, base_url="http://127.0.0.1:8765")

    def tearDown(self) -> None:
        set_paths(None)
        self._tmp.cleanup()

    def test_scan_quality_blank_dark_lowres_orientation_and_kind(self) -> None:
        pdf_bytes = _make_scan_pdf_from_images(
            [_img_good_scan(), _img_blank_page(), _img_dark_scan(), _img_low_res_scan()],
            rotate_first=90,
        )
        reader = PdfReader(io.BytesIO(pdf_bytes))
        rep = analyze_pdf_quality(reader, size_mb=0.5, max_pages_threshold=10, discard_blank=True)

        self.assertEqual(rep.pdf_kind, "SCANSIONE")
        self.assertEqual(rep.recommended_mode, "PLICO")
        self.assertEqual(rep.total_pages, 4)
        self.assertEqual(rep.blank_pages, [2])
        self.assertEqual(rep.useful_pages, 3)  # foglio bianco escluso dal conteggio utile!
        issue_codes = {p["page_number"]: p["issue_code"] for p in rep.poor_pages}
        self.assertEqual(issue_codes.get(3), "SCURA")
        self.assertEqual(issue_codes.get(4), "BASSA_RISOLUZIONE")
        self.assertTrue(any(o["page_number"] == 1 for o in rep.orientation_warnings))

    def test_mixed_pdf_kind_and_native_mode(self) -> None:
        writer = PdfWriter()
        txt_rd = PdfReader(io.BytesIO(_make_text_pdf_bytes("DDT COMOLI FERRARI 12345 del 10/01/2026 Imponibile 100,00")))
        scan_rd = _pil_image_to_pdf_page(_img_good_scan())
        writer.add_page(txt_rd.pages[0])
        writer.add_page(scan_rd.pages[0])
        buf = io.BytesIO()
        writer.write(buf)

        rep = analyze_pdf_quality(PdfReader(io.BytesIO(buf.getvalue())), size_mb=0.2)
        self.assertEqual(rep.pdf_kind, "MISTO")
        self.assertEqual(rep.recommended_mode, "PLICO")

        nat_rd = PdfReader(io.BytesIO(_make_text_pdf_bytes("FATTURA COMOLI 99 del 12/02/2026 P.IVA 01234567890", pages=2)))
        rep_nat = analyze_pdf_quality(nat_rd, size_mb=0.1)
        self.assertEqual(rep_nat.pdf_kind, "PDF_NATIVO")
        self.assertEqual(rep_nat.recommended_mode, "SINGOLO")

    def test_large_batch_chunking_excludes_blank_and_user_skipped_pages(self) -> None:
        # 7 pagine: pag. 2 e' bianca, pag. 5 scartata manualmente dall'utente -> restano 5 pagine utili -> chunk da 2 -> 3 parti!
        imgs = [
            _img_good_scan(),
            _img_blank_page(),
            _img_good_scan(),
            _img_good_scan(),
            _img_dark_scan(),
            _img_good_scan(),
            _img_good_scan(),
        ]
        pdf_bytes = _make_scan_pdf_from_images(imgs)
        parts, rep = split_pdf_into_chunks(
            pdf_bytes,
            base_filename="plico_gennaio.pdf",
            max_pages_per_chunk=2,
            discard_blank=True,
            skip_page_numbers={5},
            intake_mode="PLICO",
        )
        self.assertEqual(rep.blank_pages, [2])
        self.assertEqual(len(parts), 3)
        self.assertEqual([p.original_page_numbers for p in parts], [[1, 3], [4, 6], [7]])
        self.assertIn("Parte 1 di 3", parts[0].filename)

    def test_singolo_mode_keeps_one_document_but_still_strips_blanks(self) -> None:
        pdf_bytes = _make_scan_pdf_from_images([_img_good_scan(), _img_blank_page(), _img_dark_scan()])
        groups = prepare_pdf_groups(
            pdf_bytes,
            filename="ddt_singolo_scansione.pdf",
            intake_mode="SINGOLO",
            discard_blank_pages=True,
            check_db_duplicates=False,
        )
        self.assertEqual(len(groups), 1)
        self.assertEqual(groups[0].page_numbers, [1, 3])
        self.assertIn("scura", groups[0].quality_warning.lower())

    def test_scanned_pdf_ignores_scanner_creation_date(self) -> None:
        scan_bytes = _make_scan_pdf_from_images([_img_good_scan()], creation_date="D:20261226150000")
        reader = PdfReader(io.BytesIO(scan_bytes))
        d_scan, src_scan = extract_local_date("", reader, "scanner_001.pdf", ignore_metadata=True)
        self.assertEqual(d_scan, "")
        self.assertEqual(src_scan, "NONE")

        # Se la data e' nel nome file viene invece usata!
        d_fn, src_fn = extract_local_date("", reader, "ddt_2025-11-04_comoli.pdf", ignore_metadata=True)
        self.assertEqual(d_fn, "2025-11-04")
        self.assertEqual(src_fn, "FILENAME")

    def test_scarta_in_locale_rule_and_european_keywords(self) -> None:
        # Parole chiave europee accettate
        rel_de = evaluate_local_relevance("Rechnung Nr. 4455 MwSt 19% Netto 250,00 EUR", is_scanned=False, rules=[])
        self.assertTrue(rel_de["is_relevant"])
        self.assertTrue(rel_de["needs_ai"])

        # Regola SCARTA_IN_LOCALE blocca anche un documento con parole fiscali
        create_rule(
            {
                "nome": "Scarta pubblicita catalogo",
                "pattern_match": "CATALOGO PROMOZIONALE",
                "azione_tipo": "SCARTA_IN_LOCALE",
                "azione_valore": "SCARTATO",
            }
        )
        pdf_promo = _make_text_pdf_bytes("CATALOGO PROMOZIONALE OFFERTA SPECIALE EURO 10,00")
        res = screen_and_sort_batch([IncomingFile(filename="promo.pdf", content=pdf_promo)], check_db_duplicate=False)
        self.assertEqual(len(res["irrelevant"]), 1)
        self.assertTrue(res["irrelevant"][0].discarded_by_rule)
        self.assertTrue(len(res["irrelevant"][0].pdf_bytes) > 0)

    def test_precheck_endpoint_and_force_send_rescues_filtered_job(self) -> None:
        scan_bytes = _make_scan_pdf_from_images([_img_good_scan(), _img_blank_page(), _img_dark_scan()])
        resp_pre = self.client.post(
            "/api/precheck-batch?discard_blank=true",
            files=[("files", ("plico_test.pdf", scan_bytes, "application/pdf"))],
        )
        self.assertEqual(resp_pre.status_code, 200)
        pre = resp_pre.json()
        self.assertTrue(pre["has_warnings"])
        self.assertEqual(pre["files"][0]["pdf_kind"], "SCANSIONE")
        self.assertEqual(pre["files"][0]["blank_pages"], [2])
        self.assertEqual(pre["files"][0]["poor_count"], 1)

        # Carichiamo un PDF non pertinente -> finisce SCARTATO_LOCALE con can_force_send=True
        pdf_irr = _make_text_pdf_bytes("Appunti riunione condominiale di primavera senza importi ne dati fiscali")
        resp_up = self.client.post(
            "/api/upload-batch?sync_mode=true&intake_mode=SINGOLO",
            files=[("files", ("appunti.pdf", pdf_irr, "application/pdf"))],
        )
        self.assertEqual(resp_up.status_code, 200)
        q = self.client.get("/api/queue?limit=20").json()
        filtered_jobs = [j for j in q["jobs"] if j["filename"] == "appunti.pdf"]
        self.assertEqual(len(filtered_jobs), 1)
        self.assertEqual(filtered_jobs[0]["status"], "SCARTATO_LOCALE")
        self.assertTrue(filtered_jobs[0]["can_force_send"])

        # Forziamo invio a Gemini Flash (mockato -> zero chiamate API reali!)
        fake_extracted = EstrazioneMultipla(
            documenti=[
                DocumentoEstratto(
                    fornitore="FORNITORE FORZATO SRL",
                    tipo_documento="FATTURA",
                    numero_documento="FT-901",
                    data_documento="2026-01-15",
                    imponibile=50.0,
                    righe=[
                        RigaEstratta(
                            descrizione="Articolo recuperato",
                            quantita=1,
                            moltiplicatore=1,
                            prezzo_unitario=50.0,
                            sconti="0",
                            importo_dichiarato=50.0,
                        )
                    ],
                )
            ]
        )
        jid = filtered_jobs[0]["id"]
        with patch("backend.api.upload_routes.extract_prepared_group_with_flash", return_value=(fake_extracted, "mock-flash", 0.1)):
            resp_force = self.client.post(f"/api/jobs/{jid}/force-send?sync_mode=true")
        self.assertEqual(resp_force.status_code, 200)
        fjson = resp_force.json()
        self.assertEqual(fjson["sync_result"]["processed"], 1)
        self.assertEqual(len(fjson["sync_result"]["document_ids"]), 1)

        # Verifica anche skip_pages_json su upload-batch (scarta pag. 3 scura, pag. 2 bianca -> elabora solo pag. 1)
        with patch("backend.api.upload_routes.extract_prepared_group_with_flash", return_value=(fake_extracted, "mock-flash", 0.1)) as mock_ai:
            resp_skip = self.client.post(
                f"/api/upload-batch?sync_mode=true&intake_mode=PLICO&discard_blank=true&skip_pages_json={json.dumps({'plico_test.pdf': [3]})}",
                files=[("files", ("plico_test.pdf", scan_bytes, "application/pdf"))],
            )
        self.assertEqual(resp_skip.status_code, 200)
        self.assertEqual(mock_ai.call_count, 1)

    def test_out_of_range_ocr_date_ignored_and_large_ocr_pdf_suggests_plico(self) -> None:
        # Bug reale ddt_prova_0: rumore OCR "14/08/2096" deve essere scartato, non diventare 2096-08-14!
        d_bad, src_bad = extract_local_date("Data doc 14/08/2096 fornitore test", None, "ddt_prova_0.pdf", ignore_metadata=True)
        self.assertEqual(d_bad, "")
        self.assertEqual(src_bad, "NONE")

        # PDF multi-pagina con testo OCR + peso >= 1.5 MB e >= 10 pag. deve consigliare PLICO (non SINGOLO)
        from backend.pipeline.scan_quality import analyze_pdf_quality

        writer = PdfWriter()
        for _ in range(12):
            writer.add_blank_page(width=595, height=842)
        buf = io.BytesIO()
        writer.write(buf)
        reader = PdfReader(io.BytesIO(buf.getvalue()))
        fake_texts = ["D.D.T. fornitore testo OCR pagina di prova numero 1234567890" for _ in range(12)]
        rep = analyze_pdf_quality(reader, size_mb=3.9, page_texts=fake_texts, discard_blank=True)
        self.assertEqual(rep.recommended_mode, "PLICO")


if __name__ == "__main__":
    unittest.main()
