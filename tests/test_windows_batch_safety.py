"""Test permanente anti-regressione per script Windows (.bat/.cmd) e installer Inno Setup (regola GEMINI.md)."""

import re
import unittest
from pathlib import Path

from backend.config import PROJECT_ROOT


def _count_preceding_carets(text: str, idx: int) -> int:
    count = 0
    pos = idx - 1
    while pos >= 0 and text[pos] == "^":
        count += 1
        pos -= 1
    return count


def _find_unescaped_close_paren_in_blocks(lines: list[str], source_label: str) -> list[str]:
    """Individua parentesi chiuse ')' non escapate o blocchi if/else/for non chiusi a EOF."""
    errors: list[str] = []
    block_depth = 0
    for lineno, raw in enumerate(lines, start=1):
        stripped = raw.strip()
        if not stripped or stripped.startswith("::") or stripped.upper().startswith("REM "):
            continue

        segment = stripped
        opened_inline_block = False
        if block_depth > 0 and segment.startswith(")"):
            block_depth = max(0, block_depth - 1)
            segment = segment[1:].strip()
            if not segment:
                continue
            m_else = re.match(r"^else\b[^(\r\n]*\((.*)$", segment, flags=re.IGNORECASE)
            if m_else:
                block_depth += 1
                opened_inline_block = True
                segment = m_else.group(1).strip()
                if not segment:
                    continue

        if block_depth > 0:
            is_echo = bool(re.match(r"^@?echo(\b|[.:/\\])", segment, flags=re.IGNORECASE))
            in_quotes = False
            local_open = 0
            for idx, ch in enumerate(segment):
                escaped = (_count_preceding_carets(segment, idx) % 2) == 1
                if ch == '"' and not escaped:
                    in_quotes = not in_quotes
                elif not in_quotes and not escaped:
                    if ch == "(":
                        local_open += 1
                    elif ch == ")":
                        if is_echo or local_open == 0:
                            errors.append(
                                f"{source_label}:{lineno}: parentesi ')' non escapata dentro blocco if/else: {stripped}"
                            )
                            break
                        local_open -= 1

        if not opened_inline_block and re.search(r"\b(if|else|do)\b.*\(\s*$", segment, flags=re.IGNORECASE):
            block_depth += 1

    if block_depth > 0:
        errors.append(f"{source_label}: {block_depth} blocco/i if/else/for non chiuso/i a EOF.")
    return errors


def _has_bare_lf(raw: bytes) -> bool:
    for idx, byte in enumerate(raw):
        if byte == 0x0A and (idx == 0 or raw[idx - 1] != 0x0D):
            return True
    return False


class TestWindowsBatchSafety(unittest.TestCase):
    def test_parser_catches_else_inline_double_caret_and_escaped_quote(self) -> None:
        errs_else = _find_unescaped_close_paren_in_blocks(
            ["if 1==1 (", "echo ok", ") else ( echo (test) )", ")"],
            "sample.bat",
        )
        self.assertTrue(any("sample.bat:3" in e for e in errs_else))

        errs_caret = _find_unescaped_close_paren_in_blocks(
            ["if 1==1 (", "echo ^^)", ")"],
            "caret.bat",
        )
        self.assertTrue(any("caret.bat:2" in e for e in errs_caret))

        errs_quote = _find_unescaped_close_paren_in_blocks(
            ["if 1==1 (", 'echo ^"test)', ")"],
            "quote.bat",
        )
        self.assertTrue(any("quote.bat:2" in e for e in errs_quote))

        errs_single_caret_ok = _find_unescaped_close_paren_in_blocks(
            ["if 1==1 (", "echo ^)", ")"],
            "ok.bat",
        )
        self.assertEqual(errs_single_caret_ok, [])

    def test_all_repository_batch_scripts_have_no_trap_parentheses_bom_crlf_or_dropper_patterns(self) -> None:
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
                if _has_bare_lf(raw):
                    all_errors.append(f"{rel}: fine riga LF rilevato; richiesti CRLF coerenti con .gitattributes.")
                text = raw.decode("utf-8", errors="replace")
                lines = text.splitlines()
                all_errors.extend(_find_unescaped_close_paren_in_blocks(lines, rel))
                if re.search(r"frombase64string", text, flags=re.IGNORECASE):
                    all_errors.append(f"{rel}: pattern auto-estraente vietato (rischio falso positivo antivirus).")
                if "-m pytest" in text.lower() and "pytest" not in dev_req:
                    all_errors.append(f"{rel}: invoca '-m pytest' ma pytest non e' dichiarato in dev/requirements-dev.txt.")

        self.assertGreaterEqual(checked, 6, "Nessuno script .bat/.cmd trovato nel progetto.")
        self.assertEqual(all_errors, [], "\n".join(all_errors))

    def test_session_batch_scripts_enforce_governance_and_secret_gates(self) -> None:
        inizia = (PROJECT_ROOT / "dev" / "inizia_sessione.bat").read_text(encoding="utf-8")
        chiudi = (PROJECT_ROOT / "dev" / "chiudi_sessione.bat").read_text(encoding="utf-8")
        prepara = (PROJECT_ROOT / "dev" / "prepara_postazione.bat").read_text(encoding="utf-8")

        self.assertIn('set "CUR_BRANCH="', inizia)
        self.assertIn('if "%ENV_RC%"=="15" goto :ERR_GOVERNANCE', inizia)
        self.assertIn("requirements-dev.lock.txt", inizia)
        self.assertNotIn("uso fallback requirements.txt", inizia)
        self.assertNotIn("uso fallback dev\\requirements-dev.txt", inizia)

        self.assertIn("--controllo-segreti", chiudi)
        self.assertIn("--verifica", chiudi)
        self.assertIn('if "%SECRETS_OK%"=="0" goto :SKIP_POST_CHECKS', chiudi)
        self.assertIn('if "%GOV_OK%"=="0" goto :SKIP_POST_CHECKS', chiudi)
        self.assertIn('if "%SECRETS_OK%"=="0" goto :END_ERR', chiudi)
        self.assertIn('if "%GOV_OK%"=="0" goto :END_ERR', chiudi)
        self.assertIn("is_relative_to", chiudi)

        self.assertIn("-m pytest", prepara)
        self.assertNotIn("unittest discover", prepara)
        self.assertIn('check_ambiente.py" --verifica', prepara)
        self.assertIn('check_ambiente.py" --controllo-segreti', prepara)
        self.assertIn("WindowsApps", prepara)
        self.assertIn("py -3", prepara)
        self.assertIn('if "%VENV_PY_VER%"=="" goto :VENV_BROKEN', prepara)
        self.assertIn("Fallback automatico disattivato", prepara)
        self.assertIn("csv.DictReader", prepara)
        self.assertIn("--with-audit", prepara)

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
        self.assertIsNone(re.search(r"frombase64string", ps1_txt, flags=re.IGNORECASE))
        self.assertNotIn("::PAYLOAD_BEGIN::", ps1_txt)


if __name__ == "__main__":
    unittest.main()
