from __future__ import annotations

from src.common.enums import (
    CandidateClass,
    TriggerSuspensionSource,
    UsabilityClass,
    ZoneQuality,
)
from src.common.schemas import Layer6CandidateState


def derive_usability(
    state: Layer6CandidateState,
    zone_quality: ZoneQuality,
    trigger_suspension_source: TriggerSuspensionSource,
) -> UsabilityClass:
    """
    Derive the operational usability classification.

    Ownership rule: zone_quality is the single upstream source.
    trigger_suspension_source may explain suspension cause but does not
    create additional usability classes beyond the zone-quality mapping.

    Mapping:
      no candidate                          → NoCandidate
      Observational + ZONE_VALID            → Observational-NotTriggerable
      Observational + ZONE_INVALID          → Observational-Suspended
      Active        + ZONE_VALID            → Active-Triggerable
      Active        + ZONE_INVALID          → Active-Suspended
      Dormant       (any)                   → Dormant-NotTriggerable

    TRIGGER_ENGINE_MODE_UNUSABLE suspends Observational or Active candidates
    regardless of zone_quality.
    """
    cls = state.candidate_class

    if cls == CandidateClass.NONE:
        return UsabilityClass.NO_CANDIDATE

    if cls == CandidateClass.DORMANT:
        return UsabilityClass.DORMANT_NOT_TRIGGERABLE

    # Resolve effective suspension: zone invalid OR engine mode unusable
    suspended = (
        zone_quality == ZoneQuality.ZONE_INVALID
        or trigger_suspension_source == TriggerSuspensionSource.TRIGGER_ENGINE_MODE_UNUSABLE
    )

    if cls == CandidateClass.OBSERVATIONAL:
        return (
            UsabilityClass.OBSERVATIONAL_SUSPENDED
            if suspended
            else UsabilityClass.OBSERVATIONAL_NOT_TRIGGERABLE
        )

    # ACTIVE
    return (
        UsabilityClass.ACTIVE_SUSPENDED
        if suspended
        else UsabilityClass.ACTIVE_TRIGGERABLE
    )
