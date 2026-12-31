"""Migrazione una-tantum dal Sync legacy in chiaro al nuovo Sync 2 PC Cifrato (Zero-Knowledge).

Regole di sicurezza:
- gira in modalità ``--dry-run`` di default (sola lettura assoluta);
- scrive solo con ``--write`` esplicito verso una cartella target vuota e separata;
- non modifica mai la cartella sorgente legacy né il DB live locale;
- le passphrase non si passano da riga di comando (solo prompt nascosto ``getpass``).

Esempi:
  python dev/migrate_legacy_sync.py --source "C:\\Dropbox\\DB_CONDIVISO_ARCHIVIO_DOCUMENTI\\TEST_DEV" --target "C:\\Dropbox\\SyncApps\\ArchivioDocumentiPro\\DEV" --env DEV
  python dev/migrate_legacy_sync.py --source "..." --target "..." --env DEV --kdf-mode RECOVERY_KEY_256 --write
"""

from __future__ import annotations

import argparse
import getpass
import json
import shutil
import sqlite3
import sys
import tempfile
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from backend.config import (  # noqa: E402
    APP_ID,
    ENV_DEV,
    ENV_PROD,
    PROJECT_ROOT as APP_PROJECT_ROOT,
    SYNC_DB_FILENAME,
    SYNC_MANIFEST_FILENAME,
    DataPaths,
    ensure_data_dirs,
    get_paths,
    set_paths,
)
from backend.storage import database as db  # noqa: E402
from backend.storage.file_archive import compute_file_sha256  # noqa: E402
from backend.storage.sync.crypto import (  # noqa: E402
    KDF_MODE_ARGON2ID,
    KDF_MODE_RECOVERY,
    SyncCryptoError,
    VaultValidationError,
    create_vault,
)
from backend.storage.sync.manager import export_encrypted_snapshot  # noqa: E402
from backend.storage.sync.transport import FolderTransport, TransportError  # noqa: E402

ARCHIVE_EXTS = {".pdf", ".xml", ".p7m"}


class MigrationError(RuntimeError):
    """Errore bloccante durante verifica o migrazione dal Sync legacy."""


@dataclass(frozen=True)
class LegacyInspection:
    source_dir: Path
    db_path: Path
    db_size_bytes: int
    db_sha256: str
    manifest_present: bool
    manifest_checksum_ok: Optional[bool]
    integrity_ok: bool
    documents_count: int
    archive_files: Tuple[Path, ...]
    archive_total_bytes: int
    missing_archive_refs: Tuple[str, ...]


_TARGET_RESERVED_ENTRIES = (
    "sync_vault.json",
    "sync_manifest.json",
    "sync_snapshot.enc",
    "blobs",
    "history",
)


def _find_target_artifacts(target_dir: Path) -> List[str]:
    if not target_dir.exists() or not target_dir.is_dir():
        return []
    return [name for name in _TARGET_RESERVED_ENTRIES if (target_dir / name).exists()]


def _cleanup_target_artifacts(target_dir: Path) -> None:
    """Rimuove tutti gli artefatti cifrati creati da una migrazione fallita o interrotta."""
    if not target_dir.exists() or not target_dir.is_dir():
        return
    for name in ("sync_vault.json", "sync_manifest.json", "sync_snapshot.enc"):
        try:
            (target_dir / name).unlink(missing_ok=True)
        except OSError:
            pass
    for dirname in ("blobs", "history"):
        d = target_dir / dirname
        if d.exists():
            shutil.rmtree(d, ignore_errors=True)
    for tmp_entry in target_dir.iterdir():
        if tmp_entry.is_file() and tmp_entry.name.startswith(".") and ".tmp" in tmp_entry.name:
            try:
                tmp_entry.unlink(missing_ok=True)
            except OSError:
                pass


def _is_link_or_junction(path: Path) -> bool:
    """Rileva symlink POSIX/Windows e junction NTFS (Python 3.12+: is_junction())."""
    try:
        return path.is_symlink() or (hasattr(path, "is_junction") and path.is_junction())
    except OSError:
        return True


