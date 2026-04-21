"""
Validator-reconstructed metrics. Authoritative.
Reconstruction is from final candidate object state and candidate_lifecycle_events.
Direct implementation-emitted counts, if present, are audit-only.
"""
from __future__ import annotations
from validation.schemas import TestCaseExpected, MetricResult


def compute_metrics(cases: list[TestCaseExpected]) -> MetricResult:
    """
    Reconstruct metrics from candidate lifecycle data across all test cases.

    candidate_count_total:
        Count of distinct candidate_ids that appear in any CND_CREATE event
        across all bars across all test cases.

    density_efficiency_ratio:
        authorization_count / candidate_count_total.
        authorization_count = count of bars where authorization_state is
        "Authorized" or "Authorized-With-Restriction".
        If candidate_count_total = 0 → 0.0 (zero-safe).

    trigger_efficiency_ratio:
        Fraction of bars where trigger_state_raw = "Confirmed" that also
        have authorization_state = "Authorized" or "Authorized-With-Restriction".
        If no bars have trigger_state_raw = "Confirmed" → 0.0 (zero-safe).
    """
    all_candidate_ids: set[str] = set()
    total_bars = 0
    authorization_count = 0
    bars_with_confirmed_trigger = 0
    bars_confirmed_and_authorized = 0

    for case in cases:
        for bar in case.bars:
            total_bars += 1

            # Reconstruct candidate IDs from CND_CREATE events
            for event in bar.candidate_lifecycle.candidate_lifecycle_events:
                if event.get("event_type") == "CND_CREATE":
                    cid = event.get("candidate_id")
                    if cid:
                        all_candidate_ids.add(cid)

            # Count authorized bars
            auth = bar.authorization.authorization_state
            if auth in ("Authorized", "Authorized-With-Restriction"):
                authorization_count += 1

            # Reconstruct trigger presence
            if bar.trigger_state.trigger_state_raw == "Confirmed":
                bars_with_confirmed_trigger += 1
                if auth in ("Authorized", "Authorized-With-Restriction"):
                    bars_confirmed_and_authorized += 1

    candidate_count_total = len(all_candidate_ids)

    # Zero-safe density_efficiency_ratio: authorization_count / candidate_count_total
    if candidate_count_total == 0:
        density_efficiency_ratio = 0.0
    else:
        density_efficiency_ratio = authorization_count / candidate_count_total

    # Zero-safe trigger_efficiency_ratio
    if bars_with_confirmed_trigger == 0:
        trigger_efficiency_ratio = 0.0
    else:
        trigger_efficiency_ratio = bars_confirmed_and_authorized / bars_with_confirmed_trigger

    return MetricResult(
        candidate_count_total=candidate_count_total,
        density_efficiency_ratio=round(density_efficiency_ratio, 4),
        trigger_efficiency_ratio=round(trigger_efficiency_ratio, 4),
    )
