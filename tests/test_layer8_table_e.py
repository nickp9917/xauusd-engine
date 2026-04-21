import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.common.enums import (
    CandidateClass, DPStatus, ReadinessCause, ReadinessState,
    ThirtyMProfile, TriggerState,
)
from src.layer8_readiness.table_e import evaluate_table_e


# ---------------------------------------------------------------------------
# Tier 1 — candidate_class terminates before profile/DP/trigger
# ---------------------------------------------------------------------------

def test_none_candidate_produces_no_setup():
    state, cause = evaluate_table_e(CandidateClass.NONE, ThirtyMProfile.P1, DPStatus.DP_PERMITTED, TriggerState.CONFIRMED)
    assert state == ReadinessState.NO_SETUP
    assert cause == ReadinessCause.RDY_NO_CANDIDATE


def test_none_candidate_dp_irrelevant():
    state, _ = evaluate_table_e(CandidateClass.NONE, ThirtyMProfile.P1, DPStatus.DP_BLOCKED, TriggerState.NO_TRIGGER)
    assert state == ReadinessState.NO_SETUP


def test_dormant_candidate_produces_setup_developing():
    state, cause = evaluate_table_e(CandidateClass.DORMANT, ThirtyMProfile.P1, DPStatus.DP_PERMITTED, TriggerState.CONFIRMED)
    assert state == ReadinessState.SETUP_DEVELOPING
    assert cause == ReadinessCause.RDY_30M_DORMANT


def test_dormant_candidate_trigger_irrelevant():
    state, cause = evaluate_table_e(CandidateClass.DORMANT, ThirtyMProfile.P6, DPStatus.DP_BLOCKED, TriggerState.NO_TRIGGER)
    assert state == ReadinessState.SETUP_DEVELOPING
    assert cause == ReadinessCause.RDY_30M_DORMANT


def test_observational_candidate_produces_setup_developing():
    state, cause = evaluate_table_e(CandidateClass.OBSERVATIONAL, ThirtyMProfile.P1, DPStatus.DP_PERMITTED, TriggerState.CONFIRMED)
    assert state == ReadinessState.SETUP_DEVELOPING
    assert cause == ReadinessCause.RDY_OBSERVATIONAL_ONLY


def test_observational_candidate_trigger_irrelevant():
    state, cause = evaluate_table_e(CandidateClass.OBSERVATIONAL, ThirtyMProfile.P2, DPStatus.DP_RESTRICTED, TriggerState.NO_TRIGGER)
    assert state == ReadinessState.SETUP_DEVELOPING
    assert cause == ReadinessCause.RDY_OBSERVATIONAL_ONLY


# ---------------------------------------------------------------------------
# Tier 2 — non-supportive 30M profiles terminate for ACTIVE
# ---------------------------------------------------------------------------

def test_active_p4_failed_pullback():
    state, cause = evaluate_table_e(CandidateClass.ACTIVE, ThirtyMProfile.P4, DPStatus.DP_PERMITTED, TriggerState.CONFIRMED)
    assert state == ReadinessState.SETUP_DEVELOPING
    assert cause == ReadinessCause.RDY_30M_FAILED_PULLBACK


def test_active_p5_transition():
    state, cause = evaluate_table_e(CandidateClass.ACTIVE, ThirtyMProfile.P5, DPStatus.DP_PERMITTED, TriggerState.CONFIRMED)
    assert state == ReadinessState.SETUP_DEVELOPING
    assert cause == ReadinessCause.RDY_30M_TRANSITION


def test_active_p6_range():
    state, cause = evaluate_table_e(CandidateClass.ACTIVE, ThirtyMProfile.P6, DPStatus.DP_PERMITTED, TriggerState.CONFIRMED)
    assert state == ReadinessState.SETUP_DEVELOPING
    assert cause == ReadinessCause.RDY_30M_RANGE


def test_active_p7_unsupportive_pullback():
    state, cause = evaluate_table_e(CandidateClass.ACTIVE, ThirtyMProfile.P7, DPStatus.DP_PERMITTED, TriggerState.CONFIRMED)
    assert state == ReadinessState.SETUP_DEVELOPING
    assert cause == ReadinessCause.RDY_30M_UNSUPPORTIVE_PULLBACK


def test_active_p8_modifier_permitted_block():
    state, cause = evaluate_table_e(CandidateClass.ACTIVE, ThirtyMProfile.P8, DPStatus.DP_PERMITTED, TriggerState.CONFIRMED)
    assert state == ReadinessState.SETUP_DEVELOPING
    assert cause == ReadinessCause.RDY_30M_MODIFIER_PERMITTED_BLOCK


def test_active_p9a_dormant():
    state, cause = evaluate_table_e(CandidateClass.ACTIVE, ThirtyMProfile.P9A, DPStatus.DP_PERMITTED, TriggerState.CONFIRMED)
    assert state == ReadinessState.SETUP_DEVELOPING
    assert cause == ReadinessCause.RDY_30M_DORMANT