def _ensure_no_legacy_wal(source_dir: Path) -> None:
    for sidecar_suffix in ("-wal", "-journal"):
        sidecar = source_dir / f"{SYNC_DB_FILENAME}{sidecar_suffix}"
        if sidecar.exists() and sidecar.stat().st_size > 0:
            raise MigrationError(
                f"Trovato file SQLite temporaneo non consolidato ({sidecar.name}) nella sorgente legacy. "
                "Chiudi l'app e riesegui un export legacy pulito prima di migrare."
            )


def _extract_rel_archive_path(raw_pdf_path: str) -> str:
    norm = str(raw_pdf_path or "").strip().replace("\\", "/")
    if not norm:
        return ""
    lower = norm.lower()
    marker = "/archivio_documenti/"
    idx = lower.rfind(marker)
    if idx != -1:
        return norm[idx + len(marker) :].strip("/")
    if lower.startswith("archivio_documenti/"):
        return norm[len("archivio_documenti/") :].strip("/")
    if not norm.startswith("/") and ":" not in norm[:3]:
        return norm.lstrip("/")
    return ""


def _paths_overlap(a: Path, b: Path) -> bool:
    ra, rb = a.resolve(), b.resolve()
    return ra == rb or ra.is_relative_to(rb) or rb.is_relative_to(ra)


def validate_migration_paths(
    source_dir: Path,
    target_dir: Path,
    *,
    env: str,
    live_data_root: Optional[Path] = None,
) -> None:
    """Verifica anti-sovrapposizione e coerenza PROD/DEV prima di qualsiasi lettura/scrittura."""
    env_u = str(env or "").strip().upper()
    if env_u not in (ENV_PROD, ENV_DEV):
        raise MigrationError(f"Ambiente non valido: {env!r} (atteso PROD o DEV).")

    if _is_link_or_junction(source_dir):
        raise MigrationError(f"Cartella sorgente legacy non valida (symlink/junction non consentito): {source_dir}")
    if not source_dir.exists() or not source_dir.is_dir():
        raise MigrationError(f"Cartella sorgente legacy non trovata: {source_dir}")
    if _is_link_or_junction(target_dir):
        raise MigrationError(f"Cartella target non valida (symlink/junction non consentito): {target_dir}")
    if target_dir.exists() and not target_dir.is_dir():
        raise MigrationError(f"La destinazione target esiste ma è un file, non una cartella: {target_dir}")

    if _paths_overlap(source_dir, target_dir):
        raise MigrationError("La cartella target cifrata non può sovrapporsi alla cartella sorgente legacy.")
    if _paths_overlap(target_dir, APP_PROJECT_ROOT):
        raise MigrationError("La cartella target cifrata non può coincidere con o trovarsi nel codice sorgente.")

    active_root = live_data_root or get_paths().data_root
    if _paths_overlap(target_dir, active_root):
        raise MigrationError("La cartella target cifrata non può sovrapporsi alla cartella dati locale.")

    target_name_u = target_dir.name.strip().upper()
    source_name_u = source_dir.name.strip().upper()
    if env_u == ENV_PROD and (target_name_u == "DEV" or target_name_u.endswith("_DEV")):
        raise MigrationError(f"Incrocio bloccato: --env PROD su cartella target di sviluppo ({target_dir}).")
    if env_u == ENV_DEV and target_name_u == "PROD":
        raise MigrationError(f"Incrocio bloccato: --env DEV su cartella target PROD ({target_dir}).")
    if env_u == ENV_PROD and ("TEST_DEV" in source_name_u or source_name_u == "DEV"):
        raise MigrationError(f"Incrocio bloccato: --env PROD su sorgente legacy di sviluppo ({source_dir}).")


