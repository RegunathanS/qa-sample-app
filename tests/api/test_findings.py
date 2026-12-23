"""Spec section C - findings listing: filters (case-insensitive), sort order,
pagination, and total==matching-count."""

import pytest

from tests.api.conftest import key_headers
from tests.conftest import ACME_ADMIN

pytestmark = [pytest.mark.api]
H = key_headers(ACME_ADMIN)

STATUS_RANK = {"FAIL": 0, "CANNOT_SCAN": 1, "PASS": 2}
SEV_RANK = {"CRITICAL": 0, "HIGH": 1, "MEDIUM": 2, "LOW": 3}


def _findings(client, sid, **params):
    params.setdefault("page_size", 100)
    r = client.get(f"/api/scans/{sid}/findings", headers=H, params=params)
    assert r.status_code == 200, r.text
    return r.json()


def test_default_sort_order(client, completed_scan):
    items = _findings(client, completed_scan)["items"]
    keys = [(STATUS_RANK[i["status"]], SEV_RANK[i["severity"]], i["check_id"], i["resource_id"] or "")
            for i in items]
    assert keys == sorted(keys)


def test_status_filter_only_returns_matches(client, completed_scan):
    items = _findings(client, completed_scan, status="FAIL")["items"]
    assert items and all(i["status"] == "FAIL" for i in items)


def test_filters_are_case_insensitive(client, completed_scan):
    lo = _findings(client, completed_scan, status="fail")["items"]
    hi = _findings(client, completed_scan, status="FAIL")["items"]
    assert len(lo) == len(hi) > 0


def test_provider_filter(client, completed_scan):
    items = _findings(client, completed_scan, provider="aws")["items"]
    assert items and all(i["provider"] == "aws" for i in items)


def test_check_id_filter(client, completed_scan):
    items = _findings(client, completed_scan, check_id="AWS-EC2-01")["items"]
    assert all(i["check_id"] == "AWS-EC2-01" for i in items)


def test_pagination_pages_are_disjoint(client, completed_scan):
    full = _findings(client, completed_scan)
    if full["total"] <= 3:
        pytest.skip("not enough findings to page")
    p1 = _findings(client, completed_scan, page=1, page_size=3)
    p2 = _findings(client, completed_scan, page=2, page_size=3)
    assert len(p1["items"]) == 3
    assert {i["id"] for i in p1["items"]}.isdisjoint({i["id"] for i in p2["items"]})


@pytest.mark.xfail(strict=True, reason="BUG-04: page_findings 'total' ignores filters (counts all scan findings)")
def test_filtered_total_equals_match_count(client, completed_scan):
    data = _findings(client, completed_scan, status="FAIL")
    assert data["total"] == len(data["items"])
