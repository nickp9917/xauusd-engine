import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest
from src.common.enums import (
    CandidateClass, TriggerSuspensionSource, UsabilityClass, ZoneQuality,
)
from src.common.schemas import Layer6CandidateState
from src.layer6_candidate.usability import derive_usability


def _s(cls):
    return Layer6CandidateState(candidate_class=cls)


# ---------------------------------------------------------------------------
# No candidate
# ---------------------------------------------------------------------------

def test_no_candidate_any_zone():
    assert derive_usability(_s(CandidateClass.NONE), ZoneQuality.ZONE_VALID, TriggerSuspensionSource.NONE) == UsabilityClass.NO_CANDIDATE
    assert derive_usability(_s(CandidateClass.NONE), ZoneQuality.ZONE_INVALID, TriggerSuspensionSource.NONE) == UsabilityClass.NO_CANDIDATE


# ---------------------------------------------------------------------------
# Dormant
# ---------------------------------------------------------------------------

def test_dormant_always_not_triggerable():
    for zone in ZoneQuality:
        for src in TriggerSuspensionSource:
            assert derive_usability(_s(CandidateClass.DORMANT), zone, src) == UsabilityClass.DORMANT_NOT_TRIGGERABLE


# ---------------------------------------------------------------------------
# Observational
# ---------------------------------------------------------------------------

def test_obs_zone_valid_not_triggerable():
    assert derive_usability(
        _s(CandidateClass.OBSERVATIONAL), ZoneQuality.ZONE_VALID, TriggerSuspensionSource.NONE
    ) == UsabilityClass.OBSERVATIONAL_NOT_TRIGGERABLE


def test_obs_zone_invalid_suspended():
    assert derive_usability(
        _s(CandidateClass.OBSERVATIONAL), ZoneQuality.ZONE_INVALID, TriggerSuspensionSource.ZONE_INVALID
    ) == UsabilityClass.OBSERVATIONAL_SUSPENDED


def test_obs_trigger_engine_mode_unusable_suspended():
    assert derive_usability(
        _s(CandidateClass.OBSERVATIONAL),
        ZoneQuality.ZONE_VALID,
        TriggerSuspensionSource.TRIGGER_ENGINE_MODE_UNUSABLE,
    ) == UsabilityClass.OBSERVATIONAL_SUSPENDED


# ---------------------------------------------------------------------------
# Active
# ---------------------------------------------------------------------------

def test_active_zone_valid_triggerable():
    assert derive_usability(
        _s(CandidateClass.ACTIVE), ZoneQuality.ZONE_VALID, TriggerSuspensionSource.NONE
    ) == UsabilityClass.ACTIVE_TRIGGERABLE


def test_active_zone_invalid_suspended():
    assert derive_usability(
        _s(CandidateClass.ACTIVE), ZoneQuality.ZONE_INVALID, TriggerSuspensionSource.ZONE_INVALID
    ) == UsabilityClass.ACTIVE_SUSPENDED


def test_active_trigger_engine_mode_unusable_suspended():
    assert derive_usability(
        _s(CandidateClass.ACTIVE),
        ZoneQuality.ZONE_VALID,
        TriggerSuspensionSource.TRIGGER_ENGINE_MODE_UNUSABLE,
    ) == UsabilityClass.ACTIVE_SUSPENDED


# ---------------------------------------------------------------------------
# trigger_suspension_source consistency rule
# ---------------------------------------------------------------------------

def test_zone_invalid_source_implies_zone_invalid():
    # If trigger_suspension_source = ZONE_INVALID, zone_quality must be ZONE_INVALID
    # (caller guarantee — we verify the usability result is suspended)
    result = derive_usability(
        _s(CandidateClass.ACTIVE),
        ZoneQuality.ZONE_INVALID,
        TriggerSuspensionSource.ZONE_INVALID,
    )
    assert result == UsabilityClass.ACTIVE_SUSPENDED


def test_suspension_source_none_does_not_suspend():
    result = derive_usability(
        _s(CandidateClass.ACTIVE),
        ZoneQuality.ZONE_VALID,
        TriggerSuspensionSource.NONE,
    )
    assert result == UsabilityClass.ACTIVE_TRIGGERABLE