def inspect_legacy_source(source_dir: Path) -> LegacyInspection:
    """Ispeziona in sola lettura la cartella Sync legacy (DB, manifest, integrità SQLite e allegati)."""
    if _is_link_or_junction(source_dir):
        raise MigrationError(f"Cartella sorgente legacy non valida (symlink/junction non consentito): {source_dir}")
    db_file = source_dir / SYNC_DB_FILENAME
    if _is_link_or_junction(db_file):
        raise MigrationError(f"DB legacy non valido (symlink/junction non consentito): {db_file}")
    if not db_file.exists() or not db_file.is_file():
        raise MigrationError(f"DB legacy mancante: {db_file}")
    _ensure_no_legacy_wal(source_dir)

    db_size = db_file.stat().st_size
    if db_size <= 0:
        raise MigrationError(f"DB legacy vuoto: {db_file}")
    db_sha = compute_file_sha256(db_file).lower()

    manifest_file = source_dir / SYNC_MANIFEST_FILENAME
    if _is_link_or_junction(manifest_file):
        raise MigrationError(f"Manifest legacy non valido (symlink/junction non consentito): {manifest_file}")
    manifest_present = manifest_file.exists() and manifest_file.is_file()
    manifest_ok: Optional[bool] = None
    if manifest_present:
        try:
            manifest = json.loads(manifest_file.read_text(encoding="utf-8"))
        except Exception as exc:
            raise MigrationError(f"Manifest legacy illeggibile ({manifest_file}): {exc}") from exc
        exp_sha = str(manifest.get("db_sha256") or manifest.get("sha256") or "").strip().lower()
        if exp_sha:
            manifest_ok = exp_sha == db_sha
            if not manifest_ok:
                raise MigrationError("Checksum DB legacy diverso dal manifest (trasferimento cloud incompleto?).")

    # Copia temporanea in sola lettura per PRAGMA integrity_check senza creare WAL nella cartella Dropbox
    with tempfile.TemporaryDirectory(prefix="inspect_legacy_db_") as tmp_dir:
        tmp_db = Path(tmp_dir) / SYNC_DB_FILENAME
        shutil.copy2(db_file, tmp_db)
        conn = sqlite3.connect(str(tmp_db))
        try:
            row = conn.execute("PRAGMA integrity_check").fetchone()
            integrity_ok = bool(row and str(row[0]).lower() == "ok")
            if not integrity_ok:
                raise MigrationError(f"PRAGMA integrity_check fallito sul DB legacy: {row}")
            tables = {
                r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()
            }
            if "documenti" in tables:
                docs_count = int(conn.execute("SELECT COUNT(*) FROM documenti").fetchone()[0])
                pdf_refs = conn.execute(
                    "SELECT id, pdf_path FROM documenti WHERE COALESCE(pdf_path, '') != ''"
                ).fetchall()
            else:
                docs_count = 0
                pdf_refs = []
        finally:
            conn.close()

    arch_dir = source_dir / "archivio_documenti"
    if _is_link_or_junction(arch_dir):
        raise MigrationError(f"Cartella archivio_documenti legacy non valida (symlink/junction non consentito): {arch_dir}")
    files: List[Path] = []
    rel_index: set[str] = set()
    total_bytes = 0
    if arch_dir.exists() and arch_dir.is_dir():
        arch_root = arch_dir.resolve()
        for p in sorted(arch_dir.rglob("*")):
            if _is_link_or_junction(p):
                raise MigrationError(f"Symlink/junction non consentito nell'archivio legacy: {p}")
            if p.is_file() and p.suffix.lower() in ARCHIVE_EXTS:
                if not p.resolve().is_relative_to(arch_root):
                    raise MigrationError(f"Percorso fuori da archivio_documenti legacy non consentito: {p}")
                files.append(p)
                rel_index.add(p.relative_to(arch_dir).as_posix().lower())
                total_bytes += p.stat().st_size

    missing_refs: List[str] = []
    for doc_id, raw_pdf in pdf_refs:
        rel_ref = _extract_rel_archive_path(str(raw_pdf or "")).lower()
        if not rel_ref or rel_ref not in rel_index:
            missing_refs.append(f"Doc #{doc_id}: {raw_pdf}")

    return LegacyInspection(
        source_dir=source_dir,
        db_path=db_file,
        db_size_bytes=db_size,
        db_sha256=db_sha,
        manifest_present=manifest_present,
        manifest_checksum_ok=manifest_ok,
        integrity_ok=integrity_ok,
        documents_count=docs_count,
        archive_files=tuple(files),
        archive_total_bytes=total_bytes,
        missing_archive_refs=tuple(missing_refs),
    )


