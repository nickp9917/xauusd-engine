import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from decimal import Decimal

from src.common.enums import DegradationClass, TriggerDiagnosticReason, TriggerState
from src.layer7_trigger.aging import (
    TRIGGER_AGE_RESET,
    TRIGGER_MAX_AGE,
    accumulate_age,
    apply_expiry,
    is_aged_out,
)


# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

def test_trigger_max_age_is_three():
    assert TRIGGER_MAX_AGE == Decimal("3.0")


def test_trigger_age_reset_is_zero():
    assert TRIGGER_AGE_RESET == Decimal("0.0")


# ---------------------------------------------------------------------------
# accumulate_age — increment per degradation class
# ---------------------------------------------------------------------------

def test_accumulate_none_adds_one_point_zero():
    assert accumulate_age(Decimal("0.0"), DegradationClass.NONE) == Decimal("1.0")


def test_accumulate_intermediate_adds_one_point_five():
    assert accumulate_age(Decimal("0.0"), DegradationClass.DEG_INTERMEDIATE) == Decimal("1.5")


def test_accumulate_mild_adds_two_point_zero():
    assert accumulate_age(Decimal("0.0"), DegradationClass.DEG_MILD) == Decimal("2.0")


def test_accumulate_severe_adds_zero():
    # Engine invalidates before accumulation is reached; increment is 0.0
    assert accumulate_age(Decimal("1.0"), DegradationClass.DEG_SEVERE) == Decimal("1.0")


def test_accumulate_from_nonzero_base_none():
    assert accumulate_age(Decimal("1.0"), DegradationClass.NONE) == Decimal("2.0")


def test_accumulate_from_nonzero_base_intermediate():
    assert accumulate_age(Decimal("1.0"), DegradationClass.DEG_INTERMEDIATE) == Decimal("2.5")


def test_accumulate_from_nonzero_base_mild():
    assert accumulate_age(Decimal("1.0"), DegradationClass.DEG_MILD) == Decimal("3.0")


def test_accumulate_chained_intermediate_then_mild_exact():
    # No rounding during accumulation: 0.0 + 1.5 + 2.0 = 3.5
    age = Decimal("0.0")
    age = accumulate_age(age, DegradationClass.DEG_INTERMEDIATE)
    age = accumulate_age(age, DegradationClass.DEG_MILD)
    assert age == Decimal("3.5")


def test_accumulate_three_none_bars_reaches_three():
    age = Decimal("0.0")
    for _ in range(3):
        age = accumulate_age(age, DegradationClass.NONE)
    assert age == Decimal("3.0")


def test_accumulate_two_none_bars_stays_below_threshold():
    age = Decimal("0.0")
    age = accumulate_age(age, DegradationClass.NONE)
    age = accumulate_age(age, DegradationClass.NONE)
    assert age == Decimal("2.0")
    assert not is_aged_out(age)


# ---------------------------------------------------------------------------
# is_aged_out — threshold boundary (>= 3.0)
# ---------------------------------------------------------------------------

def test_age_zero_not_aged_out():
    assert is_aged_out(Decimal("0.0")) is False


def test_age_one_not_aged_out():
    assert is_aged_out(Decimal("1.0")) is False


def test_age_two_not_aged_out():
    assert is_aged_out(Decimal("2.0")) is False


def test_age_two_point_five_not_aged_out():
    assert is_aged_out(Decimal("2.5")) is False


def test_age_three_is_aged_out():
    assert is_aged_out(Decimal("3.0")) is True


def test_age_above_three_is_aged_out():
    assert is_aged_out(Decimal("3.5")) is True


# ---------------------------------------------------------------------------
# apply_expiry
# ---------------------------------------------------------------------------

def test_apply_expiry_zero_age_returns_confirmed():
    state, age, diag = apply_expiry(Decimal("0.0"))
    assert state == TriggerState.CONFIRMED
    assert age == Decimal("0.0")
    assert diag is None


def test_apply_expiry_two_returns_confirmed():
    state, age, diag = apply_expiry(Decimal("2.0"))
    assert state == TriggerState.CONFIRMED
    assert age == Decimal("2.0")
    assert diag is None


def test_apply_expiry_at_threshold_returns_aged_out():
    state, age, diag = apply_expiry(Decimal("3.0"))
    assert state == TriggerState.AGED_OUT
    assert diag == TriggerDiagnosticReason.TRG_DECAY


def test_apply_expiry_above_threshold_returns_aged_out():
    state, age, diag = apply_expiry(Decimal("3.5"))
    assert state == TriggerState.AGED_OUT
    assert diag == TriggerDiagnosticReason.TRG_DECAY


def test_apply_expiry_age_resets_to_zero_on_aged_out():
    _, age, _ = apply_expiry(Decimal("3.0"))
    assert age == TRIGGER_AGE_RESET


def test_apply_expiry_alive_preserves_exact_age():
    _, age, _ = apply_expiry(Decimal("1.5"))
    assert age == Decimal("1.5")
