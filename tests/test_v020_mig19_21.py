"""Test automatici locali per MIG-19 (.zip), MIG-20 (FileMetadati SDI) e MIG-21 (Anteprima FatturaPA)."""

from __future__ import annotations

import io
import tempfile
import unittest
import zipfile
from pathlib import Path

from fastapi.testclient import TestClient

from backend.api.security import LOCAL_SESSION_TOKEN
from backend.config import DataPaths, get_paths, set_paths
from backend.ingestion.archive_unpacker import ZIP_MAX_FILES, unpack_zip_bytes
from backend.ingestion.fatturapa_preview import render_fatturapa_preview_html, validate_custom_xsl
from backend.pipeline import gemini_client
from backend.server import app
from backend.storage.database import init_db

_SAMPLE_FATTURA_XML = b"""<?xml version="1.0" encoding="UTF-8"?>
<p:FatturaElettronica versione="FPR12" xmlns:p="http://ivaservizi.agenziaentrate.gov.it/docs/xsd/fatture/v1.2">
  <FatturaElettronicaHeader>
    <CedentePrestatore>
      <DatiAnagrafici>
        <IdFiscaleIVA><IdPaese>IT</IdPaese><IdCodice>01234567890</IdCodice></IdFiscaleIVA>
        <Anagrafica><Denominazione>FORNITORE TEST SRL</Denominazione></Anagrafica>
      </DatiAnagrafici>
    </CedentePrestatore>
    <CessionarioCommittente>
      <DatiAnagrafici>
        <IdFiscaleIVA><IdPaese>IT</IdPaese><IdCodice>02072970474</IdCodice></IdFiscaleIVA>
        <Anagrafica><Denominazione>AVR S.R.L.S.</Denominazione></Anagrafica>
      </DatiAnagrafici>
    </CessionarioCommittente>
  </FatturaElettronicaHeader>
  <FatturaElettronicaBody>
    <DatiGenerali>
      <DatiGeneraliDocumento>
        <TipoDocumento>TD01</TipoDocumento>
        <Divisa>EUR</Divisa>
        <Data>2026-12-31</Data>
        <Numero>FT-100</Numero>
        <ImportoTotaleDocumento>122.00</ImportoTotaleDocumento>
      </DatiGeneraliDocumento>
    </DatiGenerali>
    <DatiBeniServizi>
      <DettaglioLinee>
        <NumeroLinea>1</NumeroLinea>
        <Descrizione>CAVO FG16OR16 3G2,5</Descrizione>
        <Quantita>10.00</Quantita>
        <PrezzoUnitario>10.00</PrezzoUnitario>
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
"""

_SAMPLE_METADATA_XML = b"""<?xml version="1.0" encoding="UTF-8"?>
<ns2:FileMetadati xmlns:ns2="http://www.fatturapa.gov.it/sdi/messaggi/v1.0" versione="1.0">
  <IdentificativoSdI>123456789</IdentificativoSdI>
  <NomeFile>IT01234567890_00001.xml</NomeFile>
</ns2:FileMetadati>
"""


def _build_zip(entries: dict[str, bytes]) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for name, data in entries.items():
            zf.writestr(name, data)
    return buf.getvalue()


