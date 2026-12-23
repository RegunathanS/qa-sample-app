"""Spec section C - scan lifecycle: create (202), validation (422), concurrency
(409), listing/pagination, summary shape, and delete."""

import pytest

from tests.api.conftest import key_headers, wait_for_scan
from tests.conftest import ACME_ADMIN

pytestmark = [pytest.mark.api]
H = key_headers(ACME_ADMIN)


def _accounts(client):
    return [a["account_id"] for a in client.get("/api/accounts", headers=H).json()]


def test_create_scan_returns_202_running(client):
    r = client.post("/api/scans", headers=H, json={})
    assert r.status_code == 202
    body = r.json()
    assert body["status"] == "RUNNING" and body["id"].startswith("scn_")
    wait_for_scan(client, body["id"], H)
    client.delete(f"/api/scans/{body['id']}", headers=H)


@pytest.mark.parametrize(
    ("payload", "why"),
    [
        ({"account_ids": []}, "empty"),
        ({"account_ids": ["445566778899", "445566778899"]}, "duplicate"),
        ({"account_ids": ["no-such-account"]}, "unknown"),
    ],
    ids=["empty", "duplicate", "unknown"],
)
def test_invalid_account_ids_are_422(client, payload, why):
    assert client.post("/api/scans", headers=H, json=payload).status_code == 422


def test_scan_summary_has_full_shape(client, completed_scan):
    body = client.get(f"/api/scans/{completed_scan}", headers=H).json()
    assert body["status"] == "COMPLETED"
    assert set(body["counts"]) == {"PASS", "FAIL", "CANNOT_SCAN"}
    assert set(body["fail_by_severity"]) == {"CRITICAL", "HIGH", "MEDIUM", "LOW"}
    assert "score" in body and isinstance(body["account_scores"], dict)


def test_list_scans_is_newest_first(client):
    first = client.post("/api/scans", headers=H, json={}).json()["id"]
    second = client.post("/api/scans", headers=H, json={}).json()["id"]
    ids = [s["id"] for s in client.get("/api/scans", headers=H).json()["items"]]
    assert ids.index(second) < ids.index(first)  # newer appears earlier
    for sid in (first, second):
        wait_for_scan(client, sid, H)
        client.delete(f"/api/scans/{sid}", headers=H)


@pytest.mark.parametrize("params", [{"page": 0}, {"page_size": 0}, {"page_size": 101}])
def test_pagination_bounds_are_422(client, params):
    assert client.get("/api/scans", headers=H, params=params).status_code == 422


def test_delete_running_scan_is_409(client):
    sid = client.post("/api/scans", headers=H, json={}).json()["id"]
    r = client.delete(f"/api/scans/{sid}", headers=H)
    if r.status_code == 204:
        pytest.skip("scan completed before DELETE could observe RUNNING")
    assert r.status_code == 409
    wait_for_scan(client, sid, H)
    client.delete(f"/api/scans/{sid}", headers=H)


def test_delete_completed_scan_is_204(client):
    sid = client.post("/api/scans", headers=H, json={}).json()["id"]
    wait_for_scan(client, sid, H)
    assert client.delete(f"/api/scans/{sid}", headers=H).status_code == 204
    assert client.get(f"/api/scans/{sid}", headers=H).status_code == 404


@pytest.mark.xfail(strict=True, reason="BUG-08: no 409 guard; a second scan starts while the account's scan is RUNNING")
def test_concurrent_scan_on_running_account_is_409(client):
    accounts = _accounts(client)
    first = client.post("/api/scans", headers=H, json={"account_ids": accounts})
    assert first.status_code == 202
    first_id = first.json()["id"]
    second = None
    try:
        second = client.post("/api/scans", headers=H, json={"account_ids": [accounts[0]]})
        assert second.status_code == 409, f"expected 409, got {second.status_code}"
    finally:
        wait_for_scan(client, first_id, H)
        client.delete(f"/api/scans/{first_id}", headers=H)
        if second is not None and second.status_code == 202:
            sid = second.json()["id"]
            wait_for_scan(client, sid, H)
            client.delete(f"/api/scans/{sid}", headers=H)
