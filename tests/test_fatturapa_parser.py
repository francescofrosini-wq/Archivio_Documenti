"""Test automatici locali per il lettore deterministico FatturaPA XML / P7M (V02-01)."""

import base64

import pytest

from backend.ingestion.fatturapa_parser import (
    FatturaPAError,
    extract_xml_from_p7m,
    parse_fatturapa_bytes,
)
from backend.pipeline.local_screening import IncomingFile, screen_and_sort_batch

_OID_SIGNED_DATA = bytes.fromhex("2a864886f70d010702")
_OID_DATA = bytes.fromhex("2a864886f70d010701")


def _der_len(n: int) -> bytes:
    if n < 0x80:
        return bytes([n])
    raw = n.to_bytes((n.bit_length() + 7) // 8, "big")
    return bytes([0x80 | len(raw)]) + raw


def _der_tlv(tag: int, value: bytes) -> bytes:
    return bytes([tag]) + _der_len(len(value)) + value


def _build_p7m_der(xml_bytes: bytes, indefinite_octet: bool = False) -> bytes:
    """Costruisce una busta sintetica PKCS#7/CMS SignedData contenente l'XML."""
    if indefinite_octet:
        mid = len(xml_bytes) // 2
        part1 = _der_tlv(0x04, xml_bytes[:mid])
        part2 = _der_tlv(0x04, xml_bytes[mid:])
        octet = b"\x24\x80" + part1 + part2 + b"\x00\x00"
    else:
        octet = _der_tlv(0x04, xml_bytes)
    e_content = _der_tlv(0xA0, octet)
    encap_content_info = _der_tlv(0x30, _der_tlv(0x06, _OID_DATA) + e_content)
    version = _der_tlv(0x02, b"\x01")
    digest_algs = _der_tlv(0x31, b"")
    signed_data = _der_tlv(0x30, version + digest_algs + encap_content_info)
    content_info = _der_tlv(0x30, _der_tlv(0x06, _OID_SIGNED_DATA) + _der_tlv(0xA0, signed_data))
    return content_info


def _make_fatturapa_xml(
    tipo_doc: str = "TD01",
    numero: str = "123/2026",
    data: str = "2026-12-15",
    imponibile: str = "190.00",
    imposta: str = "41.80",
    totale_doc: str = "231.80",
    prezzo_tot_riga: str = "190.00",
    with_sconto: bool = False,
    with_ddt: bool = False,
    namespace: bool = True,
) -> bytes:
    ns_open = (
        '<p:FatturaElettronica versione="FPR12" '
        'xmlns:p="http://ivaservizi.agenziaentrate.gov.it/docs/xsd/fatture/v1.2">'
        if namespace
        else '<FatturaElettronica versione="FPR12">'
    )
    ns_close = "</p:FatturaElettronica>" if namespace else "</FatturaElettronica>"
    sconto_xml = (
        "<ScontoMaggiorazione><Tipo>SC</Tipo><Percentuale>5.00</Percentuale></ScontoMaggiorazione>"
        if with_sconto
        else ""
    )
    ddt_xml = (
        "<DatiDDT><NumeroDDT>456</NumeroDDT><DataDDT>2026-12-10</DataDDT>"
        "<RiferimentoNumeroLinea>1</RiferimentoNumeroLinea></DatiDDT>"
        if with_ddt
        else ""
    )
    xml = f"""<?xml version="1.0" encoding="UTF-8"?>
{ns_open}
  <FatturaElettronicaHeader>
    <CedentePrestatore>
      <DatiAnagrafici>
        <IdFiscaleIVA><IdPaese>IT</IdPaese><IdCodice>01234567890</IdCodice></IdFiscaleIVA>
        <Anagrafica><Denominazione>Fornitore Test S.r.l.</Denominazione></Anagrafica>
      </DatiAnagrafici>
      <Sede>
        <Indirizzo>Via Roma</Indirizzo><NumeroCivico>10</NumeroCivico>
        <CAP>20100</CAP><Comune>Milano</Comune><Provincia>MI</Provincia>
      </Sede>
    </CedentePrestatore>
    <CessionarioCommittente>
      <DatiAnagrafici>
        <IdFiscaleIVA><IdPaese>IT</IdPaese><IdCodice>09876543210</IdCodice></IdFiscaleIVA>
        <Anagrafica><Denominazione>Cliente Test S.r.l.</Denominazione></Anagrafica>
      </DatiAnagrafici>
    </CessionarioCommittente>
  </FatturaElettronicaHeader>
  <FatturaElettronicaBody>
    <DatiGenerali>
      <DatiGeneraliDocumento>
        <TipoDocumento>{tipo_doc}</TipoDocumento>
        <Divisa>EUR</Divisa>
        <Data>{data}</Data>
        <Numero>{numero}</Numero>
        <ImportoTotaleDocumento>{totale_doc}</ImportoTotaleDocumento>
      </DatiGeneraliDocumento>
      {ddt_xml}
    </DatiGenerali>
    <DatiBeniServizi>
      <DettaglioLinee>
        <NumeroLinea>1</NumeroLinea>
        <CodiceArticolo><CodiceTipo>ART</CodiceTipo><CodiceValore>CAVO100</CodiceValore></CodiceArticolo>
        <Descrizione>Cavo elettrico FG16OR16 3G2.5</Descrizione>
        <Quantita>10.00</Quantita>
        <UnitaMisura>MT</UnitaMisura>
        <PrezzoUnitario>20.00</PrezzoUnitario>
        {sconto_xml}
        <PrezzoTotale>{prezzo_tot_riga}</PrezzoTotale>
        <AliquotaIVA>22.00</AliquotaIVA>
      </DettaglioLinee>
      <DatiRiepilogo>
        <AliquotaIVA>22.00</AliquotaIVA>
        <ImponibileImporto>{imponibile}</ImponibileImporto>
        <Imposta>{imposta}</Imposta>
      </DatiRiepilogo>
    </DatiBeniServizi>
    <DatiPagamento>
      <DettaglioPagamento>
        <ModalitaPagamento>MP05</ModalitaPagamento>
        <DataScadenzaPagamento>2027-01-31</DataScadenzaPagamento>
        <ImportoPagamento>{totale_doc}</ImportoPagamento>
      </DettaglioPagamento>
    </DatiPagamento>
  </FatturaElettronicaBody>
{ns_close}"""
    return xml.encode("utf-8")


def test_parse_td01_with_discount_and_zero_ai_cost():
    xml = _make_fatturapa_xml(with_sconto=True, prezzo_tot_riga="190.00", imponibile="190.00")
    res = parse_fatturapa_bytes(xml, "IT01234567890_001.xml")
    assert res["source_format"] == "FATTURAPA_XML"
    assert res["tipo_documento"] == "FATTURA"
    assert res["fornitore"] == "Fornitore Test S.r.l."
    assert res["fornitore_piva"] == "01234567890"
    assert res["acquirente_piva"] == "09876543210"
    assert res["numero_documento"] == "123/2026"
    assert res["data_documento"] == "2026-12-15"
    assert res["squadratura_ok"] is True
    assert res["squadratura"] == 0.0
    assert len(res["righe"]) == 1
    assert res["righe"][0]["sconti"] == "5,00"
    assert res["righe"][0]["importo_calcolato"] == 190.0
    assert res["pagamenti"][0]["scadenza"] == "2027-01-31"


def test_parse_td24_with_ddt_refs_and_no_discount_defaults_zero():
    xml = _make_fatturapa_xml(
        tipo_doc="TD24",
        with_sconto=False,
        with_ddt=True,
        prezzo_tot_riga="200.00",
        imponibile="200.00",
        imposta="44.00",
        totale_doc="244.00",
    )
    res = parse_fatturapa_bytes(xml, "fattura_differita.xml")
    assert res["tipo_documento"] == "FATTURA"
    assert res["righe"][0]["sconti"] == "0"
    assert res["riferimenti_ddt"] == [{"numero_ddt": "456", "data_ddt": "2026-12-10", "righe": [1]}]
    assert res["squadratura_ok"] is True


def test_parse_td04_nota_credito_and_unknown_td_no_ddt_fallback():
    nc = parse_fatturapa_bytes(_make_fatturapa_xml(tipo_doc="TD04", prezzo_tot_riga="200.00", imponibile="200.00"))
    assert nc["tipo_documento"] == "NOTA_CREDITO"

    unknown = parse_fatturapa_bytes(_make_fatturapa_xml(tipo_doc="TD99", prezzo_tot_riga="200.00", imponibile="200.00"))
    assert unknown["tipo_documento"] == "DA_REVISIONARE"


def test_squaring_error_uses_imponibile_precedence():
    xml = _make_fatturapa_xml(
        prezzo_tot_riga="200.00",
        imponibile="201.00",
        imposta="44.22",
        totale_doc="200.00",
    )
    res = parse_fatturapa_bytes(xml, "squadrata.xml")
    assert res["squadratura_ok"] is False
    assert res["totale_confronto"] == 201.0
    assert res["squadratura"] == 1.0


@pytest.mark.parametrize("indefinite", [False, True])
def test_extract_and_parse_p7m_der_and_indefinite_ber(indefinite: bool):
    xml = _make_fatturapa_xml(prezzo_tot_riga="200.00", imponibile="200.00", imposta="44.00", totale_doc="244.00")
    p7m = _build_p7m_der(xml, indefinite_octet=indefinite)
    assert extract_xml_from_p7m(p7m) == xml
    res = parse_fatturapa_bytes(p7m, "IT01234567890_001.xml.p7m")
    assert res["source_format"] == "FATTURAPA_P7M"
    assert res["tipo_documento"] == "FATTURA"
    assert res["totale_calcolato"] == 200.0


def test_extract_p7m_base64_wrapped():
    xml = _make_fatturapa_xml(prezzo_tot_riga="200.00", imponibile="200.00")
    p7m_b64 = base64.b64encode(_build_p7m_der(xml))
    res = parse_fatturapa_bytes(p7m_b64, "fattura_b64.xml.p7m")
    assert res["source_format"] == "FATTURAPA_P7M"
    assert res["numero_documento"] == "123/2026"


def test_reject_xxe_and_invalid_xml():
    xxe = b'<?xml version="1.0"?><!DOCTYPE foo [<!ENTITY xxe SYSTEM "file:///etc/passwd">]><FatturaElettronica/>'
    with pytest.raises(FatturaPAError, match="DOCTYPE/ENTITY"):
        parse_fatturapa_bytes(xxe, "xxe.xml")

    with pytest.raises(FatturaPAError, match="non riconosciuto come FatturaPA"):
        parse_fatturapa_bytes(b"<AltroDocumento><A>1</A></AltroDocumento>", "altro.xml")

    with pytest.raises(FatturaPAError, match="corrotto"):
        parse_fatturapa_bytes(b"<FatturaElettronica><unclosed>", "rotto.xml")


def test_screening_fatturapa_zero_ai_and_double_sha_dedup():
    xml = _make_fatturapa_xml(prezzo_tot_riga="200.00", imponibile="200.00", imposta="44.00", totale_doc="244.00")
    p7m = _build_p7m_der(xml)
    bad = b"<FatturaElettronica><broken"

    rep = screen_and_sort_batch(
        [
            IncomingFile(filename="f1.xml", content=xml),
            IncomingFile(filename="f1.xml.p7m", content=p7m),
            IncomingFile(filename="bad.xml", content=bad),
        ],
        check_db_duplicate=False,
    )
    assert rep["summary"]["ready_for_processing"] == 1
    assert rep["summary"]["ready_for_ai"] == 0
    assert rep["summary"]["duplicates_skipped"] == 1
    assert rep["summary"]["invalid_rejected"] == 1

    ready_item = rep["ordered_ready"][0]
    assert ready_item.needs_ai is False
    assert ready_item.pdf_kind == "FATTURAPA_XML"
    assert ready_item.doc_date_local == "2026-12-15"
    assert ready_item.extracted_data is not None
    assert ready_item.extracted_data["fornitore"] == "Fornitore Test S.r.l."
    assert rep["duplicates"][0].duplicate_source == "BATCH"


def test_upload_routes_precheck_and_process_fatturapa_persists_xml_and_dedups_p7m(tmp_path):
    from pathlib import Path

    from backend.api.upload_routes import _precheck_single_content_sync, _process_single_job
    from backend.config import DataPaths, get_paths, set_paths
    from backend.storage.database import get_document_detail, init_db

    old_paths = get_paths()
    set_paths(DataPaths.from_root(tmp_path / "data"))
    try:
        init_db()
        xml = _make_fatturapa_xml(
            tipo_doc="TD24",
            with_ddt=True,
            prezzo_tot_riga="200.00",
            imponibile="200.00",
            imposta="44.00",
            totale_doc="244.00",
        )
        p7m = _build_p7m_der(xml)

        pre = _precheck_single_content_sync(
            "fattura_24.xml",
            xml,
            max_pages=25,
            max_mb=15.0,
            discard_blank=True,
        )
        assert pre["ok"] is True
        assert pre["item"]["pdf_kind"] == "FATTURAPA_XML"
        assert pre["item"]["needs_ai"] is False

        xml_file = tmp_path / "fattura_24.xml"
        xml_file.write_bytes(xml)
        doc_ids_xml = _process_single_job(
            {"id": 1, "filename": "fattura_24.xml", "stored_path": str(xml_file), "source_channel": "UPLOAD", "batch_id": "B1"}
        )
        assert len(doc_ids_xml) == 1
        doc_id = doc_ids_xml[0]
        detail = get_document_detail(doc_id)
        assert detail is not None
        assert detail["tipo_documento"] == "FATTURA"
        assert detail["modello_ai"] == "FATTURAPA_LOCAL"
        assert detail["fornitore"] == "Fornitore Test S.r.l."
        assert detail["riferimenti_ddt"] == "456 (2026-12-10)"
        assert Path(detail["pdf_path"]).suffix == ".xml"
        assert Path(detail["pdf_path"]).exists()

        # Re-invio della stessa fattura in formato .xml.p7m -> nessuna duplicazione
        p7m_file = tmp_path / "fattura_24.xml.p7m"
        p7m_file.write_bytes(p7m)
        doc_ids_p7m = _process_single_job(
            {"id": 2, "filename": "fattura_24.xml.p7m", "stored_path": str(p7m_file), "source_channel": "UPLOAD", "batch_id": "B2"}
        )
        assert doc_ids_p7m == [doc_id]
    finally:
        set_paths(old_paths)
