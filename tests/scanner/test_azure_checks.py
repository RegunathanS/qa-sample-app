"""Spec section B - Azure check: AZ-NSG-01 (CRITICAL).

FAIL if an Inbound/Allow rule (case-insensitive) opens 22 or 3389 - as a single
port, a comma list, a range, or '*' - over Tcp or '*' from an internet source
(*, Internet, Any, 0.0.0.0/0). Deny / Outbound / non-internet / UDP -> PASS.
"""

import pytest

pytestmark = pytest.mark.scanner


def _nsg(**rule):
    base = {"direction": "Inbound", "access": "Allow", "protocol": "Tcp",
            "source": "Internet", "destination_ports": "22", "name": "r"}
    base.update(rule)
    return {"rules": [base]}


@pytest.mark.parametrize(
    ("resource", "expected"),
    [
        (_nsg(destination_ports="22"), "FAIL"),
        (_nsg(destination_ports="3389"), "FAIL"),
        (_nsg(destination_ports="*"), "FAIL"),                      # wildcard ports
        (_nsg(destination_ports="20-30"), "FAIL"),                  # range covering 22
        (_nsg(destination_ports="80,3389,443"), "FAIL"),            # list containing 3389
        (_nsg(protocol="*", destination_ports="22"), "FAIL"),       # protocol wildcard
        (_nsg(source="0.0.0.0/0"), "FAIL"),
        (_nsg(source="any"), "FAIL"),                               # case-insensitive source
        (_nsg(access="allow", direction="inbound"), "FAIL"),        # case-insensitive dir/access
        (_nsg(access="Deny"), "PASS"),                              # Deny
        (_nsg(direction="Outbound"), "PASS"),                       # Outbound
        (_nsg(protocol="Udp"), "PASS"),                             # UDP
        (_nsg(source="10.0.0.0/8"), "PASS"),                        # non-internet source
        (_nsg(destination_ports="80,443"), "PASS"),                 # no sensitive port
        (_nsg(destination_ports="23-80"), "PASS"),                  # range excludes 22/3389
    ],
    ids=["p22", "p3389", "wildcard", "range-22", "list-3389", "proto-star",
         "cidr-all", "src-any", "lowercase", "deny", "outbound", "udp",
         "internal-src", "safe-ports", "safe-range"],
)
def test_nsg_rules(ev, taken_at, resource, expected):
    assert ev("AZ-NSG-01", resource, taken_at).status == expected


@pytest.mark.parametrize(
    "resource",
    [
        {"rules": "open"},                                          # rules not a list
        _nsg(destination_ports=None),                               # invalid destination_ports
        _nsg(destination_ports="abc"),                              # non-numeric
    ],
    ids=["rules-not-list", "null-ports", "garbage-ports"],
)
def test_nsg_cannot_scan(ev, taken_at, resource):
    assert ev("AZ-NSG-01", resource, taken_at).status == "CANNOT_SCAN"
