from dataclasses import dataclass


# ---------------------------------------------------------------------------
# Per-timeframe fractal pivot span (N_PIVOT) — spec section 0
# ---------------------------------------------------------------------------

N_PIVOT_BY_GRANULARITY: dict[str, int] = {
    "M5":  2,
    "M15": 2,
    "M30": 3,
    "H1":  3,
    "H4":  3,
    "D":   3,
    "D1":  3,
}


# ---------------------------------------------------------------------------
# Frozen structure constants — user-authorized values for test block 1
# All values are fixed. Do not change without explicit versioned authorization.
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class StructureConstants:
    """
    Pre-declared frozen constants for the Layer 3 Structure Engine.

    All values must be explicitly provided at instantiation.
    No field-level defaults exist except TRANSITION_BOS_COUNT = 1,
    which is the only value given a default in the final spec.

    Frozen values authorized for test block 1:
        ATR_LENGTH            = 14
        SIG_MULT              = 0.5
        BOS_MULT              = 0.1
        RANGE_TOL_MULT        = 0.5
        RANGE_MIN_TOUCH_COUNT = 2
        CHOP_MAX_SWING_MULT   = 1.0
        TRANSITION_BOS_COUNT  = 1
        CHOP_ALT_COUNT        = 3
        CHOP_WINDOW           = 20
        FP_CONTINUATION_WINDOW = 5
    """

    ATR_LENGTH:             int
    SIG_MULT:               float
    BOS_MULT:               float
    RANGE_TOL_MULT:         float
    RANGE_MIN_TOUCH_COUNT:  int
    CHOP_MAX_SWING_MULT:    float
    TRANSITION_BOS_COUNT:   int
    CHOP_ALT_COUNT:         int
    CHOP_WINDOW:            int
    FP_CONTINUATION_WINDOW: int


def make_test_block_1_constants() -> StructureConstants:
    """
    Return the user-authorized frozen constants for test block 1.
    These values are fixed and must not be altered during this test block.
    """
    return StructureConstants(
        ATR_LENGTH=14,
        SIG_MULT=0.5,
        BOS_MULT=0.1,
        RANGE_TOL_MULT=0.5,
        RANGE_MIN_TOUCH_COUNT=2,
        CHOP_MAX_SWING_MULT=1.0,
        TRANSITION_BOS_COUNT=1,
        CHOP_ALT_COUNT=3,
        CHOP_WINDOW=20,
        FP_CONTINUATION_WINDOW=5,
    )
