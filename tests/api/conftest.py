"""API-suite fixtures: a live HTTP client plus auth/scan helpers.

Fully black-box: nothing imports the SUT. The server is reached at API_BASE_URL
(default http://localhost:8000). If it is unreachable the whole API suite skips.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import struct
import time

import httpx
import pytest

from tests.conftest import ACME_ADMIN, ACME_VIEWER, GLOBEX_ADMIN, GLOBEX_VIEWER, Creds


def totp_now(secret: str, when: float | None = None, step_offset: int = 0) -> str:
    """RFC-6238 TOTP (SHA1 / 30s / 6 digits) - same algorithm the SUT verifies."""
    when = time.time() if when is None else when
    counter = int(when // 30) + step_offset
    key = base64.b32decode(secret.upper() + "=" * (-len(secret) % 8))
    digest = hmac.new(key, struct.pack(">Q", counter), hashlib.sha1).digest()
    off = digest[-1] & 0x0F
    code = (struct.unpack(">I", digest[off:off + 4])[0] & 0x7FFFFFFF) % 1_000_000
    return f"{code:06d}"


def _seconds_left_in_window() -> int:
    return 30 - int(time.time() % 30)


@pytest.fixture(scope="session")
def client(api_base_url: str):
    try:
        httpx.get(f"{api_base_url}/api/health", timeout=3.0).raise_for_status()
    except Exception as exc:
        pytest.skip(f"SUT API not reachable at {api_base_url}: {exc}")
    with httpx.Client(base_url=api_base_url, timeout=15.0) as c:
        yield c


def key_headers(creds: Creds) -> dict[str, str]:
    return {"X-API-Key": creds.api_key}


def login_bearer(client: httpx.Client, creds: Creds) -> str:
    """Full password + MFA login, returning a Bearer token. Retries once across a
    TOTP window boundary so it never flakes on a rollover."""
    for attempt in range(2):
        if _seconds_left_in_window() <= 2:
            time.sleep(3)
        login = client.post("/api/auth/login", json={"email": creds.email, "password": creds.password})
        assert login.status_code == 200, login.text
        token = login.json()["challenge_token"]
        mfa = client.post("/api/auth/mfa", json={"challenge_token": token, "code": totp_now(creds.totp_secret)})
        if mfa.status_code == 200:
            return mfa.json()["access_token"]
        if attempt == 0:
            continue
        raise AssertionError(f"MFA login failed: {mfa.status_code} {mfa.text}")
    raise AssertionError("unreachable")


def bearer_headers(client: httpx.Client, creds: Creds) -> dict[str, str]:
    return {"Authorization": f"Bearer {login_bearer(client, creds)}"}


def drain_mfa_rate_limit(client: httpx.Client, creds: Creds, timeout: float = 75.0) -> None:
    """Leave `creds` with an empty MFA failure counter before a rate-limit test.

    The SUT keeps a 60s sliding window of failed MFA attempts per user and clears
    it on any *successful* MFA, so a suite re-run inside that minute would start
    already limited and see nothing but 429s. Polling here is safe: while the user
    is still limited the SUT returns 429 *before* recording a new failure, so this
    can never extend the window it is waiting out.

    Setup only - it asserts nothing about the SUT's behaviour under test.
    """
    deadline = time.time() + timeout
    bad_codes = 0
    while True:
        if _seconds_left_in_window() <= 2:
            time.sleep(3)  # never generate a code across a TOTP rollover
        login = client.post("/api/auth/login", json={"email": creds.email, "password": creds.password})
        assert login.status_code == 200, login.text
        resp = client.post(
            "/api/auth/mfa",
            json={"challenge_token": login.json()["challenge_token"], "code": totp_now(creds.totp_secret)},
        )
        if resp.status_code == 200:
            return  # success clears the SUT's per-user failure counter
        if resp.status_code == 401:
            bad_codes += 1
            if bad_codes > 2:
                raise AssertionError(f"could not obtain a valid TOTP for {creds.email}: {resp.text}")
            continue
        if resp.status_code != 429:
            raise AssertionError(f"unexpected MFA status {resp.status_code}: {resp.text}")
        if time.time() >= deadline:
            raise AssertionError(f"MFA rate limit for {creds.email} did not clear within {timeout}s")
        time.sleep(2)


def wait_for_scan(client: httpx.Client, scan_id: str, headers: dict, timeout: float = 20.0) -> dict:
    deadline = time.time() + timeout
    while time.time() < deadline:
        resp = client.get(f"/api/scans/{scan_id}", headers=headers)
        resp.raise_for_status()
        body = resp.json()
        if body["status"] != "RUNNING":
            return body
        time.sleep(0.25)
    raise AssertionError(f"scan {scan_id} did not finish within {timeout}s")


# --- role credential fixtures ------------------------------------------------
@pytest.fixture
def acme_admin() -> Creds: return ACME_ADMIN


@pytest.fixture
def acme_viewer() -> Creds: return ACME_VIEWER


@pytest.fixture
def globex_admin() -> Creds: return GLOBEX_ADMIN


@pytest.fixture
def globex_viewer() -> Creds: return GLOBEX_VIEWER


@pytest.fixture
def completed_scan(client):
    """Create a full-account scan as Acme admin, wait for completion, yield its id,
    then delete it. Used by findings/CSV/SQL tests."""
    headers = key_headers(ACME_ADMIN)
    resp = client.post("/api/scans", headers=headers, json={})
    assert resp.status_code == 202, resp.text
    scan_id = resp.json()["id"]
    summary = wait_for_scan(client, scan_id, headers)
    assert summary["status"] == "COMPLETED", summary
    yield scan_id
    client.delete(f"/api/scans/{scan_id}", headers=key_headers(ACME_ADMIN))
