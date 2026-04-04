import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest
from src.common.enums import (
    AuthorizationResult, CandidateClass, CandidateTransition,
    DPStatus, ReadinessCause, ReadinessState, ThirtyMProfile, TriggerSignal,
)
from src.common.schemas import CandidateState
from src.layer5_exec.candidate import apply_transition
from src.layer5_exec.tables import (
    authorization_reducer,
    check_overlays,
    table_b_allowed,
    table_c,
    table_d_triggerable,
    table_e,
    table_f_auth_allowed,
)


def _cand(cls: CandidateClass, eligible: bool = False, bar: int = 0) -> CandidateState:
    return CandidateState(
        candidate_class=cls,
        dormant_reactivation_eligible=eligible,
        bar_index_created=bar,
    )


# ---------------------------------------------------------------------------
# Table B
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("profile", [
    ThirtyMProfile.P1, ThirtyMProfile.P2, ThirtyMProfile.P3,
    ThirtyMProfile.P4, ThirtyMProfile.P5, ThirtyMProfile.P6, ThirtyMProfile.P7,
])
def test_table_b_allowed_p1_through_p7(profile):
    assert table_b_allowed(profile) is True


@pytest.mark.parametrize("profile", [
    ThirtyMProfile.P8, ThirtyMProfile.P9A, ThirtyMProfile.P9B,
])
def test_table_b_not_allowed_p8_p9(profile):
    assert table_b_allowed(profile) is False


# ---------------------------------------------------------------------------
# Table C — None existing
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("profile", [
    ThirtyMProfile.P1, ThirtyMProfile.P2, ThirtyMProfile.P3,
    ThirtyMProfile.P4, ThirtyMProfile.P5, ThirtyMProfile.P6, ThirtyMProfile.P7,
])
def test_table_c_none_p1_p7_no_change(profile):
    assert table_c(_cand(CandidateClass.NONE), profile) == CandidateTransition.NO_CHANGE


@pytest.mark.parametrize("profile", [ThirtyMProfile.P8, ThirtyMProfile.P9A, ThirtyMProfile.P9B])
def test_table_c_none_p8_p9_invalidate(profile):
    assert table_c(_cand(CandidateClass.NONE), profile) == CandidateTransition.INVALIDATE_ALL


# ---------------------------------------------------------------------------
# Table C — Observational existing
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("profile", [
    ThirtyMProfile.P1, ThirtyMProfile.P2, ThirtyMProfile.P3,
    ThirtyMProfile.P4, ThirtyMProfile.P5, ThirtyMProfile.P6, ThirtyMProfile.P7,
])
def test_table_c_observational_p1_p7_keep(profile):
    assert table_c(_cand(CandidateClass.OBSERVATIONAL), profile) == CandidateTransition.KEEP_OBSERVATIONAL


@pytest.mark.parametrize("profile", [ThirtyMProfile.P8, ThirtyMProfile.P9A, ThirtyMProfile.P9B])
def test_table_c_observational_p8_p9_invalidate(profile):
    assert table_c(_cand(CandidateClass.OBSERVATIONAL), profile) == CandidateTransition.INVALIDATE_ALL


# ---------------------------------------------------------------------------
# Table C — Active existing
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("profile", [ThirtyMProfile.P1, ThirtyMProfile.P2, ThirtyMProfile.P3])
def test_table_c_active_p1_p3_keep_active(profile):
    assert table_c(_cand(CandidateClass.ACTIVE), profile) == CandidateTransition.KEEP_ACTIVE


@pytest.mark.parametrize("profile", [
    ThirtyMProfile.P4, ThirtyMProfile.P5, ThirtyMProfile.P6, ThirtyMProfile.P7,
])
def test_table_c_active_p4_p7_active_to_dormant(profile):
    assert table_c(_cand(CandidateClass.ACTIVE), profile) == CandidateTransition.ACTIVE_TO_DORMANT


@pytest.mark.parametrize("profile", [ThirtyMProfile.P8, ThirtyMProfile.P9A, ThirtyMProfile.P9B])
def test_table_c_active_p8_p9_invalidate(profile):
    assert table_c(_cand(CandidateClass.ACTIVE), profile) == CandidateTransition.INVALIDATE_ALL


