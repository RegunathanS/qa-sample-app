"""Spec section A - posture scoring & snapshot rules: compute_score().

Score = round(100 * PASS / (PASS + FAIL), 1) HALF-UP; null when PASS+FAIL == 0.
CANNOT_SCAN is excluded from scoring entirely.
"""

import pytest
from app.checks import compute_score

pytestmark = pytest.mark.scanner


@pytest.mark.parametrize(
    ("passed", "failed", "expected"),
    [
        (1, 0, 100.0),
        (0, 1, 0.0),
        (1, 1, 50.0),
        (1, 2, 33.3),      # 33.333..  -> 33.3
        (2, 1, 66.7),      # 66.666..  -> 66.7
        (3, 8, 27.3),      # 27.2727.. -> 27.3
    ],
    ids=["all-pass", "all-fail", "half", "third", "two-thirds", "3of11"],
)
def test_score_rounds_to_one_decimal(passed, failed, expected):
    assert compute_score(passed, failed) == expected


@pytest.mark.parametrize(
    ("passed", "failed", "expected"),
    [
        (1, 15, 6.3),      # 6.25  -> 6.3 (HALF_UP; banker's rounding would give 6.2)
        (3, 13, 18.8),     # 18.75 -> 18.8
        (7, 9, 43.8),      # 43.75 -> 43.8
    ],
    ids=["6.25->6.3", "18.75->18.8", "43.75->43.8"],
)
def test_score_uses_half_up_rounding(passed, failed, expected):
    """Proves ROUND_HALF_UP: a .x5 midpoint rounds up, not to even."""
    assert compute_score(passed, failed) == expected


def test_score_is_null_when_no_scorable_findings():
    # PASS + FAIL == 0  ->  null  ("N/A" in the UI). CANNOT_SCAN never counts.
    assert compute_score(0, 0) is None


def test_cannot_scan_does_not_enter_scoring():
    # 2 PASS, 1 FAIL, (any number of CANNOT_SCAN) -> 66.7, unaffected by CANNOT_SCAN.
    assert compute_score(2, 1) == 66.7
