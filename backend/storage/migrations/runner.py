"""Motore di esecuzione delle migrazioni numerate con backup automatico preventivo."""

import sqlite3
from pathlib import Path
from typing import Callable, List, Optional, Tuple

from backend.storage.migrations import (
    m001_initial_schema,
    m002_job_queue,
    m003_v011_schema,
    m004_fix_regole_versioni_fk,
    m005_v012_schema,
    m006_v013_ddt_key_partial_unique,
)
from backend.version import APP_VERSION, SCHEMA_VERSION

MigrationSpec = Tuple[int, str, Callable[[sqlite3.Connection], None]]

MIGRATIONS: List[MigrationSpec] = [
    (1, "001_initial_schema", m001_initial_schema.upgrade),
    (2, "002_job_queue", m002_job_queue.upgrade),
    (3, "003_v011_schema", m003_v011_schema.upgrade),
    (4, "004_fix_regole_versioni_fk", m004_fix_regole_versioni_fk.upgrade),
    (5, "005_v012_schema", m005_v012_schema.upgrade),
    (6, "006_v013_ddt_key_partial_unique", m006_v013_ddt_key_partial_unique.upgrade),
]

REBUILD_MIGRATION_VERSIONS = {3, 4, 6}


def _ensure_migrations_table(conn: sqlite3.Connection) -> None:
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS schema_migrations (
            version INTEGER PRIMARY KEY,
            name TEXT NOT NULL,
            applied_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
        )
        """
    )


def get_applied_migrations(conn: sqlite3.Connection) -> List[int]:
    """Restituisce l'elenco ordinato delle versioni di migrazione già applicate."""
    _ensure_migrations_table(conn)
    rows = conn.execute("SELECT version FROM schema_migrations ORDER BY version ASC").fetchall()
    return [int(r[0]) for r in rows]


def run_migrations(
    db_path: Path,
    backup_callback: Optional[Callable[[], Optional[Path]]] = None,
) -> List[str]:
    """Applica tutte le migrazioni pendenti in ordine, eseguendo prima un backup se il DB esiste già."""
    db_existed = db_path.exists() and db_path.stat().st_size > 0

    conn = sqlite3.connect(str(db_path), timeout=15.0)
    try:
        conn.execute("PRAGMA foreign_keys = ON;")
        conn.execute("PRAGMA busy_timeout = 10000;")
        conn.execute("PRAGMA journal_mode = WAL;")
        applied = set(get_applied_migrations(conn))
        pending = [m for m in MIGRATIONS if m[0] not in applied]
    finally:
        conn.close()

    if pending and db_existed and backup_callback is not None:
        backup_callback()

    executed_names: List[str] = []
    conn = sqlite3.connect(str(db_path), timeout=15.0, isolation_level=None)
    try:
        conn.execute("PRAGMA busy_timeout = 10000;")
        conn.execute("PRAGMA journal_mode = WAL;")
        conn.execute("PRAGMA foreign_keys = ON;")
        _ensure_migrations_table(conn)

        for version, name, upgrade_fn in pending:
            is_rebuild = version in REBUILD_MIGRATION_VERSIONS
            if is_rebuild:
                conn.execute("PRAGMA foreign_keys = OFF;")
            conn.execute("BEGIN IMMEDIATE;")
            try:
                upgrade_fn(conn)
                if is_rebuild:
                    fk_errors = conn.execute("PRAGMA foreign_key_check;").fetchall()
                    if fk_errors:
                        raise RuntimeError(f"Violazione integrità chiavi esterne in {name}: {fk_errors}")
                conn.execute(
                    "INSERT INTO schema_migrations (version, name) VALUES (?, ?)",
                    (version, name),
                )
                conn.execute("COMMIT;")
                executed_names.append(name)
            except Exception:
                if conn.in_transaction:
                    conn.execute("ROLLBACK;")
                raise
            finally:
                if is_rebuild:
                    conn.execute("PRAGMA foreign_keys = ON;")

        conn.execute(
            "INSERT INTO impostazioni (chiave, valore) VALUES ('schema_version', ?) "
            "ON CONFLICT(chiave) DO UPDATE SET valore = excluded.valore",
            (str(SCHEMA_VERSION),),
        )
        conn.execute(
            "INSERT INTO impostazioni (chiave, valore) VALUES ('app_version', ?) "
            "ON CONFLICT(chiave) DO UPDATE SET valore = excluded.valore",
            (APP_VERSION,),
        )
    finally:
        conn.close()

    return executed_names
