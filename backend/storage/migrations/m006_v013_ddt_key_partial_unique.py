"""Migrazione 006 (v0.1.3): indice UNIQUE parziale su documenti.ddt_key (esclusi cestinati soft-delete)."""

import sqlite3


def _has_legacy_ddt_key_unique(conn: sqlite3.Connection) -> bool:
    """Rileva se documenti ha ancora un vincolo UNIQUE globale su ddt_key (non parziale)."""
    row = conn.execute(
        "SELECT sql FROM sqlite_master WHERE type = 'table' AND name = 'documenti'"
    ).fetchone()
    if not row or not row[0]:
        return False
    table_sql = str(row[0]).upper()
    return "DDT_KEY TEXT UNIQUE" in " ".join(table_sql.split())


def upgrade(conn: sqlite3.Connection) -> None:
    """Sostituisce UNIQUE globale su ddt_key con un indice UNIQUE parziale sui soli documenti attivi."""
    if _has_legacy_ddt_key_unique(conn):
        cols_info = conn.execute("PRAGMA table_info(documenti)").fetchall()
        col_names = [str(r[1]) for r in cols_info]
        cols_csv = ", ".join(col_names)

        # Ricostruisce la tabella preservando tutte le colonne esistenti e rimuovendo ddt_key TEXT UNIQUE
        row = conn.execute(
            "SELECT sql FROM sqlite_master WHERE type = 'table' AND name = 'documenti'"
        ).fetchone()
        orig_sql = str(row[0])
        new_sql = orig_sql.replace("ddt_key TEXT UNIQUE", "ddt_key TEXT", 1)
        new_sql = new_sql.replace("DDT_KEY TEXT UNIQUE", "DDT_KEY TEXT", 1)
        if new_sql == orig_sql:
            raise RuntimeError("Impossibile aggiornare il vincolo UNIQUE su documenti.ddt_key")

        # Salva gli indici esistenti da ricreare (esclusi autoindex)
        idx_rows = conn.execute(
            "SELECT name, sql FROM sqlite_master WHERE type = 'index' AND tbl_name = 'documenti' AND sql IS NOT NULL"
        ).fetchall()

        conn.execute("DROP TABLE IF EXISTS documenti_v013_old")
        # Evita che SQLite riscriva le FK in righe e document_snapshots verso documenti_v013_old
        conn.execute("PRAGMA legacy_alter_table = ON;")
        try:
            conn.execute("ALTER TABLE documenti RENAME TO documenti_v013_old")
        finally:
            conn.execute("PRAGMA legacy_alter_table = OFF;")
        conn.execute(new_sql)
        conn.execute(f"INSERT INTO documenti ({cols_csv}) SELECT {cols_csv} FROM documenti_v013_old")
        conn.execute("DROP TABLE documenti_v013_old")

        for idx_name, idx_sql in idx_rows:
            if idx_name == "idx_documenti_ddt_key_active":
                continue
            conn.execute(idx_sql)

    # Indice parziale: permette di ricaricare lo stesso documento se la vecchia copia è nel Cestino
    conn.execute(
        """
        CREATE UNIQUE INDEX IF NOT EXISTS idx_documenti_ddt_key_active
        ON documenti (ddt_key)
        WHERE COALESCE(deleted_at, '') = '' AND COALESCE(ddt_key, '') <> ''
        """
    )
