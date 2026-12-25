"""Migrazione 001: schema base documenti, righe, template, regole, log e compatibilità dati esistenti."""

import json
import sqlite3

DEFAULT_COMOLI_COLUMNS = [
    {"colonna": "Numero articolo", "campo": "codice_articolo", "nota": "Codice articolo fornitore"},
    {"colonna": "Descrizione", "campo": "descrizione", "nota": "Unire alla stessa riga se va a capo"},
    {
        "colonna": "Codice Bobina",
        "campo": "codice_bobina",
        "nota": "Solo numerico e univoco per riga articolo; ignorare codici imballo/scatola 2 lettere + numeri",
    },
    {"colonna": "UM", "campo": "unita_misura", "nota": "Es. PZ, MT, M"},
    {"colonna": "Q.tà", "campo": "quantita", "nota": "Quantità"},
    {
        "colonna": "Prezzo/molt",
        "campo": "prezzo_unitario + moltiplicatore",
        "nota": "Divisori /10,/100,/1000,/10000 vanno solo in moltiplicatore anche se a capo",
    },
    {"colonna": "Sconti", "campo": "sconti", "nota": "Se vuoto valorizzare obbligatoriamente a '0'"},
    {"colonna": "C. Iva", "campo": "aliquota_iva", "nota": "Es. 22,00 -> MAI in sconti"},
    {"colonna": "Importo", "campo": "importo_dichiarato", "nota": "Importo netto di riga"},
]

DEFAULT_COMOLI_INSTRUCTIONS = (
    "Sequenza esatta delle 9 colonne nei DDT Comoli Ferrari: "
    "1) Numero articolo -> codice_articolo; "
    "2) Descrizione -> descrizione (unire se spezzata su più righe); "
    "3) Codice Bobina -> codice_bobina (SOLO NUMERICO e univoco per ogni riga articolo; "
    "IGNORA eventuali codici imballo/collo/scatola di formato 2 lettere + numeri); "
    "4) UM -> unita_misura; "
    "5) Q.tà -> quantita; "
    "6) Prezzo/molt -> prezzo_unitario (sinistra di '/') + moltiplicatore "
    "(inverso della destra: /10->0.1, /100->0.01, /1000->0.001, /10000->0.0001), MAI in sconti; "
    "7) Sconti -> sconti ('0' se vuoto); "
    "8) C. Iva -> aliquota_iva (MAI in sconti!); "
    "9) Importo -> importo_dichiarato. "
    "PAGINE 2+ SENZA INTESTAZIONE: mantieni la stessa sequenza di 9 colonne della pagina 1 "
    "e valuta 'moltiplicatore' riga per riga. "
    "Testata: NON usare il barcode lungo come numero_documento e NON usare il codice cliente come destinatario_piva."
)


def _ensure_column(conn: sqlite3.Connection, table: str, column: str, definition: str) -> None:
    cols = {str(r[1]).lower() for r in conn.execute(f"PRAGMA table_info({table})").fetchall()}
    if column.lower() not in cols:
        conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {definition}")


