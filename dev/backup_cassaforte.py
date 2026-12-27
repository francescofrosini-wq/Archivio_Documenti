r"""Motore unico della Cassaforte di Ripetibilita 100% (Dropbox Business + USB/SSD + NAS).

Crea e mantiene la struttura standard a 7 cartelle `_ARCHIVIO_SVILUPPO_PROGETTO`:
  00_KIT_EMERGENZA_PC              - Script ripristino e manuale aggiornati
  01_SOFTWARE_TERZE_PARTI_OFFLINE  - Installer offline congelati (Python, Git, Node, Inno, VS Code, VC++)
  02_LIBRERIE_PYTHON_WHEELHOUSE    - Pacchetti .whl esatti (app + dev) per ricostruire .venv senza Internet
  03_CODICE_SORGENTE_BUNDLE        - .bundle Git verificati (CORRENTE + STORICO_RELEASE) di tutti i progetti in C:\Sviluppo
  04_RELEASE_COMPILATE             - Installer .exe compilati + impronte SHA256SUMS.txt
  05_DATI_SYNC_SNAPSHOT            - Fotografie dati aziendali Sync + PDF reali di collaudo
  06_CASSAFORTE_SEGRETI_CIFRATA    - SOLO archivi cifrati AES-256 (.kdbx / .7z cifrato)

Uso:
  python dev/backup_cassaforte.py --serale
  python dev/backup_cassaforte.py --completo --dest "E:\\Backup" [--sync-src "..."] [--with-wheels]
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from datetime import datetime
from pathlib import Path
from typing import List, Optional

PROJECT_ROOT = Path(__file__).resolve().parent.parent
SVILUPPO_ROOT = PROJECT_ROOT.parent
KIT_DIR = PROJECT_ROOT / "dev" / "kit_emergenza_pc"
VERSION_FILE = PROJECT_ROOT / "backend" / "version.py"
VAULT_FOLDER_NAME = "_ARCHIVIO_SVILUPPO_PROGETTO"
COLLAUDO_REALI_DIR = Path(r"C:\Collaudo_Archivio_Kit\reali")
LOCAL_CFG_PATH = Path(os.environ.get("LOCALAPPDATA") or str(Path.home())) / "ArchivioDocumentiPro" / "cassaforte_config.json"


def read_app_version() -> str:
    if not VERSION_FILE.exists():
        return "0.0.0"
    m = re.search(r'APP_VERSION\s*=\s*["\']([^"\']+)["\']', VERSION_FILE.read_text(encoding="utf-8"))
    return m.group(1) if m else "0.0.0"


def find_git_exe() -> str:
    found = shutil.which("git")
    if found:
        return found
    std = Path(r"C:\Program Files\Git\cmd\git.exe")
    return str(std) if std.exists() else ""


def detect_dropbox_root() -> Optional[Path]:
    """Rileva la radice Dropbox Business (prioritaria) o Personal da info.json."""
    for env_key in ("LOCALAPPDATA", "APPDATA"):
        base = os.environ.get(env_key, "")
        if not base:
            continue
        info_path = Path(base) / "Dropbox" / "info.json"
        if not info_path.exists():
            continue
        try:
            data = json.loads(info_path.read_text(encoding="utf-8"))
            for tier in ("business", "personal"):
                p = (data.get(tier) or {}).get("path")
                if p and Path(p).exists():
                    return Path(p)
        except Exception:
            continue
    return None


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def write_sha256sums(folder: Path) -> int:
    """Calcola SHA256SUMS.txt per tutti i file regolari dentro `folder` (non ricorsivo)."""
    lines: List[str] = []
    for item in sorted(folder.iterdir(), key=lambda p: p.name.lower()):
        if item.is_file() and item.name != "SHA256SUMS.txt":
            lines.append(f"{sha256_file(item)}  {item.name}")
    if lines:
        (folder / "SHA256SUMS.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return len(lines)


def ensure_vault_skeleton(vault_root: Path) -> None:
    """Crea le 7 cartelle standard e i promemoria di sicurezza (senza mai sovrascrivere file utente)."""
    subdirs = [
        "00_KIT_EMERGENZA_PC",
        "01_SOFTWARE_TERZE_PARTI_OFFLINE/POOL",
        "01_SOFTWARE_TERZE_PARTI_OFFLINE/MANIFEST_RELEASE",
        "02_LIBRERIE_PYTHON_WHEELHOUSE/POOL_WHL",
        "02_LIBRERIE_PYTHON_WHEELHOUSE/MANIFEST_RELEASE",
        "03_CODICE_SORGENTE_BUNDLE/CORRENTE",
        "03_CODICE_SORGENTE_BUNDLE/STORICO_RELEASE",
        "04_RELEASE_COMPILATE",
        "05_DATI_SYNC_SNAPSHOT",
        "06_CASSAFORTE_SEGRETI_CIFRATA",
    ]
    for rel in subdirs:
        (vault_root / rel).mkdir(parents=True, exist_ok=True)

    sw_readme = vault_root / "01_SOFTWARE_TERZE_PARTI_OFFLINE" / "LEGGIMI_INSTALLER_OFFLINE.txt"
    if not sw_readme.exists():
        sw_readme.write_text(
            "Salva in questa cartella gli installer ufficiali offline congelati per ricostruire un PC a Wi-Fi spento:\n"
            "  1. Python 3.14.x (python-3.14.x-amd64.exe)\n"
            "  2. Git per Windows (Git-x.xx.x-64-bit.exe)\n"
            "  3. Node.js LTS (node-vXX.XX.X-x64.msi)\n"
            "  4. Inno Setup 6 (innosetup-6.x.x.exe)\n"
            "  5. Visual Studio Code (VSCodeUserSetup-x64-x.xx.x.exe)\n"
            "  6. Microsoft Visual C++ Redistributable 2015-2022 x64 (vc_redist.x64.exe)\n"
            "  7. Opzionale: KeePassXC (.msi) + estensioni VS Code (.vsix) in sottocartella vscode_extensions\\\n",
            encoding="utf-8",
        )

    sec_readme = vault_root / "06_CASSAFORTE_SEGRETI_CIFRATA" / "LEGGIMI_SEGRETI_SOLO_CIFRATI.txt"
    if not sec_readme.exists():
        sec_readme.write_text(
            "REGOLA ASSOLUTA DI SICUREZZA:\n"
            "NON salvare MAI file di testo, password, API Key, certificati o chiavi private in chiaro in questa cartella.\n"
            "Qui possono entrare SOLO archivi cifrati AES-256:\n"
            "  - Database KeePassXC (.kdbx) protetto da password master forte, oppure\n"
            "  - Archivio 7-Zip (.7z) cifrato AES-256 con nomi file cifrati.\n"
            "Cosa conservare dentro la cassaforte cifrata (e in copia cartacea per i codici 2FA):\n"
            "  - Codici di recupero 2FA (RoboForm, Google, GitHub, Dropbox Business, futuro Paddle/Keygen)\n"
            "  - Futura chiave privata Ed25519 delle licenze (COM-05) e dati certificato Code Signing\n",
            encoding="utf-8",
        )


def list_sviluppo_repos() -> List[Path]:
    """Individua tutti i repository Git presenti in C:\\Sviluppo (es. Archivio_Documenti + Archivio_BackOffice)."""
    repos: List[Path] = []
    if SVILUPPO_ROOT.exists():
        for child in sorted(SVILUPPO_ROOT.iterdir(), key=lambda p: p.name.lower()):
            if child.is_dir() and (child / ".git").exists():
                repos.append(child)
    if PROJECT_ROOT not in repos and (PROJECT_ROOT / ".git").exists():
        repos.insert(0, PROJECT_ROOT)
    return repos


def create_verified_bundle(git_exe: str, repo: Path, dest_file: Path) -> bool:
    """Genera un .bundle in %TEMP%, lo verifica con `git bundle verify`, poi copia atomicamente su destinazione."""
    with tempfile.TemporaryDirectory(prefix="archivio_bundle_") as tmp_dir:
        tmp_bundle = Path(tmp_dir) / dest_file.name
        proc = subprocess.run(
            [git_exe, "-C", str(repo), "bundle", "create", str(tmp_bundle), "--all"],
            capture_output=True,
            text=True,
        )
        if proc.returncode != 0 or not tmp_bundle.exists():
            print(f"[AVVISO] Impossibile creare bundle per {repo.name}: {(proc.stderr or '').strip()}")
            return False

        ver = subprocess.run(
            [git_exe, "-C", str(repo), "bundle", "verify", str(tmp_bundle)],
            capture_output=True,
            text=True,
        )
        if ver.returncode != 0:
            print(f"[ERRORE] Verifica integrita bundle fallita per {repo.name}!")
            return False

        dest_file.parent.mkdir(parents=True, exist_ok=True)
        tmp_dst = dest_file.with_suffix(".bundle.tmp")
        shutil.copy2(tmp_bundle, tmp_dst)
        os.replace(tmp_dst, dest_file)
        return True


def sync_kit_folder(vault_root: Path) -> None:
    if not KIT_DIR.exists():
        return
    dst = vault_root / "00_KIT_EMERGENZA_PC"
    dst.mkdir(parents=True, exist_ok=True)
    for item in KIT_DIR.iterdir():
        if item.is_file():
            shutil.copy2(item, dst / item.name)


def copy_releases(vault_root: Path) -> int:
    dist_dir = PROJECT_ROOT / "dist"
    if not dist_dir.exists():
        return 0
    dst = vault_root / "04_RELEASE_COMPILATE"
    dst.mkdir(parents=True, exist_ok=True)
    copied = 0
    for exe in sorted(dist_dir.glob("Setup_*.exe")):
        shutil.copy2(exe, dst / exe.name)
        copied += 1
    if copied:
        write_sha256sums(dst)
    return copied


INSTALLER_EXTS = {".exe", ".msi", ".msix", ".msixbundle", ".zip"}


def _slot_has_installer(slot_dir: Path) -> List[Path]:
    if not slot_dir.exists():
        return []
    return sorted(
        p for p in slot_dir.iterdir()
        if p.is_file() and p.suffix.lower() in INSTALLER_EXTS
    )


def _load_tracked_software_targets() -> List[dict]:
    """Legge le versioni esatte da dev/ambiente_versioni.json + prerequisito VC++ x64."""
    env_file = PROJECT_ROOT / "dev" / "ambiente_versioni.json"
    targets: List[dict] = []
    seen_ids: set[str] = set()
    if env_file.exists():
        try:
            data = json.loads(env_file.read_text(encoding="utf-8"))
            for key, item in (data.get("software") or {}).items():
                wid = str(item.get("winget_id") or "").strip()
                if not wid or wid in seen_ids:
                    continue
                seen_ids.add(wid)
                targets.append({
                    "key": key,
                    "label": str(item.get("label") or key),
                    "winget_id": wid,
                    "version": str(item.get("version") or "").strip(),
                })
        except Exception:
            pass
    if "Microsoft.VCRedist.2015+.x64" not in seen_ids:
        targets.append({
            "key": "vcredist_x64",
            "label": "Microsoft VC++ Redistributable x64",
            "winget_id": "Microsoft.VCRedist.2015+.x64",
            "version": "2015-2022",
        })
    return targets


def sync_software_pool(vault_root: Path, version_tag: str, stamp: str, allow_download: bool) -> dict:
    """POOL deduplicato installer: salva ogni <programma>__<versione> 1 sola volta + ricetta per release."""
    sw_root = vault_root / "01_SOFTWARE_TERZE_PARTI_OFFLINE"
    pool_root = sw_root / "POOL"
    man_root = sw_root / "MANIFEST_RELEASE"
    pool_root.mkdir(parents=True, exist_ok=True)
    man_root.mkdir(parents=True, exist_ok=True)

    winget_exe = shutil.which("winget") if allow_download else None
    targets = _load_tracked_software_targets()
    recipe_items: List[dict] = []
    reused = downloaded = missing = 0

    for item in targets:
        wid = item["winget_id"]
        ver = item["version"] or "latest"
        safe_ver = re.sub(r"[^0-9A-Za-z._-]", "_", ver)
        slot_name = f"{wid}__{safe_ver}"
        slot_dir = pool_root / slot_name
        existing = _slot_has_installer(slot_dir)

        if existing:
            reused += 1
            status = "IN_POOL_RIUSATO"
        elif allow_download and winget_exe:
            slot_dir.mkdir(parents=True, exist_ok=True)
            print(f"   [SCARICO NUOVO] {item['label']} ({ver}) -> POOL\\{slot_name}")
            cmd = [
                winget_exe, "download", "--id", wid, "--exact",
                "--download-directory", str(slot_dir),
                "--accept-package-agreements", "--accept-source-agreements",
            ]
            proc = subprocess.run(cmd, capture_output=True, text=True)
            existing = _slot_has_installer(slot_dir)
            if proc.returncode == 0 and existing:
                write_sha256sums(slot_dir)
                downloaded += 1
                status = "SCARICATO_ORA"
            else:
                missing += 1
                status = "DA_SCARICARE_MANUALE"
                print(f"   [AVVISO] {item['label']}: winget download non riuscito (salva manualmente in POOL\\{slot_name}).")
        else:
            missing += 1
            status = "NON_SCARICATO"

        recipe_items.append({
            "label": item["label"],
            "winget_id": wid,
            "version": ver,
            "pool_slot": f"POOL/{slot_name}",
            "files": [{"name": f.name, "sha256": sha256_file(f)} for f in existing],
            "status": status,
        })

    recipe = {
        "app_version": version_tag,
        "timestamp": stamp,
        "reused_from_pool": reused,
        "downloaded_new": downloaded,
        "missing": missing,
        "software": recipe_items,
    }
    recipe_path = man_root / f"{version_tag}_{stamp}.json"
    recipe_path.write_text(json.dumps(recipe, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return recipe


def download_wheelhouse(vault_root: Path, version_tag: str, stamp: str) -> bool:
    """POOL_WHL deduplicato condiviso tra tutte le release + copia lockfile esatti per versione."""
    venv_py = PROJECT_ROOT / ".venv" / "Scripts" / "python.exe"
    py_exe = str(venv_py) if venv_py.exists() else sys.executable
    wh_base = vault_root / "02_LIBRERIE_PYTHON_WHEELHOUSE"
    pool_whl = wh_base / "POOL_WHL"
    rel_man = wh_base / "MANIFEST_RELEASE" / f"{version_tag}_{stamp}"
    pool_whl.mkdir(parents=True, exist_ok=True)
    rel_man.mkdir(parents=True, exist_ok=True)

    lock_files = [
        ("app", PROJECT_ROOT / "requirements.lock.txt"),
        ("dev", PROJECT_ROOT / "dev" / "requirements-dev.lock.txt"),
    ]
    before_files = {p.name for p in pool_whl.iterdir() if p.is_file() and p.name != "SHA256SUMS.txt"}
    all_ok = True
    for label, req_file in lock_files:
        if not req_file.exists():
            continue
        shutil.copy2(req_file, rel_man / req_file.name)
        print(f"[INFO] Aggiornamento POOL_WHL deduplicato ({label}) da {req_file.name} ...")
        proc = subprocess.run(
            [py_exe, "-m", "pip", "download", "-r", str(req_file), "-d", str(pool_whl), "--quiet"],
            capture_output=True,
            text=True,
        )
        if proc.returncode != 0:
            print(f"[AVVISO] Download wheelhouse {label} incompleto: {(proc.stderr or '').strip()[:200]}")
            all_ok = False
    after_files = {p.name for p in pool_whl.iterdir() if p.is_file() and p.name != "SHA256SUMS.txt"}
    added = len(after_files - before_files)
    cnt = write_sha256sums(pool_whl)
    print(f"[OK] POOL_WHL unico: {cnt} pacchetti totali ({added} nuovi, {len(before_files)} gia' presenti senza duplicati).")
    return all_ok


def push_secondary_git_mirrors(git_exe: str, repos: List[Path]) -> None:
    """Se esiste un secondo remote specchio (`backup` o `gitlab`), fa push silenzioso per doppia tutela cloud."""
    for repo in repos:
        proc = subprocess.run([git_exe, "-C", str(repo), "remote"], capture_output=True, text=True)
        remotes = {r.strip() for r in (proc.stdout or "").splitlines() if r.strip()}
        for mirror in ("backup", "gitlab", "mirror"):
            if mirror in remotes:
                print(f"[INFO] Push su 2o specchio Git '{mirror}' per {repo.name} ...")
                res = subprocess.run([git_exe, "-C", str(repo), "push", mirror, "--all"], capture_output=True, text=True)
                if res.returncode == 0:
                    subprocess.run([git_exe, "-C", str(repo), "push", mirror, "--tags"], capture_output=True, text=True)
                    print(f"[OK] 2o specchio '{mirror}' aggiornato per {repo.name}.")
                else:
                    print(f"[AVVISO] Push su '{mirror}' non riuscito ({repo.name}): {(res.stderr or '').strip()[:140]}")


def load_saved_dropbox_root() -> Optional[Path]:
    """Legge il percorso Dropbox memorizzato localmente per questo PC (fuori da Git)."""
    if not LOCAL_CFG_PATH.exists():
        return None
    try:
        data = json.loads(LOCAL_CFG_PATH.read_text(encoding="utf-8"))
        raw = str(data.get("dropbox_vault_root") or "").strip()
        if raw and Path(raw).exists():
            return Path(raw)
    except Exception:
        return None
    return None


def save_dropbox_root(path: Path) -> Path:
    """Memorizza il percorso Dropbox scelto dall'utente per questo specifico PC."""
    LOCAL_CFG_PATH.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "dropbox_vault_root": str(path),
        "updated_at": datetime.now().isoformat(timespec="seconds"),
    }
    LOCAL_CFG_PATH.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return LOCAL_CFG_PATH


