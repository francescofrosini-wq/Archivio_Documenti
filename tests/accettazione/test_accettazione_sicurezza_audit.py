"""Test di accettazione del revisore esterno — Audit Sicurezza e Conformità (punti 1–5, 7 e 11).

Autore: RUOLO REVISORE (chat separata, Gemini Helium XHigh), 2027-01-01.
Riferimento: docs/revisioni/ricevuta_audit_sicurezza_conformita_2027-01-01.md
Regola: chi sviluppa implementa finché questi test sono verdi SENZA modificarli; se ritiene un test
errato si ferma e chiede all'utente.

Nota sul punto 6 (X-Local-Token su chiamate locali non-browser): la politica va decisa/documentata
dall'utente senza rompere la suite TestClient esistente, quindi è verificata nella ricevuta e non
forzata come errore rosso qui.
"""

from __future__ import annotations

import ast
import io
import re
import subprocess
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from pypdf import PdfWriter

from backend.api import sync_routes
from backend.api.security import LOCAL_SESSION_TOKEN
from backend.config import DataPaths, get_paths, set_paths
from backend.ingestion.fatturapa_parser import FatturaPAError, parse_fatturapa_bytes
from backend.ingestion.fatturapa_preview import render_fatturapa_preview_html
from backend.server import app
from backend.storage import database as db
from backend.storage.file_archive import archive_document_file
from backend.storage.secrets_dpapi import unprotect_secret

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
PARSER_PY = PROJECT_ROOT / "backend" / "ingestion" / "fatturapa_parser.py"
PREVIEW_PY = PROJECT_ROOT / "backend" / "ingestion" / "fatturapa_preview.py"
REQ_TXT = PROJECT_ROOT / "requirements.txt"
SETUP_VENV_BAT = PROJECT_ROOT / "installer" / "setup_venv.bat"
BUILD_INSTALLER_PS1 = PROJECT_ROOT / "installer" / "build_installer.ps1"

_MINIMAL_FATTURAPA_XML = b"""<?xml version="1.0" encoding="UTF-8"?>
<p:FatturaElettronica versione="FPR12" xmlns:p="http://ivaservizi.agenziaentrate.gov.it/docs/xsd/fatture/v1.2">
  <FatturaElettronicaHeader>
    <CedentePrestatore>
      <DatiAnagrafici>
        <IdFiscaleIVA><IdPaese>IT</IdPaese><IdCodice>01112223334</IdCodice></IdFiscaleIVA>
        <Anagrafica><Denominazione>Fornitore Test SRL</Denominazione></Anagrafica>
      </DatiAnagrafici>
    </CedentePrestatore>
    <CessionarioCommittente>
      <DatiAnagrafici>
        <IdFiscaleIVA><IdPaese>IT</IdPaese><IdCodice>09998887776</IdCodice></IdFiscaleIVA>
        <Anagrafica><Denominazione>Cliente Test SRL</Denominazione></Anagrafica>
      </DatiAnagrafici>
    </CessionarioCommittente>
  </FatturaElettronicaHeader>
  <FatturaElettronicaBody>
    <DatiGenerali>
      <DatiGeneraliDocumento>
        <TipoDocumento>TD01</TipoDocumento>
        <Divisa>EUR</Divisa>
        <Data>2026-12-01</Data>
        <Numero>42</Numero>
        <ImportoTotaleDocumento>122.00</ImportoTotaleDocumento>
      </DatiGeneraliDocumento>
    </DatiGenerali>
    <DatiBeniServizi>
      <DettaglioLinee>
        <NumeroLinea>1</NumeroLinea>
        <Descrizione>Materiale elettrico</Descrizione>
        <Quantita>1.00</Quantita>
        <PrezzoUnitario>100.00</PrezzoUnitario>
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
</p:FatturaElettronica>"""


