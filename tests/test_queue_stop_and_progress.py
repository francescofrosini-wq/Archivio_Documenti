"""Test locali zero-API per stop morbido coda AI e campi reali di avanzamento (MIG-14)."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from backend.api import upload_routes
from backend.api.security import get_activity, set_activity
from backend.config import DataPaths, get_paths, set_paths
from backend.pipeline.job_queue import (
    JOB_STATUS_PENDING,
    get_queue_counts,
    list_jobs,
)
from backend.storage.database import get_conn, init_db


class TestQueueStopAndProgress(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self._prev_paths = get_paths()
        set_paths(DataPaths.from_root(Path(self._tmp.name)))
        init_db()
        upload_routes.clear_queue_stop()
        set_activity(False, "PRONTO", "Reset test", 0)

    def tearDown(self) -> None:
        upload_routes.clear_queue_stop()
        set_activity(False, "PRONTO", "Reset test", 0)
        set_paths(self._prev_paths)
        self._tmp.cleanup()

    def _insert_dummy_job(self, batch_id: str, filename: str, order: int) -> int:
        p = Path(self._tmp.name) / filename
        p.write_bytes(b"%PDF-1.4 dummy")
        with get_conn() as conn:
            cur = conn.execute(
                """
                INSERT INTO job_queue (
                    batch_id, filename, stored_path, file_sha256, source_type,
                    source_channel, doc_date_local, priority_order, status, is_scanned, needs_ai
                ) VALUES (?, ?, ?, ?, 'PDF', 'UPLOAD', '2026-12-01', ?, ?, 0, 1)
                """,
                (batch_id, filename, str(p), f"sha_{order}", order, JOB_STATUS_PENDING),
            )
            return int(cur.lastrowid)

    def test_activity_tracks_and_resets_job_progress_fields(self) -> None:
        set_activity(
            True,
            "LETTURA 2/5",
            "Lettura documento 2 di 5",
            35,
            job_progress=50,
            job_started_at=1234.5,
            job_label="File 2/5 · blocco 2/4",
        )
        act = get_activity()
        self.assertTrue(act["active"])
        self.assertEqual(act["progress"], 35)
        self.assertEqual(act["job_progress"], 50)
        self.assertAlmostEqual(act["job_started_at"], 1234.5)
        self.assertEqual(act["job_label"], "File 2/5 · blocco 2/4")

        # Chiamata retrocompatibile senza keyword lascia intatti/coerenti i campi e resetta quando active=False
        set_activity(False, "PRONTO", "Fine", 0)
        act_off = get_activity()
        self.assertFalse(act_off["active"])
        self.assertEqual(act_off["job_progress"], 0)
        self.assertEqual(act_off["job_started_at"], 0.0)
        self.assertEqual(act_off["job_label"], "")

    def test_cooperative_stop_keeps_remaining_jobs_pending(self) -> None:
        bid = "PL-TEST-STOP"
        self._insert_dummy_job(bid, "doc1.pdf", 1)
        self._insert_dummy_job(bid, "doc2.pdf", 2)
        self._insert_dummy_job(bid, "doc3.pdf", 3)

        seen: list[str] = []

        def fake_process(job: dict, **_kwargs: object) -> list[int]:
            seen.append(str(job["filename"]))
            if len(seen) == 1:
                upload_routes.request_queue_stop()
            return [101]

        with patch.object(upload_routes, "_process_single_job", side_effect=fake_process):
            res = upload_routes.process_pending_queue_sync(batch_id=bid)

        self.assertTrue(res["stopped"])
        self.assertEqual(res["processed"], 1)
        self.assertEqual(res["failed"], 0)
        self.assertEqual(seen, ["doc1.pdf"])

        counts = get_queue_counts(batch_id=bid)
        self.assertEqual(counts["completati"], 1)
        self.assertEqual(counts["in_coda"], 2)

        act = get_activity()
        self.assertFalse(act["active"])
        self.assertEqual(act["phase"], "FERMATA")

    def test_api_queue_stop_sets_flag_and_status_reports_it(self) -> None:
        resp_before = upload_routes.api_queue_status(batch_id=None, status=None, limit=10)
        self.assertFalse(resp_before["stop_requested"])

        stop_resp = upload_routes.api_queue_stop()
        self.assertTrue(stop_resp["ok"])
        self.assertTrue(stop_resp["stop_requested"])

        resp_after = upload_routes.api_queue_status(batch_id=None, status=None, limit=10)
        self.assertTrue(resp_after["stop_requested"])

        # Il clear ripristina lo stato pulito per il prossimo worker
        upload_routes.clear_queue_stop()
        resp_cleared = upload_routes.api_queue_status(batch_id=None, status=None, limit=10)
        self.assertFalse(resp_cleared["stop_requested"])
        self.assertEqual(list_jobs(limit=10), [])

    def test_blocco2_concurrent_stop_http_and_batch_scoping(self) -> None:
        import threading

        from fastapi.testclient import TestClient

        from backend.api.security import LOCAL_SESSION_TOKEN
        from backend.server import app

        client = TestClient(app, base_url="http://127.0.0.1:8765")
        headers = {"X-Local-Token": LOCAL_SESSION_TOKEN, "Origin": "http://127.0.0.1:8765"}

        # HTTP /api/queue/stop: auth + stop_requested
        self.assertEqual(client.post("/api/queue/stop", headers={"Origin": "http://127.0.0.1:8765"}).status_code, 401)
        r_stop = client.post("/api/queue/stop", headers=headers)
        self.assertEqual(r_stop.status_code, 200)
        self.assertTrue(r_stop.json()["stop_requested"])
        upload_routes.clear_queue_stop()

        # B-M3: upload singolo / sync_mode occupato -> 409 se il worker è già attivo
        self.assertTrue(upload_routes._claim_sync_worker())
        try:
            self.assertFalse(upload_routes._claim_sync_worker())
        finally:
            upload_routes._release_sync_worker()

        # B-M15 + stop da thread concorrente: conteggi isolati per batch_id
        self._insert_dummy_job("BATCH-A", "a1.pdf", 1)
        self._insert_dummy_job("BATCH-A", "a2.pdf", 2)
        self._insert_dummy_job("BATCH-OTHER", "b1.pdf", 1)

        started = threading.Event()
        release = threading.Event()
        seen_batch: list[str] = []

        def slow_process(job: dict, **kwargs: object) -> list[int]:
            seen_batch.append(str(job["filename"]))
            started.set()
            release.wait(timeout=2.0)
            return [int(job["id"])]

        with patch.object(upload_routes, "_process_single_job", side_effect=slow_process):
            holder: dict[str, object] = {}

            def run_worker() -> None:
                holder["res"] = upload_routes.process_pending_queue_sync(batch_id="BATCH-A")

            t = threading.Thread(target=run_worker)
            t.start()
            self.assertTrue(started.wait(timeout=2.0))
            client.post("/api/queue/stop", headers=headers)
            release.set()
            t.join(timeout=3.0)

        res = holder["res"]
        self.assertTrue(res["stopped"])
        self.assertEqual(res["processed"], 1)
        self.assertEqual(seen_batch, ["a1.pdf"])
        self.assertEqual(get_queue_counts(batch_id="BATCH-A")["in_coda"], 1)
        self.assertEqual(get_queue_counts(batch_id="BATCH-OTHER")["in_coda"], 1)
        self.assertIn("1 rimasti in attesa", get_activity()["message"])

    def test_nb1_release_sync_worker_reruns_pending_jobs(self) -> None:
        import sqlite3

        # Nessun job in_coda -> NON rilancia
        self.assertTrue(upload_routes._claim_sync_worker())
        self.assertFalse(upload_routes.start_queue_worker_if_needed())
        with patch.object(upload_routes, "start_queue_worker_if_needed", return_value=True) as m_empty:
            upload_routes._release_sync_worker()
        self.assertEqual(m_empty.call_count, 0)

        # Con job in_coda -> rilancia inoltrando opzioni custom e _preserve_stop=True
        self._insert_dummy_job("BATCH-RERUN", "r1.pdf", 1)
        self.assertTrue(upload_routes._claim_sync_worker())
        self.assertFalse(upload_routes.start_queue_worker_if_needed(force_pro=True, split_scanned=False))
        with patch.object(upload_routes, "start_queue_worker_if_needed", return_value=True) as m_start:
            upload_routes._release_sync_worker()
        self.assertEqual(m_start.call_count, 1)
        self.assertEqual(
            m_start.call_args.kwargs,
            {
                "force_pro": True,
                "split_scanned": False,
                "intake_mode": "AUTO",
                "discard_blank": True,
                "_preserve_stop": True,
            },
        )

        # Se la coda viene fermata prima del rilascio -> azzera _WORKER_RERUN_REQUESTED e NON rilancia
        self.assertTrue(upload_routes._claim_sync_worker())
        self.assertFalse(upload_routes.start_queue_worker_if_needed())
        upload_routes.request_queue_stop()
        self.assertFalse(upload_routes._WORKER_RERUN_REQUESTED)
        with patch.object(upload_routes, "start_queue_worker_if_needed", return_value=True) as m_stop:
            upload_routes._release_sync_worker()
        self.assertEqual(m_stop.call_count, 0)

        # _preserve_stop=True NON cancella uno stop concorrente arrivato tra controllo e riavvio
        upload_routes.request_queue_stop()
        self.assertFalse(upload_routes.start_queue_worker_if_needed(_preserve_stop=True))
        self.assertTrue(upload_routes.is_queue_stop_requested())
        self.assertFalse(upload_routes._WORKER_RUNNING)

        # Errore DB in get_queue_counts dentro finally NON deve far esplodere _release_sync_worker
        self.assertTrue(upload_routes._claim_sync_worker())
        self.assertFalse(upload_routes.start_queue_worker_if_needed())
        with patch.object(upload_routes, "get_queue_counts", side_effect=sqlite3.OperationalError("locked")):
            upload_routes._release_sync_worker()
        self.assertFalse(upload_routes._WORKER_RUNNING)


if __name__ == "__main__":
    unittest.main()
