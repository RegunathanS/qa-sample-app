"""Scanner-suite fixtures.

These are the ONLY tests the ground rules permit to import SUT code
(`app.checks` / `app.aws_collector`). Everything here is pure logic - no server.
"""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

import pytest
from app.checks import CHECK_CATALOG, FindingRecord, parse_utc, run_collection

DATA_DIR = Path(__file__).resolve().parents[2] / "data"
CHECK_BY_ID = {c.id: c for c in CHECK_CATALOG}

# The id_field each check expects on a resource (so helper-built resources are valid).
ID_FIELD = {c.id: c.id_field for c in CHECK_CATALOG}


@pytest.fixture(scope="session")
def acme_snapshot() -> dict:
    return json.loads((DATA_DIR / "acme_inventory.json").read_text(encoding="utf-8"))


@pytest.fixture(scope="session")
def globex_snapshot() -> dict:
    return json.loads((DATA_DIR / "globex_inventory.json").read_text(encoding="utf-8"))


@pytest.fixture
def taken_at() -> datetime:
    """Fixed snapshot time matching the bundled inventories (2026-11-01 UTC)."""
    return parse_utc("2026-11-01T00:00:00Z")


@pytest.fixture
def ev():
    """Return a helper that evaluates one resource through the real scoring path.

    Running through run_collection() (rather than the raw check fn) means a
    raised ValueError is correctly translated to a CANNOT_SCAN finding, exactly
    as the engine does in production.
    """

    def _ev(check_id: str, resource: dict, when: datetime) -> FindingRecord:
        check = CHECK_BY_ID[check_id]
        resource = {ID_FIELD[check_id]: f"res-{check_id}", **resource}
        findings = run_collection(check, "acct-under-test", [resource], when)
        assert len(findings) == 1, f"expected 1 finding, got {len(findings)}"
        return findings[0]

    return _ev