# ---------------------------------------------------------------------------
# Table C — Dormant existing, reactivation_eligible=True
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("profile", [ThirtyMProfile.P1, ThirtyMProfile.P2, ThirtyMProfile.P3])
def test_table_c_dormant_eligible_true_p1_p3_reactivate(profile):
    assert table_c(_cand(CandidateClass.DORMANT, eligible=True), profile) == CandidateTransition.DORMANT_TO_ACTIVE


@pytest.mark.parametrize("profile", [
    ThirtyMProfile.P4, ThirtyMProfile.P5, ThirtyMProfile.P6, ThirtyMProfile.P7,
])
def test_table_c_dormant_eligible_true_p4_p7_keep_dormant(profile):
    assert table_c(_cand(CandidateClass.DORMANT, eligible=True), profile) == CandidateTransition.KEEP_DORMANT


@pytest.mark.parametrize("profile", [ThirtyMProfile.P8, ThirtyMProfile.P9A, ThirtyMProfile.P9B])
def test_table_c_dormant_eligible_true_p8_p9_invalidate(profile):
    assert table_c(_cand(CandidateClass.DORMANT, eligible=True), profile) == CandidateTransition.INVALIDATE_ALL


# ---------------------------------------------------------------------------
# Table C — Dormant existing, reactivation_eligible=False
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("profile", [
    ThirtyMProfile.P1, ThirtyMProfile.P2, ThirtyMProfile.P3,
    ThirtyMProfile.P4, ThirtyMProfile.P5, ThirtyMProfile.P6, ThirtyMProfile.P7,
])
def test_table_c_dormant_eligible_false_p1_p7_keep_dormant(profile):
    assert table_c(_cand(CandidateClass.DORMANT, eligible=False), profile) == CandidateTransition.KEEP_DORMANT


@pytest.mark.parametrize("profile", [ThirtyMProfile.P8, ThirtyMProfile.P9A, ThirtyMProfile.P9B])
def test_table_c_dormant_eligible_false_p8_p9_invalidate(profile):
    assert table_c(_cand(CandidateClass.DORMANT, eligible=False), profile) == CandidateTransition.INVALIDATE_ALL


# ---------------------------------------------------------------------------
# apply_transition
# ---------------------------------------------------------------------------

def test_apply_transition_invalidate_all_returns_none_state():
    prior = _cand(CandidateClass.ACTIVE, bar=5)
    result = apply_transition(prior, CandidateTransition.INVALIDATE_ALL)
    assert result.candidate_class == CandidateClass.NONE
    assert result.bar_index_created == -1


def test_apply_transition_keep_returns_same_object():
    prior = _cand(CandidateClass.OBSERVATIONAL, bar=3)
    for t in (
        CandidateTransition.NO_CHANGE,
        CandidateTransition.KEEP_OBSERVATIONAL,
        CandidateTransition.KEEP_ACTIVE,
        CandidateTransition.KEEP_DORMANT,
    ):
        assert apply_transition(prior, t) is prior


def test_apply_transition_active_to_dormant_sets_eligible_true():
    prior = _cand(CandidateClass.ACTIVE, eligible=False, bar=7)
    result = apply_transition(prior, CandidateTransition.ACTIVE_TO_DORMANT)
    assert result.candidate_class == CandidateClass.DORMANT
    assert result.dormant_reactivation_eligible is True
    assert result.bar_index_created == 7


def test_apply_transition_dormant_to_active_clears_eligible():
    prior = _cand(CandidateClass.DORMANT, eligible=True, bar=4)
    result = apply_transition(prior, CandidateTransition.DORMANT_TO_ACTIVE)
    assert result.candidate_class == CandidateClass.ACTIVE
    assert result.dormant_reactivation_eligible is False
    assert result.bar_index_created == 4


# ---------------------------------------------------------------------------
# Table D
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("profile", [ThirtyMProfile.P1, ThirtyMProfile.P2, ThirtyMProfile.P3])
def test_table_d_active_p1_p3_triggerable(profile):
    assert table_d_triggerable(CandidateClass.ACTIVE, profile) is True


@pytest.mark.parametrize("profile", [
    ThirtyMProfile.P4, ThirtyMProfile.P5, ThirtyMProfile.P6, ThirtyMProfile.P7,
])
def test_table_d_active_p4_p7_not_triggerable(profile):
    assert table_d_triggerable(CandidateClass.ACTIVE, profile) is False


