"""
Archivio Documenti Pro v3.1.6 — test_api_regression.py
Test di regressione mirati:
1) Precedenza di `imponibile` su `totale_dichiarato` nel calcolo squadratura in PUT /api/documents/{id}.
2) Estrazione e riarchiviazione pagine PDF tramite POST /api/documents/{id}/extract-pdf-pages.
3) Coerenza del modulo applicativo `archivio_ddt_v3_services.py`.
"""

import io
import sqlite3
import sys
import tempfile
from pathlib import Path

from fastapi.testclient import TestClient
from pypdf import PdfWriter

PROJECT_DIR = Path(__file__).resolve().parent
if str(PROJECT_DIR) not in sys.path:
    sys.path.insert(0, str(PROJECT_DIR))

import archivio_ddt_v3_database as db
import archivio_ddt_v3_server as srv
import archivio_ddt_v3_services as svc


def _make_multipage_pdf_bytes(num_pages: int = 3) -> bytes:
    writer = PdfWriter()
    for _ in range(num_pages):
        writer.add_blank_page(width=595, height=842)
    buf = io.BytesIO()
    writer.write(buf)
    return buf.getvalue()


def _seed_test_document(db_path: Path, pdf_path: Path) -> int:
    conn = sqlite3.connect(str(db_path))
    try:
        cur = conn.execute(
            """
            INSERT INTO documenti (
                ddt_key, pdf_sha256, fornitore, destinatario_nome, destinatario_piva,
                tipo_documento, numero_ddt, data_ddt, anno, mese, pdf_path,
                totale_calcolato, totale_dichiarato, imponibile, iva_importo, totale_ivato,
                squadratura, stato, motivo_revisione, ddt_cieco, modello_ai
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                svc.compute_ddt_key("FORNITORE TEST SRL", "REG-001", "DDT"),
                "sha_test_001",
                "FORNITORE TEST SRL",
                "AZIENDA CLIENTE SRL",
                "01234567890",
                "DDT",
                "REG-001",
                "2026-12-23",
                2026,
                12,
                str(pdf_path),
                100.0,
                999.0,
                100.0,
                22.0,
                122.0,
                0.0,
                "OK",
                "",
                0,
                "TEST",
            ),
        )
        doc_id = int(cur.lastrowid)
        conn.execute(
            """
            INSERT INTO righe (
                documento_id, codice_articolo, descrizione, unita_misura,
                quantita, moltiplicatore, prezzo_unitario, sconti, prezzo_netto,
                importo_calcolato
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (doc_id, "ART-1", "Articolo test", "PZ", 10.0, 1.0, 10.0, "", 10.0, 100.0),
        )
        conn.commit()
        return doc_id
    finally:
        conn.close()


def test_put_prefers_imponibile_and_extract_pdf_pages() -> None:
    with tempfile.TemporaryDirectory(prefix="archivio_reg_") as tmp:
        tmp_root = Path(tmp)
        orig_db_path = db.DB_PATH
        orig_safe_root = db.SAFE_DATA_ROOT
        orig_data_dir = db.DATA_DIR
        orig_backup_dir = db.BACKUP_DIR
        orig_rules_backup_dir = db.RULES_BACKUP_DIR

        try:
            db.SAFE_DATA_ROOT = tmp_root
            db.DATA_DIR = tmp_root / "archivio_documenti"
            db.BACKUP_DIR = tmp_root / "backups"
            db.RULES_BACKUP_DIR = db.BACKUP_DIR / "rules"
            db.DB_PATH = tmp_root / "archivio_documenti.db"
            db.init_db()

            src_pdf = db.DATA_DIR / "plico_test.pdf"
            src_pdf.parent.mkdir(parents=True, exist_ok=True)
            src_pdf.write_bytes(_make_multipage_pdf_bytes(num_pages=3))
            doc_id = _seed_test_document(db.DB_PATH, src_pdf)

            with TestClient(srv.app) as client:
                resp_put = client.put(
                    f"/api/documents/{doc_id}",
                    json={"imponibile": 100.0, "totale_dichiarato": 999.0, "stato": "OK"},
                )
                assert resp_put.status_code == 200, resp_put.text
                updated = resp_put.json()["document"]
                assert updated["stato"] == "OK"
                assert float(updated["squadratura"]) == 0.0
                print("[PASS] Precedenza imponibile in PUT /api/documents/{id} verificata.")

                resp_ext = client.post(
                    f"/api/documents/{doc_id}/extract-pdf-pages",
                    json={"pages": [1, 3]},
                )
                assert resp_ext.status_code == 200, resp_ext.text
                ext_data = resp_ext.json()
                assert ext_data["pages"] == [1, 3]
                extracted_path = Path(ext_data["pdf_path"])
                assert extracted_path.exists()
                print(f"[PASS] Estrazione pagine PDF verificata -> {extracted_path.name}")
        finally:
            db.DB_PATH = orig_db_path
            db.SAFE_DATA_ROOT = orig_safe_root
            db.DATA_DIR = orig_data_dir
            db.BACKUP_DIR = orig_backup_dir
            db.RULES_BACKUP_DIR = orig_rules_backup_dir


if __name__ == "__main__":
    test_put_prefers_imponibile_and_extract_pdf_pages()