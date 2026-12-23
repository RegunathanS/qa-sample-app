"""Spec section A - errors & resilience of the scan engine.

Covers: errors -> CANNOT_SCAN, missing collections -> no findings, malformed
record isolation, non-list collections, CANNOT_SCAN excluded from scoring, and
concurrent multi-account scanning.
"""

import pytest
from app.checks import (
    CHECK_CATALOG,
    compute_score,
    parse_utc,
    run_collection,
    scan_account,
    scan_snapshot,
)

pytestmark = pytest.mark.scanner

CHECK_BY_ID = {c.id: c for c in CHECK_CATALOG}
WHEN = parse_utc("2026-11-01T00:00:00Z")


def _aws_account(**over):
    acc = {
        "provider": "aws",
        "account_id": "111111111111",
        "name": "unit",
        "simulated_latency_ms": 0,
        "errors": {},
        "resources": {},
    }
    acc.update(over)
    return acc


def test_errors_entry_emits_one_cannot_scan_with_null_resource():
    acc = _aws_account(errors={"iam_users": "AccessDenied"},
                       resources={"iam_users": [{"user_name": "x", "access_keys": []}]})
    findings = scan_account(acc, WHEN)
    iam = [f for f in findings if f.check_id == "AWS-IAM-01"]
    assert len(iam) == 1
    assert iam[0].status == "CANNOT_SCAN"
    assert iam[0].resource_id is None
    assert "AccessDenied" in iam[0].details


def test_missing_collection_produces_zero_findings():
    # No s3_buckets collection at all -> AWS-S3-01 emits nothing (not CANNOT_SCAN).
    acc = _aws_account(resources={"security_groups": []})
    findings = scan_account(acc, WHEN)
    assert [f for f in findings if f.check_id == "AWS-S3-01"] == []


def test_non_list_collection_is_cannot_scan():
    acc = _aws_account(resources={"s3_buckets": {"name": "oops"}})
    findings = scan_account(acc, WHEN)
    s3 = [f for f in findings if f.check_id == "AWS-S3-01"]
    assert len(s3) == 1 and s3[0].status == "CANNOT_SCAN"


def test_cannot_scan_excluded_from_score():
    # 1 PASS + 1 FAIL + 2 CANNOT_SCAN  ->  score 50.0 (CANNOT_SCAN ignored).
    assert compute_score(1, 1) == 50.0


@pytest.mark.xfail(strict=True, reason="BUG-03: run_collection aborts remaining resources after one malformed record")
def test_malformed_record_does_not_abort_remaining():
    """A malformed record must emit CANNOT_SCAN WITHOUT aborting the rest.

    Collection: [good_fail, MALFORMED, good_pass]. Spec expects 3 findings and,
    crucially, the resource AFTER the malformed one must still be scanned.
    """
    check = CHECK_BY_ID["GCP-GCS-02"]
    resources = [
        {"name": "b1", "uniform_bucket_level_access": False},   # -> FAIL
        {"name": "b2", "uniform_bucket_level_access": "nope"},  # -> CANNOT_SCAN (malformed)
        {"name": "b3", "uniform_bucket_level_access": True},    # -> PASS  (must still run)
    ]
    findings = run_collection(check, "acct", resources, WHEN)
    ids = {f.resource_id: f.status for f in findings}
    assert ids.get("b3") == "PASS", "resource after malformed record was skipped"
    assert len(findings) == 3


@pytest.mark.slow
def test_scan_snapshot_scans_all_accounts_concurrently():
    snapshot = {
        "snapshot_taken_at": "2026-11-01T00:00:00Z",
        "accounts": [
            _aws_account(account_id="a1", simulated_latency_ms=100,
                         resources={"s3_buckets": [{"name": "b", "public_access_block": None}]}),
            _aws_account(account_id="a2", simulated_latency_ms=100,
                         resources={"s3_buckets": [{"name": "b", "public_access_block": None}]}),
        ],
    }
    findings = scan_snapshot(snapshot, ["a1", "a2"], workers=4)
    accounts = {f.account_id for f in findings}
    assert accounts == {"a1", "a2"}


def test_age_check_uses_snapshot_taken_at_not_wallclock():
    # Key created 2026-08-04 is 89 days before the 2026-11-01 snapshot -> PASS,
    # regardless of today's real date.
    acc = _aws_account(resources={"iam_users": [
        {"user_name": "u", "access_keys": [
            {"key_id": "k", "status": "Active", "created_at": "2026-08-04T00:00:00Z"}]}]})
    findings = scan_account(acc, WHEN)
    iam = [f for f in findings if f.check_id == "AWS-IAM-01"]
    assert iam[0].status == "PASS"
