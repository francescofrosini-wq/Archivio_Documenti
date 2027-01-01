"""Test automatici MIG-26: snapshot immutabile ORIGINALE_XML e confronto banner giallo."""

from pathlib import Path

from fastapi.testclient import TestClient

from backend.config import DataPaths, set_paths
from backend.server import app
from backend.storage import database as db


def test_original_xml_snapshot_survives_rotation_and_tracks_changes(tmp_path: Path):
    set_paths(DataPaths.from_root(tmp_path / "data"))
    try:
        db.init_db()
        client = TestClient(app, base_url="http://127.0.0.1:8765")
        with db.get_conn() as conn:
            cur = conn.execute(
                "INSERT INTO documenti "
                "(fornitore, tipo_documento, numero_ddt, data_ddt, ddt_key, pdf_path, pdf_sha256, "
                "imponibile, totale_dichiarato, totale_calcolato, stato, modello_ai, deleted_at) "
                "VALUES ('Fornitore XML', 'FATTURA', 'FT-1', '2026-12-01', 'FT-1', '', ?, 100.0, 100.0, 100.0, 'OK', 'FATTURAPA_LOCAL', '')",
                ("a" * 64,),
            )
            doc_id = int(cur.lastrowid)

        # Crea snapshot immutabile ORIGINALE_XML (una seconda chiamata non deve duplicarlo)
        orig_id = db.create_document_snapshot(doc_id, azione="ORIGINALE_XML")
        orig_id_2 = db.create_document_snapshot(doc_id, azione="ORIGINALE_XML")
        assert orig_id is not None
        assert orig_id == orig_id_2

        # All'inizio nessuna divergenza rispetto a ORIGINALE_XML
        d0 = client.get(f"/api/documents/{doc_id}").json()["document"]
        assert d0["has_original_xml_snapshot"] is True
        assert d0["original_xml_snapshot_id"] == orig_id
        assert d0["xml_modified_from_original"] is False

        # Simula 15 salvataggi normali: la rotazione keep=10 NON deve mai eliminare ORIGINALE_XML
        for i in range(15):
            db.create_document_snapshot(doc_id, azione="SALVA", keep=10)
            with db.get_conn() as conn:
                conn.execute("UPDATE documenti SET nota_a_mano = ? WHERE id = ?", (f"nota {i}", doc_id))

        snaps = client.get(f"/api/documents/{doc_id}/snapshots").json()["snapshots"]
        orig_snaps = [s for s in snaps if s["azione"] == "ORIGINALE_XML"]
        salva_snaps = [s for s in snaps if s["azione"] == "SALVA"]
        assert len(orig_snaps) == 1
        assert orig_snaps[0]["id"] == orig_id
        assert len(salva_snaps) == 10

        # Ora la scheda diverge -> banner ON
        d1 = client.get(f"/api/documents/{doc_id}").json()["document"]
        assert d1["xml_modified_from_original"] is True

        # Riportando il campo identico all'originale -> banner OFF automaticamente
        with db.get_conn() as conn:
            conn.execute("UPDATE documenti SET nota_a_mano = '' WHERE id = ?", (doc_id,))
        d2 = client.get(f"/api/documents/{doc_id}").json()["document"]
        assert d2["xml_modified_from_original"] is False

        # Modifica e ripristino via API snapshot ORIGINALE_XML -> torna identico (banner OFF)
        with db.get_conn() as conn:
            conn.execute("UPDATE documenti SET fornitore = 'CAMBIATO' WHERE id = ?", (doc_id,))
        assert client.get(f"/api/documents/{doc_id}").json()["document"]["xml_modified_from_original"] is True
        r_rest = client.post(f"/api/documents/{doc_id}/restore-snapshot", json={"snapshot_id": orig_id})
        assert r_rest.status_code == 200
        assert r_rest.json()["document"]["fornitore"] == "Fornitore XML"
        assert r_rest.json()["document"]["xml_modified_from_original"] is False
    finally:
        set_paths(None)
