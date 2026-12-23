"""Shared fixtures and configuration for the whole QA suite.

Everything the SUT needs to be reached is read from environment variables so the
suite stays fully black-box (ground rule: do not alter backend/, frontend/, data/):

    API_BASE_URL   default http://localhost:8000
    WEB_BASE_URL   default http://localhost:3000
    DB_PATH        host path to the SQLite db for direct assertions (optional)

Credentials come from the environment too (ground rule: "credentials via
environment variables"), one variable per field:

    MG_<ACCOUNT>_API_KEY / _EMAIL / _PASSWORD / _TOTP_SECRET / _ORG_ID / _ORG_NAME

where <ACCOUNT> is ACME_ADMIN, ACME_VIEWER, GLOBEX_ADMIN or GLOBEX_VIEWER. The
defaults are the local staging values published in README.md / the assignment
PDF - test-only values for a localhost sample app - so the suite runs with no
configuration, while another deployment can be targeted without editing a test.
No credential is ever committed in a form the suite cannot override.

`role` is deliberately NOT env-driven: it names which fixture is which
("the viewer"), and is test structure rather than a credential.
"""

from __future__ import annotations

import os
from dataclasses import dataclass

import pytest


@dataclass(frozen=True)
class Creds:
    org_id: str
    org_name: str
    role: str
    api_key: str
    email: str
    password: str
    totp_secret: str


def _creds(account: str, *, role: str, org_id: str, org_name: str,
           api_key: str, email: str, password: str, totp_secret: str) -> Creds:
    """Build a Creds, letting MG_<ACCOUNT>_<FIELD> override each published default."""

    def env(field: str, default: str) -> str:
        return os.environ.get(f"MG_{account}_{field}", default)

    return Creds(
        org_id=env("ORG_ID", org_id),
        org_name=env("ORG_NAME", org_name),
        role=role,
        api_key=env("API_KEY", api_key),
        email=env("EMAIL", email),
        password=env("PASSWORD", password),
        totp_secret=env("TOTP_SECRET", totp_secret),
    )


# Defaults mirror backend/app/config.py (staging test values only).
ACME_ADMIN = _creds(
    "ACME_ADMIN", role="admin", org_id="org_acme", org_name="Org Acme",
    api_key="acme-admin-key-01", email="alice@acme.example",
    password="AcmeAdmin!2026", totp_secret="JBSWY3DPEHPK3PXP",
)
ACME_VIEWER = _creds(
    "ACME_VIEWER", role="viewer", org_id="org_acme", org_name="Org Acme",
    api_key="acme-viewer-key-01", email="bob@acme.example",
    password="AcmeViewer!2026", totp_secret="JBSWY3DPEHPK3PXQ",
)
GLOBEX_ADMIN = _creds(
    "GLOBEX_ADMIN", role="admin", org_id="org_globex", org_name="Org Globex",
    api_key="globex-admin-key-01", email="carol@globex.example",
    password="GlobexAdmin!2026", totp_secret="JBSWY3DPEHPK3PXR",
)
GLOBEX_VIEWER = _creds(
    "GLOBEX_VIEWER", role="viewer", org_id="org_globex", org_name="Org Globex",
    api_key="globex-viewer-key-01", email="dan@globex.example",
    password="GlobexViewer!2026", totp_secret="JBSWY3DPEHPK3PXS",
)

ALL_CREDS = {
    "acme_admin": ACME_ADMIN,
    "acme_viewer": ACME_VIEWER,
    "globex_admin": GLOBEX_ADMIN,
    "globex_viewer": GLOBEX_VIEWER,
}


@pytest.fixture(scope="session")
def api_base_url() -> str:
    return os.environ.get("API_BASE_URL", "http://localhost:8000").rstrip("/")


@pytest.fixture(scope="session")
def web_base_url() -> str:
    return os.environ.get("WEB_BASE_URL", "http://localhost:3000").rstrip("/")


@pytest.fixture(scope="session")
def db_path() -> str | None:
    return os.environ.get("DB_PATH")
