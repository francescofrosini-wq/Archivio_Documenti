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


if __name__ == "__main__":
    unittest.main()
