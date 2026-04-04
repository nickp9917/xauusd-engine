import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.common.enums import (
    AuthorizationResult, CandidateClass, DPStatus,
    ReadinessCause, ReadinessState, ThirtyMProfile, TriggerSignal,
)
from src.common.schemas import CandidateState, Layer5Input, Layer5Output, MTFOutput
from src.layer4_mtf.predicates import MatrixResult
from src.layer5_exec.engine import evaluate


def _mtf(profile: ThirtyMProfile, bar_index: int = 0) -> MTFOutput:
    from src.common.enums import MatrixResult as MR
    return MTFOutput(
        bar_index=bar_index,
        resolved_30m_profile=profile,
        four_hour_directionally_compatible=True,
        one_hour_directionally_compatible=True,
        supportive_pullback_30m=False,
        failed_pullback_condition_active=False,
        daily_4h_matrix_result=MR.PASS,
        four_h_1h_matrix_result=MR.PASS,
    )


def _inp(
    profile: ThirtyMProfile,
    trigger: TriggerSignal = TriggerSignal.T0,
    dp_status: DPStatus = DPStatus.DP_PERMITTED,
    prior: CandidateState | None = None,
    post_event_reset: bool = False,
    zone_invalid: bool = False,
    trigger_suspended: bool = False,
    recovery_incomplete: bool = False,
    hard_block: bool = False,
    shock_block: bool = False,
    bar_index: int = 0,
) -> Layer5Input:
    return Layer5Input(
        mtf_output=_mtf(profile, bar_index),
        trigger=trigger,
        dp_status=dp_status,
        post_event_reset_active=post_event_reset,
        zone_quality_invalid=zone_invalid,
        trigger_suspension_active=trigger_suspended,
        restricted_recovery_incomplete_active=recovery_incomplete,
        prior_candidate=prior or CandidateState(),
        hard_block_active=hard_block,
        shock_block_active=shock_block,
    )


def _active(bar: int = 0) -> CandidateState:
    return CandidateState(candidate_class=CandidateClass.ACTIVE, bar_index_created=bar)


def _obs(bar: int = 0) -> CandidateState:
    return CandidateState(candidate_class=CandidateClass.OBSERVATIONAL, bar_index_created=bar)


def _dormant(eligible: bool = True, bar: int = 0) -> CandidateState:
    return CandidateState(
        candidate_class=CandidateClass.DORMANT,
        dormant_reactivation_eligible=eligible,
        bar_index_created=bar,
    )


# ---------------------------------------------------------------------------
# Output schema completeness
# ---------------------------------------------------------------------------

def test_output_is_layer5output_with_all_fields():
    out = evaluate(_inp(ThirtyMProfile.P1))
    assert isinstance(out, Layer5Output)
    assert isinstance(out.bar_index, int)
    assert isinstance(out.readiness_state, ReadinessState)
    assert isinstance(out.readiness_cause, ReadinessCause)
    assert isinstance(out.authorization_result, AuthorizationResult)
    assert isinstance(out.updated_candidate, CandidateState)


def test_bar_index_from_mtf_output():
    out = evaluate(_inp(ThirtyMProfile.P1, bar_index=55))
    assert out.bar_index == 55


# ---------------------------------------------------------------------------
# Full pipeline — P1 Active T1 DP_PERMITTED → Ready + Authorized
# ---------------------------------------------------------------------------

def test_p1_active_t1_dp_permitted_ready_authorized():
    out = evaluate(_inp(
        ThirtyMProfile.P1,
        trigger=TriggerSignal.T1,
        dp_status=DPStatus.DP_PERMITTED,
        prior=_active(bar=5),
        bar_index=10,
    ))
    assert out.readiness_state == ReadinessState.READY
    assert out.readiness_cause == ReadinessCause.NONE
    assert out.authorization_result == AuthorizationResult.AUTHORIZED


def test_p1_active_t1_dp_restricted_restricted_ready_authorized_with_restriction():
    out = evaluate(_inp(
        ThirtyMProfile.P1,
        trigger=TriggerSignal.T1,
        dp_status=DPStatus.DP_RESTRICTED,
        prior=_active(bar=5),
        bar_index=10,
    ))
    assert out.readiness_state == ReadinessState.RESTRICTED_READY
    assert out.authorization_result == AuthorizationResult.AUTHORIZED_WITH_RESTRICTION


