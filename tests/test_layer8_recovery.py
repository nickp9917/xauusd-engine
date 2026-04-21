import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from decimal import Decimal

from src.common.enums import DPStatus
from src.layer8_readiness.recovery import (
    RECOVERY_EXCEPTION_THRESHOLD,
    compute_recovery_deficiency_ratio,
    compute_restricted_recovery_incomplete_active,
    exception_condition_satisfied,
)


# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

def test_threshold_is_zero_point_one():
    assert RECOVERY_EXCEPTION_THRESHOLD == Decimal("0.1000")


# ---------------------------------------------------------------------------
# compute_restricted_recovery_incomplete_active
# ---------------------------------------------------------------------------

def test_rrcia_true_when_all_conditions_met():
    assert compute_restricted_recovery_incomplete_active(
        recovery_requirement_attached=True,
        recovery_requirement_satisfied=False,
        directional_permission=DPStatus.DP_RESTRICTED,
    ) is True


def test_rrcia_false_when_not_attached():
    assert compute_restricted_recovery_incomplete_active(
        recovery_requirement_attached=False,
        recovery_requirement_satisfied=False,
        directional_permission=DPStatus.DP_RESTRICTED,
    ) is False


def test_rrcia_false_when_satisfied():
    assert compute_restricted_recovery_incomplete_active(
        recovery_requirement_attached=True,
        recovery_requirement_satisfied=True,
        directional_permission=DPStatus.DP_RESTRICTED,
    ) is False


def test_rrcia_false_when_dp_permitted():
    assert compute_restricted_recovery_incomplete_active(
        recovery_requirement_attached=True,
        recovery_requirement_satisfied=False,
        directional_permission=DPStatus.DP_PERMITTED,
    ) is False


def test_rrcia_false_when_dp_blocked():
    assert compute_restricted_recovery_incomplete_active(
        recovery_requirement_attached=True,
        recovery_requirement_satisfied=False,
        directional_permission=DPStatus.DP_BLOCKED,
    ) is False


# ---------------------------------------------------------------------------
# compute_recovery_deficiency_ratio
# ---------------------------------------------------------------------------

def test_ratio_normal_case():
    # ref=2000, boundary=1900 → total=100; close=2050 → numerator=50; ratio=0.5
    result = compute_recovery_deficiency_ratio(2050.0, 2000.0, 1900.0)
    assert result == Decimal("0.5000")


def test_ratio_fully_recovered():
    # close == ref → numerator=0 → ratio=0.0
    result = compute_recovery_deficiency_ratio(2000.0, 2000.0, 1900.0)
    assert result == Decimal("0.0000")


def test_ratio_zero_denominator_returns_none():
    # ref == boundary → denominator=0 → None
    result = compute_recovery_deficiency_ratio(2000.0, 1900.0, 1900.0)
    assert result is None


def test_ratio_none_recovery_reference_level():
    result = compute_recovery_deficiency_ratio(2000.0, None, 1900.0)
    assert result is None


def test_ratio_none_candidate_invalidation_boundary():
    result = compute_recovery_deficiency_ratio(2000.0, 2000.0, None)
    assert result is None


def test_ratio_both_none():
    result = compute_recovery_deficiency_ratio(2000.0, None, None)
    assert result is None


def test_ratio_rounded_half_up():
    # ref=2000, boundary=1997 → total=3; close=2000.5 → numerator=0.5; raw=0.166666...
    # 0.16666... rounded ROUND_HALF_UP to 4dp = 0.1667
    result = compute_recovery_deficiency_ratio(2000.5, 2000.0, 1997.0)
    assert result == Decimal("0.1667")


def test_ratio_exactly_at_threshold():
    # Construct so ratio = exactly 0.1000
    # ref=2000, boundary=1900 → total=100; numerator must be 10 → close=2010
    result = compute_recovery_deficiency_ratio(2010.0, 2000.0, 1900.0)
    assert result == Decimal("0.1000")


def test_ratio_just_below_threshold():
    # numerator=9.99 → 9.99/100 = 0.0999
    result = compute_recovery_deficiency_ratio(2009.99, 2000.0, 1900.0)
    assert result == Decimal("0.0999")


def test_ratio_above_one_allowed():
    # close overshoots past boundary → numerator > denominator
    result = compute_recovery_deficiency_ratio(1850.0, 2000.0, 1900.0)
    assert result is not None
    assert result > Decimal("1.0000")


# ---------------------------------------------------------------------------
# exception_condition_satisfied
# ---------------------------------------------------------------------------

def test_exception_satisfied_below_threshold():
    assert exception_condition_satisfied(Decimal("0.0999")) is True


def test_exception_not_satisfied_at_threshold():
    # equality does NOT satisfy
    assert exception_condition_satisfied(Decimal("0.1000")) is False


def test_exception_not_satisfied_above_threshold():
    assert exception_condition_satisfied(Decimal("0.5000")) is False


def test_exception_satisfied_at_zero():
    assert exception_condition_satisfied(Decimal("0.0000")) is True
