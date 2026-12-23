"""Spec section C - health, metadata endpoints, and the auth gate."""

import pytest

from tests.api.conftest import bearer_headers, key_headers
from tests.conftest import ACME_ADMIN, ACME_VIEWER

pytestmark = [pytest.mark.api]


def test_health_ok(client):
    r = client.get("/api/health")
    assert r.status_code == 200 and r.json() == {"status": "ok"}


def test_checks_catalog_has_seven_checks(client):
    r = client.get("/api/checks", headers=key_headers(ACME_ADMIN))
    assert r.status_code == 200
    ids = {c["id"] for c in r.json()}
    assert ids == {
        "AWS-S3-01", "AWS-EC2-01", "AWS-IAM-01", "AZ-NSG-01",
        "GCP-GCS-01", "GCP-GCS-02", "GCP-VPC-01",
    }


def test_accounts_scoped_to_tenant(client):
    acme = client.get("/api/accounts", headers=key_headers(ACME_ADMIN)).json()
    assert {a["account_id"] for a in acme}  # non-empty
    # Globex's only account must never appear for Acme.
    assert "102030405060" not in {a["account_id"] for a in acme}


@pytest.mark.parametrize("path", ["/api/checks", "/api/accounts", "/api/scans", "/api/auth/me"])
def test_missing_credentials_is_401(client, path):
    assert client.get(path).status_code == 401


def test_invalid_api_key_is_401(client):
    assert client.get("/api/accounts", headers={"X-API-Key": "nope"}).status_code == 401


def test_me_reports_identity_via_api_key(client):
    r = client.get("/api/auth/me", headers=key_headers(ACME_ADMIN))
    assert r.status_code == 200
    body = r.json()
    assert body == {"org_id": ACME_ADMIN.org_id, "org_name": ACME_ADMIN.org_name,
                    "role": ACME_ADMIN.role, "email": ACME_ADMIN.email}


def test_me_reports_identity_via_bearer(client):
    r = client.get("/api/auth/me", headers=bearer_headers(client, ACME_VIEWER))
    assert r.status_code == 200
    assert r.json()["role"] == ACME_VIEWER.role and r.json()["org_id"] == ACME_VIEWER.org_id
