"""Test mirati per limiti risorse anti-RAM, decompression-bomb e porta configurabile."""

from __future__ import annotations

import asyncio
import io
import zipfile
from types import SimpleNamespace
from unittest.mock import patch

import pytest
from PIL import Image

from backend import server
from backend.api.upload_routes import _read_upload_limited
from backend.pipeline import scan_quality
from backend.storage.sync.bundle import (
    BUNDLE_DB_NAME,
    BUNDLE_META_NAME,
    _read_zip_member_limited,
)
from backend.storage.sync.crypto import IntegrityError


class _FakeUpload:
    """Finto UploadFile che traccia quanti byte totali vengono letti."""

    def __init__(self, chunks: list[bytes]) -> None:
        self._chunks = list(chunks)
        self.read_calls = 0

    async def read(self, _size: int = -1) -> bytes:
        self.read_calls += 1
        if not self._chunks:
            return b""
        return self._chunks.pop(0)


def test_read_upload_limited_stops_when_exceeding_cap() -> None:
    upload_ok = _FakeUpload([b"1234", b"56"])
    data, too_large = asyncio.run(_read_upload_limited(upload_ok, max_bytes=6))
    assert not too_large
    assert data == b"123456"

    upload_big = _FakeUpload([b"a" * 5, b"b" * 5, b"c" * 5])
    data_big, too_large_big = asyncio.run(_read_upload_limited(upload_big, max_bytes=8))
    assert too_large_big
    assert data_big == b""
    assert upload_big.read_calls == 2  # Si ferma al secondo blocco senza leggere il terzo.


def test_read_zip_member_limited_rejects_oversized_stream() -> None:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, mode="w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr(BUNDLE_META_NAME, "{}")
        zf.writestr(BUNDLE_DB_NAME, b"x" * 2048)

    with zipfile.ZipFile(io.BytesIO(buf.getvalue()), mode="r") as zf:
        ok = _read_zip_member_limited(zf, BUNDLE_META_NAME, max_bytes=100)
        assert ok == b"{}"
        with pytest.raises(IntegrityError):
            _read_zip_member_limited(zf, BUNDLE_DB_NAME, max_bytes=512)


def test_extract_primary_image_metrics_skips_oversized_image() -> None:
    img = Image.new("RGB", (10, 10), color=(200, 200, 200))
    raw_buf = io.BytesIO()
    img.save(raw_buf, format="PNG")
    fake_page = SimpleNamespace(images=[SimpleNamespace(data=raw_buf.getvalue())])

    with patch.object(scan_quality, "_MAX_SAFE_IMAGE_PIXELS", 50):
        assert scan_quality._extract_primary_image_metrics(fake_page) is None


def test_open_browser_when_ready_uses_configured_port() -> None:
    seen_addr: list[tuple[str, int]] = []
    seen_urls: list[str] = []

    class _DummyConn:
        def __enter__(self) -> "_DummyConn":
            return self

        def __exit__(self, *_args: object) -> None:
            return None

    def _fake_connect(addr: tuple[str, int], timeout: float = 0.5) -> _DummyConn:
        del timeout
        seen_addr.append(addr)
        return _DummyConn()

    with (
        patch.object(server, "get_port", return_value=8799),
        patch.object(server.socket, "create_connection", side_effect=_fake_connect),
        patch.object(server.webbrowser, "open", side_effect=seen_urls.append),
    ):
        server._open_browser_when_ready()

    assert seen_addr == [("127.0.0.1", 8799)]
    assert seen_urls == ["http://127.0.0.1:8799/documenti"]


def test_blocco2_batch_limits_pdf_pages_and_host_origin_checks() -> None:
    from fastapi.testclient import TestClient
    from pypdf import PdfWriter

    from backend.api.security import LOCAL_SESSION_TOKEN
    from backend.config import MAX_BATCH_FILES, MAX_PDF_PAGES
    from backend.pipeline.local_screening import validate_pdf_integrity
    from backend.server import app

    client = TestClient(app, base_url="http://127.0.0.1:8765")
    headers = {"X-Local-Token": LOCAL_SESSION_TOKEN, "Origin": "http://127.0.0.1:8765"}

    # B-M8: Host esterno / porta errata / Origin su porta diversa bloccati
    assert client.get("/", headers={"Host": "evil.example"}).status_code == 403
    assert client.get("/", headers={"Host": "127.0.0.1:9999"}).status_code == 403
    assert client.post(
        "/api/queue/stop",
        headers={"X-Local-Token": LOCAL_SESSION_TOKEN, "Origin": "http://127.0.0.1:9999"},
    ).status_code == 403

    # B-M10: troppi file nel lotto -> 400 su /precheck-batch e /upload-batch
    many_files = [("files", (f"f{i}.pdf", b"%PDF-1.4\n", "application/pdf")) for i in range(MAX_BATCH_FILES + 1)]
    assert client.post("/api/precheck-batch", files=many_files, headers=headers).status_code == 400
    assert client.post("/api/upload-batch", files=many_files, headers=headers).status_code == 400

    # B-M10: limite totale MB lotto su /upload-batch -> 413
    with patch("backend.api.upload_routes.MAX_BATCH_TOTAL_MB", 0.0001):
        big_files = [
            ("files", ("a.pdf", b"%PDF-1.4\n" + b"0" * 120, "application/pdf")),
            ("files", ("b.pdf", b"%PDF-1.4\n" + b"0" * 120, "application/pdf")),
        ]
        assert client.post("/api/upload-batch", files=big_files, headers=headers).status_code == 413

    # B-M10: PDF oltre MAX_PDF_PAGES rifiutato da validate_pdf_integrity
    w = PdfWriter()
    for _ in range(MAX_PDF_PAGES + 1):
        w.add_blank_page(width=200, height=200)
    pdf_buf = io.BytesIO()
    w.write(pdf_buf)
    res_pages = validate_pdf_integrity(pdf_buf.getvalue(), filename="enorme.pdf")
    assert not res_pages["ok"]
    assert "pagine" in res_pages["reason"].lower()


