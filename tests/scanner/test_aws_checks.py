"""Spec section B - AWS checks: AWS-S3-01, AWS-EC2-01, AWS-IAM-01.

Assertions encode the SPEC. Where the current build deviates, the case is
marked xfail(strict=True) linked to a BUG id, so CI stays green AND the defect
stays documented (ground rule: never weaken an assertion to match a bug).
"""

import pytest

pytestmark = pytest.mark.scanner


# --------------------------------------------------------------------------- #
# AWS-S3-01  (HIGH) - all 4 public_access_block flags must be true
# --------------------------------------------------------------------------- #
PAB_ALL_TRUE = {
    "block_public_acls": True,
    "ignore_public_acls": True,
    "block_public_policy": True,
    "restrict_public_buckets": True,
}


@pytest.mark.parametrize(
    ("block", "expected"),
    [
        (dict(PAB_ALL_TRUE), "PASS"),
        ({**PAB_ALL_TRUE, "block_public_acls": False}, "FAIL"),          # any false -> FAIL
        ({k: v for k, v in PAB_ALL_TRUE.items() if k != "ignore_public_acls"}, "FAIL"),  # missing flag -> FAIL
        (None, "FAIL"),                                                  # null block -> FAIL
    ],
    ids=["all-true-pass", "one-false-fail", "missing-flag-fail", "null-block-fail"],
)
def test_s3_pass_fail(ev, taken_at, block, expected):
    assert ev("AWS-S3-01", {"public_access_block": block}, taken_at).status == expected


@pytest.mark.parametrize(
    "resource",
    [
        {},                                                   # public_access_block field absent
        {"public_access_block": {"block_public_acls": "yes", "ignore_public_acls": True,
                                 "block_public_policy": True, "restrict_public_buckets": True}},  # non-bool flag
        {"public_access_block": "enabled"},                   # non-object block
    ],
    ids=["missing-field", "non-bool-flag", "non-object-block"],
)
def test_s3_cannot_scan(ev, taken_at, resource):
    assert ev("AWS-S3-01", resource, taken_at).status == "CANNOT_SCAN"


# --------------------------------------------------------------------------- #
# AWS-EC2-01 (CRITICAL) - no SSH(22)/RDP(3389) over tcp or -1 from internet
# --------------------------------------------------------------------------- #
def _sg(proto, from_port, to_port, cidrs):
    return {"ingress": [{"protocol": proto, "from_port": from_port, "to_port": to_port, "cidrs": cidrs}]}


@pytest.mark.parametrize(
    ("resource", "expected"),
    [
        (_sg("tcp", 22, 22, ["0.0.0.0/0"]), "FAIL"),
        (_sg("tcp", 3389, 3389, ["0.0.0.0/0"]), "FAIL"),
        (_sg("tcp", 3380, 3400, ["0.0.0.0/0"]), "FAIL"),         # 3389 inside range
        (_sg("-1", None, None, ["0.0.0.0/0"]), "FAIL"),          # all protocols
        (_sg("udp", 22, 22, ["0.0.0.0/0"]), "PASS"),             # UDP only
        (_sg("tcp", 22, 22, ["198.51.100.0/24"]), "PASS"),       # non-internet CIDR
        (_sg("tcp", 1, 21, ["0.0.0.0/0"]), "PASS"),              # range excludes 22/3389
        # SPEC: ::/0 is the internet too -> must FAIL. Current build omits ::/0.
        pytest.param(
            _sg("tcp", 22, 22, ["::/0"]), "FAIL",
            marks=pytest.mark.xfail(strict=True, reason="BUG-01: AWS-EC2-01 ignores IPv6 ::/0"),
            id="ipv6-ssh-open",
        ),
    ],
    ids=["tcp22", "tcp3389", "range-rdp", "all-proto", "udp-only", "corp-cidr", "range-safe", "ipv6"],
)
def test_ec2_rules(ev, taken_at, resource, expected):
    assert ev("AWS-EC2-01", resource, taken_at).status == expected


def test_ec2_ingress_not_list_is_cannot_scan(ev, taken_at):
    assert ev("AWS-EC2-01", {"ingress": "open"}, taken_at).status == "CANNOT_SCAN"


# --------------------------------------------------------------------------- #
# AWS-IAM-01 (MEDIUM) - active key age > 90d FAILs; exactly 90d is PASS
# --------------------------------------------------------------------------- #
def _user(status, created_at):
    return {"access_keys": [{"key_id": "AKIA0001", "status": status, "created_at": created_at}]}


@pytest.mark.parametrize(
    ("resource", "expected"),
    [
        (_user("Active", "2026-07-01T00:00:00Z"), "FAIL"),      # 123 days
        (_user("Active", "2026-08-02T00:00:00Z"), "FAIL"),      # 91 days
        (_user("Active", "2026-08-04T00:00:00Z"), "PASS"),      # 89 days
        (_user("Inactive", "2020-01-01T00:00:00Z"), "PASS"),    # inactive, any age
        # SPEC: exactly 90 days is PASS (<= 90d). Current build uses >= -> FAIL.
        pytest.param(
            _user("Active", "2026-08-03T00:00:00Z"), "PASS",
            marks=pytest.mark.xfail(strict=True, reason="BUG-02: AWS-IAM-01 off-by-one; exactly 90d must PASS"),
            id="exactly-90-days",
        ),
    ],
    ids=["old-fail", "91d-fail", "89d-pass", "inactive-pass", "boundary-90d"],
)
def test_iam_key_age(ev, taken_at, resource, expected):
    assert ev("AWS-IAM-01", resource, taken_at).status == expected


@pytest.mark.parametrize(
    "resource",
    [
        {"access_keys": [{"key_id": "k", "status": "Rotating", "created_at": "2026-01-01T00:00:00Z"}]},  # unknown status
        {"access_keys": [{"key_id": "k", "status": "Active", "created_at": None}]},                      # bad timestamp
        {"access_keys": "two"},                                                                          # not a list
    ],
    ids=["unknown-status", "null-created-at", "keys-not-list"],
)
def test_iam_cannot_scan(ev, taken_at, resource):
    assert ev("AWS-IAM-01", resource, taken_at).status == "CANNOT_SCAN"