def run_migration(
    source_dir: Path,
    target_dir: Path,
    *,
    env: str,
    kdf_mode: str = KDF_MODE_RECOVERY,
    write: bool = False,
    secret_provider: Optional[Callable[[], str]] = None,
) -> Dict[str, Any]:
    """Esegue anteprima (``write=False``) o migrazione cifrata in cartella target vuota (``write=True``)."""
    env_u = str(env or "").strip().upper()
    mode_u = str(kdf_mode or KDF_MODE_RECOVERY).strip().upper()
    if mode_u not in (KDF_MODE_RECOVERY, KDF_MODE_ARGON2ID):
        raise MigrationError(f"Modalità KDF non valida: {kdf_mode!r}.")

    validate_migration_paths(source_dir, target_dir, env=env_u)
    info = inspect_legacy_source(source_dir)
    target_artifacts = _find_target_artifacts(target_dir)
    target_has_vault = "sync_vault.json" in target_artifacts
    target_is_empty = (not target_dir.exists()) or (target_dir.is_dir() and not any(target_dir.iterdir()))

    summary: Dict[str, Any] = {
        "mode": "WRITE" if write else "DRY_RUN",
        "env": env_u,
        "kdf_mode": mode_u,
        "source_dir": str(source_dir),
        "target_dir": str(target_dir),
        "documents_count": info.documents_count,
        "archive_files_count": len(info.archive_files),
        "archive_total_bytes": info.archive_total_bytes,
        "missing_archive_refs": list(info.missing_archive_refs),
        "db_size_bytes": info.db_size_bytes,
        "manifest_present": info.manifest_present,
        "manifest_checksum_ok": info.manifest_checksum_ok,
        "integrity_ok": info.integrity_ok,
        "target_has_vault": target_has_vault,
        "target_existing_artifacts": target_artifacts,
        "target_is_empty": target_is_empty,
    }
    if not write:
        return summary

    if target_artifacts:
        raise MigrationError(
            f"La cartella target non è pulita (presenti: {', '.join(target_artifacts)}). "
            "Scegli una cartella vuota per evitare sovrascritture o residui incrociati."
        )
    if not target_is_empty:
        raise MigrationError(
            f"La cartella target non è vuota ({target_dir}). "
            "Per sicurezza indica una cartella dedicata nuova o vuota."
        )

    secret_val: Optional[str] = None
    if mode_u == KDF_MODE_ARGON2ID:
        if secret_provider is None:
            raise MigrationError("Per ARGON2ID_V1 è richiesta una passphrase fornita in modo sicuro.")
        secret_val = secret_provider()
        if not secret_val:
            raise MigrationError("Passphrase vuota: migrazione annullata.")
    elif secret_provider is not None:
        provided = secret_provider().strip()
        secret_val = provided or None

    device_id = f"MIGRATE-{uuid.uuid4().hex[:8]}"
    transport = FolderTransport(target_dir, device_id=device_id)
    prev_paths = get_paths()

    with tempfile.TemporaryDirectory(prefix="migrate_enc_stage_") as stage_dir:
        stage_paths = DataPaths.from_root(Path(stage_dir) / f"ArchivioDocumentiPro_{env_u}")
        ensure_data_dirs(stage_paths)
        # Anti-TOCTOU (C-M3): verifica sidecar, symlink/junction e SHA-256 dopo eventuale prompt getpass e dopo copia in staging
        if _is_link_or_junction(source_dir):
            raise MigrationError(f"Cartella sorgente legacy non valida (symlink/junction non consentito): {source_dir}")
        _ensure_no_legacy_wal(source_dir)
        if _is_link_or_junction(info.db_path):
            raise MigrationError(f"DB legacy non valido (symlink/junction non consentito): {info.db_path}")
        shutil.copy2(info.db_path, stage_paths.db_path)
        copied_sha = compute_file_sha256(stage_paths.db_path).lower()
        current_src_sha = compute_file_sha256(info.db_path).lower()
        if copied_sha != info.db_sha256 or current_src_sha != info.db_sha256:
            raise MigrationError(
                "Il DB legacy è cambiato durante la preparazione della migrazione (TOCTOU). "
                "Attendi la fine della sincronizzazione cloud e riprova."
            )
        _ensure_no_legacy_wal(source_dir)
        manifest_file = source_dir / SYNC_MANIFEST_FILENAME
        if info.manifest_present:
            if not manifest_file.exists() or _is_link_or_junction(manifest_file):
                raise MigrationError("Manifest legacy rimosso o alterato durante la migrazione.")
            try:
                manifest_now = json.loads(manifest_file.read_text(encoding="utf-8"))
            except Exception as exc:
                raise MigrationError(f"Manifest legacy divenuto illeggibile durante la migrazione: {exc}") from exc
            exp_sha_now = str(manifest_now.get("db_sha256") or manifest_now.get("sha256") or "").strip().lower()
            if exp_sha_now and exp_sha_now != copied_sha:
                raise MigrationError("Checksum DB legacy non più coerente col manifest (TOCTOU).")

        legacy_arch = source_dir / "archivio_documenti"
        if _is_link_or_junction(legacy_arch):
            raise MigrationError(f"Cartella archivio_documenti legacy non valida (symlink/junction): {legacy_arch}")
        legacy_arch_root = legacy_arch.resolve() if legacy_arch.exists() else None
        checked_dirs: set[Path] = set()
        for src_file in info.archive_files:
            if _is_link_or_junction(src_file):
                raise MigrationError(f"Symlink/junction non consentito nell'archivio legacy: {src_file}")
            cur_dir = src_file.parent
            while cur_dir != legacy_arch and cur_dir != cur_dir.parent:
                if cur_dir not in checked_dirs:
                    if _is_link_or_junction(cur_dir):
                        raise MigrationError(f"Cartella intermedia non valida nell'archivio legacy (symlink/junction): {cur_dir}")
                    checked_dirs.add(cur_dir)
                cur_dir = cur_dir.parent
            if legacy_arch_root is not None and not src_file.resolve().is_relative_to(legacy_arch_root):
                raise MigrationError(f"Percorso fuori da archivio_documenti legacy non consentito: {src_file}")
            rel = src_file.relative_to(legacy_arch)
            dst = stage_paths.archive_dir / rel
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src_file, dst)

        set_paths(stage_paths)
        write_started = False
        try:
            db.init_db()
            # Ripulisce solo eventuali metadati legacy del PC sorgente prima del primo export cifrato
            db.set_setting("sync_folder", "")
            db.set_setting("sync_enc_folder", "")
            vault, vault_key, generated_rk = create_vault(
                app_id=APP_ID,
                env=env_u,
                kdf_mode=mode_u,
                secret_value=secret_val,
            )
            if _is_link_or_junction(target_dir):
                raise MigrationError(
                    f"Cartella destinazione non valida (symlink/junction rilevato durante la preparazione): {target_dir}"
                )
            if target_dir.exists() and any(target_dir.iterdir()):
                raise MigrationError(
                    f"Cartella destinazione non più vuota durante la preparazione (TOCTOU): {target_dir}"
                )
            target_dir.mkdir(parents=True, exist_ok=True)
            write_started = True
            transport.write_vault(vault)
            export_res = export_encrypted_snapshot(
                transport,
                vault_key,
                device_id=device_id,
                app_id=APP_ID,
                env=env_u,
                keep_history=10,
                force_on_conflict=False,
            )
            if not export_res.get("ok"):
                raise MigrationError(f"Export iniziale nel nuovo vault fallito: {export_res.get('message')}")
        except MigrationError:
            if write_started:
                _cleanup_target_artifacts(target_dir)
            raise
        except (VaultValidationError, SyncCryptoError, TransportError, sqlite3.Error, OSError) as exc:
            if write_started:
                _cleanup_target_artifacts(target_dir)
            raise MigrationError(f"Errore durante la creazione del vault cifrato: {exc}") from exc
        except BaseException:
            if write_started:
                _cleanup_target_artifacts(target_dir)
            raise
        finally:
            set_paths(prev_paths)

    summary.update(
        {
            "ok": True,
            "vault_id": vault["vault_id"],
            "snapshot_id": export_res.get("snapshot_id"),
            "revision": export_res.get("revision"),
            "uploaded_blobs": export_res.get("uploaded_blobs"),
            "export_missing_files": list(export_res.get("missing_files") or []),
            "recovery_key": generated_rk if mode_u == KDF_MODE_RECOVERY else None,
        }
    )
    return summary


