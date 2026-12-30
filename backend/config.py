"""Configurazione centrale e separazione rigorosa tra cartella codice e dati aziendali."""

import os
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

PROJECT_ROOT = Path(__file__).resolve().parent.parent
FRONTEND_DIR = PROJECT_ROOT / "frontend"

DEFAULT_HOST = "127.0.0.1"
DEFAULT_PORT = 8765
APP_ID = "archivio_documenti_pro"

ENV_PROD = "PROD"
ENV_DEV = "DEV"
ALLOWED_ENVS = (ENV_PROD, ENV_DEV)

SQUARING_TOLERANCE_EUR = 0.05
MAX_PDF_MB = 25
MAX_BATCH_FILES = 50
MAX_BATCH_TOTAL_MB = 150
MAX_PDF_PAGES = 200
DEFAULT_LARGE_BATCH_PAGES = 25
DEFAULT_LARGE_BATCH_MB = 15.0
MIN_SCAN_RESOLUTION_PX = 700

SYNC_DB_FILENAME = "archivio_documenti_sync.db"
SYNC_MANIFEST_FILENAME = "sync_manifest.json"
SYNC_SETTINGS_FILENAME = "sync_settings.json"

NETWORK_MODE_LOCAL_SINGLE = "LOCAL_SINGLE"
NETWORK_MODE_LOCAL_SYNC = "LOCAL_SYNC"
NETWORK_MODE_LAN_SERVER = "LAN_SERVER"
ALLOWED_NETWORK_MODES = (NETWORK_MODE_LOCAL_SINGLE, NETWORK_MODE_LOCAL_SYNC, NETWORK_MODE_LAN_SERVER)
DEFAULT_NETWORK_MODE = NETWORK_MODE_LOCAL_SINGLE
DEFAULT_AZIENDA_ID = "DEFAULT"


def get_port() -> int:
    """Restituisce la porta locale configurata via ARCHIVIO_PORT (fallback 8765)."""
    raw = (os.environ.get("ARCHIVIO_PORT") or "").strip()
    if not raw:
        return DEFAULT_PORT
    try:
        port = int(raw)
    except ValueError as exc:
        raise ValueError(f"ARCHIVIO_PORT non valido: {raw!r} (atteso intero 1-65535).") from exc
    if not (1 <= port <= 65535):
        raise ValueError(f"ARCHIVIO_PORT fuori intervallo: {port} (atteso 1-65535).")
    return port


def get_network_mode() -> str:
    """Restituisce la modalità di rete configurata (predisposizione multi-postazione LAN/Sync)."""
    raw = (os.environ.get("ARCHIVIO_NETWORK_MODE") or DEFAULT_NETWORK_MODE).strip().upper()
    return raw if raw in ALLOWED_NETWORK_MODES else DEFAULT_NETWORK_MODE


@dataclass(frozen=True)
class DataPaths:
    """Percorsi fisici dei dati aziendali, sempre separati dal codice sorgente."""

    data_root: Path
    archive_dir: Path
    backup_dir: Path
    rules_backup_dir: Path
    db_path: Path

    @classmethod
    def from_root(cls, root: Path) -> "DataPaths":
        resolved = root.resolve()
        backup_dir = resolved / "backups"
        return cls(
            data_root=resolved,
            archive_dir=resolved / "archivio_documenti",
            backup_dir=backup_dir,
            rules_backup_dir=backup_dir / "rules",
            db_path=resolved / "archivio_documenti.db",
        )


def resolve_default_data_root() -> Path:
    """Calcola la cartella dati sicura fuori dal codice (con override via env per test/ufficio)."""
    override = (os.environ.get("ARCHIVIO_DATA_DIR") or "").strip()
    if override:
        return Path(override)
    if os.name == "nt":
        local_app_data = os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")
        return Path(local_app_data) / "ArchivioDocumentiPro"
    return Path.home() / ".local" / "share" / "ArchivioDocumentiPro"


_ACTIVE_PATHS: Optional[DataPaths] = None


def get_paths() -> DataPaths:
    """Restituisce i percorsi dati attivi (creati al primo utilizzo)."""
    global _ACTIVE_PATHS
    if _ACTIVE_PATHS is None:
        _ACTIVE_PATHS = DataPaths.from_root(resolve_default_data_root())
    return _ACTIVE_PATHS


def set_paths(paths: Optional[DataPaths]) -> DataPaths:
    """Imposta percorsi dati personalizzati (usato nei test isolati in sandbox)."""
    global _ACTIVE_PATHS
    _ACTIVE_PATHS = paths if paths is not None else DataPaths.from_root(resolve_default_data_root())
    return _ACTIVE_PATHS


def get_env(paths: Optional[DataPaths] = None) -> str:
    """Restituisce l'ambiente attivo (PROD o DEV) con guardia anti-incrocio su cartella _DEV."""
    p = paths or get_paths()
    folder_name = p.data_root.name.strip()
    is_dev_folder = folder_name.upper().endswith("_DEV")
    is_exact_prod_folder = folder_name.lower() == "archiviodocumentipro"
    raw = (os.environ.get("ARCHIVIO_ENV") or "").strip().upper()
    if not raw:
        return ENV_DEV if is_dev_folder else ENV_PROD
    if raw not in ALLOWED_ENVS:
        raise ValueError(f"ARCHIVIO_ENV non valido: {raw!r} (atteso PROD o DEV).")
    if raw == ENV_PROD and is_dev_folder:
        raise ValueError(
            f"Configurazione incoerente: ARCHIVIO_ENV=PROD su cartella dati di sviluppo ({p.data_root})."
        )
    if raw == ENV_DEV and is_exact_prod_folder:
        raise ValueError(
            f"Configurazione incoerente: ARCHIVIO_ENV=DEV sulla cartella dati di produzione ({p.data_root})."
        )
    return raw


def ensure_data_dirs(paths: Optional[DataPaths] = None) -> DataPaths:
    """Crea in modo idempotente tutte le cartelle dati e backup necessarie."""
    p = paths or get_paths()
    p.data_root.mkdir(parents=True, exist_ok=True)
    p.archive_dir.mkdir(parents=True, exist_ok=True)
    p.backup_dir.mkdir(parents=True, exist_ok=True)
    p.rules_backup_dir.mkdir(parents=True, exist_ok=True)
    return p
