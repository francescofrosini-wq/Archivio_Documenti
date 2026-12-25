"""
Archivio Documenti Pro v3.1.6 — archivio_ddt_v3_database.py
Modalità: INTEGRALE
Database SQLite in modalità WAL, backup automatici, gestione regole e versioning,
template fornitore Human-in-the-Loop, archiviazione PDF locale e sincronizzazione 2 PC
(con esclusione di gemini_api_key_enc da sync_settings.json).
"""

import hashlib
import json
import os
import re
import shutil
import sqlite3
import tempfile
from contextlib import contextmanager
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Dict, Iterator, List, Optional, Tuple

APP_VERSION = "3.1.6"
SCHEMA_VERSION = 317

BASE_DIR = Path(__file__).resolve().parent

if os.name == "nt":
    _local_app_data = os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")
    SAFE_DATA_ROOT = Path(_local_app_data) / "ArchivioDocumentiPro"
else:
    SAFE_DATA_ROOT = Path.home() / ".local" / "share" / "ArchivioDocumentiPro"

DATA_DIR = SAFE_DATA_ROOT / "archivio_documenti"
BACKUP_DIR = SAFE_DATA_ROOT / "backups"
RULES_BACKUP_DIR = BACKUP_DIR / "rules"
DB_PATH = SAFE_DATA_ROOT / "archivio_documenti.db"

SYNC_DB_FILENAME = "archivio_documenti_sync.db"
SYNC_MANIFEST_FILENAME = "sync_manifest.json"

DEFAULT_COMOLI_COLUMNS = [
    {"colonna": "Numero articolo", "campo": "codice_articolo", "nota": "Codice articolo fornitore"},
    {"colonna": "Descrizione", "campo": "descrizione", "nota": "Unire alla stessa riga se va a capo"},
    {"colonna": "Codice Bobina", "campo": "codice_bobina", "nota": "Solo numerico e univoco per riga articolo; ignorare codici imballo/scatola 2 lettere + numeri"},
    {"colonna": "UM", "campo": "unita_misura", "nota": "Es. PZ, MT, M"},
    {"colonna": "Q.tà", "campo": "quantita", "nota": "Quantità"},
    {"colonna": "Prezzo/molt", "campo": "prezzo_unitario + moltiplicatore", "nota": "Divisori /10,/100,/1000,/10000 vanno solo in moltiplicatore anche se a capo (es. /1000,0)"},
    {"colonna": "Sconti", "campo": "sconti", "nota": "Se vuoto valorizzare obbligatoriamente a '0'"},
    {"colonna": "C. Iva", "campo": "aliquota_iva", "nota": "Es. 22,00 -> MAI in sconti"},
    {"colonna": "Importo", "campo": "importo_dichiarato", "nota": "Importo netto di riga"},
]

DEFAULT_COMOLI_INSTRUCTIONS = (
    "Sequenza esatta delle 9 colonne nei DDT Comoli Ferrari: "
    "1) Numero articolo -> codice_articolo; "
    "2) Descrizione -> descrizione (unire se spezzata su più righe); "
    "3) Codice Bobina -> codice_bobina (SOLO NUMERICO e univoco per ogni riga articolo; può comparire nella riga articolo oppure in una riga sottostante priva di quantità/prezzo; IGNORA eventuali codici imballo/collo/scatola di formato 2 lettere + numeri); "
    "4) UM -> unita_misura; "
    "5) Q.tà -> quantita; "
    "6) Prezzo/molt -> prezzo_unitario (sinistra di '/') + moltiplicatore (inverso della destra: /10->0.1, /100->0.01, /1000->0.001, /10000->0.0001, anche se andato a capo come '1000,\\n0'), MAI in sconti; "
    "7) Sconti -> sconti ('0' se vuoto); "
    "8) C. Iva -> aliquota_iva (MAI in sconti!); "
    "9) Importo -> importo_dichiarato. "
    "PAGINE 2+ SENZA INTESTAZIONE: nelle pagine successive alla prima i nomi delle colonne NON sono ripetuti — mantieni rigorosamente la stessa identica sequenza di 9 colonne della pagina 1 e valuta 'moltiplicatore' riga per riga. "
    "Testata: NON usare il barcode lungo (es. '26PR005087834498B') come numero_documento (usa '26PR005087') "
    "e NON usare il codice cliente (es. 'C0834498') come destinatario_piva (usa la P.IVA a 11 cifre). "
    "Ignora le righe di intestazione ordine sopra la tabella (es. 'NS. ORD. ...', 'DATA ...', 'TIPO N. RITIRO IN FILIALE')."
)


