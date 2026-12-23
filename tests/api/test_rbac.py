"""Spec section C - RBAC. Viewers may read but must get 403 on mutating routes:
presign, upload content, POST /api/scans, DELETE /api/scans/{id}.
"""

import pytest

from tests.api.conftest import key_headers
from tests.conftest import ACME_ADMIN, ACME_VIEWER

pytestmark = [pytest.mark.api, pytest.mark.security]


def test_viewer_cannot_presign(client):
    r = client.post("/api/uploads/presign", headers=key_headers(ACME_VIEWER),
                    json={"filename": "snap.json", "content_type": "application/json"})
    assert r.status_code == 403


def test_viewer_cannot_upload_content(client):
    r = client.put("/api/uploads/upl_whatever/content?sig=x&exp=9999999999",
                   headers=key_headers(ACME_VIEWER), content=b"{}")
    assert r.status_code == 403


def test_viewer_cannot_start_scan(client):
    r = client.post("/api/scans", headers=key_headers(ACME_VIEWER), json={})
    assert r.status_code == 403


def test_viewer_can_read_scans(client):
    assert client.get("/api/scans", headers=key_headers(ACME_VIEWER)).status_code == 200


def test_admin_can_presign(client):
    r = client.post("/api/uploads/presign", headers=key_headers(ACME_ADMIN),
                    json={"filename": "snap.json", "content_type": "application/json"})
    assert r.status_code == 201
    assert r.json()["max_bytes"] == 5 * 1024 * 1024


@pytest.mark.xfail(strict=True, reason="BUG-06: DELETE /api/scans uses require_principal, so a viewer can delete")
def test_viewer_cannot_delete_scan(client, completed_scan):
    r = client.delete(f"/api/scans/{completed_scan}", headers=key_headers(ACME_VIEWER))
    assert r.status_code == 403
