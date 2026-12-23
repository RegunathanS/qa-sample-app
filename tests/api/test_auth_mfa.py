"""Spec section C - password + TOTP MFA: happy path, 401 bad/replayed code, 429."""

import time

import pytest

from tests.api.conftest import drain_mfa_rate_limit, totp_now
from tests.conftest import ACME_ADMIN, GLOBEX_VIEWER

pytestmark = [pytest.mark.api, pytest.mark.security]


def _challenge(client, creds=ACME_ADMIN):
    r = client.post("/api/auth/login", json={"email": creds.email, "password": creds.password})
    assert r.status_code == 200, r.text
    assert r.json()["mfa_required"] is True
    return r.json()["challenge_token"]


def test_login_requires_mfa_then_issues_bearer(client):
    token = _challenge(client)
    r = client.post("/api/auth/mfa", json={"challenge_token": token, "code": totp_now(ACME_ADMIN.totp_secret)})
    assert r.status_code == 200, r.text
    body = r.json()
    assert (body["token_type"] == "bearer" and body["org_id"] == ACME_ADMIN.org_id
            and body["role"] == ACME_ADMIN.role)
    # The issued token actually authenticates.
    me = client.get("/api/auth/me", headers={"Authorization": f"Bearer {body['access_token']}"})
    assert me.status_code == 200


def test_bad_password_is_401(client):
    r = client.post("/api/auth/login", json={"email": ACME_ADMIN.email, "password": "wrong"})
    assert r.status_code == 401


def test_bad_mfa_code_is_401(client):
    token = _challenge(client)
    r = client.post("/api/auth/mfa", json={"challenge_token": token, "code": "000000"})
    assert r.status_code == 401


def test_challenge_token_is_single_use(client):
    token = _challenge(client)
    code = totp_now(ACME_ADMIN.totp_secret)
    first = client.post("/api/auth/mfa", json={"challenge_token": token, "code": code})
    assert first.status_code == 200
    # Replaying the same challenge token must fail.
    second = client.post("/api/auth/mfa", json={"challenge_token": token, "code": code})
    assert second.status_code == 401


def test_rate_limit_after_repeated_failures_is_429(client):
    # Dedicated account so the shared per-user failure counter is not perturbed by
    # (or perturbing) the other MFA tests. Tolerant assertion: a 429 must appear,
    # preceded by at least one 401, and no other status may occur.
    #
    # The SUT's failure counter is a 60s sliding window that survives between runs,
    # so drain it first: without this, re-running the suite inside that minute
    # starts already limited and every attempt is a 429. Setup only - the spec
    # assertions below ("429 rate limit") are unchanged.
    drain_mfa_rate_limit(client, GLOBEX_VIEWER)
    token = _challenge(client, GLOBEX_VIEWER)
    statuses = [
        client.post("/api/auth/mfa", json={"challenge_token": token, "code": "000000"}).status_code
        for _ in range(6)
    ]
    assert 429 in statuses, statuses
    assert statuses.index(429) >= 1, statuses          # at least one 401 before the limit kicks in
    assert set(statuses) <= {401, 429}, statuses


@pytest.mark.xfail(strict=True, reason="BUG-11: TOTP code is not single-use; replayable across challenges within its window")
def test_totp_code_cannot_be_replayed_across_challenges(client):
    """A TOTP code, once accepted, must not authenticate a second login in the
    same 30s window (spec: 'single-use TOTP code')."""
    if 30 - int(time.time() % 30) <= 4:
        time.sleep(5)  # avoid window rollover between the two logins
    code = totp_now(ACME_ADMIN.totp_secret)

    t1 = _challenge(client)
    assert client.post("/api/auth/mfa", json={"challenge_token": t1, "code": code}).status_code == 200

    t2 = _challenge(client)
    replay = client.post("/api/auth/mfa", json={"challenge_token": t2, "code": code})
    assert replay.status_code == 401, "same TOTP code was accepted twice"
