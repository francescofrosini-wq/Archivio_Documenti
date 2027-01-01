"""Test automatici per MIG-19 (estrazione sicura .zip) e MIG-20 (FileMetadati SDI informativo)."""

import io
import zipfile

import pytest

from backend.ingestion.fatturapa_parser import FatturaPAMetadataError, parse_fatturapa_bytes
from backend.ingestion.zip_extractor import ZipExtractionError, extract_supported_files_from_zip
from backend.pipeline.local_screening import IncomingFile, screen_and_sort_batch


_METADATI_SDI_XML = b"""<?xml version="1.0" encoding="UTF-8"?>
<ns2:FileMetadati xmlns:ns2="http://ivaservizi.agenziaentrate.gov.it/docs/xsd/fattura/messaggi/v1.0">
  <IdentificativoSdI>1234567890</IdentificativoSdI>
  <NomeFile>IT01234567890_00001.xml</NomeFile>
  <Formato>FPR12</Formato>
</ns2:FileMetadati>
"""


def _build_zip(entries: list[tuple[str, bytes]]) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for name, data in entries:
            zf.writestr(name, data)
    return buf.getvalue()


def test_zip_extracts_supported_and_ignores_extra_and_nested():
    nested_zip = _build_zip([("inner.xml", b"<x/>")])
    raw = _build_zip(
        [
            ("fattura.xml", b"<FatturaElettronica/>"),
            ("cartella/fattura2.xml.p7m", b"p7mdata"),
            ("altro/doc.pdf", b"%PDF-1.4\n"),
            ("note.txt", b"ignora"),
            ("__MACOSX/._fattura.xml", b"junk"),
            ("sotto/inner.zip", nested_zip),
        ]
    )
    res = extract_supported_files_from_zip(raw, "lotto.zip")
    names = [e.filename for e in res.entries]
    assert names == ["fattura.xml", "fattura2.xml.p7m", "doc.pdf"]
    assert res.nested_zip_rejected == 1
    assert res.ignored_count == 1
    assert any("ZIP annidato" in n for n in res.notices)
    assert any("non supportato" in n for n in res.notices)


def test_zip_dedups_same_basename_from_subfolders():
    raw = _build_zip(
        [
            ("a/fattura.xml", b"<one/>"),
            ("b/fattura.xml", b"<two/>"),
        ]
    )
    res = extract_supported_files_from_zip(raw, "dup.zip")
    assert [e.filename for e in res.entries] == ["fattura.xml", "fattura_2.xml"]


def test_zip_blocks_path_traversal():
    raw = _build_zip([("../evil.xml", b"<x/>")])
    with pytest.raises(ZipExtractionError, match="percorso non sicuro"):
        extract_supported_files_from_zip(raw, "evil.zip")


def test_zip_blocks_bomb_compression_ratio():
    raw = _build_zip([("bomb.xml", b"A" * 500_000)])
    with pytest.raises(ZipExtractionError, match="compressione"):
        extract_supported_files_from_zip(raw, "bomb.zip")


def test_zip_blocks_max_files_and_max_file_bytes():
    raw_many = _build_zip([(f"f{i}.xml", b"<a/>") for i in range(5)])
    with pytest.raises(ZipExtractionError, match="limite di 3 file"):
        extract_supported_files_from_zip(raw_many, "many.zip", max_files=3)

    raw_big = _build_zip([("big.pdf", b"0123456789" * 20)])
    with pytest.raises(ZipExtractionError, match="limite per singolo file"):
        extract_supported_files_from_zip(raw_big, "big.zip", max_file_bytes=50)


def test_zip_corrupt_raises_error():
    with pytest.raises(ZipExtractionError, match="corrotto"):
        extract_supported_files_from_zip(b"not-a-zip", "bad.zip")


def test_file_metadati_sdi_classified_as_informational_not_error():
    with pytest.raises(FatturaPAMetadataError, match="FileMetadati"):
        parse_fatturapa_bytes(_METADATI_SDI_XML, filename="IT01234567890_00001_MT_001.xml")

    res = screen_and_sort_batch(
        [IncomingFile(filename="IT01234567890_00001_MT_001.xml", content=_METADATI_SDI_XML)],
        check_db_duplicate=False,
    )
    assert len(res["invalid"]) == 0
    assert len(res["ordered_ready"]) == 0
    assert len(res["irrelevant"]) == 1
    item = res["irrelevant"][0]
    assert item.is_valid is True
    assert item.needs_ai is False
    assert item.pdf_kind == "METADATI_SDI"
    assert item.tipo_locale == "METADATI_SDI"
    assert "ignorato automaticamente" in item.reason