def _der_len(n: int) -> bytes:
    if n < 0x80:
        return bytes([n])
    raw = n.to_bytes((n.bit_length() + 7) // 8, "big")
    return bytes([0x80 | len(raw)]) + raw


def _der_tlv(tag: int, value: bytes) -> bytes:
    return bytes([tag]) + _der_len(len(value)) + value


def _wrap_unsigned_fake_p7m(xml_payload: bytes) -> bytes:
    """Costruisce un involucro DER PKCS#7 SignedData sintetico SENZA firma reale."""
    oid_signed_data = _der_tlv(0x06, bytes.fromhex("2a864886f70d010702"))
    oid_data = _der_tlv(0x06, bytes.fromhex("2a864886f70d010701"))
    version = _der_tlv(0x02, b"\x01")
    digest_algs = _der_tlv(0x31, b"")
    encap = _der_tlv(0x30, oid_data + _der_tlv(0xA0, _der_tlv(0x04, xml_payload)))
    signed_data = _der_tlv(0x30, version + digest_algs + encap)
    return _der_tlv(0x30, oid_signed_data + _der_tlv(0xA0, signed_data))


def _make_blank_pdf_bytes() -> bytes:
    w = PdfWriter()
    w.add_blank_page(width=595, height=842)
    buf = io.BytesIO()
    w.write(buf)
    return buf.getvalue()


def _parse_csp(header_val: str) -> dict[str, list[str]]:
    directives: dict[str, list[str]] = {}
    for part in header_val.split(";"):
        tokens = part.strip().split()
        if tokens:
            directives[tokens[0].lower()] = [t.lower() for t in tokens[1:]]
    return directives


@pytest.fixture()
def isolated_client(tmp_path: Path):
    orig = get_paths()
    data_dir = tmp_path / "data"
    set_paths(DataPaths.from_root(data_dir))
    db.init_db()
    client = TestClient(app, base_url="http://127.0.0.1:8765")
    try:
        yield client, tmp_path
    finally:
        set_paths(orig)


def test_punto1_p7m_preview_non_dichiara_firma_verificata() -> None:
    """Una busta .p7m senza verifica crittografica non deve mai mostrare 'verificata'."""
    fake_p7m = _wrap_unsigned_fake_p7m(_MINIMAL_FATTURAPA_XML)
    html_out = render_fatturapa_preview_html(fake_p7m, filename="falsa.xml.p7m")
    low = html_out.lower()
    assert "verificata strutturalmente" not in low
    assert "non verificata" in low or "non è verificata" in low


def test_punto2_shell_principale_ha_header_sicurezza_http(isolated_client) -> None:
    """La shell web principale deve inviare CSP rigorosa (script), nosniff, DENY e no-referrer."""
    client, _tmp = isolated_client
    for route in ("/", "/documenti"):
        resp = client.get(route)
        assert resp.status_code == 200
        assert resp.headers.get("x-content-type-options", "").lower() == "nosniff"
        assert resp.headers.get("referrer-policy", "").lower() == "no-referrer"
        assert resp.headers.get("x-frame-options", "").upper() == "DENY"
        csp_raw = resp.headers.get("content-security-policy", "")
        assert csp_raw, f"Content-Security-Policy mancante su {route}"
        csp = _parse_csp(csp_raw)
        assert csp.get("default-src") == ["'self'"]
        assert "'self'" in csp.get("script-src", [])
        assert "'unsafe-inline'" not in csp.get("script-src", [])
        assert "'unsafe-eval'" not in csp.get("script-src", [])
        assert "*" not in csp.get("script-src", [])
        assert csp.get("object-src") == ["'none'"]
        assert csp.get("base-uri") == ["'self'"]
        assert csp.get("frame-ancestors") == ["'none'"]


def test_punto11_endpoint_pdf_invia_nosniff_e_resta_incorporabile(isolated_client) -> None:
    """/api/documents/{id}/pdf deve avere nosniff ma non bloccare l'iframe locale della scheda."""
    client, tmp_path = isolated_client
    raw_pdf = tmp_path / "sample.pdf"
    raw_pdf.write_bytes(_make_blank_pdf_bytes())
    archived = archive_document_file(raw_pdf, "Test Forn", "1", 2026, 12, "DDT")
    with db.get_conn() as conn:
        cur = conn.execute(
            """
            INSERT INTO documenti (
                ddt_key, pdf_sha256, pdf_path, fornitore, tipo_documento,
                numero_ddt, data_ddt, anno, mese, stato
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                "TEST-PDF-NOSNIFF-1",
                "a" * 64,
                str(archived),
                "Test Forn",
                "DDT",
                "1",
                "2026-12-01",
                2026,
                12,
                "OK",
            ),
        )
        doc_id = int(cur.lastrowid)
    resp = client.get(f"/api/documents/{doc_id}/pdf")
    assert resp.status_code == 200
    assert resp.headers.get("x-content-type-options", "").lower() == "nosniff"
    assert resp.headers.get("x-frame-options", "").upper() != "DENY"


@pytest.mark.parametrize("lock_name", ["SYNC_OP_LOCK", "_UNLOCK_LOCK"])
def test_punto3_cambio_cartella_sync_bloccato_durante_operazioni(isolated_client, lock_name: str) -> None:
    """POST /api/sync-enc/folder deve rispondere 409 e non modificare la cartella mentre un lock Sync è attivo."""
    client, tmp_path = isolated_client
    old_folder = str((tmp_path / "sync_vecchia").resolve())
    new_folder = str((tmp_path / "sync_nuova").resolve())
    db.set_setting("sync_enc_folder", old_folder)
    lock_obj = getattr(sync_routes, lock_name)
    assert lock_obj.acquire(blocking=False)
    try:
        resp = client.post(
            "/api/sync-enc/folder",
            json={"sync_enc_folder": new_folder},
            headers={"Origin": "http://127.0.0.1:8765", "X-Local-Token": LOCAL_SESSION_TOKEN},
        )
    finally:
        lock_obj.release()
    assert resp.status_code == 409, f"{lock_name}: atteso 409, ottenuto {resp.status_code} ({resp.text})"
    assert db.get_setting("sync_enc_folder") == old_folder


def test_punto4_fatturapa_usa_defusedxml_ed_esplicita_dipendenza() -> None:
    """fatturapa_parser.py e fatturapa_preview.py devono usare defusedxml, esplicitato in requirements.txt."""
    for py_path in (PARSER_PY, PREVIEW_PY):
        tree = ast.parse(py_path.read_text(encoding="utf-8"), filename=str(py_path))
        imports: list[str] = []
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                imports.extend(alias.name for alias in node.names)
            elif isinstance(node, ast.ImportFrom) and node.module:
                imports.append(node.module)
        assert not any(m.startswith("xml.etree") for m in imports), f"{py_path.name} importa ancora xml.etree"
        assert any(m.startswith("defusedxml") for m in imports), f"{py_path.name} deve importare defusedxml"

    req_lines = [
        ln.strip().lower()
        for ln in REQ_TXT.read_text(encoding="utf-8").splitlines()
        if ln.strip() and not ln.strip().startswith("#")
    ]
    assert any(re.match(r"^defusedxml\b", ln) for ln in req_lines), "defusedxml mancante in requirements.txt"

    xxe_utf8 = (
        b'<?xml version="1.0" encoding="UTF-8"?>'
        b'<!DOCTYPE foo [<!ENTITY xxe SYSTEM "file:///etc/passwd">]>'
        b"<FatturaElettronica>&xxe;</FatturaElettronica>"
    )
    with pytest.raises(FatturaPAError):
        parse_fatturapa_bytes(xxe_utf8, "xxe.xml")

    xxe_utf16 = (
        '<?xml version="1.0" encoding="UTF-16"?>'
        '<!DOCTYPE foo [<!ENTITY xxe "boom">]>'
        "<FatturaElettronica>&xxe;</FatturaElettronica>"
    ).encode("utf-16")
    with pytest.raises(FatturaPAError):
        parse_fatturapa_bytes(xxe_utf16, "xxe16.xml")


def test_punto5_unprotect_secret_fail_closed() -> None:
    """unprotect_secret non deve mai restituire in chiaro un valore privo di prefisso protetto valido."""
    assert unprotect_secret("") == ""
    assert unprotect_secret("segreto_in_chiaro_senza_prefisso") == ""
    assert unprotect_secret("sconosciuto:abc123") == ""
    assert unprotect_secret("dpapi:!!!non-base64!!!") == ""


def test_punto7_installer_usa_lockfile_con_require_hashes() -> None:
    """setup_venv.bat deve installare da requirements.lock.txt --require-hashes, copiato da build_installer.ps1."""
    bat_text = SETUP_VENV_BAT.read_text(encoding="utf-8", errors="replace")
    assert "requirements.lock.txt" in bat_text
    assert "--require-hashes" in bat_text
    assert not re.search(r"pip\s+install\s+-r\s+[^\r\n]*requirements\.txt\b", bat_text, re.IGNORECASE)

    ps1_text = BUILD_INSTALLER_PS1.read_text(encoding="utf-8", errors="replace")
    assert "requirements.lock.txt" in ps1_text


def test_punto3b_cambio_cartella_non_va_in_deadlock_con_vault_e_segreto(tmp_path: Path) -> None:
    """POST /api/sync-enc/folder non deve bloccarsi (deadlock su _UNLOCK_LOCK) se la nuova cartella ha già un vault."""
    script = (
        "import sys; from pathlib import Path; "
        "from backend.config import DataPaths, set_paths; "
        "from backend.storage import database as db; "
        "from backend.storage.secrets_dpapi import set_sync_vault_secret; "
        "from backend.storage.sync.crypto import create_vault; "
        "from backend.storage.sync.transport import FolderTransport; "
        "from backend.api.sync_routes import api_sync_enc_set_folder; "
        "from backend.api.sync_schemas import EncFolderPayload; "
        "root = Path(sys.argv[1]); "
        "set_paths(DataPaths.from_root(root / 'data')); db.init_db(); "
        "vf = root / 'vault'; "
        "vault, _vk, rk = create_vault(app_id='archivio_documenti_pro', env='PROD', kdf_mode='RECOVERY_KEY_256'); "
        "FolderTransport(vf).write_vault(vault); set_sync_vault_secret(rk); "
        "res = api_sync_enc_set_folder(EncFolderPayload(sync_enc_folder=str(vf))); "
        "assert isinstance(res, dict) and res.get('ok') is True, res; "
        "assert res['status'].get('unlocked') is True, res"
    )
    try:
        proc = subprocess.run(
            [sys.executable, "-c", script, str(tmp_path)],
            capture_output=True,
            text=True,
            timeout=5,
            cwd=str(PROJECT_ROOT),
        )
    except subprocess.TimeoutExpired as exc:
        pytest.fail(f"Deadlock rilevato in POST /api/sync-enc/folder (timeout 5s superato): {exc}")
    assert proc.returncode == 0, proc.stdout + proc.stderr
