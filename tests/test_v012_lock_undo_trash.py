"""Test automatici V012-03: Lucchetto 🔒, Undo 3 livelli (snapshot + Cestino soft-delete) e inversione ◀/▶."""

import tempfile
import unittest
from pathlib import Path

from fastapi.testclient import TestClient

from backend.config import DataPaths, set_paths
from backend.domain.smart_merge import merge_orphan_into_document, save_extracted_document
from backend.server import app
from backend.storage import database as db


class TestV012LockUndoTrash(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.paths = set_paths(DataPaths.from_root(Path(self._tmp.name)))
        db.init_db()
        db.set_company_profile("MILLE ELETTRICA SRL", "01234567890", "MILLE ELETTRICA")
        self.client = TestClient(app, base_url="http://127.0.0.1:8765")

    def tearDown(self) -> None:
        set_paths(None)
        self._tmp.cleanup()

    def _create_doc(self, num: str, stato_tipo: str = "DDT", fornitore: str = "FORN SRL", note_rev: str = "") -> int:
        doc_id, _stato, _m = save_extracted_document(
            fornitore=fornitore,
            destinatario_nome="MILLE ELETTRICA SRL",
            destinatario_piva="01234567890",
            tipo_documento=stato_tipo,
            numero_ddt=num,
            data_ddt="2026-12-10",
            pdf_path="",
            pdf_sha256=f"sha-{num}",
            totale_dichiarato=10.0,
            imponibile=10.0,
            iva_importo=2.2,
            totale_ivato=12.2,
            data_scadenza=None,
            riferimenti_ddt=None,
            ddt_cieco=False,
            modello_ai="test",
            extracted_text="DOCUMENTO DI TRASPORTO DDT VETTORE",
            motivo_extra=note_rev,
            righe_in=[
                {
                    "codice_articolo": "ART1",
                    "codice_fornitore": "CF1",
                    "descrizione": "Cavo elettrico",
                    "unita_misura": "PZ",
                    "quantita": 1,
                    "moltiplicatore": 1,
                    "prezzo_unitario": 10.0,
                    "sconti": "0",
                    "importo_dichiarato": 10.0,
                }
            ],
        )
        return doc_id

    def test_neighbors_order_left_decrements_right_increments(self) -> None:
        id1 = self._create_doc("101")
        id2 = self._create_doc("102")
        id3 = self._create_doc("103")
        resp = self.client.get(f"/api/documents/{id2}/neighbors")
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertEqual(data["prev_id"], id1)
        self.assertEqual(data["next_id"], id3)

    def test_lock_requires_ack_on_warnings_and_blocks_mutations_and_merge(self) -> None:
        doc_warn = self._create_doc("201", note_rev="Nota residua da confermare")
        doc_other = self._create_doc("202")

        # Senza acknowledge_notes deve restituire 409
        r_fail = self.client.post(f"/api/documents/{doc_warn}/lock", json={"acknowledge_notes": False})
        self.assertEqual(r_fail.status_code, 409)

        # Con acknowledge_notes chiude e registra locked_at
        r_ok = self.client.post(f"/api/documents/{doc_warn}/lock", json={"acknowledge_notes": True})
        self.assertEqual(r_ok.status_code, 200)
        locked_doc = r_ok.json()["document"]
        self.assertTrue(locked_doc["is_locked"])
        self.assertTrue(bool(locked_doc["locked_at"]))

        # PUT e DELETE e restore-snapshot su documento bloccato devono restituire 423 Locked
        r_put = self.client.put(f"/api/documents/{doc_warn}", json={"fornitore": "MODIFICATO"})
        self.assertEqual(r_put.status_code, 423)
        r_del_locked = self.client.delete(f"/api/documents/{doc_warn}")
        self.assertEqual(r_del_locked.status_code, 423)
        db.create_document_snapshot(doc_warn, azione="TEST_SNAP")
        r_snap_locked = self.client.post(f"/api/documents/{doc_warn}/restore-snapshot", json={})
        self.assertEqual(r_snap_locked.status_code, 423)

        # Smart Merge manuale su documento bloccato deve sollevare ValueError
        with self.assertRaises(ValueError):
            merge_orphan_into_document(doc_other, doc_warn)

        # Sblocco riabilita modifica
        r_unlock = self.client.post(f"/api/documents/{doc_warn}/unlock")
        self.assertEqual(r_unlock.status_code, 200)
        self.assertFalse(r_unlock.json()["document"]["is_locked"])

        r_put_ok = self.client.put(f"/api/documents/{doc_warn}", json={"fornitore": "MODIFICATO", "pagato_al_ritiro": True})
        self.assertEqual(r_put_ok.status_code, 200)
        self.assertEqual(r_put_ok.json()["document"]["fornitore"], "MODIFICATO")
        self.assertEqual(int(r_put_ok.json()["document"]["pagato_al_ritiro"]), 1)

    def test_undo_snapshots_restore_and_keep_max_10(self) -> None:
        doc_id = self._create_doc("301", fornitore="FORN ORIGINALE")
        for i in range(1, 13):
            r = self.client.put(f"/api/documents/{doc_id}", json={"fornitore": f"FORN V{i}"})
            self.assertEqual(r.status_code, 200)

        snaps_res = self.client.get(f"/api/documents/{doc_id}/snapshots")
        self.assertEqual(snaps_res.status_code, 200)
        snaps = snaps_res.json()["snapshots"]
        self.assertLessEqual(len(snaps), 10)
        self.assertGreaterEqual(len(snaps), 1)

        # Ripristina lo snapshot più recente (stato prima dell'ultimo PUT V12 -> V11)
        r_restore = self.client.post(f"/api/documents/{doc_id}/restore-snapshot", json={})
        self.assertEqual(r_restore.status_code, 200)
        self.assertEqual(r_restore.json()["document"]["fornitore"], "FORN V11")

    def test_trash_soft_delete_restore_and_empty(self) -> None:
        doc_id = self._create_doc("401")
        r_del = self.client.delete(f"/api/documents/{doc_id}")
        self.assertEqual(r_del.status_code, 200)
        self.assertTrue(r_del.json()["trashed"])

        # Non più nell'elenco attivo né rilevato come duplicato SHA-256 attivo
        active_ids = [d["id"] for d in self.client.get("/api/documents").json()["documents"]]
        self.assertNotIn(doc_id, active_ids)
        self.assertIsNone(db.find_document_by_sha256("sha-401"))

        # Presente nel Cestino
        trash_ids = [d["id"] for d in self.client.get("/api/trash").json()["documents"]]
        self.assertIn(doc_id, trash_ids)

        # Ripristino 1-clic
        r_res = self.client.post(f"/api/trash/{doc_id}/restore")
        self.assertEqual(r_res.status_code, 200)
        active_ids_after = [d["id"] for d in self.client.get("/api/documents").json()["documents"]]
        self.assertIn(doc_id, active_ids_after)

        # Soft-delete di nuovo e svuotamento definitivo
        self.client.delete(f"/api/documents/{doc_id}")
        r_empty = self.client.delete("/api/trash")
        self.assertEqual(r_empty.status_code, 200)
        self.assertEqual(r_empty.json()["removed_count"], 1)
        self.assertEqual(self.client.get("/api/trash").json()["documents"], [])


if __name__ == "__main__":
    unittest.main()