def _prompt_passphrase() -> str:
    p1 = getpass.getpass("Inserisci passphrase (min. 20 caratteri): ")
    p2 = getpass.getpass("Conferma passphrase: ")
    if p1 != p2:
        raise MigrationError("Le due passphrase non coincidono.")
    return p1


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Migra in sicurezza uno snapshot Sync legacy in chiaro verso un nuovo vault cifrato (default: --dry-run)."
    )
    parser.add_argument("--source", required=True, help="Cartella sorgente Sync legacy (sola lettura).")
    parser.add_argument("--target", required=True, help="Cartella target vuota per il nuovo vault cifrato.")
    parser.add_argument("--env", required=True, choices=[ENV_DEV, ENV_PROD], help="Ambiente destinazione (DEV o PROD).")
    parser.add_argument(
        "--kdf-mode",
        default=KDF_MODE_RECOVERY,
        choices=[KDF_MODE_RECOVERY, KDF_MODE_ARGON2ID],
        help="Metodo chiave del nuovo vault (default: RECOVERY_KEY_256).",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Prova a secco (default anche se omesso): nessuna scrittura su disco.",
    )
    parser.add_argument(
        "--write",
        action="store_true",
        help="Esegue realmente la creazione del nuovo vault cifrato nella cartella target.",
    )
    return parser