def test_p1_no_candidate_t0_no_setup_not_authorized():
    out = evaluate(_inp(ThirtyMProfile.P1))
    assert out.readiness_state == ReadinessState.SETUP_DEVELOPING
    assert out.readiness_cause == ReadinessCause.RDY_OBSERVATIONAL_ONLY
    assert out.authorization_result == AuthorizationResult.NOT_AUTHORIZED


# ---------------------------------------------------------------------------
# P8 → INVALIDATE_ALL → No Setup
# ---------------------------------------------------------------------------

def test_p8_prior_active_invalidates_to_no_setup():
    out = evaluate(_inp(ThirtyMProfile.P8, prior=_active(bar=3)))
    assert out.readiness_state == ReadinessState.NO_SETUP
    assert out.readiness_cause == ReadinessCause.RDY_NO_CANDIDATE
    assert out.authorization_result == AuthorizationResult.NOT_AUTHORIZED
    assert out.updated_candidate.candidate_class == CandidateClass.NONE


def test_p9a_invalidates_prior_candidate():
    out = evaluate(_inp(ThirtyMProfile.P9A, prior=_active(bar=2)))
    assert out.updated_candidate.candidate_class == CandidateClass.NONE


# ---------------------------------------------------------------------------
# P3 — never Ready; authorized only via restricted path
# ---------------------------------------------------------------------------

def test_p3_active_t1_dp_permitted_restricted_ready_not_authorized():
    out = evaluate(_inp(
        ThirtyMProfile.P3,
        trigger=TriggerSignal.T1,
        dp_status=DPStatus.DP_PERMITTED,
        prior=_active(bar=0),
    ))
    assert out.readiness_state == ReadinessState.RESTRICTED_READY
    assert out.readiness_cause == ReadinessCause.RDY_30M_MODIFIER_PERMITTED_BLOCK
    assert out.authorization_result == AuthorizationResult.NOT_AUTHORIZED


def test_p3_active_t1_dp_restricted_authorized_with_restriction():
    out = evaluate(_inp(
        ThirtyMProfile.P3,
        trigger=TriggerSignal.T1,
        dp_status=DPStatus.DP_RESTRICTED,
        prior=_active(bar=0),
    ))
    assert out.readiness_state == ReadinessState.RESTRICTED_READY
    assert out.authorization_result == AuthorizationResult.AUTHORIZED_WITH_RESTRICTION


# ---------------------------------------------------------------------------
# Overlay preempts Table E
# ---------------------------------------------------------------------------

def test_overlay_post_event_reset_preempts_ready():
    # Even though all conditions for Ready are met, overlay fires first
    out = evaluate(_inp(
        ThirtyMProfile.P1,
        trigger=TriggerSignal.T1,
        dp_status=DPStatus.DP_PERMITTED,
        prior=_active(bar=0),
        post_event_reset=True,
    ))
    assert out.readiness_state == ReadinessState.SETUP_DEVELOPING
    assert out.readiness_cause == ReadinessCause.RDY_POST_EVENT_RESET
    assert out.authorization_result == AuthorizationResult.NOT_AUTHORIZED


def test_overlay_zone_invalid_preempts_table_e():
    out = evaluate(_inp(
        ThirtyMProfile.P1,
        trigger=TriggerSignal.T1,
        dp_status=DPStatus.DP_PERMITTED,
        prior=_active(bar=0),
        zone_invalid=True,
    ))
    assert out.readiness_state == ReadinessState.SETUP_DEVELOPING
    assert out.readiness_cause == ReadinessCause.RDY_ZONE_INVALID


def test_overlay_trigger_suspension_preempts_t1():
    out = evaluate(_inp(
        ThirtyMProfile.P1,
        trigger=TriggerSignal.T2,
        dp_status=DPStatus.DP_PERMITTED,
        prior=_active(bar=0),
        trigger_suspended=True,
    ))
    assert out.readiness_state == ReadinessState.TRIGGER_PENDING
    assert out.readiness_cause == ReadinessCause.RDY_TRIGGER_SUSPENDED