@pytest.mark.parametrize("profile", [ThirtyMProfile.P1, ThirtyMProfile.P2, ThirtyMProfile.P3])
def test_table_d_observational_not_triggerable(profile):
    assert table_d_triggerable(CandidateClass.OBSERVATIONAL, profile) is False


@pytest.mark.parametrize("profile", [ThirtyMProfile.P1, ThirtyMProfile.P2, ThirtyMProfile.P3])
def test_table_d_dormant_not_triggerable(profile):
    assert table_d_triggerable(CandidateClass.DORMANT, profile) is False


@pytest.mark.parametrize("profile", [ThirtyMProfile.P8, ThirtyMProfile.P9A, ThirtyMProfile.P9B])
def test_table_d_p8_p9_not_triggerable(profile):
    assert table_d_triggerable(CandidateClass.ACTIVE, profile) is False


# ---------------------------------------------------------------------------
# Table E — None
# ---------------------------------------------------------------------------

def test_table_e_none_returns_no_setup():
    state, cause = table_e(ThirtyMProfile.P1, CandidateClass.NONE, TriggerSignal.T0, DPStatus.DP_PERMITTED)
    assert state == ReadinessState.NO_SETUP
    assert cause == ReadinessCause.RDY_NO_CANDIDATE


# ---------------------------------------------------------------------------
# Table E — Dormant
# ---------------------------------------------------------------------------

def test_table_e_dormant_any_profile_setup_developing():
    state, cause = table_e(ThirtyMProfile.P2, CandidateClass.DORMANT, TriggerSignal.T0, DPStatus.DP_PERMITTED)
    assert state == ReadinessState.SETUP_DEVELOPING
    assert cause == ReadinessCause.RDY_30M_DORMANT


# ---------------------------------------------------------------------------
# Table E — Observational
# ---------------------------------------------------------------------------

def test_table_e_obs_p1_setup_developing_obs_only():
    state, cause = table_e(ThirtyMProfile.P1, CandidateClass.OBSERVATIONAL, TriggerSignal.T0, DPStatus.DP_PERMITTED)
    assert state == ReadinessState.SETUP_DEVELOPING
    assert cause == ReadinessCause.RDY_OBSERVATIONAL_ONLY


def test_table_e_obs_p4_setup_developing_failed_pullback():
    state, cause = table_e(ThirtyMProfile.P4, CandidateClass.OBSERVATIONAL, TriggerSignal.T0, DPStatus.DP_PERMITTED)
    assert state == ReadinessState.SETUP_DEVELOPING
    assert cause == ReadinessCause.RDY_30M_FAILED_PULLBACK


def test_table_e_obs_p5_setup_developing_transition():
    state, cause = table_e(ThirtyMProfile.P5, CandidateClass.OBSERVATIONAL, TriggerSignal.T0, DPStatus.DP_PERMITTED)
    assert state == ReadinessState.SETUP_DEVELOPING
    assert cause == ReadinessCause.RDY_30M_TRANSITION


def test_table_e_obs_p6_setup_developing_range():
    state, cause = table_e(ThirtyMProfile.P6, CandidateClass.OBSERVATIONAL, TriggerSignal.T0, DPStatus.DP_PERMITTED)
    assert state == ReadinessState.SETUP_DEVELOPING
    assert cause == ReadinessCause.RDY_30M_RANGE


def test_table_e_obs_p7_setup_developing_unsupportive():
    state, cause = table_e(ThirtyMProfile.P7, CandidateClass.OBSERVATIONAL, TriggerSignal.T0, DPStatus.DP_PERMITTED)
    assert state == ReadinessState.SETUP_DEVELOPING
    assert cause == ReadinessCause.RDY_30M_UNSUPPORTIVE_PULLBACK


# ---------------------------------------------------------------------------
# Table E — Active + P4/P5/P6/P7 → Context Blocked
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("profile,expected_cause", [
    (ThirtyMProfile.P4, ReadinessCause.RDY_30M_FAILED_PULLBACK),
    (ThirtyMProfile.P5, ReadinessCause.RDY_30M_TRANSITION),
    (ThirtyMProfile.P6, ReadinessCause.RDY_30M_RANGE),
    (ThirtyMProfile.P7, ReadinessCause.RDY_30M_UNSUPPORTIVE_PULLBACK),
])
def test_table_e_active_p4_p7_context_blocked(profile, expected_cause):
    state, cause = table_e(profile, CandidateClass.ACTIVE, TriggerSignal.T0, DPStatus.DP_PERMITTED)
    assert state == ReadinessState.CONTEXT_BLOCKED
    assert cause == expected_cause