class TestV020Mig19To21(unittest.TestCase):
    def setUp(self) -> None:
        self._orig_paths = get_paths()
        self._tmp = tempfile.TemporaryDirectory()
        root = Path(self._tmp.name)
        set_paths(DataPaths.from_root(root / "data"))
        init_db()
        self.client = TestClient(app, base_url="http://127.0.0.1:8765")
        self.headers = {"X-Local-Token": LOCAL_SESSION_TOKEN}

    def tearDown(self) -> None:
        gemini_client.clear_session_model_caches()
        set_paths(self._orig_paths)
        self._tmp.cleanup()

    def test_zip_unpacker_extracts_valid_and_blocks_traversal_and_limit(self) -> None:
        zbytes = _build_zip(
            {
                "__MACOSX/._junk.xml": b"<x/>",
                "sub/fattura.xml": _SAMPLE_FATTURA_XML,
                "ricevuta.txt": b"ok",
            }
        )
        res = unpack_zip_bytes(zbytes, "lotto.zip")
        self.assertIsNone(res.error)
        self.assertEqual([n for n, _ in res.extracted], ["fattura.xml"])
        self.assertEqual(res.ignored_files, ["ricevuta.txt"])

        traversal = _build_zip({"../evil.xml": _SAMPLE_FATTURA_XML})
        res_bad = unpack_zip_bytes(traversal, "evil.zip")
        self.assertIsNotNone(res_bad.error)
        self.assertIn("percorso non sicuro", res_bad.error)

        too_many = _build_zip({f"f{i}.xml": b"<x/>" for i in range(ZIP_MAX_FILES + 1)})
        res_many = unpack_zip_bytes(too_many, "many.zip")
        self.assertIsNotNone(res_many.error)
        self.assertIn(str(ZIP_MAX_FILES), res_many.error)

    def test_precheck_and_upload_zip_with_fattura_and_filemetadati(self) -> None:
        zbytes = _build_zip(
            {
                "IT01234567890_00001.xml": _SAMPLE_FATTURA_XML,
                "IT01234567890_00001_MT_001.xml": _SAMPLE_METADATA_XML,
                "note.txt": b"info",
            }
        )
        pre = self.client.post(
            "/api/precheck-batch",
            headers=self.headers,
            files=[("files", ("fatture_sdi.zip", zbytes, "application/zip"))],
        )
        self.assertEqual(pre.status_code, 200)
        pdata = pre.json()
        self.assertTrue(pdata["ok"])
        kinds = {item["filename"]: item["pdf_kind"] for item in pdata["files"]}
        self.assertEqual(kinds["IT01234567890_00001.xml"], "FATTURAPA_XML")
        self.assertEqual(kinds["IT01234567890_00001_MT_001.xml"], "METADATI_SDI")
        self.assertEqual(kinds["fatture_sdi.zip"], "ARCHIVIO_ZIP")

        up = self.client.post(
            "/api/upload-batch?sync_mode=true",
            headers=self.headers,
            files=[("files", ("fatture_sdi.zip", zbytes, "application/zip"))],
        )
        self.assertEqual(up.status_code, 200)
        udata = up.json()
        self.assertTrue(udata["ok"])
        self.assertEqual(udata["summary"]["ready_for_processing"], 1)
        self.assertEqual(udata["summary"]["ready_for_ai"], 0)
        self.assertEqual(udata["summary"]["irrelevant_filtered"], 1)

        docs = self.client.get("/api/documents").json()["documents"]
        self.assertEqual(len(docs), 1)
        doc_id = docs[0]["id"]

        prev = self.client.get(f"/api/documents/{doc_id}/fatturapa-preview?theme=dark")
        self.assertEqual(prev.status_code, 200)
        prev_json = prev.json()
        self.assertTrue(prev_json["ok"])
        self.assertIn("FORNITORE TEST SRL", prev_json["html"])
        self.assertIn("@media print", prev_json["html"])

    def test_fatturapa_preview_settings_and_custom_xsl_security(self) -> None:
        html_min = render_fatturapa_preview_html(_SAMPLE_FATTURA_XML, filename="f.xml", mode="MINISTERIALE")
        self.assertIn("Modello Ministeriale", html_min)

        with self.assertRaises(ValueError):
            validate_custom_xsl('<!DOCTYPE xsl:stylesheet [<!ENTITY xxe "bad">]><xsl:stylesheet/>')

        valid_xsl = '<xsl:stylesheet version="1.0" xmlns:xsl="http://www.w3.org/1999/XSL/Transform"></xsl:stylesheet>'
        r = self.client.post(
            "/api/settings/fatturapa-preview",
            headers=self.headers,
            json={"mode": "XSL_CUSTOM", "custom_xsl": valid_xsl},
        )
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["mode"], "XSL_CUSTOM")
        self.assertTrue(r.json()["has_custom_xsl"])