def _ensure_dirs() -> None:
    """Crea le directory di lavoro, archivio PDF e backup se non esistono."""
    SAFE_DATA_ROOT.mkdir(parents=True, exist_ok=True)
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    RULES_BACKUP_DIR.mkdir(parents=True, exist_ok=True)


@contextmanager
def get_conn() -> Iterator[sqlite3.Connection]:
    """Restituisce una connessione SQLite configurata con foreign keys e timeout."""
    _ensure_dirs()
    conn = sqlite3.connect(str(DB_PATH), timeout=15.0)
    conn.row_factory = sqlite3.Row
    try:
        conn.execute("PRAGMA foreign_keys = ON;")
        conn.execute("PRAGMA busy_timeout = 10000;")
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def _run_vacuum() -> None:
    """Esegue VACUUM fuori da qualsiasi transazione attiva."""
    conn = sqlite3.connect(str(DB_PATH), timeout=15.0, isolation_level=None)
    try:
        conn.execute("PRAGMA busy_timeout = 10000;")
        conn.execute("VACUUM;")
    finally:
        conn.close()


def _ensure_column(conn: sqlite3.Connection, table: str, column: str, definition: str) -> None:
    """Aggiunge una colonna in modo idempotente se non esiste ancora."""
    cols = {str(r["name"]).lower() for r in conn.execute(f"PRAGMA table_info({table})").fetchall()}
    if column.lower() not in cols:
        conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {definition}")


def init_db() -> None:
    """Inizializza lo schema SQLite in modalità WAL, migra colonne e aggiorna metadati."""
    _ensure_dirs()
    with get_conn() as conn:
        conn.execute("PRAGMA journal_mode = WAL;")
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
                tipo_documento TEXT DEFAULT 'DDT',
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
                stato TEXT DEFAULT 'OK',
                motivo_revisione TEXT DEFAULT '',
                ddt_cieco INTEGER DEFAULT 0,
                modello_ai TEXT DEFAULT '',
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
                sconti TEXT DEFAULT '',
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
        _ensure_column(conn, "righe", "codice_bobina", "TEXT DEFAULT ''")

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


def _norm_template_key(val: str) -> str:
    return re.sub(r"[^A-Z0-9]+", "", str(val or "").upper())


def list_templates(only_approved: bool = False) -> List[Dict[str, Any]]:
    where = "WHERE approvato = 1" if only_approved else ""
    with get_conn() as conn:
        rows = conn.execute(
            f"SELECT * FROM template_fornitore {where} ORDER BY fornitore_label ASC, tipo_documento ASC"
        ).fetchall()
    out: List[Dict[str, Any]] = []
    for r in rows:
        d = dict(r)
        try:
            d["schema_colonne"] = json.loads(d.get("schema_colonne_json") or "[]")
        except Exception:
            d["schema_colonne"] = []
        out.append(d)
    return out


def get_template_for_doc(fornitore: str, tipo_documento: str = "DDT") -> Optional[Dict[str, Any]]:
    f_norm = _norm_template_key(fornitore)
    t_norm = str(tipo_documento or "DDT").strip().upper()
    if not f_norm:
        return None
    for tpl in list_templates(only_approved=True):
        if str(tpl.get("tipo_documento") or "").upper() != t_norm:
            continue
        k = _norm_template_key(tpl.get("fornitore_key") or "")
        if k and (k in f_norm or f_norm in k):
            return tpl
    return None


