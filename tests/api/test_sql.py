"""Spec section C - direct SQLite assertions via DB_PATH: persistence, count
integrity, and cascade-delete.

These run only when DB_PATH points at a host-readable copy of the SUT database.
With plain `docker compose up` the DB lives in a named volume, so these skip.
To run them, start the stack with the opt-in overlay:
    docker compose -f docker-compose.yml -f docker-compose.sqltests.yml up -d --build --wait
    DB_PATH="$(pwd)/.tmp/mg/scans.db" pytest tests/api -m sql

The SUT's database is only ever read, never modified (ground rule: do not alter
the SUT).
"""

import os
import shutil
import sqlite3
from pathlib import Path

import pytest

from tests.api.conftest import key_headers, wait_for_scan
from tests.conftest import ACME_ADMIN

pytestmark = [pytest.mark.api, pytest.mark.sql]
H = key_headers(ACME_ADMIN)


@pytest.fixture
def read_db(db_path, tmp_path):
    """Return a callable that snapshots the SUT database and opens the copy.

    Attaching a reader to the *live* WAL database across the Docker bind mount
    makes the SUT's own writer fail with `sqlite3.OperationalError: disk I/O
    error` on Windows (mmap of the -shm file), which is why these tests used to
    be Linux-only. Copying scans.db + -wal into a private temp dir first is plain
    file I/O, so the suite now behaves identically on Linux, macOS and Windows.

    Each call returns a *fresh* snapshot, so a test can assert before and after a
    mutating API call. Call it only once the API call under test has returned.
    """
    if not db_path:
        pytest.skip("DB_PATH not set - see docker-compose.sqltests.yml to expose the SUT DB")
    if not os.path.exists(db_path):
        pytest.skip(f"DB_PATH does not exist on host: {db_path}")

    opened = []

    def _snapshot():
        dest_dir = tmp_path / f"snap{len(opened)}"
        dest_dir.mkdir()
        target = dest_dir / "scans.db"
        # -wal carries commits not yet checkpointed into the main file; -shm is a
        # pure cache and is rebuilt on the copy.
        for suffix in ("", "-wal"):
            src = Path(f"{db_path}{suffix}")
            if src.exists():
                copy = Path(f"{target}{suffix}")
                shutil.copy2(src, copy)
                # copy2 preserves the SUT's mode; ensure OUR copy is writable so
                # SQLite may replay the -wal regardless of the source's bits.
                copy.chmod(0o600)
        # Read-write on our private throwaway copy so SQLite may replay the -wal.
        # The SUT's own files are only ever read, by shutil.copy2 above.
        conn = sqlite3.connect(target, timeout=10)
        conn.row_factory = sqlite3.Row
        opened.append(conn)
        return conn

    yield _snapshot

    for conn in opened:
        conn.close()


def _count(conn, sql, *params):
    return conn.execute(sql, params).fetchone()[0]


def test_scan_row_is_persisted(client, read_db, completed_scan):
    assert _count(read_db(), "SELECT COUNT(*) FROM scans WHERE id = ?", completed_scan) == 1


def test_db_status_counts_match_api_summary(client, read_db, completed_scan):
    summary = client.get(f"/api/scans/{completed_scan}", headers=H).json()["counts"]
    conn = read_db()
    for status in ("PASS", "FAIL", "CANNOT_SCAN"):
        db_n = _count(conn, "SELECT COUNT(*) FROM findings WHERE scan_id = ? AND status = ?",
                      completed_scan, status)
        assert db_n == summary[status], f"{status}: db={db_n} api={summary[status]}"


@pytest.mark.xfail(strict=True, reason="BUG-07: PRAGMA foreign_keys off -> ON DELETE CASCADE never fires; findings orphaned")
def test_delete_cascades_findings_in_sql(client, read_db):
    sid = client.post("/api/scans", headers=H, json={}).json()["id"]
    wait_for_scan(client, sid, H)
    assert _count(read_db(), "SELECT COUNT(*) FROM findings WHERE scan_id = ?", sid) > 0
    assert client.delete(f"/api/scans/{sid}", headers=H).status_code == 204
    remaining = _count(read_db(), "SELECT COUNT(*) FROM findings WHERE scan_id = ?", sid)
    assert remaining == 0, f"{remaining} orphaned findings remain after scan delete"
