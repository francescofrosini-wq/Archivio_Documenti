"""Test automatici per anteprima HTML sicura FatturaPA XML/P7M e rotta /preview (MIG-21)."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from fastapi.testclient import TestClient

from backend.api import upload_routes
from backend.config import DataPaths, get_paths, set_paths
from backend.ingestion.fatturapa_parser import FatturaPAError
from backend.ingestion.fatturapa_preview import PREVIEW_CSP_HEADER, render_fatturapa_preview_html
from backend.server import app
from backend.storage.database import get_conn, get_document_detail, init_db, set_setting

_SAMPLE_XML = """<?xml version="1.0" encoding="UTF-8"?>
<p:FatturaElettronica versione="FPR12" xmlns:p="http://ivaservizi.agenziaentrate.gov.it/docs/xsd/fattura/v1.2">
  <FatturaElettronicaHeader>
    <CedentePrestatore>
      <DatiAnagrafici>
        <IdFiscaleIVA><IdPaese>IT</IdPaese><IdCodice>01234567890</IdCodice></IdFiscaleIVA>
        <Anagrafica><Denominazione>Fornitore &lt;script&gt;alert(1)&lt;/script&gt; SRL</Denominazione></Anagrafica>
      </DatiAnagrafici>
      <Sede><Indirizzo>Via Roma</Indirizzo><NumeroCivico>10</NumeroCivico><CAP>20100</CAP><Comune>Milano</Comune><Provincia>MI</Provincia><Nazione>IT</Nazione></Sede>
    </CedentePrestatore>
    <CessionarioCommittente>
      <DatiAnagrafici>
        <IdFiscaleIVA><IdPaese>IT</IdPaese><IdCodice>09876543210</IdCodice></IdFiscaleIVA>
        <Anagrafica><Denominazione>Impresa Test SNC</Denominazione></Anagrafica>
      </DatiAnagrafici>
    </CessionarioCommittente>
  </FatturaElettronicaHeader>
  <FatturaElettronicaBody>
    <DatiGenerali>
      <DatiGeneraliDocumento>
        <TipoDocumento>TD24</TipoDocumento>
        <Divisa>EUR</Divisa>
        <Data>2026-12-20</Data>
        <Numero>FT-2026-42</Numero>
        <ImportoTotaleDocumento>122.00</ImportoTotaleDocumento>
        <Causale>Fornitura cantiere Alfa</Causale>
      </DatiGeneraliDocumento>
      <DatiDDT><NumeroDDT>155</NumeroDDT><DataDDT>2026-12-10</DataDDT></DatiDDT>
    </DatiGenerali>
    <DatiBeniServizi>
      <DettaglioLinee>
        <NumeroLinea>1</NumeroLinea>
        <CodiceArticolo><CodiceTipo>FOR</CodiceTipo><CodiceValore>ART-99</CodiceValore></CodiceArticolo>
        <Descrizione>Cavo FS17 2.5mm</Descrizione>
        <Quantita>10.00</Quantita>
        <UnitaMisura>MT</UnitaMisura>
        <PrezzoUnitario>10.0000</PrezzoUnitario>
        <PrezzoTotale>100.00</PrezzoTotale>
        <AliquotaIVA>22.00</AliquotaIVA>
      </DettaglioLinee>
      <DatiRiepilogo>
        <AliquotaIVA>22.00</AliquotaIVA>
        <ImponibileImporto>100.00</ImponibileImporto>
        <Imposta>22.00</Imposta>
      </DatiRiepilogo>
    </DatiBeniServizi>
  </FatturaElettronicaBody>
</p:FatturaElettronica>
""".encode("utf-8")


class TestFatturaPaPreview(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self._prev_paths = get_paths()
        self._paths = DataPaths.from_root(Path(self._tmp.name))
        set_paths(self._paths)
        init_db()

    def tearDown(self) -> None:
        set_paths(self._prev_paths)
        self._tmp.cleanup()

    def test_render_preview_escapes_html_and_shows_key_fields(self) -> None:
        out = render_fatturapa_preview_html(_SAMPLE_XML, filename="FT_42.xml")
        self.assertIn("TD24", out)
        self.assertIn("FT-2026-42", out)
        self.assertIn("20/12/2026", out)
        self.assertIn("122,00", out)
        self.assertIn("ART-99", out)
        self.assertIn("Cavo FS17 2.5mm", out)
        self.assertIn("155 (10/12/2026)", out)
        self.assertIn("Fornitura cantiere Alfa", out)
        self.assertNotIn("<script>alert(1)</script>", out)
        self.assertIn("&lt;script&gt;alert(1)&lt;/script&gt;", out)

    def test_render_preview_blocks_doctype_entity(self) -> None:
        bad = b"<!DOCTYPE x [<!ENTITY a 'b'>]><FatturaElettronica/>"
        with self.assertRaises(FatturaPAError):
            render_fatturapa_preview_html(bad, filename="evil.xml")

    def test_api_preview_endpoint_returns_html_with_csp(self) -> None:
        arch = self._paths.archive_dir / "2026" / "12"
        arch.mkdir(parents=True, exist_ok=True)
        xml_file = arch / "fattura_42.xml"
        xml_file.write_bytes(_SAMPLE_XML)

        with get_conn() as conn:
            cur = conn.execute(
                """
                INSERT INTO documenti (
                    ddt_key, fornitore, tipo_documento, numero_ddt, data_ddt,
                    anno, mese, pdf_path, totale_calcolato, stato, source_type
                ) VALUES (?, ?, 'FATTURA', 'FT-2026-42', '2026-12-20', 2026, 12, ?, 100.0, 'OK', 'FATTURAPA_XML')
                """,
                ("TEST-PREV-42", "Fornitore Test", str(xml_file)),
            )
            doc_id = int(cur.lastrowid)

        with TestClient(app, base_url="http://127.0.0.1:8765") as client:
            resp = client.get(f"/api/documents/{doc_id}/preview")
        self.assertEqual(resp.status_code, 200)
        self.assertIn("text/html", resp.headers.get("content-type", ""))
        self.assertEqual(resp.headers.get("content-security-policy"), PREVIEW_CSP_HEADER)
        self.assertEqual(resp.headers.get("x-content-type-options"), "nosniff")
        self.assertIn("FT-2026-42", resp.text)
        self.assertNotIn("<script>alert(1)</script>", resp.text)

    def test_valid_ok_fatturapa_xml_is_auto_locked_on_import(self) -> None:
        set_setting("azienda_piva", "09876543210")
        xml_file = Path(self._tmp.name) / "IT01234567890_LOCK1.xml"
        xml_file.write_bytes(_SAMPLE_XML)
        job = {
            "id": 1,
            "batch_id": "PL-LOCK-1",
            "filename": xml_file.name,
            "stored_path": str(xml_file),
            "source_channel": "UPLOAD",
        }
        doc_ids = upload_routes._process_single_job(job)
        self.assertEqual(len(doc_ids), 1)
        doc = get_document_detail(doc_ids[0])
        self.assertIsNotNone(doc)
        self.assertEqual(doc["stato"], "OK")
        self.assertTrue(doc["is_locked"])
        self.assertTrue(str(doc.get("locked_at") or "").strip())
