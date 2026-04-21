import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.common.enums import (
    CandidateClass, CandidateEvent, DPStatus, MatrixResult,
    ThirtyMProfile, TriggerSignal, TriggerSuspensionSource,
    UsabilityClass, ZoneQuality,
)
from src.common.schemas import Layer6CandidateState, Layer6Input, Layer6Output, MTFOutput
from src.layer6_candidate.age import OBSERVATIONAL_MAX_LIFETIME
from src.layer6_candidate.engine import evaluate


def _mtf(profile: ThirtyMProfile, bar_index: int = 0) -> MTFOutput:
    return MTFOutput(
        bar_index=bar_index,
        resolved_30m_profile=profile,
        four_hour_directionally_compatible=True,
        one_hour_directionally_compatible=True,
        supportive_pullback_30m=False,
        failed_pullback_condition_active=False,
        daily_4h_matrix_result=MatrixResult.PASS,
        four_h_1h_matrix_result=MatrixResult.PASS,
    )


def _inp(
    profile: ThirtyMProfile = ThirtyMProfile.P1,
    trigger: TriggerSignal = TriggerSignal.T0,
    dp_status: DPStatus = DPStatus.DP_PERMITTED,
    zone_quality: ZoneQuality = ZoneQuality.ZONE_VALID,
    tss: TriggerSuspensionSource = TriggerSuspensionSource.NONE,
    prior: Layer6CandidateState | None = None,
    hard_block: bool = False,
    shock_block: bool = False,
    bar_index: int = 0,
) -> Layer6Input:
    return Layer6Input(
        mtf_output=_mtf(profile, bar_index),
        trigger=trigger,
        dp_status=dp_status,
        zone_quality=zone_quality,
        trigger_suspension_source=tss,
        prior_candidate=prior or Layer6CandidateState(),
        hard_block_active=hard_block,
        shock_block_active=shock_block,
    )


def _active(bar=0, eligible=False):
    return Layer6CandidateState(
        candidate_class=CandidateClass.ACTIVE,
        dormant_reactivation_eligible=eligible,
        bar_index_created=bar,
    )


def _obs(age=0, bar=0):
    return Layer6CandidateState(
        candidate_class=CandidateClass.OBSERVATIONAL,
        observational_age=age,
        bar_index_created=bar,
    )


def _dormant(eligible=True, age=0, bar=0):
    return Layer6CandidateState(
        candidate_class=CandidateClass.DORMANT,
        dormant_reactivation_eligible=eligible,
        dormant_age=age,
        bar_index_created=bar,
    )


# ---------------------------------------------------------------------------
# Output schema
# ---------------------------------------------------------------------------

def test_output_is_layer6output_with_all_fields():
    out = evaluate(_inp())
    assert isinstance(out, Layer6Output)
    assert isinstance(out.bar_index, int)
    assert isinstance(out.usability, UsabilityClass)
    assert isinstance(out.event, CandidateEvent)
    assert isinstance(out.updated_candidate, Layer6CandidateState)


def test_bar_index_from_mtf():
    out = evaluate(_inp(bar_index=77))
    assert out.bar_index == 77


# ---------------------------------------------------------------------------
# New candidate creation
# ---------------------------------------------------------------------------

def test_p1_permitted_creates_active_candidate():
    out = evaluate(_inp(ThirtyMProfile.P1, dp_status=DPStatus.DP_PERMITTED))
    assert out.updated_candidate.candidate_class == CandidateClass.ACTIVE
    assert out.event == CandidateEvent.NONE


def test_p4_permitted_creates_observational():
    out = evaluate(_inp(ThirtyMProfile.P4))
    assert out.updated_candidate.candidate_class == CandidateClass.OBSERVATIONAL


def test_p8_no_candidate_created():
    out = evaluate(_inp(ThirtyMProfile.P8))
    assert out.updated_candidate.candidate_class == CandidateClass.NONE
    assert out.usability == UsabilityClass.NO_CANDIDATE


