"""Test guardiano accessibilità/standard form HTML nel frontend (id/name su ogni controllo + username su form password)."""

import re
import unittest
from pathlib import Path

FRONTEND_DIR = Path(__file__).resolve().parent.parent / "frontend"
_FIELD_RE = re.compile(r"<(input|select|textarea)\b([^>]*)>", re.IGNORECASE | re.DOTALL)
_FORM_RE = re.compile(r"<form\b[^>]*>(.*?)</form>", re.IGNORECASE | re.DOTALL)
_ATTR_ID_OR_NAME = re.compile(r"\b(?:id|name)\s*=", re.IGNORECASE)
_PASSWORD_INPUT = re.compile(r'type\s*=\s*["\']password["\']', re.IGNORECASE)
_USERNAME_INPUT = re.compile(r'autocomplete\s*=\s*["\']username["\']', re.IGNORECASE)


def _iter_frontend_sources():
    for path in sorted(FRONTEND_DIR.rglob("*")):
        if not path.is_file() or path.suffix not in (".html", ".js"):
            continue
        if "vendor" in path.parts:
            continue
        yield path, path.read_text(encoding="utf-8", errors="ignore")


class TestFrontendFormStandards(unittest.TestCase):
    def test_all_form_controls_have_id_or_name(self) -> None:
        missing = []
        for path, txt in _iter_frontend_sources():
            for match in _FIELD_RE.finditer(txt):
                attrs = match.group(2)
                if not _ATTR_ID_OR_NAME.search(attrs):
                    line_no = txt.count("\n", 0, match.start()) + 1
                    missing.append(f"{path.relative_to(FRONTEND_DIR.parent)}:{line_no} <{match.group(1)}>")
        self.assertEqual(
            missing,
            [],
            "Controlli form senza attributo id o name:\n" + "\n".join(missing),
        )

    def test_password_inputs_live_inside_form_with_username(self) -> None:
        issues = []
        for path, txt in _iter_frontend_sources():
            if not _PASSWORD_INPUT.search(txt):
                continue
            forms = list(_FORM_RE.finditer(txt))
            if not forms:
                issues.append(f"{path.relative_to(FRONTEND_DIR.parent)}: campo password fuori da <form>")
                continue
            for form_match in forms:
                body = form_match.group(1)
                if _PASSWORD_INPUT.search(body) and not _USERNAME_INPUT.search(body):
                    issues.append(f"{path.relative_to(FRONTEND_DIR.parent)}: <form> password privo di campo username")
        self.assertEqual(issues, [], "\n".join(issues))


if __name__ == "__main__":
    unittest.main()