def upsert_template(data: Dict[str, Any]) -> Dict[str, Any]:
    label = str(data.get("fornitore_label") or data.get("fornitore_key") or "").strip()
    key = _norm_template_key(data.get("fornitore_key") or label)
    if not key:
        raise ValueError("fornitore_key o fornitore_label obbligatorio.")
    tipo = str(data.get("tipo_documento") or "DDT").strip().upper()
    cols = data.get("schema_colonne")
    if isinstance(cols, list):
        cols_json = json.dumps(cols, ensure_ascii=False)
    else:
        cols_json = str(data.get("schema_colonne_json") or "[]")
    istruzioni = str(data.get("istruzioni_ai") or "").strip()
    approvato = 1 if data.get("approvato", True) else 0
    with get_conn() as conn:
        conn.execute(
            """
            INSERT INTO template_fornitore (
                fornitore_key, fornitore_label, tipo_documento,
                schema_colonne_json, istruzioni_ai, approvato, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, datetime('now', 'localtime'))
            ON CONFLICT(fornitore_key, tipo_documento) DO UPDATE SET
                fornitore_label = excluded.fornitore_label,
                schema_colonne_json = excluded.schema_colonne_json,
                istruzioni_ai = excluded.istruzioni_ai,
                approvato = excluded.approvato,
                updated_at = datetime('now', 'localtime')
            """,
            (key, label or key, tipo, cols_json, istruzioni, approvato),
        )
        row = conn.execute(
            "SELECT * FROM template_fornitore WHERE fornitore_key = ? AND tipo_documento = ?",
            (key, tipo),
        ).fetchone()
    res = dict(row)
    try:
        res["schema_colonne"] = json.loads(res.get("schema_colonne_json") or "[]")
    except Exception:
        res["schema_colonne"] = []
    return res


def add_log(livello: str, modulo: str, messaggio: str, documento_id: Optional[int] = None) -> None:
    try:
        with get_conn() as conn:
            conn.execute(
                "INSERT INTO logs (livello, modulo, messaggio, documento_id) VALUES (?, ?, ?, ?)",
                (
                    str(livello or "INFO").upper(),
                    str(modulo or "APP").upper(),
                    str(messaggio or "")[:2000],
                    documento_id,
                ),
            )
    except Exception:
        pass


def list_logs(livello: Optional[str] = None, q: Optional[str] = None, limit: int = 200) -> List[Dict[str, Any]]:
    clauses: List[str] = []
    params: List[Any] = []
    if livello:
        clauses.append("UPPER(livello) = ?")
        params.append(livello.strip().upper())
    if q:
        clauses.append("(messaggio LIKE ? OR modulo LIKE ?)")
        like_q = f"%{q.strip()}%"
        params.extend([like_q, like_q])
    where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    params.append(max(1, min(int(limit or 200), 1000)))
    with get_conn() as conn:
        rows = conn.execute(
            f"SELECT id, livello, modulo, messaggio, documento_id, created_at FROM logs {where} ORDER BY id DESC LIMIT ?",
            tuple(params),
        ).fetchall()
    return [dict(r) for r in rows]


def clear_logs() -> None:
    with get_conn() as conn:
        conn.execute("DELETE FROM logs")


def reset_database(include_rules: bool = False, include_settings: bool = False) -> Dict[str, Any]:
    backup = auto_backup_startup_db(keep=10)
    if include_rules:
        export_rules_snapshot_file(reason="pre_db_reset", keep=30)
    with get_conn() as conn:
        conn.execute("DELETE FROM righe")
        conn.execute("DELETE FROM documenti")
        conn.execute("DELETE FROM logs")
        if include_rules:
            conn.execute("DELETE FROM regole_versioni")
            conn.execute("DELETE FROM regole")
        if include_settings:
            conn.execute("DELETE FROM impostazioni WHERE chiave NOT IN ('schema_version', 'app_version')")
    _run_vacuum()
    msg = (
        f"Database azzerato (regole={'SÌ' if include_rules else 'NO'}, "
        f"impostazioni={'SÌ' if include_settings else 'NO'}). "
        f"Backup: {backup.name if backup else 'N/D'}."
    )
    add_log("WARN", "DB", msg)
    return {
        "ok": True,
        "backup": backup.name if backup else None,
        "include_rules": include_rules,
        "include_settings": include_settings,
        "message": msg,
    }


def auto_backup_startup_db(keep: int = 5) -> Optional[Path]:
    _ensure_dirs()
    if not DB_PATH.exists():
        return None
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    bak_path = BACKUP_DIR / f"archivio_documenti_{ts}.db"
    src = sqlite3.connect(str(DB_PATH), timeout=10.0)
    dst = sqlite3.connect(str(bak_path), timeout=10.0)
    try:
        src.backup(dst)
    finally:
        dst.close()
        src.close()
    backups = sorted(BACKUP_DIR.glob("archivio_documenti_*.db"), key=lambda p: p.stat().st_mtime, reverse=True)
    for old in backups[keep:]:
        try:
            old.unlink(missing_ok=True)
        except Exception:
            pass
    return bak_path


