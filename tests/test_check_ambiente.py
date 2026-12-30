"""Test automatici per dev/check_ambiente.py (LF/CRLF, fail-closed, anti-downgrade, segreti)."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from dev import check_ambiente as ca  # noqa: E402


def _gov_doc(version: str, body: str = "Regole") -> str:
    return f"# Regole Globali\n\n> **Governance-Version:** `{version}`\n\n---\n\n{body}\n"


def test_governance_hash_normalizes_crlf_lf_and_bom(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    ref = tmp_path / "GLOBAL_GEMINI.md"
    loc = tmp_path / "GEMINI.md"
    ref.write_bytes(_gov_doc("2026-12-30.1").encode("utf-8"))
    loc.write_bytes(b"\xef\xbb\xbf" + _gov_doc("2026-12-30.1").replace("\n", "\r\n").encode("utf-8"))
    monkeypatch.setattr(ca, "GLOBAL_GOVERNANCE_REF", ref)
    monkeypatch.setattr(ca, "GLOBAL_GOVERNANCE_LOCAL", loc)

    ok, msg = ca.check_global_governance()
    assert ok is True
    assert "2026-12-30.1" in msg


def test_governance_missing_ref_or_anti_downgrade_fail_closed(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    ref = tmp_path / "missing_ref.md"
    loc = tmp_path / "GEMINI.md"
    loc.write_text(_gov_doc("2027-01-05.1"), encoding="utf-8")
    monkeypatch.setattr(ca, "GLOBAL_GOVERNANCE_REF", ref)
    monkeypatch.setattr(ca, "GLOBAL_GOVERNANCE_LOCAL", loc)

    ok, msg, hint = ca._check_global_governance_detail()
    assert ok is False
    assert hint is False
    assert "mancante" in msg

    ref.write_text(_gov_doc("2026-12-30.1"), encoding="utf-8")
    ok2, msg2, hint2 = ca._check_global_governance_detail()
    assert ok2 is False
    assert hint2 is False
    assert "ANTI-DOWNGRADE" in msg2


def test_governance_version_ignores_code_block_and_normalizes_dot_zero() -> None:
    text = "# Header\n```\n> Governance-Version: `2099-01-01.9`\n```\n> **Governance-Version:** `2026-12-30.1`\n"
    assert ca._extract_governance_version(text) == "2026-12-30.1"
    tilde_text = "# Header\n~~~\n> Governance-Version: `2099-01-01.9`\n~~~\n> **Governance-Version:** `2026-12-30.2`\n"
    assert ca._extract_governance_version(tilde_text) == "2026-12-30.2"
    four_bt = "# Header\n````\n```\n> Governance-Version: `2099-01-01.9`\n```\n````\n> **Governance-Version:** `2026-12-30.3`\n"
    assert ca._extract_governance_version(four_bt) == "2026-12-30.3"
    assert ca._extract_governance_version("# Header\n> **Governance-Version:** `2026-12-30.2a`\n") == ""
    assert ca._compare_governance_versions("2026-12-30.0", "2026-12-30") == 0
    assert ca._compare_governance_versions("2026-12-30.2", "2026-12-30.1") == 1


def test_cmd_verify_checks_governance_even_if_manifest_missing_or_corrupt(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    ref = tmp_path / "GLOBAL_GEMINI.md"
    loc = tmp_path / "GEMINI.md"
    manifest = tmp_path / "ambiente_versioni.json"
    ref.write_text(_gov_doc("2026-12-30.1"), encoding="utf-8")
    loc.write_text(_gov_doc("2026-12-29.1"), encoding="utf-8")
    monkeypatch.setattr(ca, "GLOBAL_GOVERNANCE_REF", ref)
    monkeypatch.setattr(ca, "GLOBAL_GOVERNANCE_LOCAL", loc)
    monkeypatch.setattr(ca, "MANIFEST_PATH", manifest)

    assert ca.cmd_verify(interactive=False) == 15

    manifest.write_text("{corrupt", encoding="utf-8")
    assert ca.cmd_verify(interactive=False) == 15

    loc.write_text(_gov_doc("2026-12-30.1"), encoding="utf-8")
    assert ca.cmd_verify(interactive=False) == 1


def test_compare_versions_returns_none_on_unparseable() -> None:
    assert ca.compare_versions("abc", "1.0.0") is None
    assert ca.compare_versions("2.1.0", "2.0.9") == 1


def test_winget_allowlist_rejects_arbitrary_id(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(ca.shutil, "which", lambda _name: "winget.exe")
    assert ca._is_allowed_winget_id("Git.Git") is True
    assert ca._is_allowed_winget_id("Python.Python.3.14") is True
    assert ca._is_allowed_winget_id("Evil.Package") is False
    assert ca._run_winget_upgrade({"label": "Evil", "winget_id": "Evil.Package"}) is False


def test_parse_requirement_name_handles_pep508_bom_and_egg(monkeypatch: pytest.MonkeyPatch) -> None:
    assert ca._strip_inline_comment("pkg @ https://example.com/a.whl#egg=pkg  # comment") == (
        "pkg @ https://example.com/a.whl#egg=pkg"
    )
    assert ca._parse_requirement_name("My_Pkg.Extra[fast]>=1.0; python_version>='3.10'") == "my-pkg-extra"
    assert ca._parse_dist_requirement("pytest>=8; extra == 'dev'") is None
    assert ca._parse_dist_requirement("pytest>=8; extra=='dev'") is None
    assert ca._parse_dist_requirement('pytest>=8; "dev" == extra') is None

    # Verifica esplicita del percorso regex fallback senza packaging
    monkeypatch.setattr(ca, "Requirement", None)
    assert ca._parse_dist_requirement('pytest>=8; "dev" == extra') is None
    assert ca._parse_dist_requirement("pytest>=8; extra=='dev'") is None
    assert ca._parse_dist_requirement("my-extra-pkg>=1.0") == "my-extra-pkg"


def test_secret_scan_catches_utf16_prod_env_and_url_creds(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(ca, "PROJECT_ROOT", tmp_path)
    (tmp_path / "prod.env").write_text("FOO=bar\n", encoding="utf-8")
    fake_url = "url=https://" + "adm" + ":" + "fake_tok_test" + "@db.internal/app\n"
    (tmp_path / "leak.log").write_bytes(fake_url.encode("utf-16-le"))
    (tmp_path / "data.sqlite-wal").write_bytes(b"wal")
    assert ca.cmd_scan_secrets() == 30


def test_secret_scan_catches_user_with_real_password_and_ignores_placeholder(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(ca, "PROJECT_ROOT", tmp_path)
    placeholder = "https://" + "user" + ":" + "pass" + "@example.com/api\n"
    (tmp_path / "doc.md").write_text(placeholder, encoding="utf-8")
    assert ca.cmd_scan_secrets() == 0

    real_like = "https://" + "user" + ":" + "MiaPwdTest99" + "@db.prod/app\n"
    (tmp_path / "cfg.ini").write_text(real_like, encoding="utf-8")
    assert ca.cmd_scan_secrets() == 30

    (tmp_path / "cfg.ini").unlink()
    sftp_like = "sftp://" + "deploy" + ":" + "SftpPwd99" + "@server.internal/data\n"
    (tmp_path / "cfg.ini").write_text(sftp_like, encoding="utf-8")
    assert ca.cmd_scan_secrets() == 30

    (tmp_path / "cfg.ini").unlink()
    your_real = "https://" + "YOUR_USER" + ":" + "RealSecret99" + "@db.prod/app\n"
    (tmp_path / "cfg.ini").write_text(your_real, encoding="utf-8")
    assert ca.cmd_scan_secrets() == 30

    (tmp_path / "cfg.ini").unlink()
    your_placeholder = "https://" + "YOUR_USER" + ":" + "YOUR_PASS" + "@example.com/app\n"
    (tmp_path / "cfg.ini").write_text(your_placeholder, encoding="utf-8")
    assert ca.cmd_scan_secrets() == 0


def test_atomic_write_text(tmp_path: Path) -> None:
    dest = tmp_path / "out.json"
    ca._atomic_write_text(dest, json.dumps({"ok": True}))
    assert json.loads(dest.read_text(encoding="utf-8")) == {"ok": True}
    assert list(tmp_path.glob("*.tmp")) == []


def test_pytest_declared_in_dev_root_packages() -> None:
    assert "pytest" in ca.DEV_ROOT_PACKAGES
    assert ca.load_dev_root_packages() == ca.DEV_ROOT_PACKAGES


def test_python_upgrade_does_not_mask_governance_exit_15(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    ref = tmp_path / "GLOBAL_GEMINI.md"
    loc = tmp_path / "GEMINI.md"
    manifest = tmp_path / "ambiente_versioni.json"
    ref.write_text(_gov_doc("2026-12-30.2"), encoding="utf-8")
    loc.write_text(_gov_doc("2026-12-29.1"), encoding="utf-8")
    manifest.write_text(
        json.dumps(
            {
                "updated_by": "CASA",
                "updated_at": "2026-12-30T00:00:00",
                "python_version": "3.14.11",
                "software": {
                    "python": {"label": "Python", "version": "3.14.11", "winget_id": "Python.Python.3.14"},
                },
                "dev_tools": {},
            }
        ),
        encoding="utf-8",
    )
    monkeypatch.setattr(ca, "GLOBAL_GOVERNANCE_REF", ref)
    monkeypatch.setattr(ca, "GLOBAL_GOVERNANCE_LOCAL", loc)
    monkeypatch.setattr(ca, "MANIFEST_PATH", manifest)
    monkeypatch.setattr(
        ca,
        "collect_local_environment",
        lambda: {
            "python_version": "3.12.0",
            "requirements_lock_sha256": "",
            "dev_lock_sha256": "",
            "software": {"python": {"label": "Python", "version": "3.12.0", "winget_id": "Python.Python.3.12"}},
            "dev_tools": {},
        },
    )
    monkeypatch.setattr(ca, "_run_winget_upgrade", lambda _item: True)
    monkeypatch.setattr("builtins.input", lambda _prompt: "s")
    assert ca.cmd_verify(interactive=True) == 15

    loc.write_text(_gov_doc("2026-12-30.2"), encoding="utf-8")
    assert ca.cmd_verify(interactive=True) == 20


def test_collect_pinned_tree_fails_on_missing_root_package(monkeypatch: pytest.MonkeyPatch) -> None:
    def _missing(_name: str):
        raise ca.importlib_metadata.PackageNotFoundError("missing")

    monkeypatch.setattr(ca.importlib_metadata, "distribution", _missing)
    with pytest.raises(RuntimeError, match="Pacchetto radice mancante"):
        ca._collect_pinned_tree(["nonexistent-root-pkg-xyz"])


def test_lockfile_sha256_lf_normalizes_crlf_and_registry_prefers_exact_match(tmp_path: Path) -> None:
    f_lf = tmp_path / "lf.lock.txt"
    f_crlf = tmp_path / "crlf.lock.txt"
    f_lf.write_bytes(b"pytest==9.2.0\nruff==0.17.8\n")
    f_crlf.write_bytes(b"pytest==9.2.0\r\nruff==0.17.8\r\n")
    assert ca.compute_file_sha256_lf(f_lf) == ca.compute_file_sha256_lf(f_crlf)

    entries = [
        ("Dropbox Update Helper", "1.3.999"),
        ("Dropbox", "283.4.6250"),
    ]
    assert ca._match_registry_version(entries, ["dropbox"]) == "283.4.6250"
