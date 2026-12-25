"""Migrazione 002: tabella persistente coda lavori (scrematura locale, ordine cronologico e invio AI)."""

import sqlite3


def upgrade(conn: sqlite3.Connection) -> None:
    """Crea la tabella job_queue per tracciare i lotti in lavorazione in modo persistente."""
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS job_queue (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            batch_id TEXT NOT NULL,
            filename TEXT NOT NULL,
            stored_path TEXT DEFAULT '',
            file_sha256 TEXT DEFAULT '',
            source_type TEXT DEFAULT 'PDF',
            source_channel TEXT DEFAULT 'UPLOAD',
            doc_date_local TEXT DEFAULT '',
            priority_order INTEGER DEFAULT 0,
            status TEXT NOT NULL DEFAULT 'IN_CODA',
            is_scanned INTEGER DEFAULT 0,
            needs_ai INTEGER DEFAULT 1,
            local_reason TEXT DEFAULT '',
            result_doc_ids TEXT DEFAULT '[]',
            error_message TEXT DEFAULT '',
            attempts INTEGER DEFAULT 0,
            created_at TEXT DEFAULT (datetime('now', 'localtime')),
            updated_at TEXT DEFAULT (datetime('now', 'localtime'))
        )
        """
    )
    conn.execute("CREATE INDEX IF NOT EXISTS idx_job_queue_batch ON job_queue(batch_id)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_job_queue_status ON job_queue(status, priority_order, id)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_job_queue_sha256 ON job_queue(file_sha256)")