def test_overlay_recovery_incomplete_preempts_table_e():
    out = evaluate(_inp(
        ThirtyMProfile.P1,
        trigger=TriggerSignal.T1,
        dp_status=DPStatus.DP_PERMITTED,
        prior=_active(bar=0),
        recovery_incomplete=True,
    ))
    assert out.readiness_state == ReadinessState.SETUP_DEVELOPING
    assert out.readiness_cause == ReadinessCause.RDY_RECOVERY_INCOMPLETE


# ---------------------------------------------------------------------------
# Generational independence
# ---------------------------------------------------------------------------

def test_generational_independence_active_degrades_new_obs_created():
    # Prior Active + P4 → Table C gives ACTIVE_TO_DORMANT (existing_post = Dormant)
    # Generational independence: new Observational still created
    # Supersession: Observational(pri=2) > Dormant(pri=1) → operative = Observational
    # Table E: Observational + P4 → Setup Developing / RDY_30M_FAILED_PULLBACK (not Context Blocked)
    out = evaluate(_inp(
        ThirtyMProfile.P4,
        prior=_active(bar=0),
        bar_index=5,
    ))
    assert out.readiness_state == ReadinessState.SETUP_DEVELOPING
    assert out.readiness_cause == ReadinessCause.RDY_30M_FAILED_PULLBACK
    assert out.updated_candidate.candidate_class == CandidateClass.OBSERVATIONAL


def test_generational_independence_existing_degradation_does_not_block_new_candidate():
    # Same bar: existing becomes Dormant (degraded), new Observational is independently created
    out = evaluate(_inp(ThirtyMProfile.P5, prior=_active(bar=0), bar_index=3))
    assert out.updated_candidate.candidate_class == CandidateClass.OBSERVATIONAL


# ---------------------------------------------------------------------------
# Supersession
# ---------------------------------------------------------------------------

def test_supersession_active_overrides_new_observational():
    # Prior Active on P1 → Table C: KEEP_ACTIVE
    # New Observational created (generational independence)
    # Active(pri=3) > Observational(pri=2) → operative = Active
    out = evaluate(_inp(
        ThirtyMProfile.P1,
        trigger=TriggerSignal.T1,
        dp_status=DPStatus.DP_PERMITTED,
        prior=_active(bar=0),
        bar_index=10,
    ))
    # Must be Active-driven (Ready), not Observational-driven (Setup Developing)
    assert out.readiness_state == ReadinessState.READY
    assert out.updated_candidate.candidate_class == CandidateClass.ACTIVE


def test_supersession_dormant_reactivated_active_overrides_new_obs():
    # Prior Dormant(eligible=True) + P1 → DORMANT_TO_ACTIVE → existing_post = Active
    # New Observational also created → Active supersedes
    out = evaluate(_inp(
        ThirtyMProfile.P1,
        trigger=TriggerSignal.T1,
        dp_status=DPStatus.DP_PERMITTED,
        prior=_dormant(eligible=True, bar=0),
        bar_index=5,
    ))
    assert out.readiness_state == ReadinessState.READY
    assert out.updated_candidate.candidate_class == CandidateClass.ACTIVE


# ---------------------------------------------------------------------------
# Hard block / shock block — suppress candidate creation
# ---------------------------------------------------------------------------

def test_hard_block_prevents_new_candidate_creation():
    # No prior candidate, P1 bar, hard_block → no new candidate created
    out = evaluate(_inp(ThirtyMProfile.P1, hard_block=True))
    assert out.updated_candidate.candidate_class == CandidateClass.NONE
    assert out.readiness_state == ReadinessState.NO_SETUP


def test_shock_block_prevents_new_candidate_creation():
    out = evaluate(_inp(ThirtyMProfile.P2, shock_block=True))
    assert out.updated_candidate.candidate_class == CandidateClass.NONE
    assert out.readiness_state == ReadinessState.NO_SETUP