def resolve_dropbox_root() -> tuple[Optional[Path], str]:
    """Priorita: 1) percorso memorizzato sul PC, 2) rilevamento automatico info.json Dropbox."""
    saved = load_saved_dropbox_root()
    if saved:
        return saved, "memorizzato su questo PC"
    detected = detect_dropbox_root()
    if detected:
        return detected, "rilevato da Dropbox info.json"
    return None, "non rilevato"


def run_serale(custom_dropbox: str = "") -> int:
    if custom_dropbox:
        dbx, src_lbl = Path(custom_dropbox), "passato manualmente"
    else:
        dbx, src_lbl = resolve_dropbox_root()
    if not dbx or not dbx.exists():
        print("[AVVISO] Cartella Dropbox Business non trovata: imposta il percorso in 03_backup_emergenza.bat [5].")
        return 0

    git_exe = find_git_exe()
    if not git_exe:
        print("[AVVISO] Git non trovato: aggiornamento bundle serale saltato.")
        return 0

    vault = dbx if dbx.name == VAULT_FOLDER_NAME else (dbx / VAULT_FOLDER_NAME)
    ensure_vault_skeleton(vault)
    sync_kit_folder(vault)

    repos = list_sviluppo_repos()
    curr_dir = vault / "03_CODICE_SORGENTE_BUNDLE" / "CORRENTE"
    ok_count = 0
    for repo in repos:
        dst = curr_dir / f"{repo.name}_latest.bundle"
        if create_verified_bundle(git_exe, repo, dst):
            ok_count += 1
    write_sha256sums(curr_dir)
    copy_releases(vault)
    push_secondary_git_mirrors(git_exe, repos)
    print(f"[OK] Cassaforte Dropbox serale aggiornata ({ok_count}/{len(repos)} repo | {src_lbl}: {vault}).")
    return 0


