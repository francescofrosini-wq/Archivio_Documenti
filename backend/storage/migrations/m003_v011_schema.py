"""Migrazione 003 (v0.1.1): tubi vuoti multi-postazione/multi-azienda, valute UE/Extra-UE e 50+ Template multi-variante."""

import sqlite3
import uuid


def _ensure_column(conn: sqlite3.Connection, table: str, column: str, definition: str) -> None:
    cols = {str(r[1]).lower() for r in conn.execute(f"PRAGMA table_info({table})").fetchall()}
    if column.lower() not in cols:
        conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {definition}")


def _backfill_uuids(conn: sqlite3.Connection, table: str) -> None:
    rows = conn.execute(f"SELECT id FROM {table} WHERE record_uuid IS NULL OR TRIM(record_uuid) = ''").fetchall()
    for row in rows:
        conn.execute(f"UPDATE {table} SET record_uuid = ? WHERE id = ?", (str(uuid.uuid4()), int(row[0])))


def _rebuild_template_table_with_variants(conn: sqlite3.Connection) -> None:
    """Ricostruisce template_fornitore con UNIQUE(fornitore_key, tipo_documento, variante) preservando tutti i dati."""
    cols = {str(r[1]).lower() for r in conn.execute("PRAGMA table_info(template_fornitore)").fetchall()}
    if "variante" in cols and "layout_warning" in cols and "record_uuid" in cols:
        return

    conn.execute("ALTER TABLE template_fornitore RENAME TO template_fornitore_old")
    conn.execute(
        """
        CREATE TABLE template_fornitore (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            record_uuid TEXT DEFAULT '',
            azienda_id TEXT DEFAULT 'DEFAULT',
            fornitore_key TEXT NOT NULL,
            fornitore_label TEXT NOT NULL,
            tipo_documento TEXT NOT NULL DEFAULT 'DDT',
            variante TEXT NOT NULL DEFAULT 'DEFAULT',
            attivo INTEGER DEFAULT 1,
            area_fiscale TEXT DEFAULT 'IT',
            parole_riconoscimento TEXT DEFAULT '',
            schema_colonne_json TEXT DEFAULT '[]',
            istruzioni_ai TEXT DEFAULT '',
            approvato INTEGER DEFAULT 0,
            utilizzo_count INTEGER DEFAULT 0,
            consecutive_failures INTEGER DEFAULT 0,
            layout_warning INTEGER DEFAULT 0,
            updated_by_device TEXT DEFAULT '',
            updated_at TEXT DEFAULT (datetime('now', 'localtime')),
            UNIQUE(fornitore_key, tipo_documento, variante)
        )
        """
    )

    old_rows = conn.execute("SELECT * FROM template_fornitore_old ORDER BY id ASC").fetchall()
    old_cols = [str(r[1]) for r in conn.execute("PRAGMA table_info(template_fornitore_old)").fetchall()]
    for r in old_rows:
        d = dict(zip(old_cols, r))
        fk = str(d.get("fornitore_key") or "").strip()
        fl = str(d.get("fornitore_label") or fk).strip()
        parole_default = str(d.get("parole_riconoscimento") or "").strip()
        if not parole_default:
            parole_default = f"{fk}, {fl}" if fl and fl.upper() != fk.upper() else fk
        conn.execute(
            """
            INSERT INTO template_fornitore (
                id, record_uuid, azienda_id, fornitore_key, fornitore_label, tipo_documento,
                variante, attivo, area_fiscale, parole_riconoscimento, schema_colonne_json,
                istruzioni_ai, approvato, utilizzo_count, consecutive_failures, layout_warning,
                updated_by_device, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                d.get("id"),
                str(d.get("record_uuid") or uuid.uuid4()),
                str(d.get("azienda_id") or "DEFAULT"),
                fk,
                fl,
                str(d.get("tipo_documento") or "DDT"),
                str(d.get("variante") or "DEFAULT"),
                int(d.get("attivo") if d.get("attivo") is not None else 1),
                str(d.get("area_fiscale") or "IT"),
                parole_default,
                str(d.get("schema_colonne_json") or "[]"),
                str(d.get("istruzioni_ai") or ""),
                int(d.get("approvato") if d.get("approvato") is not None else 0),
                int(d.get("utilizzo_count") or 0),
                int(d.get("consecutive_failures") or 0),
                int(d.get("layout_warning") or 0),
                str(d.get("updated_by_device") or ""),
                str(d.get("updated_at") or ""),
            ),
        )
    conn.execute("DROP TABLE template_fornitore_old")


def upgrade(conn: sqlite3.Connection) -> None:
    """Applica in modo idempotente le estensioni schema v0.1.1 e i tubi vuoti multi-postazione/multi-azienda."""
    # 1. Tubi vuoti + campi valuta/fiscale/scansione/template su documenti
    _ensure_column(conn, "documenti", "record_uuid", "TEXT DEFAULT ''")
    _ensure_column(conn, "documenti", "updated_at", "TEXT DEFAULT ''")
    _ensure_column(conn, "documenti", "updated_by_device", "TEXT DEFAULT ''")
    _ensure_column(conn, "documenti", "azienda_id", "TEXT DEFAULT 'DEFAULT'")
    _ensure_column(conn, "documenti", "valuta", "TEXT DEFAULT 'EUR'")
    _ensure_column(conn, "documenti", "area_fiscale", "TEXT DEFAULT 'IT'")
    _ensure_column(conn, "documenti", "tasso_cambio", "REAL")
    _ensure_column(conn, "documenti", "controvalore_eur", "REAL")
    _ensure_column(conn, "documenti", "qualita_scansione", "TEXT DEFAULT ''")
    _ensure_column(conn, "documenti", "nota_scansione", "TEXT DEFAULT ''")
    _ensure_column(conn, "documenti", "nota_a_mano", "TEXT DEFAULT ''")
    _ensure_column(conn, "documenti", "template_usato_id", "INTEGER")
    _ensure_column(conn, "documenti", "template_layout_warning", "TEXT DEFAULT ''")

    # 2. Tubi vuoti su regole
    _ensure_column(conn, "regole", "record_uuid", "TEXT DEFAULT ''")
    _ensure_column(conn, "regole", "updated_by_device", "TEXT DEFAULT ''")
    _ensure_column(conn, "regole", "azienda_id", "TEXT DEFAULT 'DEFAULT'")

    # 3. Template fornitore multi-variante + salute layout + tubi vuoti
    _rebuild_template_table_with_variants(conn)

    # 4. Backfill UUID e indici rapidi
    _backfill_uuids(conn, "documenti")
    _backfill_uuids(conn, "regole")
    _backfill_uuids(conn, "template_fornitore")

    conn.execute("UPDATE documenti SET updated_at = created_at WHERE updated_at IS NULL OR updated_at = ''")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_documenti_uuid ON documenti(record_uuid)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_documenti_azienda ON documenti(azienda_id)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_documenti_fornitore ON documenti(fornitore)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_tpl_attivo_uso ON template_fornitore(attivo, approvato, utilizzo_count DESC)")
