"""Test locali zero-API per posticipo/ripresa job in coda e activity su /api/queue (MIG-14 / MIG-23)."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from fastapi import HTTPException

from backend.api import upload_routes
from backend.api.security import set_activity
from backend.config import DataPaths, get_paths, set_paths
from backend.pipeline.job_queue import (
    JOB_STATUS_DEFERRED,
    JOB_STATUS_FILTERED,
    JOB_STATUS_PENDING,
    claim_next_pending_job,
    defer_job_in_queue,
    discard_job_from_queue,
    get_queue_counts,
    resume_deferred_job,
)
from backend.storage.database import get_conn, init_db


class TestJobQueueDefer(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self._prev_paths = get_paths()
        set_paths(DataPaths.from_root(Path(self._tmp.name)))
        init_db()
        set_activity(False, "PRONTO", "Reset test", 0)

    def tearDown(self) -> None:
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
                (batch_id, filename, str(p), f"sha_defer_{order}", order, JOB_STATUS_PENDING),
            )
            return int(cur.lastrowid)

    def test_defer_resume_and_claim_skips_deferred(self) -> None:
        bid = "PL-DEFER-1"
        j1 = self._insert_dummy_job(bid, "a.pdf", 1)
        j2 = self._insert_dummy_job(bid, "b.pdf", 2)

        deferred = defer_job_in_queue(j1)
        self.assertIsNotNone(deferred)
        self.assertEqual(deferred["status"], JOB_STATUS_DEFERRED)

        counts = get_queue_counts(batch_id=bid)
        self.assertEqual(counts["in_coda"], 1)
        self.assertEqual(counts["posticipati"], 1)

        claimed = claim_next_pending_job(batch_id=bid)
        self.assertIsNotNone(claimed)
        self.assertEqual(int(claimed["id"]), j2)
        self.assertIsNone(claim_next_pending_job(batch_id=bid))

        resumed = resume_deferred_job(j1)
        self.assertIsNotNone(resumed)
        self.assertEqual(resumed["status"], JOB_STATUS_PENDING)

        claimed_after = claim_next_pending_job(batch_id=bid)
        self.assertIsNotNone(claimed_after)
        self.assertEqual(int(claimed_after["id"]), j1)

    def test_discard_allowed_from_deferred_state(self) -> None:
        bid = "PL-DEFER-2"
        j1 = self._insert_dummy_job(bid, "c.pdf", 1)
        self.assertIsNotNone(defer_job_in_queue(j1))
        self.assertTrue(discard_job_from_queue(j1))

        with get_conn() as conn:
            row = conn.execute("SELECT status FROM job_queue WHERE id = ?", (j1,)).fetchone()
        self.assertEqual(row["status"], JOB_STATUS_FILTERED)

    def test_api_defer_resume_and_activity_snapshot(self) -> None:
        bid = "PL-DEFER-API"
        j1 = self._insert_dummy_job(bid, "d.pdf", 1)

        resp_defer = upload_routes.api_job_defer(j1)
        self.assertTrue(resp_defer["ok"])
        self.assertEqual(resp_defer["job_id"], j1)

        with self.assertRaises(HTTPException) as ctx_404_defer:
            upload_routes.api_job_defer(j1)
        self.assertEqual(ctx_404_defer.exception.status_code, 404)

        set_activity(False, "COMPLETATO", "Coda completata: 2 file elaborati, 0 errori.", 100)
        q_status = upload_routes.api_queue_status(batch_id=bid, status=None, limit=10)
        self.assertEqual(q_status["counts"]["posticipati"], 1)
        self.assertEqual(q_status["activity"]["phase"], "COMPLETATO")
        self.assertIn("2 file elaborati", q_status["activity"]["message"])

        resp_resume = upload_routes.api_job_resume(j1)
        self.assertTrue(resp_resume["ok"])
        self.assertEqual(resp_resume["job_id"], j1)

        with self.assertRaises(HTTPException) as ctx_404_resume:
            upload_routes.api_job_resume(j1)
        self.assertEqual(ctx_404_resume.exception.status_code, 404)
