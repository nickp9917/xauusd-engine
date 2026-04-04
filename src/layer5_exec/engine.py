from __future__ import annotations

from src.common.enums import CandidateClass, TriggerSignal
from src.common.schemas import CandidateState, Layer5Input, Layer5Output
from src.layer5_exec.candidate import apply_transition
from src.layer5_exec.tables import (
    authorization_reducer,
    check_overlays,
    table_b_allowed,
    table_c,
    table_d_triggerable,
    table_e,
)

_CLASS_PRIORITY: dict[CandidateClass, int] = {
    CandidateClass.ACTIVE:        3,
    CandidateClass.OBSERVATIONAL: 2,
    CandidateClass.DORMANT:       1,
    CandidateClass.NONE:          0,
}


def _select_operative(
    existing: CandidateState,
    new: CandidateState | None,
) -> CandidateState:
    """
    Supersession rule: Active > Observational > Dormant > None.
    Tie-break (same class): newer bar_index_created wins.
    """
    if new is None:
        return existing
    pe = _CLASS_PRIORITY[existing.candidate_class]
    pn = _CLASS_PRIORITY[new.candidate_class]
    if pn > pe:
        return new
    if pe > pn:
        return existing
    # Tie: newer wins
    return new if new.bar_index_created >= existing.bar_index_created else existing


def evaluate(inp: Layer5Input) -> Layer5Output:
    """
    Layer 5 — 30M Continuation Execution Policy evaluator.

    Processing order:
      1. Table C  — transition existing candidate (bucket 6 entry)
      2. Generational independence — new candidate creation (independent of Table C result)
      3. Supersession — select operative candidate
      4. Table D  — resolve effective trigger signal
      5. Overlay precedence — preempt Table E if any overlay is active
      6. Table E  — readiness output (only if no overlay fired)
      7. Authorization reducer — final authorization decision
    """
    profile   = inp.mtf_output.resolved_30m_profile
    bar_index = inp.mtf_output.bar_index

    # Step 1: Table C
    transition    = table_c(inp.prior_candidate, profile)
    existing_post = apply_transition(inp.prior_candidate, transition)

    # Step 2: Generational independence — new candidate creation
    # hard_block_active and shock_block_active gate initial candidate creation.
    # Existing candidate degradation (Table C result) must not suppress new formation.
    creation_blocked = inp.hard_block_active or inp.shock_block_active
    new_candidate: CandidateState | None = None
    if table_b_allowed(profile) and not creation_blocked:
        new_candidate = CandidateState(
            candidate_class=CandidateClass.OBSERVATIONAL,
            dormant_reactivation_eligible=False,
            bar_index_created=bar_index,
        )

    # Step 3: Supersession
    operative = _select_operative(existing_post, new_candidate)

    # Step 4: Table D — effective trigger
    triggerable       = table_d_triggerable(operative.candidate_class, profile)
    effective_trigger = inp.trigger if triggerable else TriggerSignal.T0

    # Step 5: Overlay precedence
    # T2 is always preempted by trigger_suspension_active before Table E is reached.
    overlay = check_overlays(
        inp.post_event_reset_active,
        inp.zone_quality_invalid,
        inp.trigger_suspension_active,
        inp.restricted_recovery_incomplete_active,
    )

    if overlay:
        readiness_state, readiness_cause = overlay
    else:
        # Step 6: Table E
        readiness_state, readiness_cause = table_e(
            profile, operative.candidate_class, effective_trigger, inp.dp_status
        )

    # Step 7: Authorization reducer
    auth = authorization_reducer(readiness_state, inp.dp_status, profile)

    return Layer5Output(
        bar_index=bar_index,
        readiness_state=readiness_state,
        readiness_cause=readiness_cause,
        authorization_result=auth,
        updated_candidate=operative,
    )
