"""Spec section C - cross-tenant IDOR. One org must never reach another org's
scans/findings/CSV (404), and a foreign account_id in POST /api/scans is 422.
"""

import pytest

from tests.api.conftest import key_headers
from tests.conftest import ACME_ADMIN, GLOBEX_ADMIN

pytestmark = [pytest.mark.api, pytest.mark.security]

GLOBEX_ACCOUNT_ID = "102030405060"  # belongs to org_globex, not org_acme


def test_cross_tenant_scan_read_is_404(client, completed_scan):
    r = client.get(f"/api/scans/{completed_scan}", headers=key_headers(GLOBEX_ADMIN))
    assert r.status_code == 404


def test_cross_tenant_findings_is_404(client, completed_scan):
    r = client.get(f"/api/scans/{completed_scan}/findings", headers=key_headers(GLOBEX_ADMIN))
    assert r.status_code == 404


def test_cross_tenant_delete_is_404(client, completed_scan):
    r = client.delete(f"/api/scans/{completed_scan}", headers=key_headers(GLOBEX_ADMIN))
    assert r.status_code == 404


def test_foreign_account_id_is_422(client):
    r = client.post("/api/scans", headers=key_headers(ACME_ADMIN),
                    json={"account_ids": [GLOBEX_ACCOUNT_ID]})
    assert r.status_code == 422


@pytest.mark.xfail(strict=True, reason="BUG-05: findings.csv uses get_scan_by_id (not tenant-scoped) -> cross-tenant data leak")
def test_cross_tenant_csv_is_404(client, completed_scan):
    r = client.get(f"/api/scans/{completed_scan}/findings.csv", headers=key_headers(GLOBEX_ADMIN))
    assert r.status_code == 404, f"leaked another tenant's CSV: {r.status_code}"
