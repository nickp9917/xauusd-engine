from __future__ import annotations

from src.common.enums import CandidateClass, CandidateEvent
from src.common.schemas import Layer6CandidateState, Layer6Input, Layer6Output
from src.layer6_candidate.age import increment_age
from src.layer6_candidate.creation import (
    apply_active_to_dormant,
    try_create_candidate,
    try_reactivate_dormant,
    try_upgrade_observational_to_active,
)
from src.layer6_candidate.decay import evaluate_expiry
from src.layer6_candidate.usability import derive_usability

_CLASS_PRIORITY: dict[CandidateClass, int] = {
    CandidateClass.ACTIVE:        3,
    CandidateClass.OBSERVATIONAL: 2,
    CandidateClass.DORMANT:       1,
    CandidateClass.NONE:          0,
}


def _select_operative(
    a: Layer6CandidateState,
    b: Layer6CandidateState | None,
) -> Layer6CandidateState:
    """
    Supersession: Active > Observational > Dormant > None.
    Tie-break (same class): newer bar_index_created wins.
    """
    if b is None:
        return a
    pa = _CLASS_PRIORITY[a.candidate_class]
    pb = _CLASS_PRIORITY[b.candidate_class]
    if pb > pa:
        return b
    if pa > pb:
        return a
    return b if b.bar_index_created >= a.bar_index_created else a


def evaluate(inp: Layer6Input) -> Layer6Output:
    """
    Layer 6 — Continuation Candidate Engine.

    Ordered bucket model:
      Bucket 1–3 : resolved upstream (inputs pre-supplied)
      Bucket 4   : expiry evaluation (pre-bucket-4 state only)
      Bucket 5   : age increment for survivors
      Bucket 6   : upgrade / reactivation / new candidate creation (generational independence)
      Post-bucket: usability derivation, output assembly
    """
    profile   = inp.mtf_output.resolved_30m_profile
    bar_index = inp.mtf_output.bar_index
    trigger   = inp.trigger
    dp_status = inp.dp_status

    # -----------------------------------------------------------------------
    # Bucket 4 — expiry (evaluated against pre-bucket-4 state)
    # -----------------------------------------------------------------------
    state_b4, event = evaluate_expiry(inp.prior_candidate, trigger)

    # -----------------------------------------------------------------------
    # Bucket 5 — age increment for surviving candidates
    # -----------------------------------------------------------------------
    state_b5 = increment_age(state_b4) if event == CandidateEvent.NONE else state_b4

    # -----------------------------------------------------------------------
    # Bucket 6 — upgrade / reactivation / new candidate (generational independence)
    # -----------------------------------------------------------------------

    # Step 6-pre: ACTIVE_TO_DORMANT — demote Active candidate if profile exits P1–P3
    existing_post = apply_active_to_dormant(state_b5, profile)

    # Step 6a: attempt upgrade of existing Observational → Active
    existing_post = try_upgrade_observational_to_active(existing_post, profile, dp_status)

    # Step 6b: attempt Dormant → Active reactivation
    existing_post = try_reactivate_dormant(existing_post, profile, dp_status)

    # Step 6c: CANDIDATE_NOT_ALLOWED — invalidate existing
    from src.layer5_exec.tables import table_b_allowed  # reuse Layer 5 Table B
    if not table_b_allowed(profile):
        existing_post = Layer6CandidateState()

    # Step 6d: generational independence — new candidate (independent of existing)
    # If the existing candidate is already Active (from upgrade, reactivation, or carry-forward),
    # preserve object identity — do not create a superseding new candidate.
    new_candidate: Layer6CandidateState | None = None
    if existing_post.candidate_class != CandidateClass.ACTIVE:
        new_candidate = try_create_candidate(
            profile=profile,
            dp_status=dp_status,
            bar_index=bar_index,
            hard_block_active=inp.hard_block_active,
            shock_block_active=inp.shock_block_active,
            prior_candidate=inp.prior_candidate,
        )

    # Step 6e: supersession — select operative candidate
    operative = _select_operative(existing_post, new_candidate)

    # -----------------------------------------------------------------------
    # Usability derivation
    # -----------------------------------------------------------------------
    usability = derive_usability(operative, inp.zone_quality, inp.trigger_suspension_source)

    return Layer6Output(
        bar_index=bar_index,
        usability=usability,
        event=event,
        updated_candidate=operative,
    )