def main(argv: Optional[List[str]] = None) -> int:
    parser = _build_parser()
    args = parser.parse_args(argv)
    if args.dry_run and args.write:
        print("[ERRORE] Non usare contemporaneamente --dry-run e --write.", file=sys.stderr)
        return 2

    do_write = bool(args.write)
    secret_cb = _prompt_passphrase if (do_write and args.kdf_mode == KDF_MODE_ARGON2ID) else None
    try:
        res = run_migration(
            Path(args.source),
            Path(args.target),
            env=args.env,
            kdf_mode=args.kdf_mode,
            write=do_write,
            secret_provider=secret_cb,
        )
    except MigrationError as exc:
        print(f"[ERRORE] {exc}", file=sys.stderr)
        return 1

    print(f"=== Migrazione Sync Legacy -> Cifrato ({res['mode']}) ===")
    print(f"Ambiente: {res['env']} | KDF: {res['kdf_mode']}")
    print(f"Sorgente (sola lettura): {res['source_dir']}")
    print(f"Destinazione cifrata:    {res['target_dir']}")
    print(
        f"DB legacy: {res['db_size_bytes']} byte | integrity_check={'OK' if res['integrity_ok'] else 'KO'} | "
        f"documenti={res['documents_count']}"
    )
    print(f"Allegati trovati: {res['archive_files_count']} ({res['archive_total_bytes']} byte)")
    missing = res.get("missing_archive_refs") or []
    if missing:
        print(f"[AVVISO] {len(missing)} riferimenti pdf_path nel DB legacy mancano in archivio_documenti/:")
        for item in missing[:5]:
            print(f"  - {item}")
    print(f"Manifest legacy presente: {res['manifest_present']} | checksum_ok={res['manifest_checksum_ok']}")
    print(f"Residui cifrati già presenti in target: {res['target_existing_artifacts'] or 'nessuno'}")

    if not do_write:
        print("[DRY-RUN] Nessun file scritto. Aggiungi --write solo dopo verifica ed esplicito AUTORIZZO.")
        return 0

    print(f"[OK] Vault creato: id={res['vault_id']} | rev=#{res['revision']} | blob={res['uploaded_blobs']}")
    export_missing = res.get("export_missing_files") or []
    if export_missing:
        print(f"[AVVISO] {len(export_missing)} allegati non inclusi nell'export cifrato (mancanti su disco):")
        for item in export_missing[:10]:
            print(f"  - {item}")
        if len(export_missing) > 10:
            print(f"  ... e altri {len(export_missing) - 10}.")
    if res.get("recovery_key"):
        print("\n[IMPORTANTE] Salva subito questa Recovery Key fuori dalla cartella cloud Sync (non verrà mostrata di nuovo):")
        print(f"  {res['recovery_key']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