def run_completo(dest_base: Path, sync_src: str, with_wheels: bool, with_installers: bool = False) -> int:
    git_exe = find_git_exe()
    app_ver = f"v{read_app_version()}"
    stamp = datetime.now().strftime("%Y-%m-%d_%H%M")
    vault = dest_base if dest_base.name == VAULT_FOLDER_NAME else (dest_base / VAULT_FOLDER_NAME)

    ensure_vault_skeleton(vault)
    sync_kit_folder(vault)
    print(f"[1/6] Kit emergenza sincronizzato in {vault / '00_KIT_EMERGENZA_PC'}")

    repos = list_sviluppo_repos()
    if git_exe:
        curr_dir = vault / "03_CODICE_SORGENTE_BUNDLE" / "CORRENTE"
        hist_dir = vault / "03_CODICE_SORGENTE_BUNDLE" / "STORICO_RELEASE" / f"{app_ver}_{stamp}"
        hist_dir.mkdir(parents=True, exist_ok=True)
        ok_cnt = 0
        for repo in repos:
            if create_verified_bundle(git_exe, repo, curr_dir / f"{repo.name}_latest.bundle"):
                shutil.copy2(curr_dir / f"{repo.name}_latest.bundle", hist_dir / f"{repo.name}_{app_ver}.bundle")
                ok_cnt += 1
        write_sha256sums(curr_dir)
        write_sha256sums(hist_dir)
        print(f"[2/6] Bundle Git verificati: {ok_cnt}/{len(repos)} progetti salvati (CORRENTE + STORICO {app_ver}_{stamp}).")
    else:
        print("[2/6] [AVVISO] Git non trovato: bundle codice saltati.")

    rel_cnt = copy_releases(vault)
    print(f"[3/6] Release compilate (.exe): {rel_cnt} file copiati con SHA256SUMS.txt.")

    sw_rec = sync_software_pool(vault, app_ver, stamp, allow_download=with_installers)
    print(
        f"[4/6] POOL Software terze parti (senza duplicati): {sw_rec['reused_from_pool']} gia' in pool, "
        f"{sw_rec['downloaded_new']} nuovi scaricati, {sw_rec['missing']} mancanti (ricetta {app_ver}_{stamp}.json)."
    )

    if with_wheels:
        download_wheelhouse(vault, app_ver, stamp)
    else:
        print("[5/6] POOL_WHL .whl saltata (usa --with-wheels per congelare i pacchetti Python offline).")

    snap_dir = vault / "05_DATI_SYNC_SNAPSHOT" / f"Snapshot_{stamp}"
    copied_any_data = False
    if sync_src and Path(sync_src).exists():
        shutil.copytree(Path(sync_src), snap_dir / "Dati_Sync_Aziendali", dirs_exist_ok=True)
        copied_any_data = True
    if COLLAUDO_REALI_DIR.exists():
        try:
            shutil.copytree(COLLAUDO_REALI_DIR, snap_dir / "Collaudo_Reali", dirs_exist_ok=True)
            copied_any_data = True
        except (OSError, shutil.Error) as exc:
            print(f"[AVVISO] Copia Collaudo_Reali saltata: {exc}")
    if copied_any_data:
        print(f"[6/6] Dati operativi Sync + Collaudo reali salvati in {snap_dir}")
    else:
        print("[6/6] Nessun dato Sync/Collaudo reale aggiuntivo da copiare.")

    print(f"\n[OK] CASSAFORTE COMPLETA AGGIORNATA: {vault}")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Gestore Cassaforte di Ripetibilita 100% (Dropbox/USB/NAS).")
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--serale", action="store_true", help="Aggiornamento rapido serale su Dropbox Business")
    mode.add_argument("--completo", action="store_true", help="Congelamento completo su Dropbox, USB o NAS")
    mode.add_argument("--mostra-dropbox", action="store_true", help="Stampa il percorso Dropbox attivo su questo PC")
    mode.add_argument("--salva-dropbox", default="", help="Memorizza il percorso Dropbox Business per questo PC")
    parser.add_argument("--dest", default="", help="Cartella destinazione (per --completo o override Dropbox)")
    parser.add_argument("--sync-src", default="", help="Percorso cartella Sync aziendale da fotografare")
    parser.add_argument("--with-wheels", action="store_true", help="Aggiorna il POOL_WHL offline (app + dev)")
    parser.add_argument("--with-installers", action="store_true", help="Scarica nel POOL solo gli installer mancanti/aggiornati via winget")
    args = parser.parse_args()

    if args.mostra_dropbox:
        dbx, _ = resolve_dropbox_root()
        if dbx:
            print(str(dbx))
        return 0

    if args.salva_dropbox:
        p = Path(args.salva_dropbox.strip().strip('"'))
        if not p.exists():
            print(f"[ERRORE] Percorso non trovato: {p}")
            return 1
        cfg_file = save_dropbox_root(p)
        print(f"[OK] Percorso Dropbox memorizzato per questo PC: {p} ({cfg_file})")
        return 0

    if args.serale:
        return run_serale(custom_dropbox=args.dest)
    if args.dest:
        dest = Path(args.dest)
    else:
        dest, _ = resolve_dropbox_root()
    if not dest:
        print("[ERRORE] Specifica --dest oppure memorizza il percorso Dropbox con 03_backup_emergenza.bat [5].")
        return 1
    return run_completo(dest, sync_src=args.sync_src, with_wheels=args.with_wheels, with_installers=args.with_installers)


if __name__ == "__main__":
    raise SystemExit(main())
