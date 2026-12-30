"""Test automatici permanenti per API FastAPI, rotte multi-finestra, scrematura batch e asset frontend (V01-08)."""

import io
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient
from pypdf import PdfWriter

from backend.config import DataPaths, FRONTEND_DIR, get_paths, set_paths
from backend.pipeline.prompts import DocumentoEstratto, EstrazioneMultipla, RigaEstratta
import backend.server as srv
from backend.version import APP_VERSION


def _make_blank_pdf(pages: int = 2) -> bytes:
    w = PdfWriter()
    for _ in range(pages):
        w.add_blank_page(width=595, height=842)
    buf = io.BytesIO()
    w.write(buf)
    return buf.getvalue()


def _make_text_pdf(text: str) -> bytes:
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


class TestApiAndMultiWindow(unittest.TestCase):
    def setUp(self) -> None:
        self._orig_paths = get_paths()
        self._tmp = tempfile.TemporaryDirectory(prefix="archivio_api_v01_")
        set_paths(DataPaths.from_root(Path(self._tmp.name)))

    def tearDown(self) -> None:
        set_paths(self._orig_paths)
        self._tmp.cleanup()

    def test_multiwindow_routes_and_static_assets(self) -> None:
        with TestClient(srv.app, base_url="http://127.0.0.1:8765") as client:
            st = client.get("/api/status")
            self.assertEqual(st.status_code, 200)
            self.assertEqual(st.json()["version"], APP_VERSION)

            web_paths = (
                "/",
                "/ingresso",
                "/documenti",
                "/documenti/42",
                "/riconciliazione",
                "/fornitori",
                "/regole",
                "/impostazioni",
            )
            for path in web_paths:
                resp = client.get(path)
                self.assertEqual(resp.status_code, 200, f"Rotta web fallita: {path}")
                self.assertIn('id="viewRoot"', resp.text)
                self.assertIn("data-popout=", resp.text)

            static_assets = (
                "/static/css/theme.css",
                "/static/css/layout.css",
                "/static/js/app.js",
                "/static/js/api.js",
                "/static/js/router.js",
                "/static/js/window_sync.js",
                "/static/js/ui_helpers.js",
                "/static/js/views/inbox_view.js",
                "/static/js/views/documents_view.js",
                "/static/js/views/document_detail_view.js",
                "/static/js/views/reconcile_view.js",
                "/static/js/views/rules_templates_view.js",
                "/static/js/views/settings_view.js",
            )
            for asset in static_assets:
                resp = client.get(asset)
                self.assertEqual(resp.status_code, 200, f"Asset statico mancante: {asset}")

            # Verifica presenza BroadcastChannel e banner #detailMotivo ad alta evidenza
            ws_txt = (FRONTEND_DIR / "js" / "window_sync.js").read_text(encoding="utf-8")
            self.assertIn("BroadcastChannel", ws_txt)
            det_txt = (FRONTEND_DIR / "js" / "views" / "document_detail_view.js").read_text(encoding="utf-8")
            self.assertIn('id="detailMotivo"', det_txt)
            self.assertIn("⛔", det_txt)
            self.assertIn("⚠️", det_txt)

    def test_upload_batch_chronological_screening_and_document_lifecycle(self) -> None:
        pdf_dec = _make_text_pdf("Documento di Trasporto DDT 200 del 18/12/2026 P.IVA 01234567890 Imponibile 100,00")
        pdf_feb = _make_text_pdf("Documento di Trasporto DDT 100 del 04/02/2026 P.IVA 01234567890 Imponibile 200,00")
        pdf_irrelevant = _make_text_pdf("Circolare auguri festivi e orari apertura ufficio mese agosto senza importi.")

        call_dates = []

        def fake_flash(grp, force_pro=False):
            call_dates.append(grp.doc_date_local)
            is_feb = grp.doc_date_local == "2026-02-04"
            return (
                EstrazioneMultipla(
                    documenti=[
                        DocumentoEstratto(
                            fornitore="COMOLI FERRARI",
                            destinatario_nome="AZIENDA CLIENTE",
                            destinatario_piva="01234567890",
                            tipo_documento="DDT",
                            numero_documento="DDT-100" if is_feb else "DDT-200",
                            data_documento=grp.doc_date_local or "2026-12-18",
                            imponibile=200.0 if is_feb else 100.0,
                            totale_documento_dichiarato=244.0 if is_feb else 122.0,
                            righe=[
                                RigaEstratta(
                                    codice_articolo="CAVO-1",
                                    codice_bobina="AB12345" if is_feb else "654321",
                                    descrizione="Cavo elettrico",
                                    unita_misura="MT",
                                    quantita=100.0,
                                    moltiplicatore=100,
                                    prezzo_unitario=200.0 if is_feb else 100.0,
                                    sconti="22",
                                    aliquota_iva=22.0,
                                    importo_dichiarato=200.0 if is_feb else 100.0,
                                )
                            ],
                        )
                    ]
                ),
                "gemini-2.5-flash",
                0.05,
            )

        with TestClient(srv.app, base_url="http://127.0.0.1:8765") as client:
            with patch("backend.api.upload_routes.extract_prepared_group_with_flash", side_effect=fake_flash):
                resp = client.post(
                    "/api/upload-batch?sync_mode=true&split_scanned=false",
                    files=[
                        ("files", ("dic.pdf", pdf_dec, "application/pdf")),
                        ("files", ("dic_copia.pdf", pdf_dec, "application/pdf")),
                        ("files", ("rotto.pdf", b"NON_PDF", "application/pdf")),
                        ("files", ("auguri.pdf", pdf_irrelevant, "application/pdf")),
                        ("files", ("feb.pdf", pdf_feb, "application/pdf")),
                    ],
                )
            self.assertEqual(resp.status_code, 200, resp.text)
            payload = resp.json()
            summary = payload["summary"]
            self.assertEqual(summary["total_received"], 5)
            self.assertEqual(summary["duplicates_skipped"], 1)
            self.assertEqual(summary["invalid_rejected"], 1)
            self.assertEqual(summary["irrelevant_filtered"], 1)
            self.assertEqual(summary["ready_for_processing"], 2)

            # Gemini Flash deve aver ricevuto prima febbraio, poi dicembre!
            self.assertEqual(call_dates, ["2026-02-04", "2026-12-18"])

            doc_ids = payload["sync_result"]["document_ids"]
            self.assertEqual(len(doc_ids), 2)

            doc_feb = client.get(f"/api/documents/{doc_ids[0]}").json()["document"]
            self.assertEqual(doc_feb["righe"][0]["codice_bobina"], "")      # AB12345 scartato (Regola 2)
            self.assertEqual(doc_feb["righe"][0]["sconti"], "0")            # IVA 22 azzerata (Regola 1)
            self.assertAlmostEqual(doc_feb["righe"][0]["moltiplicatore"], 0.01)

            doc_dec = client.get(f"/api/documents/{doc_ids[1]}").json()["document"]
            self.assertEqual(doc_dec["righe"][0]["codice_bobina"], "654321")  # Numerico valido conservato

            # Precedenza imponibile in PUT /api/documents/{id} (Regola 3)
            put_resp = client.put(
                f"/api/documents/{doc_ids[0]}",
                json={"imponibile": 200.0, "totale_dichiarato": 9999.0, "stato": "OK"},
            )
            self.assertEqual(put_resp.status_code, 200)
            self.assertEqual(put_resp.json()["document"]["stato"], "OK")
            self.assertEqual(float(put_resp.json()["document"]["squadratura"]), 0.0)

            # Verifica endpoints operativi: coda, regole, template, riconciliazione, Excel, PDF
            self.assertEqual(client.get("/api/queue").status_code, 200)
            self.assertEqual(client.get("/api/reconcile").status_code, 200)
            self.assertEqual(client.get("/api/rules").status_code, 200)
            self.assertEqual(client.get("/api/templates").status_code, 200)
            pdf_resp = client.get(f"/api/documents/{doc_ids[0]}/pdf")
            self.assertEqual(pdf_resp.status_code, 200)
            self.assertIn("inline", (pdf_resp.headers.get("content-disposition") or "").lower())

            # Auto-promozione SQUADRATURA -> OK su PUT quando dopo la correzione il delta rientra <= 0.05
            sq_resp = client.put(
                f"/api/documents/{doc_ids[0]}",
                json={"imponibile": 250.0, "stato": "OK"},
            )
            self.assertEqual(sq_resp.json()["document"]["stato"], "SQUADRATURA")
            ok_auto = client.put(
                f"/api/documents/{doc_ids[0]}",
                json={"imponibile": 200.0, "stato": "SQUADRATURA"},
            )
            self.assertEqual(ok_auto.status_code, 200)
            self.assertEqual(ok_auto.json()["document"]["stato"], "OK")
            self.assertEqual(ok_auto.json()["document"]["motivo_revisione"], "")
            excel_resp = client.get("/api/export/excel")
            self.assertEqual(excel_resp.status_code, 200)
            self.assertIn("spreadsheetml", excel_resp.headers["content-type"])

            # Verifica blocco origine esterna su rotta mutante
            blocked = client.post(
                "/api/backup",
                headers={"Origin": "https://sito-esterno-non-autorizzato.example"},
            )
            self.assertEqual(blocked.status_code, 403)

    def test_extract_pdf_pages_endpoint(self) -> None:
        pdf3 = _make_blank_pdf(3)

        def fake_scan(_grp, force_pro=False):
            return (
                EstrazioneMultipla(
                    documenti=[
                        DocumentoEstratto(
                            fornitore="FORN TEST",
                            tipo_documento="FATTURA",
                            numero_documento="FAT-3",
                            data_documento="2026-10-01",
                            imponibile=50.0,
                            righe=[RigaEstratta(codice_articolo="X", quantita=1, prezzo_unitario=50.0)],
                        )
                    ]
                ),
                "gemini-2.5-flash",
                0.04,
            )

        with TestClient(srv.app, base_url="http://127.0.0.1:8765") as client:
            with patch("backend.api.upload_routes.extract_prepared_group_with_flash", side_effect=fake_scan):
                r = client.post(
                    "/api/upload-batch?sync_mode=true&split_scanned=false",
                    files=[("files", ("plico3.pdf", pdf3, "application/pdf"))],
                )
            doc_id = r.json()["sync_result"]["document_ids"][0]
            ext = client.post(f"/api/documents/{doc_id}/extract-pdf-pages", json={"pages": [1, 3]})
            self.assertEqual(ext.status_code, 200, ext.text)
            self.assertEqual(ext.json()["pages"], [1, 3])
            self.assertTrue(Path(ext.json()["pdf_path"]).exists())


if __name__ == "__main__":
    unittest.main()
