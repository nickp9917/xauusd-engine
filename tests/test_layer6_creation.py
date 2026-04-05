import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest
from src.common.enums import CandidateClass, DPStatus, ThirtyMProfile
from src.common.schemas import Layer6CandidateState
from src.layer6_candidate.creation import (
    compute_active_class_eligible,
    compute_observational_class_eligible,
    try_create_candidate,
    try_reactivate_dormant,
    try_upgrade_observational_to_active,
)


def _prior(cls=CandidateClass.NONE, eligible=False, bar=0):
    return Layer6CandidateState(
        candidate_class=cls,
        dormant_reactivation_eligible=eligible,
        bar_index_created=bar,
    )


# ---------------------------------------------------------------------------
# active_class_eligible
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("profile", [ThirtyMProfile.P1, ThirtyMProfile.P2, ThirtyMProfile.P3])
def test_active_eligible_p1_p3_permitted(profile):
    assert compute_active_class_eligible(profile, DPStatus.DP_PERMITTED) is True


@pytest.mark.parametrize("profile", [ThirtyMProfile.P1, ThirtyMProfile.P2, ThirtyMProfile.P3])
def test_active_eligible_p1_p3_restricted(profile):
    assert compute_active_class_eligible(profile, DPStatus.DP_RESTRICTED) is True


@pytest.mark.parametrize("profile", [ThirtyMProfile.P1, ThirtyMProfile.P2, ThirtyMProfile.P3])
def test_active_not_eligible_dp_blocked(profile):
    assert compute_active_class_eligible(profile, DPStatus.DP_BLOCKED) is False


@pytest.mark.parametrize("profile", [
    ThirtyMProfile.P4, ThirtyMProfile.P5, ThirtyMProfile.P6, ThirtyMProfile.P7,
    ThirtyMProfile.P8, ThirtyMProfile.P9A, ThirtyMProfile.P9B,
])
def test_active_not_eligible_p4_p9(profile):
    assert compute_active_class_eligible(profile, DPStatus.DP_PERMITTED) is False


# ---------------------------------------------------------------------------
# observational_class_eligible
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("profile", [
    ThirtyMProfile.P4, ThirtyMProfile.P5, ThirtyMProfile.P6, ThirtyMProfile.P7,
])
def test_obs_eligible_p4_p7_when_active_false(profile):
    assert compute_observational_class_eligible(profile, active_class_eligible=False) is True


@pytest.mark.parametrize("profile", [ThirtyMProfile.P1, ThirtyMProfile.P2, ThirtyMProfile.P3])
def test_obs_not_eligible_when_active_true(profile):
    # Mutually exclusive invariant
    assert compute_observational_class_eligible(profile, active_class_eligible=True) is False


@pytest.mark.parametrize("profile", [ThirtyMProfile.P8, ThirtyMProfile.P9A, ThirtyMProfile.P9B])
def test_obs_not_eligible_p8_p9(profile):
    assert compute_observational_class_eligible(profile, active_class_eligible=False) is False


def test_active_and_obs_never_both_true():
    for profile in ThirtyMProfile:
        for dp in DPStatus:
            active = compute_active_class_eligible(profile, dp)
            obs    = compute_observational_class_eligible(profile, active)
            assert not (active and obs), f"Both true for profile={profile}, dp={dp}"


# ---------------------------------------------------------------------------
# try_create_candidate
# ---------------------------------------------------------------------------

def test_create_active_for_p1_permitted():
    result = try_create_candidate(
        ThirtyMProfile.P1, DPStatus.DP_PERMITTED, bar_index=5,
        hard_block_active=False, shock_block_active=False,
        prior_candidate=_prior(),
    )
    assert result is not None
    assert result.candidate_class == CandidateClass.ACTIVE
    assert result.bar_index_created == 5
    assert result.observational_age == 0
    assert result.dormant_age == 0


def test_create_observational_for_p4_permitted():
    result = try_create_candidate(
        ThirtyMProfile.P4, DPStatus.DP_PERMITTED, bar_index=3,
        hard_block_active=False, shock_block_active=False,
        prior_candidate=_prior(),
    )
    assert result is not None
    assert result.candidate_class == CandidateClass.OBSERVATIONAL


def test_create_none_for_p8():
    result = try_create_candidate(
        ThirtyMProfile.P8, DPStatus.DP_PERMITTED, bar_index=0,
        hard_block_active=False, shock_block_active=False,
        prior_candidate=_prior(),
    )
    assert result is None