# ---------------------------------------------------------------------------
# Table E — Active + P1/P2 rows
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("profile", [ThirtyMProfile.P1, ThirtyMProfile.P2])
def test_table_e_active_p1p2_t0_trigger_pending(profile):
    state, cause = table_e(profile, CandidateClass.ACTIVE, TriggerSignal.T0, DPStatus.DP_PERMITTED)
    assert state == ReadinessState.TRIGGER_PENDING
    assert cause == ReadinessCause.RDY_TRIGGER_PENDING


@pytest.mark.parametrize("profile", [ThirtyMProfile.P1, ThirtyMProfile.P2])
def test_table_e_active_p1p2_t1_dp_permitted_ready(profile):
    state, cause = table_e(profile, CandidateClass.ACTIVE, TriggerSignal.T1, DPStatus.DP_PERMITTED)
    assert state == ReadinessState.READY
    assert cause == ReadinessCause.NONE


@pytest.mark.parametrize("profile", [ThirtyMProfile.P1, ThirtyMProfile.P2])
def test_table_e_active_p1p2_t1_dp_restricted_restricted_ready(profile):
    state, cause = table_e(profile, CandidateClass.ACTIVE, TriggerSignal.T1, DPStatus.DP_RESTRICTED)
    assert state == ReadinessState.RESTRICTED_READY
    assert cause == ReadinessCause.NONE


# ---------------------------------------------------------------------------
# Table E — Active + P3 rows (P3 never produces Ready)
# ---------------------------------------------------------------------------

def test_table_e_active_p3_t0_dp_permitted_trigger_pending_modifier_block():
    state, cause = table_e(ThirtyMProfile.P3, CandidateClass.ACTIVE, TriggerSignal.T0, DPStatus.DP_PERMITTED)
    assert state == ReadinessState.TRIGGER_PENDING
    assert cause == ReadinessCause.RDY_30M_MODIFIER_PERMITTED_BLOCK


def test_table_e_active_p3_t0_dp_restricted_trigger_pending():
    state, cause = table_e(ThirtyMProfile.P3, CandidateClass.ACTIVE, TriggerSignal.T0, DPStatus.DP_RESTRICTED)
    assert state == ReadinessState.TRIGGER_PENDING
    assert cause == ReadinessCause.RDY_TRIGGER_PENDING


def test_table_e_active_p3_t1_dp_permitted_restricted_ready_modifier_block():
    state, cause = table_e(ThirtyMProfile.P3, CandidateClass.ACTIVE, TriggerSignal.T1, DPStatus.DP_PERMITTED)
    assert state == ReadinessState.RESTRICTED_READY
    assert cause == ReadinessCause.RDY_30M_MODIFIER_PERMITTED_BLOCK


def test_table_e_active_p3_t1_dp_restricted_restricted_ready():
    state, cause = table_e(ThirtyMProfile.P3, CandidateClass.ACTIVE, TriggerSignal.T1, DPStatus.DP_RESTRICTED)
    assert state == ReadinessState.RESTRICTED_READY
    assert cause == ReadinessCause.NONE


def test_table_e_p3_never_produces_ready():
    for dp in DPStatus:
        for trigger in (TriggerSignal.T0, TriggerSignal.T1):
            state, _ = table_e(ThirtyMProfile.P3, CandidateClass.ACTIVE, trigger, dp)
            assert state != ReadinessState.READY, (
                f"P3 must never produce Ready: trigger={trigger}, dp={dp}, got {state}"
            )


# ---------------------------------------------------------------------------
# Table F
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("profile", [ThirtyMProfile.P1, ThirtyMProfile.P2, ThirtyMProfile.P3])
def test_table_f_auth_allowed_p1_p3(profile):
    assert table_f_auth_allowed(profile) is True


