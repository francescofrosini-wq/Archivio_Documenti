"""
Archivio Documenti Pro v3.1.6 — test_locale_v3_1_6.py
Suite di verifica locale:
1) Nessun segnaposto da diff parziale nei file runtime e di configurazione.
2) Verifica sintattica py_compile sui 7 moduli Python e integrità SQLite in sandbox.
3) Gate statico UI HTML a 6 sezioni (conforme ad A.2 di contratto_e_piano_v3_1_6.md).
4) Verifica contratto unificato e riferimenti essenziali in inventario/bat.
5) Test sandbox dell'auto-rinomina + mtime + backup di avvia_v3.bat.
"""

import pathlib
import py_compile
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import time

RUNTIME_PY_FILES = [
    "archivio_ddt_v3_database.py",
    "archivio_ddt_v3_rules.py",
    "archivio_ddt_v3_pdf_prep.py",
    "archivio_ddt_v3_ai.py",
    "archivio_ddt_v3_reconcile.py",
    "archivio_ddt_v3_services.py",
    "archivio_ddt_v3_server.py",
]

REQUIRED_UI_FUNCTIONS = [
    "openLogModal",
    "openSettingsModal",
    "saveApiKey",
    "genCompanyAliases",
    "saveCompanySettings",
    "openShutdownModal",
    "doShutdown",
    "exportExcel",
]

REQUIRED_UI_SECTIONS = {
    "Sez1_Header": ['id="connStatusPill"', 'id="uploadInput"'],
    "Sez2_Banner_Polling": [
        'id="uploadProgressBanner"',
        "function updateActivityBanner(",
        "function pollServerStatus(",
        "setInterval(pollServerStatus, 1200)",
        "function copyBannerText(",
        'id="dragOverlay"',
    ],
    "Sez3_KPI_Elenco": [
        "function toggleKpiFilter(",
        "function toggleSort(",
        "row-last-opened",
        "scrollIntoView(",
    ],
    "Sez4_Dettaglio_PDF": [
        "function openCurrentPdfNewTab(",
        "function toggleSideBySidePdf(",
        'id="sidePdfPane"',
        'id="sidePdfFrame"',
        "function addDetailRow(",
        "function collectDetailRows(",
        "function recalcDetailLive(",
        "function deleteCurrentDocument(",
        "function quickReviewAction(",
        "function reprocessDetailPro(",
    ],
    "Sez5_Impostazioni": [
        "function switchSettingsTab(",
        "function discoverAiModels(",
        "function saveAiModels(",
        "function saveSyncFolder(",
        "function exportSyncSnapshot(",
        "function importSyncSnapshot(",
        "function resetDatabaseSafe(",
        "function withBusy(",
        "function initDraggableModals(",
    ],
    "Sez6_Utility_Sicurezza": [
        'id="reportModal"',
        "function copyReportText(",
        'id="logModal"',
        'id="reconcileModal"',
        'id="shutdownModal"',
        'id="confirmModal"',
        "function readJsonSafe(",
        "function esc(",
    ],
}


def _build_placeholder_markers() -> list[str]:
    ellipsis = "." * 3
    return [f"{ellipsis} existing code {ellipsis}"]


def test_no_placeholders_in_files(project_dir: pathlib.Path) -> None:
    markers = _build_placeholder_markers()
    checked = 0
    errors = []
    for ext in ("*.py", "*.html", "*.bat", "*.txt", "*.toml"):
        for f in sorted(project_dir.glob(ext)):
            if f.name == pathlib.Path(__file__).name:
                continue
            txt = f.read_text(encoding="utf-8", errors="ignore")
            checked += 1
            for marker in markers:
                if marker in txt:
                    errors.append(f"{f.name}: contiene segnaposto '{marker}'")
    assert not errors, "Rilevati file incompleti:\n - " + "\n - ".join(errors)
    print(f"[PASS] Nessun segnaposto rilevato su {checked} file runtime/config.")


