"""Test automatici MIG-24: Cestino, duplicati, pulizia file fisici e statistiche."""

from pathlib import Path

from fastapi.testclient import TestClient

from backend.config import DataPaths, set_paths
from backend.server import app
from backend.storage import database as db


def _setup_client(tmp_path: Path) -> tuple[TestClient, Path]:
    paths = set_paths(DataPaths.from_root(tmp_path / "data"))
    db.init_db()
    client = TestClient(app, base_url="http://127.0.0.1:8765")
    return client, paths.archive_dir


def _insert_doc(
    archive_dir: Path,
    *,
    filename: str,
    content: bytes,
    sha256: str,
    ddt_key: str,
    deleted: bool = False,
) -> tuple[int, Path]:
    archive_dir.mkdir(parents=True, exist_ok=True)
    fpath = archive_dir / filename
    fpath.write_bytes(content)
    with db.get_conn() as conn:
        cur = conn.execute(
            "INSERT INTO documenti "
            "(fornitore, tipo_documento, numero_ddt, data_ddt, ddt_key, pdf_path, pdf_sha256, stato, deleted_at) "
            "VALUES (?, 'DDT', ?, '2026-12-01', ?, ?, ?, 'OK', ?)",
            (
                "FORNITORE TEST",
                ddt_key,
                ddt_key,
                str(fpath),
                sha256,
                "2026-11-01 10:00:00" if deleted else "",
            ),
        )
        doc_id = int(cur.lastrowid)
    return doc_id, fpath


def test_find_by_sha256_include_deleted(tmp_path: Path):
    _client, archive_dir = _setup_client(tmp_path)
    try:
        sha = "a" * 64
        doc_id, _ = _insert_doc(
            archive_dir, filename="dup.pdf", content=b"%PDF-1.4", sha256=sha, ddt_key="K-1", deleted=True
        )
        assert db.find_document_by_sha256(sha) is None
        found = db.find_document_by_sha256(sha, include_deleted=True)
        assert found is not None
        assert int(found["id"]) == doc_id
        assert found["deleted_at"]
    finally:
        set_paths(None)


def test_restore_conflict_returns_409_and_preserves_ddt_key(tmp_path: Path):
    client, archive_dir = _setup_client(tmp_path)
    try:
        sha1 = "b" * 64
        sha2 = "c" * 64
        active_id, _ = _insert_doc(
            archive_dir, filename="attivo.pdf", content=b"%PDF-1.4 A", sha256=sha1, ddt_key="DUP-KEY"
        )
        with db.get_conn() as conn:
            cur = conn.execute(
                "INSERT INTO documenti "
                "(fornitore, tipo_documento, numero_ddt, data_ddt, ddt_key, pdf_path, pdf_sha256, stato, deleted_at) "
                "VALUES ('FORNITORE TEST', 'DDT', 'DUP-KEY', '2026-12-01', 'DUP-KEY', ?, ?, 'OK', '2026-12-10 09:00:00')",
                (str(archive_dir / "cestino.pdf"), sha2),
            )
            trashed_id = int(cur.lastrowid)

        resp = client.post(f"/api/trash/{trashed_id}/restore")
        assert resp.status_code == 409
        assert f"#{active_id}" in resp.json()["detail"]

        with db.get_conn() as conn:
            row = conn.execute("SELECT ddt_key, deleted_at FROM documenti WHERE id = ?", (trashed_id,)).fetchone()
        assert row["ddt_key"] == "DUP-KEY"
        assert row["deleted_at"] != ""

        resp_ok = client.post(f"/api/trash/{trashed_id}/restore?force_duplicate=true")
        assert resp_ok.status_code == 200
        assert resp_ok.json()["forced_duplicate"] is True
    finally:
        set_paths(None)


def test_permanent_delete_removes_unreferenced_file_only(tmp_path: Path):
    client, archive_dir = _setup_client(tmp_path)
    try:
        id1, shared_path = _insert_doc(
            archive_dir, filename="shared.xml", content=b"<xml>1</xml>", sha256="d" * 64, ddt_key="S-1", deleted=True
        )
        with db.get_conn() as conn:
            conn.execute(
                "INSERT INTO documenti "
                "(fornitore, tipo_documento, numero_ddt, data_ddt, ddt_key, pdf_path, pdf_sha256, stato, deleted_at) "
                "VALUES ('FORNITORE TEST', 'FATTURA', 'S-2', '2026-12-01', 'S-2', ?, ?, 'OK', '')",
                (str(shared_path), "e" * 64),
            )

        r1 = client.delete(f"/api/documents/{id1}?permanent=true")
        assert r1.status_code == 200
        assert r1.json()["removed_files_count"] == 0
        assert shared_path.exists()

        id2, solo_path = _insert_doc(
            archive_dir, filename="solo.xml", content=b"<xml>2222</xml>", sha256="f" * 64, ddt_key="S-3", deleted=True
        )
        r2 = client.delete(f"/api/documents/{id2}?permanent=true")
        assert r2.status_code == 200
        assert r2.json()["removed_files_count"] == 1
        assert r2.json()["freed_bytes"] == len(b"<xml>2222</xml>")
        assert not solo_path.exists()
    finally:
        set_paths(None)


def test_trash_stats_and_empty_trash_cleans_files(tmp_path: Path):
    client, archive_dir = _setup_client(tmp_path)
    try:
        _id1, p1 = _insert_doc(
            archive_dir, filename="old.pdf", content=b"%PDF-1.4 old", sha256="1" * 64, ddt_key="T-1", deleted=True
        )
        _id2, p2 = _insert_doc(
            archive_dir, filename="old2.p7m", content=b"p7m-data", sha256="2" * 64, ddt_key="T-2", deleted=True
        )

        st_res = client.get("/api/trash")
        assert st_res.status_code == 200
        stats = st_res.json()["stats"]
        assert stats["count"] == 2
        assert stats["old_count"] == 2
        assert stats["total_bytes"] == len(b"%PDF-1.4 old") + len(b"p7m-data")

        empty_res = client.delete("/api/trash")
        assert empty_res.status_code == 200
        data = empty_res.json()
        assert data["removed_count"] == 2
        assert data["removed_files_count"] == 2
        assert data["freed_bytes"] == len(b"%PDF-1.4 old") + len(b"p7m-data")
        assert not p1.exists()
        assert not p2.exists()
    finally:
        set_paths(None)
