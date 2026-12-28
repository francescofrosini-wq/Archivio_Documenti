"""Migrazione 005 (v0.1.2): codice_fornitore METEL, lucchetto locked_at, pagato_al_ritiro, cestino soft-delete e document_snapshots."""

import sqlite3


def _ensure_column(conn: sqlite3.Connection, table: str, column: str, definition: str) -> None:
    cols = {str(r[1]).lower() for r in conn.execute(f"PRAGMA table_info({table})").fetchall()}
    if column.lower() not in cols:
        conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {definition}")


def upgrade(conn: sqlite3.Connection) -> None:
    """Applica in modo idempotente le estensioni schema per v0.1.2."""
    # 1. righe: codice_fornitore (per regola Comoli/METEL)
    _ensure_column(conn, "righe", "codice_fornitore", "TEXT DEFAULT ''")

    # 2. documenti: lucchetto, pagato al ritiro, cestino soft-delete, metadati extra
    _ensure_column(conn, "documenti", "locked_at", "TEXT DEFAULT ''")
    _ensure_column(conn, "documenti", "pagato_al_ritiro", "INTEGER DEFAULT 0")
    _ensure_column(conn, "documenti", "deleted_at", "TEXT DEFAULT ''")
    _ensure_column(conn, "documenti", "extra_json", "TEXT DEFAULT '{}'")

    # 3. template_fornitore: opzioni Comoli/METEL e arrotondamento per fornitore
    _ensure_column(conn, "template_fornitore", "estrai_codice_metel", "INTEGER DEFAULT 0")
    _ensure_column(conn, "template_fornitore", "arrotondamento_modo", "TEXT DEFAULT 'TOTALE_RIGA'")
    _ensure_column(conn, "template_fornitore", "arrotondamento_decimali", "INTEGER DEFAULT 4")

    # 4. Tabella snapshot automatici per Undo Livello 2
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS document_snapshots (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            documento_id INTEGER NOT NULL,
            azione TEXT NOT NULL DEFAULT 'SALVA',
            snapshot_json TEXT NOT NULL,
            created_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
            FOREIGN KEY (documento_id) REFERENCES documenti(id) ON DELETE CASCADE
        )
        """
    )
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_document_snapshots_doc ON document_snapshots (documento_id, id DESC)"
    )
