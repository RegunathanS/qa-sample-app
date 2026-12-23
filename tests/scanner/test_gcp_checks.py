"""Spec section B - GCP checks: GCP-GCS-01, GCP-GCS-02, GCP-VPC-01."""

import pytest

pytestmark = pytest.mark.scanner


# --------------------------------------------------------------------------- #
# GCP-GCS-01 (HIGH) - FAIL if any IAM binding grants a role to allUsers /
#                     allAuthenticatedUsers
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize(
    ("resource", "expected"),
    [
        ({"iam_bindings": [{"role": "roles/storage.objectViewer", "members": ["allUsers"]}]}, "FAIL"),
        ({"iam_bindings": [{"role": "roles/storage.admin", "members": ["allAuthenticatedUsers"]}]}, "FAIL"),
        ({"iam_bindings": [{"role": "roles/storage.admin", "members": ["user:alice@acme.example"]}]}, "PASS"),
        ({"iam_bindings": []}, "PASS"),
    ],
    ids=["allUsers-fail", "allAuth-fail", "named-pass", "empty-pass"],
)
def test_gcs01(ev, taken_at, resource, expected):
    assert ev("GCP-GCS-01", resource, taken_at).status == expected


@pytest.mark.parametrize(
    "resource",
    [
        {"iam_bindings": "public"},                                       # not a list
        {"iam_bindings": [{"role": "r", "members": "allUsers"}]},         # members not a list
    ],
    ids=["bindings-not-list", "members-not-list"],
)
def test_gcs01_cannot_scan(ev, taken_at, resource):
    assert ev("GCP-GCS-01", resource, taken_at).status == "CANNOT_SCAN"


# --------------------------------------------------------------------------- #
# GCP-GCS-02 (LOW) - PASS iff uniform_bucket_level_access is true
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize(
    ("resource", "expected"),
    [
        ({"uniform_bucket_level_access": True}, "PASS"),
        ({"uniform_bucket_level_access": False}, "FAIL"),
    ],
    ids=["true-pass", "false-fail"],
)
def test_gcs02(ev, taken_at, resource, expected):
    assert ev("GCP-GCS-02", resource, taken_at).status == expected


@pytest.mark.parametrize(
    "resource",
    [
        {},                                                  # field missing
        {"uniform_bucket_level_access": "true"},             # non-bool
    ],
    ids=["missing", "non-bool"],
)
def test_gcs02_cannot_scan(ev, taken_at, resource):
    assert ev("GCP-GCS-02", resource, taken_at).status == "CANNOT_SCAN"


# --------------------------------------------------------------------------- #
# GCP-VPC-01 (CRITICAL) - FAIL if enabled, INGRESS, tcp/all on 22/3389 (or
#                         omitted ports) from 0.0.0.0/0 or ::/0
# --------------------------------------------------------------------------- #
def _fw(**over):
    base = {
        "direction": "INGRESS",
        "disabled": False,
        "source_ranges": ["0.0.0.0/0"],
        "allowed": [{"IPProtocol": "tcp", "ports": ["22"]}],
    }
    base.update(over)
    return base


@pytest.mark.parametrize(
    ("resource", "expected"),
    [
        (_fw(), "FAIL"),
        (_fw(source_ranges=["::/0"]), "FAIL"),                                  # IPv6 internet (engine handles this one)
        (_fw(allowed=[{"IPProtocol": "tcp", "ports": ["3389"]}]), "FAIL"),
        (_fw(allowed=[{"IPProtocol": "all"}]), "FAIL"),                         # all protocols
        (_fw(allowed=[{"IPProtocol": "tcp"}]), "FAIL"),                         # ports omitted => all ports
        (_fw(allowed=[{"IPProtocol": "tcp", "ports": ["3380-3400"]}]), "FAIL"), # range covers 3389
        (_fw(disabled=True), "PASS"),                                          # disabled
        (_fw(direction="EGRESS"), "PASS"),                                     # egress
        (_fw(source_ranges=["10.0.0.0/8"]), "PASS"),                           # non-internet
        (_fw(allowed=[{"IPProtocol": "udp", "ports": ["22"]}]), "PASS"),       # udp
        (_fw(allowed=[{"IPProtocol": "tcp", "ports": ["80", "443"]}]), "PASS"),# safe ports
    ],
    ids=["open-ssh", "ipv6", "rdp", "all-proto", "ports-omitted", "range",
         "disabled", "egress", "internal", "udp", "safe"],
)
def test_vpc01(ev, taken_at, resource, expected):
    assert ev("GCP-VPC-01", resource, taken_at).status == expected


@pytest.mark.parametrize(
    "resource",
    [
        {"disabled": "no", "source_ranges": ["0.0.0.0/0"], "allowed": []},     # disabled non-bool
        {"disabled": False, "source_ranges": "0.0.0.0/0", "allowed": []},      # source_ranges not list
        {"disabled": False, "source_ranges": ["0.0.0.0/0"], "allowed": "tcp"}, # allowed not list
    ],
    ids=["disabled-non-bool", "ranges-not-list", "allowed-not-list"],
)
def test_vpc01_cannot_scan(ev, taken_at, resource):
    assert ev("GCP-VPC-01", resource, taken_at).status == "CANNOT_SCAN"
