"""Spec section B - verify the bundled acme_inventory.json and derive expected
scan results from it (ground rule: inspect the inventories to know the answers).

Also validates both snapshots against a jsonschema contract.
"""

import pytest

jsonschema = pytest.importorskip("jsonschema")

from app.checks import parse_utc, scan_snapshot

pytestmark = pytest.mark.scanner


SNAPSHOT_SCHEMA = {
    "type": "object",
    "required": ["snapshot_taken_at", "accounts"],
    "properties": {
        "snapshot_taken_at": {"type": "string"},
        "accounts": {
            "type": "array",
            "minItems": 1,
            "items": {
                "type": "object",
                "required": ["provider", "account_id"],
                "properties": {
                    "provider": {"enum": ["aws", "azure", "gcp"]},
                    "account_id": {"type": "string", "minLength": 1},
                    "name": {"type": "string"},
                    "errors": {"type": "object"},
                    "resources": {"type": "object"},
                },
            },
        },
    },
}


def test_acme_snapshot_matches_schema(acme_snapshot):
    jsonschema.validate(acme_snapshot, SNAPSHOT_SCHEMA)


def test_globex_snapshot_matches_schema(globex_snapshot):
    jsonschema.validate(globex_snapshot, SNAPSHOT_SCHEMA)


def test_snapshot_taken_at_is_valid_utc(acme_snapshot):
    assert parse_utc(acme_snapshot["snapshot_taken_at"]).tzinfo is not None


def test_account_ids_are_unique(acme_snapshot):
    ids = [a["account_id"] for a in acme_snapshot["accounts"]]
    assert len(ids) == len(set(ids))


def _status_of(snapshot, resource_id):
    account_ids = [a["account_id"] for a in snapshot["accounts"]]
    findings = scan_snapshot(snapshot, account_ids, workers=4)
    matches = [f for f in findings if f.resource_id == resource_id]
    assert matches, f"no finding for {resource_id}"
    return matches[0].status


# --- expected results derived from data/acme_inventory.json -------------------
@pytest.mark.parametrize(
    ("resource_id", "expected"),
    [
        ("sg-acme-all-open", "FAIL"),     # protocol -1 from 0.0.0.0/0
        ("sg-acme-range-rdp", "FAIL"),    # tcp 3380-3400 (covers 3389) from 0.0.0.0/0
        ("sg-acme-corp-ssh", "PASS"),     # tcp 22 from 198.51.100.0/24 (corp CIDR)
        ("sg-acme-udp-dns", "PASS"),      # udp from 0.0.0.0/0
        ("legacy-sync", "FAIL"),          # active key > 90 days old
        ("ex-vendor", "PASS"),            # inactive key
    ],
    ids=["all-open", "range-rdp", "corp-ssh", "udp", "legacy-sync", "ex-vendor"],
)
def test_expected_acme_findings(acme_snapshot, resource_id, expected):
    assert _status_of(acme_snapshot, resource_id) == expected


@pytest.mark.xfail(strict=True, reason="BUG-01: IPv6 ::/0 SSH exposure not detected")
def test_ipv6_ssh_group_should_fail(acme_snapshot):
    # sg-acme-ssh-v6 opens tcp/22 from ::/0 -> spec FAIL, current build PASS.
    assert _status_of(acme_snapshot, "sg-acme-ssh-v6") == "FAIL"


@pytest.mark.xfail(strict=True, reason="BUG-02: key at exactly 90 days wrongly FAILs")
def test_exactly_90_day_key_should_pass(acme_snapshot):
    # deploy-bot's only active key is exactly 90 days old at snapshot time -> PASS.
    assert _status_of(acme_snapshot, "deploy-bot") == "PASS"


def test_access_denied_collection_is_cannot_scan(acme_snapshot):
    # acme-aws-sandbox (998877665544) has errors.iam_users = AccessDenied.
    findings = scan_snapshot(acme_snapshot, ["998877665544"], workers=4)
    iam = [f for f in findings if f.check_id == "AWS-IAM-01"]
    assert len(iam) == 1 and iam[0].status == "CANNOT_SCAN" and iam[0].resource_id is None