def run_db_maintenance(retention_days: int = 90) -> Dict[str, Any]:
    cutoff = (datetime.now() - timedelta(days=retention_days)).strftime("%Y-%m-%d %H:%M:%S")
    with get_conn() as conn:
        cur = conn.execute("DELETE FROM logs WHERE created_at < ?", (cutoff,))
        pruned_logs = cur.rowcount
    _run_vacuum()
    add_log("INFO", "DB", f"Manutenzione completata (VACUUM, log rimossi: {pruned_logs}).")
    return {"ok": True, "pruned_logs": pruned_logs}


def parse_ddt_date(data_str: Optional[str]) -> Tuple[int, int, str]:
    raw = str(data_str or "").strip()
    now = datetime.now()
    if not raw or raw.upper() == "NON SPECIFICATO":
        return now.year, now.month, raw
    for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y", "%d.%m.%Y", "%d/%m/%y"):
        try:
            dt = datetime.strptime(raw[:10], fmt)
            return dt.year, dt.month, dt.strftime("%Y-%m-%d")
        except ValueError:
            continue
    m = re.search(r"(\d{1,2})[\/\-\.](\d{1,2})[\/\-\.](\d{2,4})", raw)
    if m:
        d, mo, y = int(m.group(1)), int(m.group(2)), int(m.group(3))
        if y < 100:
            y += 2000
        if 1 <= mo <= 12 and 1 <= d <= 31:
            return y, mo, f"{y:04d}-{mo:02d}-{d:02d}"
    return now.year, now.month, raw


def _safe_slug(val: str, fallback: str = "DOC") -> str:
    cleaned = re.sub(r"[^A-Za-z0-9_\-]+", "_", str(val or "").strip()).strip("_")
    return (cleaned[:48] or fallback).upper()


def archive_pdf_file(
    src_path: Path,
    fornitore: str,
    numero_doc: str,
    anno: int,
    mese: int,
    tipo_documento: str = "DDT",
) -> Path:
    _ensure_dirs()
    tipo_dir = _safe_slug(tipo_documento, "DDT")
    forn_dir = _safe_slug(fornitore, "FORNITORE")
    num_slug = _safe_slug(numero_doc, "SENZA_NUM")
    dest_dir = DATA_DIR / tipo_dir / f"{anno:04d}" / f"{mese:02d}" / forn_dir
    dest_dir.mkdir(parents=True, exist_ok=True)
    dest_path = dest_dir / f"{tipo_dir}_{num_slug}.pdf"
    if not dest_path.exists():
        shutil.copy2(str(src_path), str(dest_path))
        return dest_path
    try:
        src_hash = hashlib.sha256(src_path.read_bytes()).hexdigest()
        dst_hash = hashlib.sha256(dest_path.read_bytes()).hexdigest()
        if src_hash == dst_hash:
            return dest_path
        alt_path = dest_dir / f"{tipo_dir}_{num_slug}_{src_hash[:8]}.pdf"
        if not alt_path.exists():
            shutil.copy2(str(src_path), str(alt_path))
        return alt_path
    except Exception:
        return dest_path


def move_archived_pdf(
    pdf_path: Optional[str],
    fornitore: str,
    numero_doc: str,
    anno: int,
    mese: int,
    tipo_documento: str = "DDT",
) -> str:
    if not pdf_path:
        return ""
    src = resolve_archived_pdf_path(pdf_path)
    if not src or not src.exists():
        return str(pdf_path)
    tipo_dir = _safe_slug(tipo_documento, "DDT")
    forn_dir = _safe_slug(fornitore, "FORNITORE")
    num_slug = _safe_slug(numero_doc, "SENZA_NUM")
    dest_dir = DATA_DIR / tipo_dir / f"{anno:04d}" / f"{mese:02d}" / forn_dir
    dest_dir.mkdir(parents=True, exist_ok=True)
    dest_path = dest_dir / f"{tipo_dir}_{num_slug}.pdf"
    try:
        if src.resolve() != dest_path.resolve():
            shutil.copy2(str(src), str(dest_path))
        return str(dest_path)
    except Exception:
        return str(src)


def resolve_archived_pdf_path(pdf_path: Optional[str]) -> Optional[Path]:
    if not pdf_path:
        return None
    data_root = DATA_DIR.resolve()
    p = Path(str(pdf_path))
    candidates: List[Path] = []
    if p.is_absolute():
        candidates.append(p)
    else:
        candidates.append(DATA_DIR / p)
        candidates.append(DATA_DIR / p.name)
    for cand in candidates:
        try:
            resolved = cand.resolve()
        except Exception:
            continue
        if resolved.is_relative_to(data_root) and resolved.exists() and resolved.is_file():
            return resolved
    return None


