"""Migrazione 004 (MIG-09): rimuove vecchia FK obsoleta di regole_versioni verso regole_classificazione."""

import sqlite3


def _has_obsolete_fk(conn: sqlite3.Connection) -> bool:
    """Restituisce True se regole_versioni ha una foreign key verso una tabella obsoleta."""
    fk_rows = conn.execute("PRAGMA foreign_key_list('regole_versioni')").fetchall()
    for row in fk_rows:
        target_table = str(row[2] or "").strip().lower()
        if target_table and target_table != "regole":
            return True
    return False


def upgrade(conn: sqlite3.Connection) -> None:
    """Ricrea regole_versioni senza la vecchia FK obsoleta, preservando tutti i record esistenti."""
    table_exists = conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name='regole_versioni'"
    ).fetchone()
    if not table_exists:
        return

    if not _has_obsolete_fk(conn):
        return

    conn.execute("ALTER TABLE regole_versioni RENAME TO regole_versioni_old")
    conn.execute(
        """
        CREATE TABLE regole_versioni (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            regola_id INTEGER NOT NULL,
            versione INTEGER NOT NULL,
            snapshot_json TEXT NOT NULL,
            motivo TEXT DEFAULT '',
            created_at TEXT DEFAULT (datetime('now', 'localtime'))
        )
        """
    )
    conn.execute(
        """
        INSERT INTO regole_versioni (id, regola_id, versione, snapshot_json, motivo, created_at)
        SELECT id, regola_id, versione, snapshot_json, motivo, created_at
        FROM regole_versioni_old
        ORDER BY id ASC
        """
    )
    conn.execute("DROP TABLE regole_versioni_old")
