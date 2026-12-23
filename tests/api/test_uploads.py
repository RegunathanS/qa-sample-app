"""Spec section C - signed uploads: presign validation + PUT content enforcement
(signature 403, expiry 403, size 413, JSON 400)."""

from urllib.parse import parse_qs, urlparse

import pytest

from tests.api.conftest import key_headers
from tests.conftest import ACME_ADMIN

pytestmark = [pytest.mark.api, pytest.mark.security]

VALID_SNAPSHOT = b'{"snapshot_taken_at":"2026-11-01T00:00:00Z","accounts":[]}'


def _presign(client, filename="snap.json", content_type="application/json"):
    r = client.post("/api/uploads/presign", headers=key_headers(ACME_ADMIN),
                    json={"filename": filename, "content_type": content_type})
    assert r.status_code == 201, r.text
    body = r.json()
    q = parse_qs(urlparse(body["upload_url"]).query)
    return body["upload_id"], q["sig"][0], int(q["exp"][0])


def _put(client, upload_id, sig, exp, body):
    return client.put(f"/api/uploads/{upload_id}/content",
                      params={"sig": sig, "exp": exp},
                      headers=key_headers(ACME_ADMIN), content=body)


def test_presign_returns_signed_url_and_limit(client):
    uid, sig, exp = _presign(client)
    assert uid.startswith("upl_") and sig and exp > 0


def test_presign_rejects_non_json_type(client):
    r = client.post("/api/uploads/presign", headers=key_headers(ACME_ADMIN),
                    json={"filename": "snap.txt", "content_type": "text/plain"})
    assert r.status_code == 422


def test_upload_happy_path_is_ready(client):
    uid, sig, exp = _presign(client)
    r = _put(client, uid, sig, exp, VALID_SNAPSHOT)
    assert r.status_code == 200 and r.json()["status"] == "READY"


def test_upload_bad_signature_is_403(client):
    uid, _, exp = _presign(client)
    r = _put(client, uid, "deadbeefdeadbeefdeadbeef", exp, VALID_SNAPSHOT)
    assert r.status_code == 403


def test_upload_expired_signature_is_403(client):
    uid, sig, _ = _presign(client)
    r = _put(client, uid, sig, 1, VALID_SNAPSHOT)  # exp in the past
    assert r.status_code == 403


def test_upload_invalid_json_is_400(client):
    uid, sig, exp = _presign(client)
    r = _put(client, uid, sig, exp, b"this is not json")
    assert r.status_code == 400


def test_upload_unknown_id_is_404(client):
    _, sig, exp = _presign(client)
    r = _put(client, "upl_doesnotexist", sig, exp, VALID_SNAPSHOT)
    assert r.status_code == 404


@pytest.mark.parametrize("bad_name", ["../../etc/passwd", "/abs/evil.json", "a\\b.json"])
@pytest.mark.xfail(strict=True, reason="BUG-09: presign does not reject path-traversal filenames")
def test_presign_rejects_path_traversal(client, bad_name):
    r = client.post("/api/uploads/presign", headers=key_headers(ACME_ADMIN),
                    json={"filename": bad_name, "content_type": "application/json"})
    assert r.status_code == 422


@pytest.mark.xfail(strict=True, reason="BUG-10: PUT content does not enforce max_bytes (should be 413)")
def test_upload_over_max_bytes_is_413(client):
    uid, sig, exp = _presign(client)
    oversized = b'{"pad":"' + b"A" * (5 * 1024 * 1024) + b'"}'  # > 5 MiB, still valid JSON
    r = _put(client, uid, sig, exp, oversized)
    assert r.status_code == 413
