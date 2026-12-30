"""Test permanente anti-regressione per script Windows (.bat/.cmd) e installer Inno Setup (regola GEMINI.md)."""

import re
import unittest
from pathlib import Path

from backend.config import PROJECT_ROOT


def _find_unescaped_close_paren_in_blocks(lines: list[str], source_label: str) -> list[str]:
    """Individua parentesi chiuse ')' non escapate o blocchi if/else/for non chiusi a EOF."""
    errors: list[str] = []
    block_depth = 0
    for lineno, raw in enumerate(lines, start=1):
        stripped = raw.strip()
        if not stripped or stripped.startswith("::") or stripped.upper().startswith("REM "):
            continue

        if block_depth > 0 and stripped.startswith(")"):
            block_depth = max(0, block_depth - 1)
            if stripped.endswith("("):
                block_depth += 1
            continue

        if block_depth > 0:
            is_echo = bool(re.match(r"^@?echo(\b|[.:/\\])", stripped, flags=re.IGNORECASE))
            in_quotes = False
            local_open = 0
            for idx, ch in enumerate(stripped):
                if ch == '"':
                    in_quotes = not in_quotes
                elif not in_quotes:
                    escaped = idx > 0 and stripped[idx - 1] == "^"
                    if ch == "(" and not escaped:
                        local_open += 1
                    elif ch == ")" and not escaped:
                        if is_echo or local_open == 0:
                            errors.append(
                                f"{source_label}:{lineno}: parentesi ')' non escapata dentro blocco if/else: {stripped}"
                            )
                            break
                        local_open -= 1

        if re.search(r"\b(if|else|do)\b.*\(\s*$", stripped, flags=re.IGNORECASE):
            block_depth += 1

    if block_depth > 0:
        errors.append(f"{source_label}: {block_depth} blocco/i if/else/for non chiuso/i a EOF.")
    return errors


class TestWindowsBatchSafety(unittest.TestCase):
    def test_all_repository_batch_scripts_have_no_trap_parentheses_bom_or_dropper_patterns(self) -> None:
        excluded = {".venv", ".git", "dist", "__pycache__"}
        checked = 0
        all_errors: list[str] = []
        dev_req = (PROJECT_ROOT / "dev" / "requirements-dev.txt").read_text(encoding="utf-8-sig").lower()
        for path in PROJECT_ROOT.rglob("*"):
            if any(part in excluded for part in path.parts):
                continue
            if path.is_file() and path.suffix.lower() in (".bat", ".cmd"):
                checked += 1
                raw = path.read_bytes()
                rel = str(path.relative_to(PROJECT_ROOT))
                if raw.startswith(b"\xef\xbb\xbf"):
                    all_errors.append(f"{rel}: BOM UTF-8 non ammesso negli script .bat/.cmd.")
                text = raw.decode("utf-8", errors="replace")
                lines = text.splitlines()
                all_errors.extend(_find_unescaped_close_paren_in_blocks(lines, rel))
                if "FromBase64String" in text:
                    all_errors.append(f"{rel}: pattern auto-estraente vietato (rischio falso positivo antivirus).")
                if "-m pytest" in text.lower() and "pytest" not in dev_req:
                    all_errors.append(f"{rel}: invoca '-m pytest' ma pytest non e' dichiarato in dev/requirements-dev.txt.")

        self.assertGreaterEqual(checked, 6, "Nessuno script .bat/.cmd trovato nel progetto.")
        self.assertEqual(all_errors, [], "\n".join(all_errors))

    def test_session_batch_scripts_enforce_governance_and_secret_gates(self) -> None:
        inizia = (PROJECT_ROOT / "dev" / "inizia_sessione.bat").read_text(encoding="utf-8")
        chiudi = (PROJECT_ROOT / "dev" / "chiudi_sessione.bat").read_text(encoding="utf-8")

        self.assertIn('set "CUR_BRANCH="', inizia)
        self.assertIn('if "%ENV_RC%"=="15" goto :ERR_GOVERNANCE', inizia)
        self.assertIn("requirements-dev.lock.txt", inizia)

        self.assertIn("--controllo-segreti", chiudi)
        self.assertIn("--verifica", chiudi)
        self.assertIn('if "%SECRETS_OK%"=="0" goto :END_ERR', chiudi)
        self.assertIn('if "%GOV_OK%"=="0" goto :END_ERR', chiudi)

    def test_inno_setup_installer_files_are_present_and_clean(self) -> None:
        iss_path: Path = PROJECT_ROOT / "installer" / "archivio_setup.iss"
        ps1_path: Path = PROJECT_ROOT / "installer" / "build_installer.ps1"
        venv_bat: Path = PROJECT_ROOT / "installer" / "setup_venv.bat"
        self.assertTrue(iss_path.exists())
        self.assertTrue(ps1_path.exists())
        self.assertTrue(venv_bat.exists())

        iss_txt = iss_path.read_text(encoding="utf-8")
        ps1_txt = ps1_path.read_text(encoding="utf-8")
        self.assertIn("Setup_ArchivioDocumentiPro_v{#MyAppVersion}", iss_txt)
        self.assertIn("ArchivioDocumentiPro_App", iss_txt)
        self.assertIn("setup_venv.bat", iss_txt)
        self.assertIn("ISCC.exe", ps1_txt)
        self.assertNotIn("FromBase64String", ps1_txt)
        self.assertNotIn("::PAYLOAD_BEGIN::", ps1_txt)


if __name__ == "__main__":
    unittest.main()