def test_hard_block_does_not_affect_existing_active():
    # hard_block only gates NEW candidate creation; existing Active should still be processed
    out = evaluate(_inp(
        ThirtyMProfile.P1,
        trigger=TriggerSignal.T1,
        dp_status=DPStatus.DP_PERMITTED,
        prior=_active(bar=0),
        hard_block=True,
        bar_index=5,
    ))
    # Existing Active still processes through Table C (KEEP_ACTIVE) and Table E
    assert out.readiness_state == ReadinessState.READY
    assert out.updated_candidate.candidate_class == CandidateClass.ACTIVE


# ---------------------------------------------------------------------------
# Prior state carries forward correctly
# ---------------------------------------------------------------------------

def test_observational_persists_to_next_bar_as_prior():
    # Bar 0: no prior → Observational created
    out0 = evaluate(_inp(ThirtyMProfile.P1, bar_index=0))
    assert out0.updated_candidate.candidate_class == CandidateClass.OBSERVATIONAL

    # Bar 1: prior = Observational from bar 0 → Table C: KEEP_OBSERVATIONAL
    out1 = evaluate(_inp(ThirtyMProfile.P1, prior=out0.updated_candidate, bar_index=1))
    assert out1.updated_candidate.candidate_class == CandidateClass.OBSERVATIONAL


def test_active_to_dormant_persists_across_bars():
    # Bar 5: prior Active + P4 → existing_post = Dormant; new Obs created; Obs supersedes
    out5 = evaluate(_inp(ThirtyMProfile.P4, prior=_active(bar=0), bar_index=5))
    # Obs is operative → returned as updated_candidate
    assert out5.updated_candidate.candidate_class == CandidateClass.OBSERVATIONAL

    # Bar 6: prior Obs + P4 → KEEP_OBSERVATIONAL; new Obs at bar 6 created; newer wins tie
    out6 = evaluate(_inp(ThirtyMProfile.P4, prior=out5.updated_candidate, bar_index=6))
    assert out6.updated_candidate.candidate_class == CandidateClass.OBSERVATIONAL


def test_dormant_reactivation_eligible_true_on_active_to_dormant():
    # Force existing to stay dormant path: pass prior=Active, profile=P5 (P4-P7)
    # But Observational supersedes dormant, so check the dormant directly via apply_transition test
    from src.layer5_exec.candidate import apply_transition
    from src.common.enums import CandidateTransition
    prior = CandidateState(candidate_class=CandidateClass.ACTIVE, bar_index_created=3)
    dormant = apply_transition(prior, CandidateTransition.ACTIVE_TO_DORMANT)
    assert dormant.dormant_reactivation_eligible is True


# ---------------------------------------------------------------------------
# Context Blocked for Active + P4-P7 (no generational independence blocking)
# ---------------------------------------------------------------------------

def test_active_with_p4_without_creation_block_gives_obs_not_context_blocked():
    # Without creation_block: generational independence creates Observational
    # Obs supersedes Dormant (from ACTIVE_TO_DORMANT) → Setup Developing, not Context Blocked
    out = evaluate(_inp(ThirtyMProfile.P4, prior=_active(bar=0)))
    assert out.readiness_state != ReadinessState.CONTEXT_BLOCKED


def test_context_blocked_only_when_active_survives_p4_via_no_creation():
    # Force context blocked: prior Active, hard_block prevents new candidate creation
    # Table C: ACTIVE_TO_DORMANT → existing_post=Dormant
    # Creation blocked → no new candidate
    # Operative = Dormant → Table E: Dormant → Setup Developing / RDY_30M_DORMANT
    # (Context Blocked requires Active, not Dormant)
    out = evaluate(_inp(ThirtyMProfile.P4, prior=_active(bar=0), hard_block=True))
    assert out.readiness_state == ReadinessState.SETUP_DEVELOPING
    assert out.readiness_cause == ReadinessCause.RDY_30M_DORMANT


# ---------------------------------------------------------------------------
# DP_BLOCKED
# ---------------------------------------------------------------------------

def test_dp_blocked_not_authorized_even_with_t1_ready_conditions():
    out = evaluate(_inp(
        ThirtyMProfile.P1,
        trigger=TriggerSignal.T1,
        dp_status=DPStatus.DP_BLOCKED,
        prior=_active(bar=0),
    ))
    assert out.authorization_result == AuthorizationResult.NOT_AUTHORIZED
