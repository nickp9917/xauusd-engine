import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest
from src.common.enums import CandidateClass, CandidateEvent, TriggerSignal
from src.common.schemas import Layer6CandidateState
from src.layer6_candidate.age import DORMANT_MAX_LIFETIME, OBSERVATIONAL_MAX_LIFETIME
from src.layer6_candidate.decay import evaluate_expiry


def _s(cls, obs=0, dorm=0, eligible=False):
    return Layer6CandidateState(
        candidate_class=cls,
        observational_age=obs,
        dormant_age=dorm,
        dormant_reactivation_eligible=eligible,
    )


# ---------------------------------------------------------------------------
# Observational expiry
# ---------------------------------------------------------------------------

def test_observational_expires_at_max_lifetime_t0():
    state, event = evaluate_expiry(
        _s(CandidateClass.OBSERVATIONAL, obs=OBSERVATIONAL_MAX_LIFETIME),
        TriggerSignal.T0,
    )
    assert event == CandidateEvent.CND_EXPIRY
    assert state.candidate_class == CandidateClass.NONE


def test_observational_expires_at_max_lifetime_t2():
    state, event = evaluate_expiry(
        _s(CandidateClass.OBSERVATIONAL, obs=OBSERVATIONAL_MAX_LIFETIME),
        TriggerSignal.T2,
    )
    assert event == CandidateEvent.CND_EXPIRY


def test_observational_does_not_expire_when_t1():
    state, event = evaluate_expiry(
        _s(CandidateClass.OBSERVATIONAL, obs=OBSERVATIONAL_MAX_LIFETIME),
        TriggerSignal.T1,
    )
    assert event == CandidateEvent.NONE
    assert state.candidate_class == CandidateClass.OBSERVATIONAL


def test_observational_does_not_expire_below_lifetime():
    state, event = evaluate_expiry(
        _s(CandidateClass.OBSERVATIONAL, obs=OBSERVATIONAL_MAX_LIFETIME - 1),
        TriggerSignal.T0,
    )
    assert event == CandidateEvent.NONE


def test_observational_expires_above_max_lifetime():
    state, event = evaluate_expiry(
        _s(CandidateClass.OBSERVATIONAL, obs=OBSERVATIONAL_MAX_LIFETIME + 1),
        TriggerSignal.T0,
    )
    assert event == CandidateEvent.CND_EXPIRY


# ---------------------------------------------------------------------------
# Dormant expiry
# ---------------------------------------------------------------------------

def test_dormant_expires_at_max_lifetime():
    state, event = evaluate_expiry(
        _s(CandidateClass.DORMANT, dorm=DORMANT_MAX_LIFETIME),
        TriggerSignal.T0,
    )
    assert event == CandidateEvent.CND_EXPIRY
    assert state.candidate_class == CandidateClass.NONE


def test_dormant_does_not_expire_below_lifetime():
    state, event = evaluate_expiry(
        _s(CandidateClass.DORMANT, dorm=DORMANT_MAX_LIFETIME - 1),
        TriggerSignal.T0,
    )
    assert event == CandidateEvent.NONE


def test_dormant_expiry_not_gated_by_trigger():
    # Dormant expiry has no T1 rescue clause
    state, event = evaluate_expiry(
        _s(CandidateClass.DORMANT, dorm=DORMANT_MAX_LIFETIME),
        TriggerSignal.T1,
    )
    assert event == CandidateEvent.CND_EXPIRY


# ---------------------------------------------------------------------------
# Active and None — never expire
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("cls", [CandidateClass.ACTIVE, CandidateClass.NONE])
def test_active_and_none_never_expire(cls):
    state, event = evaluate_expiry(
        _s(cls, obs=99, dorm=99),
        TriggerSignal.T0,
    )
    assert event == CandidateEvent.NONE


# ---------------------------------------------------------------------------
# Expiry resets state to NONE
# ---------------------------------------------------------------------------

def test_expiry_resets_to_clean_none_state():
    state, event = evaluate_expiry(
        _s(CandidateClass.OBSERVATIONAL, obs=OBSERVATIONAL_MAX_LIFETIME),
        TriggerSignal.T0,
    )
    assert state.candidate_class == CandidateClass.NONE
    assert state.observational_age == 0
    assert state.dormant_age == 0
    assert state.dormant_reactivation_eligible is False
    assert state.bar_index_created == -1


# ---------------------------------------------------------------------------
# Bucket-local purity — expiry ignores same-bar bucket 6 outcomes
# ---------------------------------------------------------------------------

def test_expiry_bucket_local_purity_no_rescue():
    # Even if structural conditions would support upgrade (T1), the expiry
    # condition is: trigger != T1. T1 is the only rescue for Observational.
    # Dormant has no rescue at all.
    state, event = evaluate_expiry(
        _s(CandidateClass.DORMANT, dorm=DORMANT_MAX_LIFETIME),
        TriggerSignal.T1,  # T1 does not rescue Dormant
    )
    assert event == CandidateEvent.CND_EXPIRY