def test_hard_block_prevents_creation():
    result = try_create_candidate(
        ThirtyMProfile.P1, DPStatus.DP_PERMITTED, bar_index=0,
        hard_block_active=True, shock_block_active=False,
        prior_candidate=_prior(),
    )
    assert result is None


def test_shock_block_prevents_creation():
    result = try_create_candidate(
        ThirtyMProfile.P1, DPStatus.DP_PERMITTED, bar_index=0,
        hard_block_active=False, shock_block_active=True,
        prior_candidate=_prior(),
    )
    assert result is None


def test_dp_blocked_creates_observational_not_active():
    # P1 + DP_BLOCKED → active_eligible=False → obs_eligible=True → Observational
    result = try_create_candidate(
        ThirtyMProfile.P1, DPStatus.DP_BLOCKED, bar_index=0,
        hard_block_active=False, shock_block_active=False,
        prior_candidate=_prior(),
    )
    assert result is not None
    assert result.candidate_class == CandidateClass.OBSERVATIONAL


# ---------------------------------------------------------------------------
# try_upgrade_observational_to_active
# ---------------------------------------------------------------------------

def test_upgrade_obs_to_active_when_eligible():
    state = Layer6CandidateState(
        candidate_class=CandidateClass.OBSERVATIONAL,
        observational_age=2,
        bar_index_created=3,
    )
    result = try_upgrade_observational_to_active(state, ThirtyMProfile.P1, DPStatus.DP_PERMITTED)
    assert result.candidate_class == CandidateClass.ACTIVE
    assert result.observational_age == 0
    assert result.dormant_age == 0
    assert result.dormant_reactivation_eligible is False
    assert result.bar_index_created == 3  # preserved


def test_upgrade_obs_not_eligible_p4():
    state = Layer6CandidateState(
        candidate_class=CandidateClass.OBSERVATIONAL,
        observational_age=1,
    )
    result = try_upgrade_observational_to_active(state, ThirtyMProfile.P4, DPStatus.DP_PERMITTED)
    assert result.candidate_class == CandidateClass.OBSERVATIONAL


def test_upgrade_active_unchanged():
    state = Layer6CandidateState(candidate_class=CandidateClass.ACTIVE)
    result = try_upgrade_observational_to_active(state, ThirtyMProfile.P1, DPStatus.DP_PERMITTED)
    assert result is state


def test_upgrade_blocked_by_dp_blocked():
    state = Layer6CandidateState(candidate_class=CandidateClass.OBSERVATIONAL, observational_age=1)
    result = try_upgrade_observational_to_active(state, ThirtyMProfile.P1, DPStatus.DP_BLOCKED)
    assert result.candidate_class == CandidateClass.OBSERVATIONAL


# ---------------------------------------------------------------------------
# try_reactivate_dormant
# ---------------------------------------------------------------------------

def test_reactivate_dormant_eligible_p1():
    state = Layer6CandidateState(
        candidate_class=CandidateClass.DORMANT,
        dormant_reactivation_eligible=True,
        dormant_age=2,
        bar_index_created=1,
    )
    result = try_reactivate_dormant(state, ThirtyMProfile.P1, DPStatus.DP_PERMITTED)
    assert result.candidate_class == CandidateClass.ACTIVE
    assert result.dormant_age == 0
    assert result.dormant_reactivation_eligible is False
    assert result.bar_index_created == 1


def test_reactivate_dormant_not_eligible():
    state = Layer6CandidateState(
        candidate_class=CandidateClass.DORMANT,
        dormant_reactivation_eligible=False,
    )
    result = try_reactivate_dormant(state, ThirtyMProfile.P1, DPStatus.DP_PERMITTED)
    assert result.candidate_class == CandidateClass.DORMANT


def test_reactivate_dormant_p4_not_reactivated():
    state = Layer6CandidateState(
        candidate_class=CandidateClass.DORMANT,
        dormant_reactivation_eligible=True,
    )
    result = try_reactivate_dormant(state, ThirtyMProfile.P4, DPStatus.DP_PERMITTED)
    assert result.candidate_class == CandidateClass.DORMANT


def test_reactivate_dormant_dp_blocked_not_reactivated():
    state = Layer6CandidateState(
        candidate_class=CandidateClass.DORMANT,
        dormant_reactivation_eligible=True,
    )
    result = try_reactivate_dormant(state, ThirtyMProfile.P1, DPStatus.DP_BLOCKED)
    assert result.candidate_class == CandidateClass.DORMANT