def test_blocco2_scan_quality_rgba_transparent_and_16bit_luma() -> None:
    # B-M14: RGBA trasparente (0,0,0,0) va compositato su bianco (non scuro!)
    rgba = Image.new("RGBA", (1000, 1000), color=(0, 0, 0, 0))
    rgba_buf = io.BytesIO()
    rgba.save(rgba_buf, format="PNG")
    fake_rgba_page = SimpleNamespace(images=[SimpleNamespace(data=rgba_buf.getvalue())])
    metrics_rgba = scan_quality._extract_primary_image_metrics(fake_rgba_page)
    assert metrics_rgba is not None
    assert metrics_rgba[2] >= 254.0

    # B-M14: I;16 scuro (~1024 su 65535 -> ~4 su 255) NON deve essere clampato a 255.0 (falso BIANCA)
    i16 = Image.new("I;16", (100, 100), color=1024)
    i16_buf = io.BytesIO()
    i16.save(i16_buf, format="PNG")
    fake_i16_page = SimpleNamespace(images=[SimpleNamespace(data=i16_buf.getvalue())])
    metrics_i16 = scan_quality._extract_primary_image_metrics(fake_i16_page)
    assert metrics_i16 is not None
    assert metrics_i16[2] < 20.0


def test_nb3_scan_quality_alpha_float_nan_and_16bit_variants() -> None:
    def _pixels(img: Image.Image) -> list[int]:
        return list(img.get_flattened_data() if hasattr(img, "get_flattened_data") else img.getdata())

    # PA e RGBa trasparenti -> compositati su bianco; opachi neri -> nero (0)
    pa = Image.new("PA", (20, 20), color=(0, 0))
    assert scan_quality._image_to_grayscale_l(pa).getextrema() == (255, 255)
    pa_opaque = Image.new("PA", (20, 20), color=(0, 255))
    assert scan_quality._image_to_grayscale_l(pa_opaque).getextrema() == (0, 0)
    rgba_pm = Image.new("RGBa", (20, 20), color=(0, 0, 0, 0))
    assert scan_quality._image_to_grayscale_l(rgba_pm).getextrema() == (255, 255)
    rgba_opaque = Image.new("RGBa", (20, 20), color=(0, 0, 0, 255))
    assert scan_quality._image_to_grayscale_l(rgba_opaque).getextrema() == (0, 0)

    # F uniforme 1.0 -> bianco (255), F uniforme 0.0 -> nero (0)
    f_white = Image.new("F", (10, 10), color=1.0)
    assert scan_quality._image_to_grayscale_l(f_white).getextrema() == (255, 255)
    f_black = Image.new("F", (10, 10), color=0.0)
    assert scan_quality._image_to_grayscale_l(f_black).getextrema() == (0, 0)

    # F con range bassissimo [0.001, 0.01] NON deve essere stretched a [0, 255]
    f_low = Image.new("F", (2, 2))
    f_low.putdata([0.001, 0.005, 0.008, 0.01])
    _lo, hi = scan_quality._image_to_grayscale_l(f_low).getextrema()
    assert hi < 10

    # F con NaN / Inf: tutti i pixel verificati (0, 0, 128, 255)
    f_nan = Image.new("F", (2, 2))
    f_nan.putdata([float("nan"), float("inf"), 0.5, 1.0])
    out_nan = scan_quality._image_to_grayscale_l(f_nan)
    assert out_nan.mode == "L"
    assert _pixels(out_nan) == [0, 0, 128, 255]

    # F con pixel 0 finito e resto NaN: NON deve diventare bianco puro 255.0 (falso BIANCA)
    f_leading_one = Image.new("F", (10, 10))
    f_leading_one.putdata([1.0] + [float("nan")] * 99)
    out_lead = scan_quality._image_to_grayscale_l(f_leading_one)
    lead_px = _pixels(out_lead)
    assert lead_px[0] == 255
    assert all(p == 0 for p in lead_px[1:])
    assert sum(lead_px) / len(lead_px) < 20.0

    # F tutto NaN -> nero sicuro (0)
    f_all_nan = Image.new("F", (4, 4))
    f_all_nan.putdata([float("nan")] * 16)
    assert scan_quality._image_to_grayscale_l(f_all_nan).getextrema() == (0, 0)

    # Modo I nel range 16-bit (scuro e chiaro)
    i_dark = Image.new("I", (10, 10), color=1024)
    assert scan_quality._image_to_grayscale_l(i_dark).getextrema()[1] < 20
    i_bright = Image.new("I", (10, 10), color=60000)
    assert scan_quality._image_to_grayscale_l(i_bright).getextrema()[0] > 220

    # Varianti 16-bit I;16L / I;16B / I;16N (scuro e chiaro)
    for mode in ("I;16L", "I;16B", "I;16N"):
        im16_dark = Image.new(mode, (10, 10), color=1024)
        lo16, hi16 = scan_quality._image_to_grayscale_l(im16_dark).getextrema()
        assert lo16 < 20 and hi16 < 20
        im16_bright = Image.new(mode, (10, 10), color=60000)
        lo_b, hi_b = scan_quality._image_to_grayscale_l(im16_bright).getextrema()
        assert lo_b > 220 and hi_b > 220
