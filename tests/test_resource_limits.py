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