def upgrade(conn: sqlite3.Connection) -> None:
    """Crea o aggiorna le tabelle principali in modo idempotente senza perdere dati esistenti."""
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS impostazioni (
            chiave TEXT PRIMARY KEY,
            valore TEXT DEFAULT ''
        )
        """
    )
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS documenti (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            ddt_key TEXT UNIQUE,
            pdf_sha256 TEXT,
            fornitore TEXT,
            destinatario_nome TEXT,
            destinatario_piva TEXT,
            tipo_documento TEXT DEFAULT 'DA_REVISIONARE',
            numero_ddt TEXT,
            data_ddt TEXT,
            anno INTEGER,
            mese INTEGER,
            pdf_path TEXT,
            totale_calcolato REAL DEFAULT 0.0,
            totale_dichiarato REAL,
            imponibile REAL,
            iva_importo REAL,
            totale_ivato REAL,
            data_scadenza TEXT,
            riferimenti_ddt TEXT,
            squadratura REAL,
            stato TEXT DEFAULT 'DA_REVISIONARE',
            motivo_revisione TEXT DEFAULT '',
            ddt_cieco INTEGER DEFAULT 0,
            modello_ai TEXT DEFAULT '',
            source_type TEXT DEFAULT 'PDF',
            source_channel TEXT DEFAULT 'UPLOAD',
            extra_json TEXT DEFAULT '{}',
            created_at TEXT DEFAULT (datetime('now', 'localtime'))
        )
        """
    )
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS righe (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            documento_id INTEGER NOT NULL,
            codice_articolo TEXT DEFAULT '',
            codice_bobina TEXT DEFAULT '',
            descrizione TEXT DEFAULT '',
            unita_misura TEXT DEFAULT '',
            quantita REAL DEFAULT 0.0,
            moltiplicatore REAL DEFAULT 1.0,
            prezzo_unitario REAL DEFAULT 0.0,
            sconti TEXT DEFAULT '0',
            prezzo_netto REAL DEFAULT 0.0,
            importo_calcolato REAL DEFAULT 0.0,
            importo_dichiarato REAL,
            aliquota_iva REAL,
            note TEXT DEFAULT '',
            FOREIGN KEY (documento_id) REFERENCES documenti(id) ON DELETE CASCADE
        )
        """
    )
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS template_fornitore (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            fornitore_key TEXT NOT NULL,
            fornitore_label TEXT NOT NULL,
            tipo_documento TEXT NOT NULL DEFAULT 'DDT',
            schema_colonne_json TEXT DEFAULT '[]',
            istruzioni_ai TEXT DEFAULT '',
            approvato INTEGER DEFAULT 0,
            updated_at TEXT DEFAULT (datetime('now', 'localtime')),
            UNIQUE(fornitore_key, tipo_documento)
        )
        """
    )
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS regole (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            rule_hash TEXT UNIQUE,
            nome TEXT NOT NULL,
            attiva INTEGER DEFAULT 1,
            priorita INTEGER DEFAULT 50,
            ambito TEXT DEFAULT 'CLASSIFICAZIONE',
            pattern_match TEXT NOT NULL,
            is_regex INTEGER DEFAULT 0,
            azione_tipo TEXT NOT NULL,
            azione_valore TEXT DEFAULT '',
            created_at TEXT DEFAULT (datetime('now', 'localtime')),
            updated_at TEXT DEFAULT (datetime('now', 'localtime'))
        )
        """
    )
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS regole_versioni (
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
        CREATE TABLE IF NOT EXISTS logs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            livello TEXT DEFAULT 'INFO',
            modulo TEXT DEFAULT 'APP',
            messaggio TEXT NOT NULL,
            documento_id INTEGER,
            created_at TEXT DEFAULT (datetime('now', 'localtime'))
        )
        """
    )

    _ensure_column(conn, "documenti", "extra_json", "TEXT DEFAULT '{}'")
    _ensure_column(conn, "documenti", "source_type", "TEXT DEFAULT 'PDF'")
    _ensure_column(conn, "documenti", "source_channel", "TEXT DEFAULT 'UPLOAD'")
    _ensure_column(conn, "righe", "codice_bobina", "TEXT DEFAULT ''")

    conn.execute("CREATE INDEX IF NOT EXISTS idx_documenti_sha256 ON documenti(pdf_sha256)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_documenti_anno_mese ON documenti(anno, mese)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_documenti_stato ON documenti(stato)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_righe_doc_id ON righe(documento_id)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_righe_bobina ON righe(codice_bobina)")

    conn.execute(
        """
        INSERT OR IGNORE INTO template_fornitore (
            fornitore_key, fornitore_label, tipo_documento,
            schema_colonne_json, istruzioni_ai, approvato
        ) VALUES (?, ?, ?, ?, ?, 1)
        """,
        (
            "COMOLI",
            "Comoli, Ferrari & C. S.p.A.",
            "DDT",
            json.dumps(DEFAULT_COMOLI_COLUMNS, ensure_ascii=False),
            DEFAULT_COMOLI_INSTRUCTIONS,
        ),
    )