def list_documents(
    anno: Optional[int] = None,
    mese: Optional[int] = None,
    tipo_documento: Optional[str] = None,
    fornitore: Optional[str] = None,
    stato: Optional[str] = None,
    q: Optional[str] = None,
) -> List[Dict[str, Any]]:
    clauses: List[str] = []
    params: List[Any] = []
    if anno is not None:
        clauses.append("anno = ?")
        params.append(int(anno))
    if mese is not None:
        clauses.append("mese = ?")
        params.append(int(mese))
    if tipo_documento:
        clauses.append("UPPER(tipo_documento) = ?")
        params.append(tipo_documento.strip().upper())
    if fornitore:
        clauses.append("fornitore LIKE ?")
        params.append(f"%{fornitore.strip()}%")
    if stato:
        clauses.append("UPPER(stato) = ?")
        params.append(stato.strip().upper())
    if q:
        like_q = f"%{q.strip()}%"
        clauses.append(
            "(fornitore LIKE ? OR numero_ddt LIKE ? OR destinatario_nome LIKE ? OR destinatario_piva LIKE ? OR data_ddt LIKE ?)"
        )
        params.extend([like_q, like_q, like_q, like_q, like_q])
    where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    with get_conn() as conn:
        rows = conn.execute(f"SELECT * FROM documenti {where} ORDER BY id DESC", tuple(params)).fetchall()
    return [dict(r) for r in rows]


def get_document_detail(doc_id: int) -> Optional[Dict[str, Any]]:
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM documenti WHERE id = ?", (int(doc_id),)).fetchone()
        if not row:
            return None
        doc = dict(row)
        righe_rows = conn.execute(
            "SELECT * FROM righe WHERE documento_id = ? ORDER BY id ASC", (int(doc_id),)
        ).fetchall()
        doc["righe"] = [dict(r) for r in righe_rows]
        return doc


def get_archive_tree(tipo_documento: Optional[str] = None) -> Dict[str, Any]:
    docs = list_documents(tipo_documento=tipo_documento)
    tree: Dict[str, Dict[str, int]] = {}
    for d in docs:
        y = str(d.get("anno") or "0")
        m = f"{int(d.get('mese') or 0):02d}"
        tree.setdefault(y, {})
        tree[y][m] = tree[y].get(m, 0) + 1
    return tree


def _compute_rule_hash(data: Dict[str, Any]) -> str:
    raw = "|".join([
        str(data.get("ambito") or "CLASSIFICAZIONE").strip().upper(),
        str(data.get("pattern_match") or "").strip().lower(),
        "1" if data.get("is_regex") else "0",
        str(data.get("azione_tipo") or "").strip().upper(),
        str(data.get("azione_valore") or "").strip().upper(),
    ])
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def list_rules(only_active: bool = False) -> List[Dict[str, Any]]:
    where = "WHERE attiva = 1" if only_active else ""
    with get_conn() as conn:
        rows = conn.execute(f"SELECT * FROM regole {where} ORDER BY priorita ASC, id ASC").fetchall()
    return [dict(r) for r in rows]


def _save_rule_version(conn: sqlite3.Connection, rule_row: Dict[str, Any], motivo: str) -> None:
    rid = int(rule_row["id"])
    row = conn.execute(
        "SELECT COALESCE(MAX(versione), 0) AS max_v FROM regole_versioni WHERE regola_id = ?", (rid,)
    ).fetchone()
    next_v = int(row["max_v"] if row else 0) + 1
    conn.execute(
        "INSERT INTO regole_versioni (regola_id, versione, snapshot_json, motivo) VALUES (?, ?, ?, ?)",
        (rid, next_v, json.dumps(rule_row, ensure_ascii=False), str(motivo or "")[:300]),
    )