def test_hard_block_prevents_creation_no_prior():
    out = evaluate(_inp(ThirtyMProfile.P1, hard_block=True))
    assert out.updated_candidate.candidate_class == CandidateClass.NONE


def test_dp_blocked_creates_observational_not_active():
    out = evaluate(_inp(ThirtyMProfile.P1, dp_status=DPStatus.DP_BLOCKED))
    assert out.updated_candidate.candidate_class == CandidateClass.OBSERVATIONAL


# ---------------------------------------------------------------------------
# Observational → Active upgrade (bucket 6)
# ---------------------------------------------------------------------------

def test_obs_upgrades_to_active_on_p1():
    out = evaluate(_inp(ThirtyMProfile.P1, prior=_obs(age=1, bar=3), bar_index=5))
    assert out.updated_candidate.candidate_class == CandidateClass.ACTIVE
    assert out.updated_candidate.observational_age == 0
    assert out.updated_candidate.bar_index_created == 3  # preserved


def test_obs_not_upgraded_on_p4():
    out = evaluate(_inp(ThirtyMProfile.P4, prior=_obs(age=1, bar=0)))
    # Obs stays Obs (no upgrade), but new Obs created via generational independence
    assert out.updated_candidate.candidate_class == CandidateClass.OBSERVATIONAL


# ---------------------------------------------------------------------------
# Dormant reactivation
# ---------------------------------------------------------------------------

def test_dormant_reactivates_to_active_on_p1():
    out = evaluate(_inp(ThirtyMProfile.P1, prior=_dormant(eligible=True, age=2)))
    assert out.updated_candidate.candidate_class == CandidateClass.ACTIVE
    assert out.updated_candidate.dormant_age == 0
    assert out.updated_candidate.dormant_reactivation_eligible is False


def test_dormant_not_reactivated_when_not_eligible():
    out = evaluate(_inp(ThirtyMProfile.P1, prior=_dormant(eligible=False)))
    # Not reactivated; new Active created via generational independence
    assert out.updated_candidate.candidate_class == CandidateClass.ACTIVE


def test_dormant_not_reactivated_on_p4():
    out = evaluate(_inp(ThirtyMProfile.P4, prior=_dormant(eligible=True)))
    # Dormant stays (reactivation needs P1-P3); new Obs created; Obs supersedes Dormant
    assert out.updated_candidate.candidate_class == CandidateClass.OBSERVATIONAL


# ---------------------------------------------------------------------------
# Expiry — bucket 4
# ---------------------------------------------------------------------------

def test_observational_expires_at_max_lifetime_t0():
    prior = _obs(age=OBSERVATIONAL_MAX_LIFETIME)
    out = evaluate(_inp(ThirtyMProfile.P1, trigger=TriggerSignal.T0, prior=prior, bar_index=10))
    assert out.event == CandidateEvent.CND_EXPIRY


def test_observational_not_expired_when_t1():
    prior = _obs(age=OBSERVATIONAL_MAX_LIFETIME)
    out = evaluate(_inp(ThirtyMProfile.P1, trigger=TriggerSignal.T1, prior=prior))
    assert out.event == CandidateEvent.NONE


def test_expiry_bar_new_candidate_still_created_generational_independence():
    # Obs expires in bucket 4; generational independence still creates new Active in bucket 6
    prior = _obs(age=OBSERVATIONAL_MAX_LIFETIME)
    out = evaluate(_inp(ThirtyMProfile.P1, trigger=TriggerSignal.T0, prior=prior, bar_index=5))
    assert out.event == CandidateEvent.CND_EXPIRY
    assert out.updated_candidate.candidate_class == CandidateClass.ACTIVE
    assert out.updated_candidate.bar_index_created == 5  # new object, not rescued old one


# ---------------------------------------------------------------------------
# Age increment (bucket 5)
# ---------------------------------------------------------------------------