def test_active_p9b_dormant():
    state, cause = evaluate_table_e(CandidateClass.ACTIVE, ThirtyMProfile.P9B, DPStatus.DP_PERMITTED, TriggerState.CONFIRMED)
    assert state == ReadinessState.SETUP_DEVELOPING
    assert cause == ReadinessCause.RDY_30M_DORMANT


def test_non_supportive_profile_dp_not_evaluated():
    # DP_BLOCKED on non-supportive profile → still SETUP_DEVELOPING, not CONTEXT_BLOCKED
    state, cause = evaluate_table_e(CandidateClass.ACTIVE, ThirtyMProfile.P6, DPStatus.DP_BLOCKED, TriggerState.CONFIRMED)
    assert state == ReadinessState.SETUP_DEVELOPING
    assert cause == ReadinessCause.RDY_30M_RANGE


# ---------------------------------------------------------------------------
# Tier 3 — DP_BLOCKED terminates for ACTIVE + supportive
# ---------------------------------------------------------------------------

def test_active_p1_dp_blocked_context_blocked():
    state, cause = evaluate_table_e(CandidateClass.ACTIVE, ThirtyMProfile.P1, DPStatus.DP_BLOCKED, TriggerState.CONFIRMED)
    assert state == ReadinessState.CONTEXT_BLOCKED
    assert cause == ReadinessCause.RDY_DP_BLOCKED


def test_active_p2_dp_blocked():
    state, cause = evaluate_table_e(CandidateClass.ACTIVE, ThirtyMProfile.P2, DPStatus.DP_BLOCKED, TriggerState.NO_TRIGGER)
    assert state == ReadinessState.CONTEXT_BLOCKED
    assert cause == ReadinessCause.RDY_DP_BLOCKED


def test_active_p3_dp_blocked_suspended_trigger():
    state, cause = evaluate_table_e(CandidateClass.ACTIVE, ThirtyMProfile.P3, DPStatus.DP_BLOCKED, TriggerState.SUSPENDED)
    assert state == ReadinessState.CONTEXT_BLOCKED
    assert cause == ReadinessCause.RDY_DP_BLOCKED


# ---------------------------------------------------------------------------
# Tier 4 — trigger state (ACTIVE + supportive + not DP_BLOCKED)
# ---------------------------------------------------------------------------

def test_confirmed_dp_permitted_ready():
    state, cause = evaluate_table_e(CandidateClass.ACTIVE, ThirtyMProfile.P1, DPStatus.DP_PERMITTED, TriggerState.CONFIRMED)
    assert state == ReadinessState.READY
    assert cause == ReadinessCause.NONE


def test_confirmed_dp_restricted_restricted_ready():
    state, cause = evaluate_table_e(CandidateClass.ACTIVE, ThirtyMProfile.P1, DPStatus.DP_RESTRICTED, TriggerState.CONFIRMED)
    assert state == ReadinessState.RESTRICTED_READY
    assert cause == ReadinessCause.NONE


def test_no_trigger_dp_permitted_trigger_pending():
    state, cause = evaluate_table_e(CandidateClass.ACTIVE, ThirtyMProfile.P1, DPStatus.DP_PERMITTED, TriggerState.NO_TRIGGER)
    assert state == ReadinessState.TRIGGER_PENDING
    assert cause == ReadinessCause.RDY_TRIGGER_PENDING


def test_no_trigger_dp_restricted_trigger_pending():
    state, cause = evaluate_table_e(CandidateClass.ACTIVE, ThirtyMProfile.P1, DPStatus.DP_RESTRICTED, TriggerState.NO_TRIGGER)
    assert state == ReadinessState.TRIGGER_PENDING
    assert cause == ReadinessCause.RDY_TRIGGER_PENDING


def test_suspended_trigger_context_blocked():
    state, cause = evaluate_table_e(CandidateClass.ACTIVE, ThirtyMProfile.P2, DPStatus.DP_PERMITTED, TriggerState.SUSPENDED)
    assert state == ReadinessState.CONTEXT_BLOCKED
    assert cause == ReadinessCause.RDY_TRIGGER_SUSPENDED


def test_suspended_trigger_dp_restricted_still_context_blocked():
    state, cause = evaluate_table_e(CandidateClass.ACTIVE, ThirtyMProfile.P3, DPStatus.DP_RESTRICTED, TriggerState.SUSPENDED)
    assert state == ReadinessState.CONTEXT_BLOCKED
    assert cause == ReadinessCause.RDY_TRIGGER_SUSPENDED


def test_p1_p2_p3_all_supportive_reach_ready():
    for profile in (ThirtyMProfile.P1, ThirtyMProfile.P2, ThirtyMProfile.P3):
        state, _ = evaluate_table_e(CandidateClass.ACTIVE, profile, DPStatus.DP_PERMITTED, TriggerState.CONFIRMED)
        assert state == ReadinessState.READY