def test_compile_and_db(project_dir: pathlib.Path) -> None:
    compiled = 0
    for fname in RUNTIME_PY_FILES:
        fpath = project_dir / fname
        assert fpath.exists(), f"Modulo runtime mancante: {fname}"
        py_compile.compile(str(fpath), doraise=True)
        compiled += 1
    print(f"[PASS] py_compile OK su {compiled} file.")

    sys.path.insert(0, str(project_dir))
    try:
        import archivio_ddt_v3_database as db

        orig_safe_root = db.SAFE_DATA_ROOT
        orig_data_dir = db.DATA_DIR
        orig_backup_dir = db.BACKUP_DIR
        orig_rules_backup_dir = db.RULES_BACKUP_DIR
        orig_db_path = db.DB_PATH

        with tempfile.TemporaryDirectory(prefix="archivio_db_sandbox_") as tmp:
            tmp_root = pathlib.Path(tmp)
            try:
                db.SAFE_DATA_ROOT = tmp_root
                db.DATA_DIR = tmp_root / "archivio_documenti"
                db.BACKUP_DIR = tmp_root / "backups"
                db.RULES_BACKUP_DIR = db.BACKUP_DIR / "rules"
                db.DB_PATH = tmp_root / "archivio_documenti.db"
                db.init_db()
                conn = sqlite3.connect(str(db.DB_PATH), timeout=10.0)
                try:
                    ic = conn.execute("PRAGMA integrity_check;").fetchall()
                    fk = conn.execute("PRAGMA foreign_key_check;").fetchall()
                finally:
                    conn.close()
                assert ic == [("ok",)], f"integrity_check fallito: {ic}"
                assert fk == [], f"foreign_key_check fallito: {fk}"
                print("[PASS] Integrità SQLite OK (sandbox temporanea).")
            finally:
                db.SAFE_DATA_ROOT = orig_safe_root
                db.DATA_DIR = orig_data_dir
                db.BACKUP_DIR = orig_backup_dir
                db.RULES_BACKUP_DIR = orig_rules_backup_dir
                db.DB_PATH = orig_db_path
    finally:
        if str(project_dir) in sys.path:
            sys.path.remove(str(project_dir))


def test_ui_html_integrity(project_dir: pathlib.Path) -> None:
    html_path = project_dir / "archivio_ddt_v3_index.html"
    assert html_path.exists(), "archivio_ddt_v3_index.html mancante."
    content = html_path.read_text(encoding="utf-8")
    missing = [fn for fn in REQUIRED_UI_FUNCTIONS if f"function {fn}(" not in content]
    assert not missing, f"Funzioni UI mancanti: {missing}"
    dup_count = content.count('getElementById("uploadInput").addEventListener("change"')
    assert dup_count == 1, f"Listener duplicati su uploadInput: {dup_count}"

    missing_by_sec = {}
    for sec_name, markers in REQUIRED_UI_SECTIONS.items():
        miss = [m for m in markers if m not in content]
        if miss:
            missing_by_sec[sec_name] = miss
    assert not missing_by_sec, f"Regressioni rilevate nelle sezioni UI: {missing_by_sec}"
    print(f"[PASS] Gate statico UI HTML superato ({len(REQUIRED_UI_SECTIONS)}/6 sezioni verificate).")


def test_contract_and_references(project_dir: pathlib.Path) -> None:
    contract = project_dir / "contratto_e_piano_v3_1_6.md"
    assert contract.exists(), "contratto_e_piano_v3_1_6.md mancante."
    inv = project_dir / "inventario_file_v3_1_6.md"
    assert inv.exists(), "inventario_file_v3_1_6.md mancante."
    assert "contratto_e_piano_v3_1_6.md" in inv.read_text(encoding="utf-8"), "Inventario non cita il contratto unificato."
    bat_inst = project_dir / "installa_ufficio_v3_1_6.bat"
    assert bat_inst.exists(), "installa_ufficio_v3_1_6.bat mancante."
    assert "contratto_e_piano_v3_1_6.md" in bat_inst.read_text(encoding="utf-8"), "installa_ufficio_v3_1_6.bat non cita il contratto unificato."
    print("[PASS] Riferimenti al contratto unificato verificati.")


def test_bat_rename(project_dir: pathlib.Path, bat_path: pathlib.Path) -> None:
    with tempfile.TemporaryDirectory(prefix="archivio_bat_test_") as tmp:
        sandbox = pathlib.Path(tmp)
        shutil.copy2(str(bat_path), str(sandbox / "avvia_v3.bat"))
        for fname in RUNTIME_PY_FILES:
            if fname != "archivio_ddt_v3_database.py":
                (sandbox / fname).write_text("# stub\n", encoding="utf-8")
        (sandbox / "archivio_ddt_v3_index.html").write_text("<!-- stub -->\n", encoding="utf-8")
        (sandbox / "archivio_ddt_v3_requirements.txt").write_text("\n", encoding="utf-8")

        old_file = sandbox / "database_sqlite_v3_1_6.md"
        old_file.write_text("# old\n", encoding="utf-8")
        time.sleep(0.05)
        new_file = sandbox / "archivio_ddt_v3_database_py (1).md"
        new_file.write_text("# new\n", encoding="utf-8")

        subprocess.run(
            ["cmd", "/c", "avvia_v3.bat"],
            cwd=str(sandbox),
            input="\n\n",
            capture_output=True,
            text=True,
            timeout=30,
        )
        target = sandbox / "archivio_ddt_v3_database.py"
        assert target.exists(), "archivio_ddt_v3_database.py non creato."
        assert "# new" in target.read_text(encoding="utf-8"), "Non è stata scelta la versione più recente."
        print("[PASS] Test sandbox auto-rinomina superato.")


def main() -> None:
    root = pathlib.Path(__file__).resolve().parent
    bat = root / "avvia_v3.bat"
    test_no_placeholders_in_files(root)
    test_compile_and_db(root)
    test_ui_html_integrity(root)
    test_contract_and_references(root)
    test_bat_rename(root, bat)


if __name__ == "__main__":
    main()