@pytest.mark.parametrize("profile", [
    ThirtyMProfile.P4, ThirtyMProfile.P5, ThirtyMProfile.P6, ThirtyMProfile.P7,
    ThirtyMProfile.P8, ThirtyMProfile.P9A, ThirtyMProfile.P9B,
])
def test_table_f_auth_not_allowed_p4_p9(profile):
    assert table_f_auth_allowed(profile) is False


# ---------------------------------------------------------------------------
# Overlay precedence
# ---------------------------------------------------------------------------

def test_overlay_none_returns_none():
    assert check_overlays(False, False, False, False) is None


def test_overlay_post_event_reset_fires_first():
    result = check_overlays(True, True, True, True)
    assert result == (ReadinessState.SETUP_DEVELOPING, ReadinessCause.RDY_POST_EVENT_RESET)


def test_overlay_zone_invalid_fires_when_no_post_event():
    result = check_overlays(False, True, True, True)
    assert result == (ReadinessState.SETUP_DEVELOPING, ReadinessCause.RDY_ZONE_INVALID)


def test_overlay_trigger_suspension_fires():
    result = check_overlays(False, False, True, True)
    assert result == (ReadinessState.TRIGGER_PENDING, ReadinessCause.RDY_TRIGGER_SUSPENDED)


def test_overlay_recovery_incomplete_fires_last():
    result = check_overlays(False, False, False, True)
    assert result == (ReadinessState.SETUP_DEVELOPING, ReadinessCause.RDY_RECOVERY_INCOMPLETE)


def test_overlay_trigger_suspension_preempts_table_e_for_t2():
    # Spec: T2 is always preempted by trigger_suspension overlay
    result = check_overlays(False, False, True, False)
    assert result == (ReadinessState.TRIGGER_PENDING, ReadinessCause.RDY_TRIGGER_SUSPENDED)


# ---------------------------------------------------------------------------
# Authorization reducer
# ---------------------------------------------------------------------------

def test_auth_reducer_ready_dp_permitted_p1_authorized():
    assert authorization_reducer(
        ReadinessState.READY, DPStatus.DP_PERMITTED, ThirtyMProfile.P1
    ) == AuthorizationResult.AUTHORIZED


def test_auth_reducer_restricted_ready_dp_restricted_p2_authorized_with_restriction():
    assert authorization_reducer(
        ReadinessState.RESTRICTED_READY, DPStatus.DP_RESTRICTED, ThirtyMProfile.P2
    ) == AuthorizationResult.AUTHORIZED_WITH_RESTRICTION


def test_auth_reducer_ready_dp_restricted_not_authorized():
    assert authorization_reducer(
        ReadinessState.READY, DPStatus.DP_RESTRICTED, ThirtyMProfile.P1
    ) == AuthorizationResult.NOT_AUTHORIZED


def test_auth_reducer_dp_blocked_always_not_authorized():
    assert authorization_reducer(
        ReadinessState.READY, DPStatus.DP_BLOCKED, ThirtyMProfile.P1
    ) == AuthorizationResult.NOT_AUTHORIZED


def test_auth_reducer_p4_not_allowed_not_authorized():
    assert authorization_reducer(
        ReadinessState.READY, DPStatus.DP_PERMITTED, ThirtyMProfile.P4
    ) == AuthorizationResult.NOT_AUTHORIZED


def test_auth_reducer_p3_dp_permitted_restricted_ready_not_authorized():
    # P3 + DP_PERMITTED → Restricted-Ready (not Ready) → NOT_AUTHORIZED
    assert authorization_reducer(
        ReadinessState.RESTRICTED_READY, DPStatus.DP_PERMITTED, ThirtyMProfile.P3
    ) == AuthorizationResult.NOT_AUTHORIZED


def test_auth_reducer_p3_dp_restricted_restricted_ready_authorized_with_restriction():
    assert authorization_reducer(
        ReadinessState.RESTRICTED_READY, DPStatus.DP_RESTRICTED, ThirtyMProfile.P3
    ) == AuthorizationResult.AUTHORIZED_WITH_RESTRICTION


def test_auth_reducer_trigger_pending_never_authorized():
    for profile in (ThirtyMProfile.P1, ThirtyMProfile.P2, ThirtyMProfile.P3):
        assert authorization_reducer(
            ReadinessState.TRIGGER_PENDING, DPStatus.DP_PERMITTED, profile
        ) == AuthorizationResult.NOT_AUTHORIZED