def create_rule(data: Dict[str, Any], motivo: str = "Creazione") -> Dict[str, Any]:
    r_hash = _compute_rule_hash(data)
    with get_conn() as conn:
        existing = conn.execute("SELECT * FROM regole WHERE rule_hash = ?", (r_hash,)).fetchone()
        if existing:
            return dict(existing)
        cur = conn.execute(
            """
            INSERT INTO regole (rule_hash, nome, attiva, priorita, ambito, pattern_match, is_regex, azione_tipo, azione_valore)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                r_hash,
                str(data.get("nome") or "Regola senza nome").strip(),
                1 if data.get("attiva", True) else 0,
                int(data.get("priorita", 50)),
                str(data.get("ambito") or "CLASSIFICAZIONE").strip().upper(),
                str(data.get("pattern_match") or "").strip(),
                1 if data.get("is_regex") else 0,
                str(data.get("azione_tipo") or "SET_TIPO_DOCUMENTO").strip().upper(),
                str(data.get("azione_valore") or "").strip(),
            ),
        )
        rid = int(cur.lastrowid)
        row = dict(conn.execute("SELECT * FROM regole WHERE id = ?", (rid,)).fetchone())
        _save_rule_version(conn, row, motivo)
        return row


def update_rule(rule_id: int, data: Dict[str, Any], motivo: str = "Modifica") -> Optional[Dict[str, Any]]:
    with get_conn() as conn:
        cur_row = conn.execute("SELECT * FROM regole WHERE id = ?", (int(rule_id),)).fetchone()
        if not cur_row:
            return None
        merged = dict(cur_row)
        for k in ("nome", "attiva", "priorita", "ambito", "pattern_match", "is_regex", "azione_tipo", "azione_valore"):
            if k in data:
                merged[k] = data[k]
        merged["attiva"] = 1 if merged.get("attiva", True) else 0
        merged["is_regex"] = 1 if merged.get("is_regex", False) else 0
        merged["priorita"] = int(merged.get("priorita", 50))
        r_hash = _compute_rule_hash(merged)
        conn.execute(
            """
            UPDATE regole
            SET rule_hash=?, nome=?, attiva=?, priorita=?, ambito=?, pattern_match=?, is_regex=?, azione_tipo=?, azione_valore=?,
                updated_at=datetime('now', 'localtime')
            WHERE id=?
            """,
            (
                r_hash,
                merged["nome"],
                merged["attiva"],
                merged["priorita"],
                merged["ambito"],
                merged["pattern_match"],
                merged["is_regex"],
                merged["azione_tipo"],
                merged["azione_valore"],
                int(rule_id),
            ),
        )
        row = dict(conn.execute("SELECT * FROM regole WHERE id = ?", (int(rule_id),)).fetchone())
        _save_rule_version(conn, row, motivo)
        return row


def delete_rule(rule_id: int) -> bool:
    with get_conn() as conn:
        cur = conn.execute("DELETE FROM regole WHERE id = ?", (int(rule_id),))
        return cur.rowcount > 0


def get_rule_versions(regola_id: Optional[int] = None) -> List[Dict[str, Any]]:
    with get_conn() as conn:
        if regola_id is not None:
            rows = conn.execute(
                "SELECT * FROM regole_versioni WHERE regola_id = ? ORDER BY id DESC", (int(regola_id),)
            ).fetchall()
        else:
            rows = conn.execute("SELECT * FROM regole_versioni ORDER BY id DESC LIMIT 200").fetchall()
    return [dict(r) for r in rows]


def rollback_rule(rule_id: int, version_id: int) -> Optional[Dict[str, Any]]:
    with get_conn() as conn:
        vrow = conn.execute(
            "SELECT * FROM regole_versioni WHERE id = ? AND regola_id = ?", (int(version_id), int(rule_id))
        ).fetchone()
        if not vrow:
            return None
        snap = json.loads(vrow["snapshot_json"])
    return update_rule(rule_id, snap, motivo=f"Rollback a versione #{version_id}")


def export_rules_snapshot_file(reason: str = "manual", keep: int = 30) -> Optional[Path]:
    _ensure_dirs()
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    out = RULES_BACKUP_DIR / f"regole_{reason}_{ts}.json"
    out.write_text(
        json.dumps({"app_version": APP_VERSION, "rules": list_rules(only_active=False)}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    files = sorted(RULES_BACKUP_DIR.glob("regole_*.json"), key=lambda p: p.stat().st_mtime, reverse=True)
    for old in files[keep:]:
        try:
            old.unlink(missing_ok=True)
        except Exception:
            pass
    return out


def import_rules_merge(rules_list: List[Dict[str, Any]], motivo: str = "Merge") -> Dict[str, int]:
    imported = 0
    skipped = 0
    for r in rules_list or []:
        if not isinstance(r, dict) or not str(r.get("pattern_match") or "").strip():
            skipped += 1
            continue
        r_hash = _compute_rule_hash(r)
        with get_conn() as conn:
            exists = conn.execute("SELECT id FROM regole WHERE rule_hash = ?", (r_hash,)).fetchone()
        if exists:
            skipped += 1
        else:
            create_rule(r, motivo=motivo)
            imported += 1
    return {"imported": imported, "skipped": skipped}


def get_sync_folder() -> str:
    try:
        with get_conn() as conn:
            row = conn.execute("SELECT valore FROM impostazioni WHERE chiave = 'sync_folder'").fetchone()
            return str(row["valore"] or "").strip() if row else ""
    except Exception:
        return ""


def set_sync_folder(folder: str) -> str:
    clean = str(folder or "").strip()
    with get_conn() as conn:
        conn.execute(
            "INSERT INTO impostazioni (chiave, valore) VALUES ('sync_folder', ?) "
            "ON CONFLICT(chiave) DO UPDATE SET valore = excluded.valore",
            (clean,),
        )
    return clean


def check_sync_status() -> Dict[str, Any]:
    folder = get_sync_folder()
    if not folder:
        return {"configured": False, "remote_newer": False, "message": "Nessuna cartella Sync configurata."}
    sync_dir = Path(folder)
    manifest_file = sync_dir / SYNC_MANIFEST_FILENAME
    db_remote = sync_dir / SYNC_DB_FILENAME
    if not manifest_file.exists() or not db_remote.exists():
        return {"configured": True, "remote_newer": False, "message": "Nessuno snapshot remoto trovato."}
    try:
        manifest = json.loads(manifest_file.read_text(encoding="utf-8"))
        remote_ts = float(manifest.get("timestamp_epoch") or 0.0)
        local_ts = DB_PATH.stat().st_mtime if DB_PATH.exists() else 0.0
        return {
            "configured": True,
            "remote_newer": remote_ts > (local_ts + 2.0),
            "remote_host": manifest.get("host"),
            "remote_created_at": manifest.get("created_at"),
        }
    except Exception:
        return {"configured": True, "remote_newer": False}


def export_sync_snapshot(include_settings: bool = False) -> Dict[str, Any]:
    backup = auto_backup_startup_db(keep=10)
    folder = get_sync_folder()
    if not folder:
        return {
            "ok": False,
            "skipped": True,
            "backup": backup.name if backup else None,
            "message": "Nessuna cartella Sync configurata.",
        }
    sync_dir = Path(folder)
    sync_dir.mkdir(parents=True, exist_ok=True)
    export_rules_snapshot_file(reason="sync_export", keep=30)
    db_remote = sync_dir / SYNC_DB_FILENAME
    src = sqlite3.connect(str(DB_PATH), timeout=10.0)
    dst = sqlite3.connect(str(db_remote), timeout=10.0)
    try:
        src.backup(dst)
    finally:
        dst.close()
        src.close()
    settings_exported = False
    if include_settings:
        try:
            with get_conn() as conn:
                rows = conn.execute(
                    "SELECT chiave, valore FROM impostazioni WHERE chiave IN ('azienda_nome', 'azienda_piva', 'azienda_alias')"
                ).fetchall()
                cfg = {str(r["chiave"]): str(r["valore"] or "") for r in rows}
            (sync_dir / "sync_settings.json").write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8")
            settings_exported = True
        except Exception:
            pass
    remote_pdf_root = sync_dir / "archivio_documenti"
    copied_pdfs = 0
    if DATA_DIR.exists():
        for f in DATA_DIR.rglob("*.pdf"):
            if f.is_file():
                rel = f.relative_to(DATA_DIR)
                dst_f = remote_pdf_root / rel
                if not dst_f.exists() or f.stat().st_size != dst_f.stat().st_size:
                    dst_f.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(f, dst_f)
                    copied_pdfs += 1
    now = datetime.now()
    manifest = {
        "app_version": APP_VERSION,
        "host": os.environ.get("COMPUTERNAME") or os.uname().nodename if hasattr(os, "uname") else "PC",
        "created_at": now.isoformat(timespec="seconds"),
        "timestamp_epoch": now.timestamp(),
        "copied_pdfs": copied_pdfs,
        "settings_exported": settings_exported,
    }
    (sync_dir / SYNC_MANIFEST_FILENAME).write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    msg = f"Sync esportato ({copied_pdfs} PDF aggiornati{' + profilo azienda' if settings_exported else ''})."
    add_log("OK", "SYNC", msg)
    return {"ok": True, "backup": backup.name if backup else None, "copied_pdfs": copied_pdfs, "settings_exported": settings_exported, "message": msg}


def _apply_sync_db_with_staging(source_db_path: Path, local_rules: List[Dict[str, Any]], motivo: str) -> Dict[str, int]:
    _ensure_dirs()
    with tempfile.TemporaryDirectory(prefix="sync_stage_", dir=str(BACKUP_DIR)) as tmp_dir:
        staged_db = Path(tmp_dir) / "staged_sync.db"
        src = sqlite3.connect(str(source_db_path), timeout=10.0)
        dst = sqlite3.connect(str(staged_db), timeout=10.0)
        try:
            src.backup(dst)
        finally:
            dst.close()
            src.close()

        chk = sqlite3.connect(str(staged_db), timeout=10.0)
        try:
            ic = chk.execute("PRAGMA integrity_check;").fetchall()
            if ic != [("ok",)]:
                raise RuntimeError(f"Snapshot in staging non integro: {ic}")
        finally:
            chk.close()

        src_staged = sqlite3.connect(str(staged_db), timeout=10.0)
        dst_live = sqlite3.connect(str(DB_PATH), timeout=10.0)
        try:
            src_staged.backup(dst_live)
        finally:
            dst_live.close()
            src_staged.close()

    return import_rules_merge(local_rules, motivo=motivo)


def import_sync_snapshot(include_settings: bool = False) -> Dict[str, Any]:
    folder = get_sync_folder()
    if not folder:
        return {"ok": False, "message": "Nessuna cartella Sync configurata."}
    sync_dir = Path(folder)
    db_remote = sync_dir / SYNC_DB_FILENAME
    if not db_remote.exists():
        return {"ok": False, "message": "File di snapshot remoto non trovato nella cartella Sync."}
    backup = auto_backup_startup_db(keep=10)
    local_rules = list_rules(only_active=False)
    export_rules_snapshot_file(reason="pre_sync_import", keep=30)
    merge_res = _apply_sync_db_with_staging(db_remote, local_rules, motivo="Merge regole post-sync")
    settings_imported = False
    settings_file = sync_dir / "sync_settings.json"
    if include_settings and settings_file.exists():
        try:
            cfg = json.loads(settings_file.read_text(encoding="utf-8"))
            if isinstance(cfg, dict):
                with get_conn() as conn:
                    for k in ("azienda_nome", "azienda_piva", "azienda_alias"):
                        if k in cfg and str(cfg[k] or "").strip():
                            conn.execute(
                                "INSERT INTO impostazioni (chiave, valore) VALUES (?, ?) ON CONFLICT(chiave) DO UPDATE SET valore = excluded.valore",
                                (k, str(cfg[k])),
                            )
                settings_imported = True
        except Exception:
            pass
    remote_pdf_root = sync_dir / "archivio_documenti"
    copied_pdfs = 0
    if remote_pdf_root.exists():
        for f in remote_pdf_root.rglob("*.pdf"):
            if f.is_file():
                rel = f.relative_to(remote_pdf_root)
                dst_f = DATA_DIR / rel
                if not dst_f.exists() or f.stat().st_size != dst_f.stat().st_size:
                    dst_f.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(f, dst_f)
                    copied_pdfs += 1
    msg = (
        f"Sync importato ({copied_pdfs} PDF aggiornati, {merge_res['imported']} regole locali preservate"
        f"{' + dati Azienda' if settings_imported else ''}). Backup: {backup.name if backup else 'N/D'}."
    )
    add_log("OK", "SYNC", msg)
    return {
        "ok": True,
        "backup": backup.name if backup else None,
        "copied_pdfs": copied_pdfs,
        "settings_imported": settings_imported,
        "message": msg,
    }


def import_sync_db_file(db_file_path: Path) -> Dict[str, Any]:
    if not db_file_path.exists():
        return {"ok": False, "message": "File di sincronizzazione non trovato."}
    backup = auto_backup_startup_db(keep=10)
    local_rules = list_rules(only_active=False)
    export_rules_snapshot_file(reason="pre_sync_upload", keep=30)
    merge_res = _apply_sync_db_with_staging(db_file_path, local_rules, motivo="Merge regole post-upload sync")
    msg = (
        f"File di sincronizzazione importato ({merge_res['imported']} regole locali preservate). "
        f"Backup: {backup.name if backup else 'N/D'}."
    )
    add_log("OK", "SYNC", msg)
    return {"ok": True, "backup": backup.name if backup else None, "message": msg}