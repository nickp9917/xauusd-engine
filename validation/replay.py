"""
Canonical replay driver for XAU/USD decision stack (Layers 3-9).
Feeds a 5M OHLC dataset sequentially through all layers and produces
per-bar validation output records.

Usage:
    python3.11 -m validation.replay \
        --input validation/test_cases/TC_DS001_CLEAN_TREND_BULLISH.input.json \
        --output-actual validation/test_cases/TC_DS001_CLEAN_TREND_BULLISH.actual.json \
        --output-expected validation/expected_outputs/TC_DS001_CLEAN_TREND_BULLISH.expected.json
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from decimal import Decimal
from typing import Optional

import pandas as pd

# ---------------------------------------------------------------------------
# Layer imports
# ---------------------------------------------------------------------------
from src.common.constants import make_test_block_1_constants
from src.common.enums import (
    CandidateChurnEventType,
    CandidateClass,
    CandidateEvent,
    Direction,
    DirectionalContext,
    DPStatus,
    FPMode,
    MacroRegime,
    ReadinessCause,
    StructuralState,
    ThirtyMProfile,
    TriggerSignal,
    TriggerSuspensionSource,
    TriggerState,
    UsabilityClass,
    ZoneQuality,
    ZoneState,
)
from src.common.schemas import (
    Layer6CandidateState,
    Layer6Input,
    Layer7Input,
    Layer7TriggerState,
    Layer8Input,
    Layer9Input,
    MTFInput,
    StructureOutput,
)
from src.layer3_structure.engine import StructureEngine
from src.layer4_mtf.engine import evaluate as layer4_evaluate
from src.layer6_candidate.engine import evaluate as layer6_evaluate
from src.layer7_trigger.engine import evaluate as layer7_evaluate
from src.layer8_readiness.engine import evaluate as layer8_evaluate
from src.layer9_authorization.engine import evaluate as layer9_evaluate
from src.layer6_candidate.creation import compute_active_class_eligible


# ---------------------------------------------------------------------------
# Validation schema imports
# ---------------------------------------------------------------------------
from validation.schemas import (
    AuthorizationRecord,
    BarRecord,
    CandidateLifecycleRecord,
    ReadinessRecord,
    TriggerStateRecord,
)


# ---------------------------------------------------------------------------
# Constants  (replay-wide defaults — overridable per test case via input JSON)
# ---------------------------------------------------------------------------
DIRECTION = Direction.LONG
EVALUATED_DIRECTION = DirectionalContext.Bullish
FP_MODE = FPMode.PRIMARY
MACRO_REGIME = MacroRegime.MACRO_CLEAR        # default; overridable via input "macro_regime"
DP_STATUS = DPStatus.DP_PERMITTED             # default; overridable via input "directional_permission"
ZONE_QUALITY = ZoneQuality.ZONE_VALID
ZONE_STATE = ZoneState.ZONE_STRONG
TRIGGER_SUSPENSION_SOURCE = TriggerSuspensionSource.NONE
FOUR_HOUR_DIRECTIONALLY_COMPATIBLE = True
ONE_HOUR_DIRECTIONALLY_COMPATIBLE  = True
TRANSITION_BOUNDARY_APPROACH_ACTIVE: Optional[bool] = None
HARD_BLOCK_ACTIVE = False
SHOCK_BLOCK_ACTIVE = False
POST_EVENT_RESET_INCOMPLETE = False
RECOVERY_REQUIREMENT_ATTACHED = False
RECOVERY_REQUIREMENT_SATISFIED = False

# ---------------------------------------------------------------------------
# Per-test-case external reducer input helpers
# ---------------------------------------------------------------------------
_DP_STATUS_MAP: dict[str, DPStatus] = {e.value: e for e in DPStatus}
_MACRO_REGIME_MAP: dict[str, MacroRegime] = {e.value: e for e in MacroRegime}
_TRIGGER_SUSPENSION_SOURCE_MAP: dict[str, TriggerSuspensionSource] = {
    e.value: e for e in TriggerSuspensionSource
}
_ZONE_QUALITY_MAP: dict[str, ZoneQuality] = {e.value: e for e in ZoneQuality}
_STRUCTURAL_STATE_MAP: dict[str, StructuralState] = {e.value: e for e in StructuralState}
_DIRECTIONAL_CONTEXT_MAP: dict[str, DirectionalContext] = {e.value: e for e in DirectionalContext}


def _parse_dp_status(s: str) -> DPStatus:
    try:
        return _DP_STATUS_MAP[s]
    except KeyError:
        raise ValueError(f"Unknown directional_permission value: {s!r}. Valid: {sorted(_DP_STATUS_MAP)}")


def _parse_macro_regime(s: str) -> MacroRegime:
    try:
        return _MACRO_REGIME_MAP[s]
    except KeyError:
        raise ValueError(f"Unknown macro_regime value: {s!r}. Valid: {sorted(_MACRO_REGIME_MAP)}")


def _parse_bool(v: "bool | str") -> bool:
    if isinstance(v, bool):
        return v
    if isinstance(v, str):
        low = v.lower()
        if low == "true":
            return True
        if low == "false":
            return False
    raise ValueError(f"Cannot parse bool from {v!r}. Expected true/false or True/False.")


def _parse_zone_quality(s: str) -> ZoneQuality:
    try:
        return _ZONE_QUALITY_MAP[s]
    except KeyError:
        raise ValueError(
            f"Unknown zone_quality value: {s!r}. "
            f"Valid: {sorted(_ZONE_QUALITY_MAP)}"
        )


_THIRTY_M_PROFILE_MAP: dict[str, ThirtyMProfile] = {e.value: e for e in ThirtyMProfile}


def _parse_thirty_m_profile(s: str) -> ThirtyMProfile:
    try:
        return _THIRTY_M_PROFILE_MAP[s]
    except KeyError:
        raise ValueError(
            f"Unknown resolved_30m_profile value: {s!r}. "
            f"Valid: {sorted(_THIRTY_M_PROFILE_MAP)}"
        )


def _parse_trigger_suspension_source(s: str) -> TriggerSuspensionSource:
    try:
        return _TRIGGER_SUSPENSION_SOURCE_MAP[s]
    except KeyError:
        raise ValueError(
            f"Unknown trigger_suspension_source value: {s!r}. "
            f"Valid: {sorted(_TRIGGER_SUSPENSION_SOURCE_MAP)}"
        )


_READINESS_CAUSE_MAP: dict[str, ReadinessCause] = {e.value: e for e in ReadinessCause}


def _parse_readiness_cause(s: str) -> ReadinessCause:
    try:
        return _READINESS_CAUSE_MAP[s]
    except KeyError:
        raise ValueError(
            f"Unknown layer9_readiness_cause value: {s!r}. "
            f"Valid: {sorted(_READINESS_CAUSE_MAP)}"
        )


_LAYER9_TRIGGER_STATE_MAP: dict[str, TriggerState] = {e.value: e for e in TriggerState}


def _parse_layer9_trigger_state(s: str) -> TriggerState:
    try:
        return _LAYER9_TRIGGER_STATE_MAP[s]
    except KeyError:
        raise ValueError(
            f"Unknown layer9_raw_trigger_state value: {s!r}. "
            f"Valid: {sorted(_LAYER9_TRIGGER_STATE_MAP)}"
        )


def _parse_float(v: "int | float | str | None") -> "float | None":
    if v is None:
        return None
    if isinstance(v, (int, float)):
        return float(v)
    if isinstance(v, str):
        try:
            return float(v)
        except ValueError:
            pass
    raise ValueError(f"Cannot parse float from {v!r}. Expected a numeric value or None.")


def _parse_structural_state(s: str) -> StructuralState:
    try:
        return _STRUCTURAL_STATE_MAP[s]
    except KeyError:
        raise ValueError(
            f"Unknown five_minute_structural_state value: {s!r}. "
            f"Valid: {sorted(_STRUCTURAL_STATE_MAP)}"
        )


def _parse_directional_context(s: str) -> DirectionalContext:
    try:
        return _DIRECTIONAL_CONTEXT_MAP[s]
    except KeyError:
        raise ValueError(
            f"Unknown five_minute_directional_context value: {s!r}. "
            f"Valid: {sorted(_DIRECTIONAL_CONTEXT_MAP)}"
        )


def _make_df(bars: list[dict]) -> pd.DataFrame:
    """Build a DataFrame from bar dicts with the required column format."""
    rows = []
    for b in bars:
        rows.append({
            "time": pd.Timestamp(b["bar_timestamp"]),
            "open": b["open"],
            "high": b["high"],
            "low": b["low"],
            "close": b["close"],
            "volume": 0,
        })
    return pd.DataFrame(rows)


def _aggregate_30m_bars(bars: list[dict]) -> list[dict]:
    """
    Aggregate 5M bars into 30M bars (6 per 30M bar).
    30M bar group = bar_index // 6.
    OHLC: first open, max high, min low, last close.
    Returns one dict per 30M group (complete and incomplete).
    """
    groups: dict[int, list[dict]] = {}
    for b in bars:
        g = b["bar_index"] // 6
        if g not in groups:
            groups[g] = []
        groups[g].append(b)

    result = {}
    for g, members in sorted(groups.items()):
        result[g] = {
            "bar_index": g,
            "bar_timestamp": members[0]["bar_timestamp"],
            "open": members[0]["open"],
            "high": max(m["high"] for m in members),
            "low": min(m["low"] for m in members),
            "close": members[-1]["close"],
        }
    return result


def _build_synth_structure_output(
    bar_index: int,
    structural_state: StructuralState,
    directional_context: DirectionalContext,
) -> StructureOutput:
    """Build a synthetic StructureOutput for higher timeframes."""
    return StructureOutput(
        bar_index=bar_index,
        structural_state=structural_state,
        directional_context=directional_context,
        failed_pullback_modifier_flag=False,
        recovery_reference_level=None,
        active_external_high=None,
        active_external_low=None,
    )


def _trigger_signal_from_layer7(
    layer7_trigger_state: TriggerState,
) -> TriggerSignal:
    """Map Layer 7 TriggerState to Layer 6 TriggerSignal."""
    if layer7_trigger_state == TriggerState.CONFIRMED:
        return TriggerSignal.T1
    if layer7_trigger_state == TriggerState.SUSPENDED:
        return TriggerSignal.T2
    return TriggerSignal.T0


def _zone_state_from_zone_quality(zone_quality: ZoneQuality) -> ZoneState:
    if zone_quality == ZoneQuality.ZONE_VALID:
        return ZoneState.ZONE_STRONG
    return ZoneState.ZONE_INVALID


def run_replay(input_data: dict) -> list[BarRecord]:
    """
    Run the full Layers 3-9 replay over all bars.
    Returns a list of BarRecord objects.

    Per-test-case external reducer inputs (optional, additive, backward-compatible):
      input_data["directional_permission"] — top-level default dp_status for all bars
      input_data["macro_regime"]           — top-level default macro_regime for all bars
      bar["directional_permission"]        — per-bar override (takes precedence)
      bar["macro_regime"]                  — per-bar override (takes precedence)
    If neither top-level nor per-bar value is present the module-level constants apply.
    """
    bars = input_data["bars"]

    # Resolve top-level per-test defaults (fall back to module-level constants)
    _default_dp_status: DPStatus = (
        _parse_dp_status(input_data["directional_permission"])
        if "directional_permission" in input_data
        else DP_STATUS
    )
    _default_macro_regime: MacroRegime = (
        _parse_macro_regime(input_data["macro_regime"])
        if "macro_regime" in input_data
        else MACRO_REGIME
    )
    _default_post_event_reset: bool = (
        _parse_bool(input_data["post_event_reset_incomplete"])
        if "post_event_reset_incomplete" in input_data
        else POST_EVENT_RESET_INCOMPLETE
    )
    _default_recovery_attached: bool = (
        _parse_bool(input_data["recovery_requirement_attached"])
        if "recovery_requirement_attached" in input_data
        else RECOVERY_REQUIREMENT_ATTACHED
    )
    _default_recovery_satisfied: bool = (
        _parse_bool(input_data["recovery_requirement_satisfied"])
        if "recovery_requirement_satisfied" in input_data
        else RECOVERY_REQUIREMENT_SATISFIED
    )
    _default_candidate_invalidation_boundary: "float | None" = (
        _parse_float(input_data["candidate_invalidation_boundary"])
        if "candidate_invalidation_boundary" in input_data
        else None
    )
    _default_recovery_reference_level: "float | None" = (
        _parse_float(input_data["recovery_reference_level"])
        if "recovery_reference_level" in input_data
        else None
    )
    _default_trigger_suspension_source: TriggerSuspensionSource = (
        _parse_trigger_suspension_source(input_data["trigger_suspension_source"])
        if "trigger_suspension_source" in input_data
        else TRIGGER_SUSPENSION_SOURCE
    )
    _default_zone_quality: ZoneQuality = (
        _parse_zone_quality(input_data["zone_quality"])
        if "zone_quality" in input_data
        else ZONE_QUALITY
    )
    _default_four_hour_compatible: bool = (
        _parse_bool(input_data["four_hour_directionally_compatible"])
        if "four_hour_directionally_compatible" in input_data
        else FOUR_HOUR_DIRECTIONALLY_COMPATIBLE
    )
    _default_one_hour_compatible: bool = (
        _parse_bool(input_data["one_hour_directionally_compatible"])
        if "one_hour_directionally_compatible" in input_data
        else ONE_HOUR_DIRECTIONALLY_COMPATIBLE
    )
    _default_tba: Optional[bool] = (
        _parse_bool(input_data["transition_boundary_approach_active"])
        if "transition_boundary_approach_active" in input_data
        else TRANSITION_BOUNDARY_APPROACH_ACTIVE
    )
    _default_resolved_30m_profile: "ThirtyMProfile | None" = (
        _parse_thirty_m_profile(input_data["resolved_30m_profile"])
        if "resolved_30m_profile" in input_data
        else None
    )
    _default_hard_block_active: bool = (
        _parse_bool(input_data["hard_block_active"])
        if "hard_block_active" in input_data
        else HARD_BLOCK_ACTIVE
    )
    _default_layer9_readiness_cause: "ReadinessCause | None" = (
        _parse_readiness_cause(input_data["layer9_readiness_cause"])
        if "layer9_readiness_cause" in input_data
        else None
    )
    _default_layer9_raw_trigger_state: "TriggerState | None" = (
        _parse_layer9_trigger_state(input_data["layer9_raw_trigger_state"])
        if "layer9_raw_trigger_state" in input_data
        else None
    )
    n_bars = len(bars)

    # ---------------------------------------------------------------------------
    # Step 1: Run Layer 3 on the full 5M bar stream
    # ---------------------------------------------------------------------------
    constants = make_test_block_1_constants()
    engine_5m_primary = StructureEngine("M5", FPMode.PRIMARY, constants)
    engine_5m_modifier = StructureEngine("M5", FPMode.MODIFIER, constants)
    df_5m = _make_df(bars)
    structure_5m_primary = engine_5m_primary.analyze(df_5m)  # list of StructureOutput
    # We also need MODIFIER mode for FP detection in some predicates
    # For this clean bullish dataset, PRIMARY is used for Layer 4

    # ---------------------------------------------------------------------------
    # Step 2: Aggregate 5M bars into 30M groups and run Layer 3 on them
    # ---------------------------------------------------------------------------
    m30_groups = _aggregate_30m_bars(bars)
    # Build completed 30M bar stream (only complete groups of 6)
    # For each 5M bar_index i, the 30M group is i // 6
    # We pre-run Layer 3 on ALL 30M bars (complete groups only)
    # Incomplete groups use the running OHLC but will be treated as Transition until complete

    # Build full 30M DataFrame from completed groups
    completed_30m_groups = {g: v for g, v in m30_groups.items() if len([b for b in bars if b["bar_index"] // 6 == g]) == 6}
    all_30m_groups_sorted = sorted(m30_groups.keys())

    # To run Layer 3 on 30M, build a DataFrame with all available 30M bars
    # (including incomplete final group)
    df_30m_all = _make_df([m30_groups[g] for g in all_30m_groups_sorted])
    engine_30m = StructureEngine("M30", FPMode.PRIMARY, constants)
    structure_30m_all = engine_30m.analyze(df_30m_all)  # indexed 0..N_30m-1

    # Map: 30m_group_index → StructureOutput (from the 30M engine output)
    structure_30m_by_group = {
        g_idx: structure_30m_all[i]
        for i, g_idx in enumerate(all_30m_groups_sorted)
    }

    # For each 5M bar, determine the 30M StructureOutput to use.
    # We use the 30M bar from the SAME group (current group's 30M output,
    # which reflects structure up to the last completed 30M bar <= this group)
    # For the 30M structure engine, bar at group index g is "confirmed" once
    # all 6 constituent bars are closed — but since Layer 3 runs on the 30M OHLC,
    # we use the 30M output for the current group.
    def get_30m_structure_for_5m_bar(bar_5m_index: int) -> StructureOutput:
        group = bar_5m_index // 6
        # Use the most recently COMPLETED 30M bar's structure
        # A 30M bar g is complete when bar_index >= (g+1)*6 - 1, i.e., bar (g*6+5) is closed
        # For bar_5m_index, the CURRENT group g = bar_5m_index // 6
        # The current 30M bar is complete only if bar_5m_index >= group*6 + 5
        # For incomplete groups, use the previous completed group's structure
        is_complete = (bar_5m_index % 6 == 5) or (bar_5m_index == n_bars - 1)

        if is_complete or group == 0:
            # Use the current group's 30M structure (already includes this bar's close)
            out = structure_30m_by_group.get(group)
            if out is not None:
                return out

        # Try the most recently completed group before this one
        for g in range(group - 1, -1, -1):
            out = structure_30m_by_group.get(g)
            if out is not None:
                return out

        # Fallback: Transition
        return _build_synth_structure_output(
            bar_5m_index, StructuralState.Transition, DirectionalContext.Neutral
        )

    # ---------------------------------------------------------------------------
    # Synthetic higher-timeframe structure for H1, H4, Daily
    # For this clean bullish dataset: all show Bullish Trend throughout
    # (bootstrapped from the data pattern assumption)
    # ---------------------------------------------------------------------------
    synth_bullish_trend = _build_synth_structure_output(
        0, StructuralState.Trend, DirectionalContext.Bullish
    )

    # ---------------------------------------------------------------------------
    # Per-bar state
    # ---------------------------------------------------------------------------
    prior_candidate_6: Layer6CandidateState = Layer6CandidateState()
    prior_trigger_state_7: Layer7TriggerState = Layer7TriggerState()
    prior_5m_structure: StructureOutput | None = None

    # Candidate churn tracking
    active_candidate_id: str | None = None
    active_candidate_class: CandidateClass = CandidateClass.NONE

    bar_records: list[BarRecord] = []

    for i, bar in enumerate(bars):
        bar_index = bar["bar_index"]
        bar_timestamp = bar["bar_timestamp"]
        close_price = bar["close"]

        # Resolve per-bar external reducer inputs (per-bar overrides top-level default)
        bar_dp_status: DPStatus = (
            _parse_dp_status(bar["directional_permission"])
            if "directional_permission" in bar
            else _default_dp_status
        )
        bar_macro_regime: MacroRegime = (
            _parse_macro_regime(bar["macro_regime"])
            if "macro_regime" in bar
            else _default_macro_regime
        )
        bar_post_event_reset: bool = (
            _parse_bool(bar["post_event_reset_incomplete"])
            if "post_event_reset_incomplete" in bar
            else _default_post_event_reset
        )
        bar_recovery_attached: bool = (
            _parse_bool(bar["recovery_requirement_attached"])
            if "recovery_requirement_attached" in bar
            else _default_recovery_attached
        )
        bar_recovery_satisfied: bool = (
            _parse_bool(bar["recovery_requirement_satisfied"])
            if "recovery_requirement_satisfied" in bar
            else _default_recovery_satisfied
        )
        bar_candidate_invalidation_boundary: "float | None" = (
            _parse_float(bar["candidate_invalidation_boundary"])
            if "candidate_invalidation_boundary" in bar
            else _default_candidate_invalidation_boundary
        )
        bar_recovery_reference_level: "float | None" = (
            _parse_float(bar["recovery_reference_level"])
            if "recovery_reference_level" in bar
            else _default_recovery_reference_level
        )
        bar_trigger_suspension_source: TriggerSuspensionSource = (
            _parse_trigger_suspension_source(bar["trigger_suspension_source"])
            if "trigger_suspension_source" in bar
            else _default_trigger_suspension_source
        )
        bar_zone_quality: ZoneQuality = (
            _parse_zone_quality(bar["zone_quality"])
            if "zone_quality" in bar
            else _default_zone_quality
        )
        bar_zone_state: ZoneState = _zone_state_from_zone_quality(bar_zone_quality)
        bar_four_hour_compatible: bool = (
            _parse_bool(bar["four_hour_directionally_compatible"])
            if "four_hour_directionally_compatible" in bar
            else _default_four_hour_compatible
        )
        bar_one_hour_compatible: bool = (
            _parse_bool(bar["one_hour_directionally_compatible"])
            if "one_hour_directionally_compatible" in bar
            else _default_one_hour_compatible
        )
        bar_tba_override: Optional[bool] = (
            _parse_bool(bar["transition_boundary_approach_active"])
            if "transition_boundary_approach_active" in bar
            else _default_tba
        )
        bar_resolved_30m_profile: "ThirtyMProfile | None" = (
            _parse_thirty_m_profile(bar["resolved_30m_profile"])
            if "resolved_30m_profile" in bar
            else _default_resolved_30m_profile
        )
        bar_hard_block_active: bool = (
            _parse_bool(bar["hard_block_active"])
            if "hard_block_active" in bar
            else _default_hard_block_active
        )
        bar_layer9_readiness_cause: "ReadinessCause | None" = (
            _parse_readiness_cause(bar["layer9_readiness_cause"])
            if "layer9_readiness_cause" in bar
            else _default_layer9_readiness_cause
        )
        bar_layer9_raw_trigger_state: "TriggerState | None" = (
            _parse_layer9_trigger_state(bar["layer9_raw_trigger_state"])
            if "layer9_raw_trigger_state" in bar
            else _default_layer9_raw_trigger_state
        )
        bar_five_minute_structural_state: "StructuralState | None" = (
            _parse_structural_state(bar["five_minute_structural_state"])
            if "five_minute_structural_state" in bar
            else None
        )
        bar_five_minute_directional_context: "DirectionalContext | None" = (
            _parse_directional_context(bar["five_minute_directional_context"])
            if "five_minute_directional_context" in bar
            else None
        )
        bar_fp_trigger_permitted: "bool | None" = (
            _parse_bool(bar["five_minute_failed_pullback_trigger_permitted"])
            if "five_minute_failed_pullback_trigger_permitted" in bar
            else None
        )

        # -----------------------------------------------------------------------
        # Layer 3 — 5M structure for this bar
        # -----------------------------------------------------------------------
        s5m: StructureOutput = structure_5m_primary[i]
        prior_s5m: StructureOutput = structure_5m_primary[i - 1] if i > 0 else s5m

        # -----------------------------------------------------------------------
        # Layer 4 MTF — build snapshot using 30M structure + synth HTF
        # -----------------------------------------------------------------------
        s30m: StructureOutput = get_30m_structure_for_5m_bar(i)
        # Override bar_index to match the 30M group index (Layer 4 expects this)
        s30m_for_mtf = StructureOutput(
            bar_index=i,  # use 5M bar index for output alignment
            structural_state=s30m.structural_state,
            directional_context=s30m.directional_context,
            failed_pullback_modifier_flag=s30m.failed_pullback_modifier_flag,
            recovery_reference_level=s30m.recovery_reference_level,
            active_external_high=s30m.active_external_high,
            active_external_low=s30m.active_external_low,
        )

        # Build synthetic H1 / H4 / Daily structures with same bullish bias
        # but using the current 5M bar index
        def synth_bullish(bidx: int) -> StructureOutput:
            return StructureOutput(
                bar_index=bidx,
                structural_state=StructuralState.Trend,
                directional_context=DirectionalContext.Bullish,
                failed_pullback_modifier_flag=False,
                recovery_reference_level=None,
                active_external_high=None,
                active_external_low=None,
            )

        mtf_input = MTFInput(
            daily=synth_bullish(i),
            h4=synth_bullish(i),
            h1=synth_bullish(i),
            m30=s30m_for_mtf,
        )
        mtf_output = layer4_evaluate(mtf_input, EVALUATED_DIRECTION, FP_MODE)

        # Apply per-bar resolved_30m_profile override. Injects profile directly
        # into the MTFOutput before all downstream consumers (L6 and L8).
        if bar_resolved_30m_profile is not None:
            mtf_output = mtf_output.model_copy(update={"resolved_30m_profile": bar_resolved_30m_profile})

        # Apply per-bar H4/H1 compatibility overrides. When no override is
        # present, these equal the module-level defaults (True), which matches
        # the synthetic bullish baseline produced by layer4_evaluate.
        effective_four_hour_compatible: bool = bar_four_hour_compatible
        effective_one_hour_compatible:  bool = bar_one_hour_compatible

        # -----------------------------------------------------------------------
        # Compute active_class_eligible from Layer 6 creation logic
        # -----------------------------------------------------------------------
        active_class_eligible = compute_active_class_eligible(
            mtf_output.resolved_30m_profile,
            bar_dp_status,
        )

        # higher_structure_support_intact: True iff H4 compatible, H1 compatible,
        # no matrix conflicts, and DP not blocked
        higher_structure_support_intact = (
            effective_four_hour_compatible
            and effective_one_hour_compatible
            and mtf_output.daily_4h_matrix_result.value == "PASS"
            and mtf_output.four_h_1h_matrix_result.value == "PASS"
            and bar_dp_status != DPStatus.DP_BLOCKED
        )

        # -----------------------------------------------------------------------
        # Layer 7 — Trigger Engine (need to run BEFORE Layer 6 for TriggerSignal)
        # We pass the PRIOR trigger state, so we can evaluate Layer 7 first
        # to get the current bar's trigger signal for Layer 6's bucket 4 (expiry)
        # -----------------------------------------------------------------------
        layer7_inp = Layer7Input(
            bar_index=bar_index,
            direction=DIRECTION,
            candidate_class=prior_candidate_6.candidate_class,
            candidate_usability=_derive_usability_from_state(prior_candidate_6, bar_zone_quality, bar_trigger_suspension_source),
            active_class_eligible=active_class_eligible,
            higher_structure_support_intact=higher_structure_support_intact,
            four_hour_directionally_compatible=effective_four_hour_compatible,
            one_hour_directionally_compatible=effective_one_hour_compatible,
            zone_state=bar_zone_state,
            five_minute_structural_state_current=(
                bar_five_minute_structural_state if bar_five_minute_structural_state is not None
                else s5m.structural_state
            ),
            five_minute_structural_state_prior=prior_s5m.structural_state,
            five_minute_directional_context_current=(
                bar_five_minute_directional_context if bar_five_minute_directional_context is not None
                else s5m.directional_context
            ),
            five_minute_directional_context_prior=prior_s5m.directional_context,
            five_minute_failed_pullback_trigger_permitted=(
                bar_fp_trigger_permitted if bar_fp_trigger_permitted is not None
                else _is_fp_trigger_permitted(s5m, EVALUATED_DIRECTION)
            ),
            explicit_candidate_invalidation_active=False,
            execution_consumed_trigger=bar.get("execution_consumed_trigger", False),
            prior_trigger_state=prior_trigger_state_7,
            transition_boundary_approach_active=bar_tba_override,
        )
        layer7_out = layer7_evaluate(layer7_inp)

        # Map L7 trigger state → TriggerSignal for Layer 6
        trigger_signal_6 = _trigger_signal_from_layer7(layer7_out.trigger_state_raw)

        # -----------------------------------------------------------------------
        # Layer 6 — Candidate Engine
        # -----------------------------------------------------------------------
        layer6_inp = Layer6Input(
            mtf_output=mtf_output,
            trigger=trigger_signal_6,
            dp_status=bar_dp_status,
            zone_quality=bar_zone_quality,
            trigger_suspension_source=bar_trigger_suspension_source,
            prior_candidate=prior_candidate_6,
            hard_block_active=bar_hard_block_active,
            shock_block_active=SHOCK_BLOCK_ACTIVE,
        )
        layer6_out = layer6_evaluate(layer6_inp)

        # -----------------------------------------------------------------------
        # Now re-run Layer 7 with CURRENT candidate class (post-L6)
        # Actually Layer 7 uses the PRIOR bar's candidate class in its carry-forward
        # state; the current candidate_class for degradation checks is the CURRENT
        # bar's output from L6. But the L7 engine uses inp.candidate_class which
        # is the CURRENT candidate class for coupling and dormancy termination.
        # So we need to re-evaluate L7 with the updated candidate class.
        # -----------------------------------------------------------------------
        layer7_inp_final = Layer7Input(
            bar_index=bar_index,
            direction=DIRECTION,
            candidate_class=layer6_out.updated_candidate.candidate_class,
            candidate_usability=layer6_out.usability,
            active_class_eligible=active_class_eligible,
            higher_structure_support_intact=higher_structure_support_intact,
            four_hour_directionally_compatible=effective_four_hour_compatible,
            one_hour_directionally_compatible=effective_one_hour_compatible,
            zone_state=bar_zone_state,
            five_minute_structural_state_current=(
                bar_five_minute_structural_state if bar_five_minute_structural_state is not None
                else s5m.structural_state
            ),
            five_minute_structural_state_prior=prior_s5m.structural_state,
            five_minute_directional_context_current=(
                bar_five_minute_directional_context if bar_five_minute_directional_context is not None
                else s5m.directional_context
            ),
            five_minute_directional_context_prior=prior_s5m.directional_context,
            five_minute_failed_pullback_trigger_permitted=(
                bar_fp_trigger_permitted if bar_fp_trigger_permitted is not None
                else _is_fp_trigger_permitted(s5m, EVALUATED_DIRECTION)
            ),
            explicit_candidate_invalidation_active=False,
            execution_consumed_trigger=bar.get("execution_consumed_trigger", False),
            prior_trigger_state=prior_trigger_state_7,
            transition_boundary_approach_active=bar_tba_override,
        )
        layer7_out_final = layer7_evaluate(layer7_inp_final)

        # -----------------------------------------------------------------------
        # Layer 8 — Readiness Engine
        # -----------------------------------------------------------------------
        layer8_inp = Layer8Input(
            bar_index=bar_index,
            candidate_class=layer6_out.updated_candidate.candidate_class,
            candidate_usability=layer6_out.usability,
            zone_quality=bar_zone_quality,
            raw_trigger_state=layer7_out_final.trigger_state_raw,
            resolved_30m_profile=mtf_output.resolved_30m_profile,
            directional_permission=bar_dp_status,
            recovery_requirement_attached=bar_recovery_attached,
            recovery_requirement_satisfied=bar_recovery_satisfied,
            post_event_reset_incomplete=bar_post_event_reset,
            current_bar_close=close_price,
            candidate_invalidation_boundary=(
                bar_candidate_invalidation_boundary
                if bar_candidate_invalidation_boundary is not None
                else layer6_out.updated_candidate.candidate_invalidation_boundary
            ),
            recovery_reference_level=(
                bar_recovery_reference_level
                if bar_recovery_reference_level is not None
                else layer6_out.updated_candidate.recovery_reference_level
            ),
        )
        layer8_out = layer8_evaluate(layer8_inp)

        # -----------------------------------------------------------------------
        # Layer 9 — Authorization Engine
        # -----------------------------------------------------------------------
        layer9_inp = Layer9Input(
            bar_index=bar_index,
            readiness_state=layer8_out.readiness_state,
            readiness_cause=(
                bar_layer9_readiness_cause
                if bar_layer9_readiness_cause is not None
                else layer8_out.readiness_cause
            ),
            pre_overlay_readiness_state=layer8_out.pre_overlay_readiness_state,
            pre_overlay_readiness_cause=layer8_out.pre_overlay_readiness_cause,
            directional_permission=bar_dp_status,
            macro_regime=bar_macro_regime,
            raw_trigger_state=(
                bar_layer9_raw_trigger_state
                if bar_layer9_raw_trigger_state is not None
                else layer7_out_final.trigger_state_raw
            ),
            candidate_class=layer6_out.updated_candidate.candidate_class,
            candidate_usability=layer6_out.usability,
            zone_quality=bar_zone_quality,
        )
        layer9_out = layer9_evaluate(layer9_inp)

        # -----------------------------------------------------------------------
        # Candidate churn event tracking
        # -----------------------------------------------------------------------
        current_class = layer6_out.updated_candidate.candidate_class
        churn_events = []

        if layer6_out.event == CandidateEvent.CND_EXPIRY:
            # Expiry: the old candidate expired this bar
            if active_candidate_id is not None:
                churn_events.append({
                    "candidate_id": active_candidate_id,
                    "bar_index": bar_index,
                    "bar_timestamp": bar_timestamp,
                    "event_type": CandidateChurnEventType.CND_EXPIRY.value,
                })
            active_candidate_id = None
            active_candidate_class = CandidateClass.NONE

        if current_class != CandidateClass.NONE:
            current_bar_created = layer6_out.updated_candidate.bar_index_created
            new_candidate_id = f"cnd_{current_bar_created}"

            if active_candidate_id is None:
                # Brand new candidate
                active_candidate_id = new_candidate_id
                active_candidate_class = current_class
                churn_events.append({
                    "candidate_id": active_candidate_id,
                    "bar_index": bar_index,
                    "bar_timestamp": bar_timestamp,
                    "event_type": CandidateChurnEventType.CND_CREATE.value,
                })
            elif new_candidate_id != active_candidate_id:
                # Supersession: old candidate replaced by new
                churn_events.append({
                    "candidate_id": active_candidate_id,
                    "bar_index": bar_index,
                    "bar_timestamp": bar_timestamp,
                    "event_type": CandidateChurnEventType.CND_SUPERSESSION.value,
                })
                active_candidate_id = new_candidate_id
                active_candidate_class = current_class
                churn_events.append({
                    "candidate_id": active_candidate_id,
                    "bar_index": bar_index,
                    "bar_timestamp": bar_timestamp,
                    "event_type": CandidateChurnEventType.CND_CREATE.value,
                })
            else:
                # Same candidate — check for class transitions
                if current_class != active_candidate_class:
                    if (
                        active_candidate_class == CandidateClass.OBSERVATIONAL
                        and current_class == CandidateClass.ACTIVE
                    ):
                        churn_events.append({
                            "candidate_id": active_candidate_id,
                            "bar_index": bar_index,
                            "bar_timestamp": bar_timestamp,
                            "event_type": CandidateChurnEventType.CND_UPGRADE.value,
                        })
                    elif current_class == CandidateClass.DORMANT:
                        churn_events.append({
                            "candidate_id": active_candidate_id,
                            "bar_index": bar_index,
                            "bar_timestamp": bar_timestamp,
                            "event_type": CandidateChurnEventType.CND_DORMANCY_SHIFT.value,
                        })
                    elif (
                        active_candidate_class == CandidateClass.DORMANT
                        and current_class == CandidateClass.ACTIVE
                    ):
                        churn_events.append({
                            "candidate_id": active_candidate_id,
                            "bar_index": bar_index,
                            "bar_timestamp": bar_timestamp,
                            "event_type": CandidateChurnEventType.CND_UPGRADE.value,
                        })
                    active_candidate_class = current_class
        else:
            if layer6_out.event != CandidateEvent.CND_EXPIRY:
                # No expiry but candidate is now NONE (was cleared by CANDIDATE_NOT_ALLOWED)
                if active_candidate_id is not None:
                    churn_events.append({
                        "candidate_id": active_candidate_id,
                        "bar_index": bar_index,
                        "bar_timestamp": bar_timestamp,
                        "event_type": CandidateChurnEventType.CND_TERMINALIZATION.value,
                    })
                    active_candidate_id = None
                    active_candidate_class = CandidateClass.NONE

        # -----------------------------------------------------------------------
        # Build BarRecord
        # -----------------------------------------------------------------------
        candidate_present = current_class != CandidateClass.NONE

        # trigger_age as int (truncated)
        trigger_age_val = int(layer7_out_final.trigger_age) if layer7_out_final.trigger_state_raw in (
            TriggerState.CONFIRMED, TriggerState.SUSPENDED, TriggerState.AGED_OUT
        ) and layer7_out_final.trigger_age != Decimal("0.0") else None
        if layer7_out_final.trigger_state_raw == TriggerState.CONFIRMED:
            trigger_age_val = int(layer7_out_final.trigger_age)
        elif layer7_out_final.trigger_state_raw == TriggerState.NO_TRIGGER:
            trigger_age_val = None

        candidate_lc = CandidateLifecycleRecord(
            candidate_present=candidate_present,
            candidate_class=current_class.value if candidate_present else None,
            candidate_invalidation_boundary=layer6_out.updated_candidate.candidate_invalidation_boundary,
            recovery_reference_level=layer6_out.updated_candidate.recovery_reference_level,
            candidate_lifecycle_events=churn_events,
        )

        trigger_rec = TriggerStateRecord(
            trigger_state_raw=layer7_out_final.trigger_state_raw.value,
            trigger_age=trigger_age_val,
            degradation_class=layer7_out_final.degradation_class.value if layer7_out_final.degradation_class else None,
            diagnostic_reason=layer7_out_final.diagnostic_reason.value if layer7_out_final.diagnostic_reason else None,
            structural_diagnostic_reason=layer7_out_final.structural_diagnostic_reason.value if layer7_out_final.structural_diagnostic_reason else None,
            execution_diagnostic_reason=layer7_out_final.execution_diagnostic_reason.value if layer7_out_final.execution_diagnostic_reason else None,
            execution_consumed_trigger_rejected=layer7_out_final.execution_consumed_trigger_rejected,
            execution_consumed_trigger_late=layer7_out_final.execution_consumed_trigger_late,
        )

        readiness_rec = ReadinessRecord(
            readiness_state=layer8_out.readiness_state.value,
            readiness_cause=layer8_out.readiness_cause.value,
            pre_overlay_readiness_state=layer8_out.pre_overlay_readiness_state.value,
            pre_overlay_readiness_cause=layer8_out.pre_overlay_readiness_cause.value,
            overlay_applied=layer8_out.overlay_applied,
            recovery_exception_applied=layer8_out.recovery_exception_applied,
            overlay_reason=layer8_out.overlay_reason.value if layer8_out.overlay_reason else None,
        )

        auth_rec = AuthorizationRecord(
            authorization_state=layer9_out.authorization_state.value,
            technical_authorization_state=layer9_out.technical_authorization_state.value if layer9_out.technical_authorization_state else None,
            macro_regime_applied=layer9_out.macro_regime_applied.value if layer9_out.macro_regime_applied else None,
            macro_reducer_fired=layer9_out.macro_reducer_fired,
            sanity_failure=layer9_out.sanity_failure,
            sanity_cause=layer9_out.sanity_cause.value if layer9_out.sanity_cause else None,
        )

        bar_record = BarRecord(
            bar_index=bar_index,
            bar_timestamp=bar_timestamp,
            candidate_lifecycle=candidate_lc,
            trigger_state=trigger_rec,
            readiness=readiness_rec,
            authorization=auth_rec,
        )
        bar_records.append(bar_record)

        # -----------------------------------------------------------------------
        # Advance state
        # -----------------------------------------------------------------------
        prior_candidate_6 = layer6_out.updated_candidate
        prior_trigger_state_7 = layer7_out_final.updated_trigger_state

    return bar_records


def _derive_usability_from_state(
    state: Layer6CandidateState,
    zone_quality: ZoneQuality,
    trigger_suspension_source: TriggerSuspensionSource,
) -> UsabilityClass:
    """Derive usability from a Layer6CandidateState (mirrors layer6.usability.derive_usability)."""
    from src.layer6_candidate.usability import derive_usability
    return derive_usability(state, zone_quality, trigger_suspension_source)


def _is_fp_trigger_permitted(
    s5m: StructureOutput,
    evaluated_direction: DirectionalContext,
) -> bool:
    """
    FP trigger is permitted when the 5M is in Failed Pullback state
    with the same directional context as evaluated direction.
    """
    return (
        s5m.structural_state == StructuralState.Failed_Pullback
        and s5m.directional_context == evaluated_direction
    )


def build_output_document(input_data: dict, bar_records: list[BarRecord]) -> dict:
    """Build the output JSON document matching the TestCaseActual schema."""
    bars_out = []
    for rec in bar_records:
        bars_out.append(json.loads(rec.model_dump_json()))

    return {
        "test_case_id": input_data["test_case_id"],
        "title": input_data["title"],
        "scope": input_data["scope"],
        "behavioral_control_mode": input_data["behavioral_control_mode"],
        "price_precision": input_data["price_precision"],
        "timezone": input_data["timezone"],
        "bar_count": input_data["bar_count"],
        "bars": bars_out,
    }


def compute_statistics(bar_records: list[BarRecord]) -> None:
    """Print statistics from the actual output data."""
    n = len(bar_records)

    # Count unique CND_CREATE events
    unique_creates: set[str] = set()
    all_churn_events: list[dict] = []
    for rec in bar_records:
        for ev in rec.candidate_lifecycle.candidate_lifecycle_events:
            all_churn_events.append(ev)
            if ev.get("event_type") == "CND_CREATE":
                cid = ev.get("candidate_id")
                if cid:
                    unique_creates.add(cid)

    candidate_count_total = len(unique_creates)
    bars_with_candidate = sum(1 for r in bar_records if r.candidate_lifecycle.candidate_present)
    bars_observational = sum(1 for r in bar_records if r.candidate_lifecycle.candidate_class == "Observational")
    bars_active = sum(1 for r in bar_records if r.candidate_lifecycle.candidate_class == "Active")
    bars_dormant = sum(1 for r in bar_records if r.candidate_lifecycle.candidate_class == "Dormant")

    supersession_count = sum(1 for ev in all_churn_events if ev.get("event_type") == "CND_SUPERSESSION")
    churn_events_total = len(all_churn_events)

    bars_confirmed = sum(1 for r in bar_records if r.trigger_state.trigger_state_raw == "Trigger Confirmed")
    bars_authorized = sum(1 for r in bar_records if r.authorization.authorization_state in ("Authorized", "Authorized-With-Restriction"))

    # Readiness breakdown
    readiness_counts: dict[str, int] = {}
    for r in bar_records:
        rs = r.readiness.readiness_state
        readiness_counts[rs] = readiness_counts.get(rs, 0) + 1

    # Authorization breakdown
    auth_counts: dict[str, int] = {}
    for r in bar_records:
        az = r.authorization.authorization_state
        auth_counts[az] = auth_counts.get(az, 0) + 1

    print(f"\n{'='*60}")
    print("REPLAY STATISTICS")
    print(f"{'='*60}")
    print(f"1.  Total bars processed:                    {n}")
    print(f"2.  Replay completion status:                CLEAN")
    print(f"3.  Validation pass/fail:                    (see validation step)")
    print(f"4.  candidate_count_total:                   {candidate_count_total}")
    print(f"5.  candidate_count_total_per_bar:           {candidate_count_total/n:.4f}")
    print(f"6.  candidate_count_observational_per_bar:   {bars_observational/n:.4f}")
    print(f"7.  candidate_count_active_per_bar:          {bars_active/n:.4f}")
    print(f"8.  candidate_count_dormant_per_bar:         {bars_dormant/n:.4f}")
    print(f"9.  candidate_supersession_count:            {supersession_count}")
    print(f"10. candidate_churn_rate_per_bar:            {churn_events_total/n:.4f}")
    # Metric computations (locked formulas)
    # trigger_efficiency_ratio = valid_triggers / total_triggers  (0 if total_triggers = 0)
    # density_efficiency_ratio = authorization_count / candidate_count_total  (0 if candidate_count_total = 0)
    valid_triggers = bars_confirmed  # all confirmed triggers are valid in current framework
    total_triggers = bars_confirmed
    trigger_efficiency_ratio = (valid_triggers / total_triggers) if total_triggers > 0 else 0.0
    density_efficiency_ratio = (bars_authorized / candidate_count_total) if candidate_count_total > 0 else 0.0

    print(f"11. total_triggers (Confirmed):              {total_triggers}")
    print(f"12. valid_triggers:                          {valid_triggers}")
    print(f"13. trigger_efficiency_ratio:                {trigger_efficiency_ratio:.4f}")
    print(f"14. density_efficiency_ratio:                {density_efficiency_ratio:.4f}")
    print(f"15. authorization_count:                     {bars_authorized}")
    print(f"16. authorization_rate:                      {bars_authorized/n:.4f}")
    print(f"17. blocked_ready_count:                     (Context-Blocked bars: {readiness_counts.get('Context Blocked', 0)})")
    print(f"\nBars by readiness state:")
    for state, count in sorted(readiness_counts.items()):
        print(f"    {state}: {count}")
    print(f"\nBars by authorization state:")
    for state, count in sorted(auth_counts.items()):
        print(f"    {state}: {count}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Replay driver for Layers 3-9")
    parser.add_argument("--input", required=True, help="Path to input JSON")
    parser.add_argument("--output-actual", required=True, help="Path to write actual output JSON")
    parser.add_argument("--output-expected", required=True, help="Path to write expected output JSON")
    args = parser.parse_args()

    print(f"Loading input: {args.input}")
    with open(args.input) as f:
        input_data = json.load(f)

    print(f"Running replay over {input_data['bar_count']} bars...")
    bar_records = run_replay(input_data)
    print(f"Replay complete. {len(bar_records)} bars processed.")

    # Build output documents
    actual_doc = build_output_document(input_data, bar_records)
    expected_doc = build_output_document(input_data, bar_records)

    # Write actual
    Path(args.output_actual).parent.mkdir(parents=True, exist_ok=True)
    with open(args.output_actual, "w") as f:
        json.dump(actual_doc, f, indent=2)
    print(f"Actual written:   {args.output_actual}")

    # Write expected (copy of actual — canonical baseline)
    Path(args.output_expected).parent.mkdir(parents=True, exist_ok=True)
    with open(args.output_expected, "w") as f:
        json.dump(expected_doc, f, indent=2)
    print(f"Expected written: {args.output_expected}")

    # Print statistics
    compute_statistics(bar_records)


if __name__ == "__main__":
    main()