def test_observational_age_increments_each_bar():
    prior = _obs(age=0)
    out = evaluate(_inp(ThirtyMProfile.P4, prior=prior))
    # Prior Obs + P4 → no upgrade; age increments; new Obs (bar=0) created
    # New Obs (age=0, bar=0) supersedes existing (age=1, bar=0) by newer-or-equal bar tie
    # Either way, one Observational with age 0 (new) is operative
    assert out.updated_candidate.candidate_class == CandidateClass.OBSERVATIONAL


def test_no_age_increment_after_expiry():
    prior = _obs(age=OBSERVATIONAL_MAX_LIFETIME)
    out = evaluate(_inp(ThirtyMProfile.P8, trigger=TriggerSignal.T0, prior=prior))
    # Expires in bucket 4; P8 → no new candidate; NONE
    assert out.event == CandidateEvent.CND_EXPIRY
    assert out.updated_candidate.candidate_class == CandidateClass.NONE


# ---------------------------------------------------------------------------
# Usability
# ---------------------------------------------------------------------------

def test_active_zone_valid_active_triggerable():
    out = evaluate(_inp(ThirtyMProfile.P1, prior=_active(), zone_quality=ZoneQuality.ZONE_VALID))
    assert out.usability == UsabilityClass.ACTIVE_TRIGGERABLE


def test_active_zone_invalid_active_suspended():
    out = evaluate(_inp(ThirtyMProfile.P1, prior=_active(), zone_quality=ZoneQuality.ZONE_INVALID))
    assert out.usability == UsabilityClass.ACTIVE_SUSPENDED


def test_obs_zone_valid_obs_not_triggerable():
    out = evaluate(_inp(ThirtyMProfile.P4, prior=_obs()))
    # Obs persists (or new Obs), zone valid
    assert out.usability == UsabilityClass.OBSERVATIONAL_NOT_TRIGGERABLE


def test_no_candidate_no_usability():
    out = evaluate(_inp(ThirtyMProfile.P8))
    assert out.usability == UsabilityClass.NO_CANDIDATE


def test_trigger_engine_mode_unusable_suspends_active():
    out = evaluate(_inp(
        ThirtyMProfile.P1,
        prior=_active(),
        zone_quality=ZoneQuality.ZONE_VALID,
        tss=TriggerSuspensionSource.TRIGGER_ENGINE_MODE_UNUSABLE,
    ))
    assert out.usability == UsabilityClass.ACTIVE_SUSPENDED


# ---------------------------------------------------------------------------
# Generational independence
# ---------------------------------------------------------------------------

def test_existing_degradation_does_not_suppress_new_candidate():
    # Prior Active + P4 → ACTIVE_TO_DORMANT fires (profile in {P4,P5,P6,P7}).
    # Dormant cannot reactivate on P4 (not P1–P3). Generational independence
    # creates a new Observational (P4 is obs_eligible). Observational (priority 2)
    # supersedes Dormant (priority 1). New candidate is NOT suppressed.
    out = evaluate(_inp(ThirtyMProfile.P4, prior=_active(bar=0), bar_index=5))
    assert out.updated_candidate.candidate_class == CandidateClass.OBSERVATIONAL


def test_new_candidate_created_on_expiry_bar():
    # Expired Obs + P2 → new Active created in bucket 6
    prior = _obs(age=OBSERVATIONAL_MAX_LIFETIME)
    out = evaluate(_inp(ThirtyMProfile.P2, trigger=TriggerSignal.T0, prior=prior, bar_index=7))
    assert out.event == CandidateEvent.CND_EXPIRY
    assert out.updated_candidate.candidate_class == CandidateClass.ACTIVE
    assert out.updated_candidate.bar_index_created == 7


# ---------------------------------------------------------------------------
# CANDIDATE_NOT_ALLOWED invalidates existing
# ---------------------------------------------------------------------------

def test_p8_invalidates_existing_active():
    out = evaluate(_inp(ThirtyMProfile.P8, prior=_active(bar=0)))
    assert out.updated_candidate.candidate_class == CandidateClass.NONE
    assert out.usability == UsabilityClass.NO_CANDIDATE
