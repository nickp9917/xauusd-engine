from __future__ import annotations

from typing import Optional
import pandas as pd
from pydantic import BaseModel, ConfigDict

from decimal import Decimal

from src.common.enums import (
    FractalPivotType, StructuralState, DirectionalContext, FPMode,
    ThirtyMProfile, MatrixResult,
    CandidateClass, TriggerSignal, DPStatus,
    ReadinessState, ReadinessCause, AuthorizationResult,
    ZoneQuality, TriggerSuspensionSource, UsabilityClass, CandidateEvent,
    ZoneState, Direction, RawTriggerSignal,
    TriggerState, NormalizedTrigger, DegradationClass, TriggerDiagnosticReason,
    AuthorizationState, AuthorizationSanityCause, MacroRegime,
    CandidateChurnEventType,
)


class FractalPivot(BaseModel):
    """
    A single confirmed fractal pivot point detected in an OHLCV DataFrame.

    Attributes
    ----------
    pivot_time      : UTC-aware timestamp of the pivot candle.
    pivot_index     : Integer positional index of the pivot candle in the DataFrame.
    pivot_type      : HIGH or LOW (FractalPivotType).
    price           : The pivot price (high for HIGH pivots, low for LOW pivots).
    left_span       : Number of candles to the left used in fractal comparison.
    right_span      : Number of candles to the right used in fractal comparison.
    is_significant  : Whether this pivot passes the ATR-based significance filter.
                      Defaults to False; set by filter_significant_pivots().
    """

    model_config = ConfigDict(arbitrary_types_allowed=True)

    pivot_time: pd.Timestamp
    pivot_index: int
    pivot_type: FractalPivotType
    price: float
    left_span: int
    right_span: int
    is_significant: bool = False


class BOSEvent(BaseModel):
    """
    A single confirmed Break of Structure (BOS) event detected at bar close.

    Attributes
    ----------
    bar_index          : Integer positional index of the closing bar that
                         confirmed the BOS.
    direction          : DirectionalContext.Bullish or DirectionalContext.Bearish.
    close_price        : The bar close price that triggered the BOS.
    broken_pivot_price : Price of the significant pivot that was broken.
    broken_pivot_index : pivot_index of the significant pivot that was broken.
    """

    bar_index:          int
    direction:          DirectionalContext
    close_price:        float
    broken_pivot_price: float
    broken_pivot_index: int


class StructureOutput(BaseModel):
    """
    The per-bar output produced by the Structure Engine.

    All six fields are required by the spec (section 1, Structure output fields).
    active_external_high and active_external_low are updated only on BOS
    confirmation or Range entry override — they persist on all other bars.

    Attributes
    ----------
    bar_index                     : Integer positional index of the evaluated bar.
    structural_state              : One of: Trend, Pullback, Failed Pullback,
                                    Transition, Range, Chop.
    directional_context           : Bullish / Bearish / Neutral.
                                    Valid pairs enforced by spec locked schema.
    failed_pullback_modifier_flag : True only in FP_MODE_MODIFIER when FP entry
                                    conditions are active. Always False otherwise.
    recovery_reference_level      : Last SPH (Bullish Pullback) or last SPL
                                    (Bearish Pullback), or violated external level
                                    on FP entry. Null when not in Pullback / FP.
    active_external_high          : Most recent SPH that produced a confirmed
                                    Bullish BOS. Null until first qualifying BOS.
    active_external_low           : Most recent SPL that produced a confirmed
                                    Bearish BOS. Null until first qualifying BOS.
    """

    bar_index:                    int
    structural_state:             StructuralState
    directional_context:          DirectionalContext
    failed_pullback_modifier_flag: bool
    recovery_reference_level:     Optional[float] = None
    active_external_high:         Optional[float] = None
    active_external_low:          Optional[float] = None


class MTFInput(BaseModel):
    """
    Pre-aligned per-bar snapshot of StructureOutput across all timeframes
    consumed by the Layer 4 MTF engine. No alignment logic — typed bundle only.

    Attributes
    ----------
    daily : StructureOutput from the Daily timeframe.
    h4    : StructureOutput from the 4-hour timeframe.
    h1    : StructureOutput from the 1-hour timeframe.
    m30   : StructureOutput from the 30-minute timeframe.
    """

    daily: StructureOutput
    h4:    StructureOutput
    h1:    StructureOutput
    m30:   StructureOutput


class MTFOutput(BaseModel):
    """
    Output produced by the Layer 4 MTF engine for a single M30 bar evaluation.

    Attributes
    ----------
    bar_index                        : Integer positional index of the evaluated M30 bar.
    resolved_30m_profile             : ThirtyMProfile classification (P1–P9B).
    four_hour_directionally_compatible  : Whether H4 direction is compatible with M30.
    one_hour_directionally_compatible   : Whether H1 direction is compatible with M30.
    supportive_pullback_30m          : Whether M30 is in a supportive pullback condition.
    failed_pullback_condition_active : Whether a failed pullback condition is active.
    daily_4h_matrix_result           : MatrixResult for the Daily / H4 alignment matrix.
    four_h_1h_matrix_result          : MatrixResult for the H4 / H1 alignment matrix.
    """

    bar_index:                           int
    resolved_30m_profile:                ThirtyMProfile
    four_hour_directionally_compatible:  bool
    one_hour_directionally_compatible:   bool
    supportive_pullback_30m:             bool
    failed_pullback_condition_active:    bool
    daily_4h_matrix_result:              MatrixResult
    four_h_1h_matrix_result:             MatrixResult


class CandidateState(BaseModel):
    """
    Per-bar candidate state carried across bar boundaries by the Layer 5 engine.

    Attributes
    ----------
    candidate_class              : Current lifecycle class of the candidate.
    dormant_reactivation_eligible: Whether a Dormant candidate may be reactivated
                                   on the next qualifying P1/P2/P3 bar.
                                   Set True on ACTIVE_TO_DORMANT; fixed at entry.
    bar_index_created            : Bar index at which this candidate was created.
                                   Used for tie-break supersession (-1 = no candidate).
    """
    candidate_class:               CandidateClass = CandidateClass.NONE
    dormant_reactivation_eligible: bool            = False
    bar_index_created:             int             = -1


class Layer5Input(BaseModel):
    """
    Full input bundle consumed by the Layer 5 engine per bar.

    Attributes
    ----------
    mtf_output                           : Layer 4 output for the current bar.
    trigger                              : Normalized trigger signal (T0/T1/T2).
    dp_status                            : DP gate status (PERMITTED/RESTRICTED/BLOCKED).
    post_event_reset_active              : Overlay: post-event reset not yet completed.
    zone_quality_invalid                 : Overlay: zone quality gate failed.
    trigger_suspension_active            : Overlay: trigger suspended (catches T2).
    restricted_recovery_incomplete_active: Overlay: restricted recovery not complete.
    prior_candidate                      : Candidate state from the prior bar.
    hard_block_active                    : Hard block gate — suppresses candidate creation.
    shock_block_active                   : Shock block gate — suppresses candidate creation.
    """
    mtf_output:                            MTFOutput
    trigger:                               TriggerSignal
    dp_status:                             DPStatus
    post_event_reset_active:               bool
    zone_quality_invalid:                  bool
    trigger_suspension_active:             bool
    restricted_recovery_incomplete_active: bool
    prior_candidate:                       CandidateState
    hard_block_active:                     bool
    shock_block_active:                    bool


class Layer5Output(BaseModel):
    """
    Output produced by the Layer 5 engine for a single bar evaluation.

    Attributes
    ----------
    bar_index            : Integer positional index of the evaluated M30 bar.
    readiness_state      : Readiness classification from Table E (or overlay).
    readiness_cause      : Cause code accompanying the readiness state.
    authorization_result : Final authorization decision from the reducer.
    updated_candidate    : Operative candidate state to pass as prior_candidate next bar.
    """
    bar_index:            int
    readiness_state:      ReadinessState
    readiness_cause:      ReadinessCause
    authorization_result: AuthorizationResult
    updated_candidate:    CandidateState


class Layer6CandidateState(BaseModel):
    """
    Per-bar candidate state carried across bar boundaries by the Layer 6 engine.

    Attributes
    ----------
    candidate_class              : Current lifecycle class.
    observational_age            : Bars elapsed as Observational (0 on creation bar).
                                   Reset to 0 on upgrade to Active; not inherited.
    dormant_age                  : Bars elapsed as Dormant (0 on ACTIVE_TO_DORMANT bar).
                                   Reset to 0 on DORMANT_TO_ACTIVE; not inherited.
    dormant_reactivation_eligible: True when ACTIVE_TO_DORMANT sets Dormant; cleared
                                   to False on DORMANT_TO_ACTIVE.
    bar_index_created            : Bar index of initial candidate creation (-1 = none).
    """
    candidate_class:               CandidateClass = CandidateClass.NONE
    observational_age:             int             = 0
    dormant_age:                   int             = 0
    dormant_reactivation_eligible: bool            = False
    bar_index_created:             int             = -1
    candidate_invalidation_boundary: Optional[float] = None
    recovery_reference_level:       Optional[float] = None


class Layer6Input(BaseModel):
    """
    Full input bundle consumed by the Layer 6 engine per bar.

    Attributes
    ----------
    mtf_output               : Layer 4 MTFOutput for the current bar.
    trigger                  : Normalized trigger signal (T0/T1/T2).
    dp_status                : DP gate status.
    zone_quality             : Upstream zone quality (ZONE_VALID / ZONE_INVALID).
    trigger_suspension_source: Upstream trigger suspension source.
    prior_candidate          : Layer 6 candidate state from the prior bar.
    hard_block_active        : Gates initial candidate creation.
    shock_block_active       : Gates initial candidate creation.
    """
    mtf_output:                MTFOutput
    trigger:                   TriggerSignal
    dp_status:                 DPStatus
    zone_quality:              ZoneQuality
    trigger_suspension_source: TriggerSuspensionSource
    prior_candidate:           Layer6CandidateState
    hard_block_active:         bool
    shock_block_active:        bool


class Layer6Output(BaseModel):
    """
    Output produced by the Layer 6 engine for a single bar evaluation.

    Attributes
    ----------
    bar_index         : Integer positional index of the evaluated M30 bar.
    usability         : Operational usability classification.
    event             : CND_EXPIRY when expiry fired this bar, else NONE.
    updated_candidate : Candidate state to pass as prior_candidate next bar.
    """
    bar_index:         int
    usability:         UsabilityClass
    event:             CandidateEvent
    updated_candidate: Layer6CandidateState


# ---------------------------------------------------------------------------
# Layer 7 — 5M Trigger Engine
# ---------------------------------------------------------------------------

class Layer7TriggerState(BaseModel):
    """
    Carry-forward trigger state passed between bars for a single direction.

    Attributes
    ----------
    trigger_state                         : Raw 4-value trigger lifecycle state.
    trigger_age                           : Accumulated age in closed-bar units
                                            (fixed decimal, 1dp). 0.0 when no
                                            live trigger.
    non_severe_degradation_active_prior_bar: True if DEG_MILD or DEG_INTERMEDIATE
                                            was active on the previous bar.
                                            Used for persistence invalidation.
    prior_zone_state                      : ZoneState from the previous bar.
                                            Used for suspension-resolution
                                            transition detection (Case A).
    prior_candidate_class                 : CandidateClass from the previous bar.
                                            Used for dormancy-termination detection.
    """
    trigger_state:                          TriggerState    = TriggerState.NO_TRIGGER
    trigger_age:                            Decimal         = Decimal("0.0")
    non_severe_degradation_active_prior_bar: bool           = False
    prior_zone_state:                       ZoneState       = ZoneState.ZONE_INVALID
    prior_candidate_class:                  CandidateClass  = CandidateClass.NONE


class Layer7Input(BaseModel):
    """
    Full input bundle consumed by the Layer 7 engine per bar, per direction.

    Attributes
    ----------
    bar_index                                 : Integer positional index of the
                                                evaluated 5M bar.
    direction                                 : Evaluated direction (LONG / SHORT).
    candidate_class                           : Current candidate lifecycle class
                                                from Layer 6.
    candidate_usability                       : Usability classification from Layer 6.
    active_class_eligible                     : Upstream resolved boolean.
    higher_structure_support_intact           : Upstream resolved boolean. True iff
                                                4H and 1H both compatible and no
                                                matrix conflicts and DP not blocked.
    four_hour_directionally_compatible        : Upstream resolved boolean.
    one_hour_directionally_compatible         : Upstream resolved boolean.
    zone_state                                : Authoritative 3-value zone state.
    five_minute_structural_state_current      : 5M StructuralState on this bar.
    five_minute_structural_state_prior        : 5M StructuralState on the prior bar.
    five_minute_directional_context_current   : 5M DirectionalContext on this bar.
    five_minute_directional_context_prior     : 5M DirectionalContext on the prior bar.
    five_minute_failed_pullback_trigger_permitted: True when a Failed Pullback state
                                                is permitted as trigger-confirming
                                                for the evaluated direction. Resolved
                                                upstream; Layer 7 consumes only.
    explicit_candidate_invalidation_active    : Upstream resolved boolean. True when
                                                explicit candidate invalidation is
                                                active on the current bar.
    execution_consumed_trigger                : True when execution log is attached
                                                before bar-close evaluation and records
                                                trigger consumption this bar.
    prior_trigger_state                       : Carry-forward state from the prior bar.
    """
    bar_index:                                    int
    direction:                                    Direction
    candidate_class:                              CandidateClass
    candidate_usability:                          UsabilityClass
    active_class_eligible:                        bool
    higher_structure_support_intact:              bool
    four_hour_directionally_compatible:           bool
    one_hour_directionally_compatible:            bool
    zone_state:                                   ZoneState
    five_minute_structural_state_current:         StructuralState
    five_minute_structural_state_prior:           StructuralState
    five_minute_directional_context_current:      DirectionalContext
    five_minute_directional_context_prior:        DirectionalContext
    five_minute_failed_pullback_trigger_permitted: bool
    explicit_candidate_invalidation_active:       bool
    execution_consumed_trigger:                   bool
    prior_trigger_state:                          Layer7TriggerState
    transition_boundary_approach_active:          Optional[bool]          = None


class Layer7Output(BaseModel):
    """
    Output produced by the Layer 7 engine for a single bar / direction evaluation.

    Attributes
    ----------
    bar_index                         : Integer positional index of the evaluated bar.
    direction                         : Evaluated direction.
    trigger_state_raw                 : Internal 4-value trigger lifecycle state.
    trigger_state_normalized          : 3-value readiness view consumed by
                                        downstream layers.
    trigger_age                       : Accumulated age scalar (fixed decimal, 1dp).
    degradation_class                 : Degradation severity classified this bar.
    diagnostic_reason                 : Reason code for trigger state change, or None.
    execution_consumed_trigger_rejected: True only when late consumption rule fired.
    execution_consumed_trigger_late   : True only when late consumption rule fired.
    updated_trigger_state             : Carry-forward state for the next bar.
    """
    bar_index:                          int
    direction:                          Direction
    trigger_state_raw:                  TriggerState
    trigger_state_normalized:           NormalizedTrigger
    trigger_age:                        Decimal
    degradation_class:                  DegradationClass
    diagnostic_reason:                  Optional[TriggerDiagnosticReason] = None
    structural_diagnostic_reason:       Optional[TriggerDiagnosticReason] = None
    execution_diagnostic_reason:        Optional[TriggerDiagnosticReason] = None
    execution_consumed_trigger_rejected: bool
    execution_consumed_trigger_late:    bool
    updated_trigger_state:              Layer7TriggerState


# ---------------------------------------------------------------------------
# Layer 8 — Execution Readiness Engine
# ---------------------------------------------------------------------------

class Layer8Input(BaseModel):
    """
    Full input bundle consumed by the Layer 8 engine per bar.

    Attributes
    ----------
    bar_index                      : Integer positional index of the evaluated bar.
    candidate_class                : Candidate lifecycle class from Layer 6.
    candidate_usability            : Operational usability classification from Layer 6.
    zone_quality                   : Upstream zone quality gate.
    raw_trigger_state              : Raw 4-value trigger lifecycle state from Layer 7.
    resolved_30m_profile           : ThirtyMProfile from Layer 4 MTF output.
    directional_permission         : DP gate status.
    recovery_requirement_attached  : True when a recovery requirement has been attached.
    recovery_requirement_satisfied : True when the attached recovery requirement is met.
    post_event_reset_incomplete    : True when a post-event reset is not yet complete.
    current_bar_close              : Close price of the current bar.
    candidate_invalidation_boundary: Structural invalidation boundary price; None if unavailable.
    recovery_reference_level       : Structural recovery reference price; None if unavailable.
    """
    bar_index:                       int
    candidate_class:                 CandidateClass
    candidate_usability:             UsabilityClass
    zone_quality:                    ZoneQuality
    raw_trigger_state:               TriggerState
    resolved_30m_profile:            ThirtyMProfile
    directional_permission:          DPStatus
    recovery_requirement_attached:   bool
    recovery_requirement_satisfied:  bool
    post_event_reset_incomplete:     bool
    current_bar_close:               float
    candidate_invalidation_boundary: Optional[float]
    recovery_reference_level:        Optional[float]


class Layer8Output(BaseModel):
    """
    Output produced by the Layer 8 engine for a single bar evaluation.

    Attributes
    ----------
    bar_index                    : Integer positional index of the evaluated bar.
    readiness_state              : Final readiness state after overlay application.
    readiness_cause              : Final cause code after overlay application.
    pre_overlay_readiness_state  : Table E readiness state before overlay application.
    pre_overlay_readiness_cause  : Table E cause code before overlay application.
    overlay_applied              : True when any overlay modified the Table E result.
    recovery_exception_applied   : True when the recovery exception pathway fired.
    overlay_reason               : Cause code of the overlay that fired; None if no overlay.
    """
    bar_index:                   int
    readiness_state:             ReadinessState
    readiness_cause:             ReadinessCause
    pre_overlay_readiness_state: ReadinessState
    pre_overlay_readiness_cause: ReadinessCause
    overlay_applied:             bool
    recovery_exception_applied:  bool
    overlay_reason:              Optional[ReadinessCause]


# ---------------------------------------------------------------------------
# Layer 9 — Authorization Engine
# ---------------------------------------------------------------------------

class Layer9Input(BaseModel):
    bar_index:                    int
    readiness_state:              ReadinessState
    readiness_cause:              ReadinessCause
    pre_overlay_readiness_state:  ReadinessState
    pre_overlay_readiness_cause:  ReadinessCause
    directional_permission:       DPStatus
    macro_regime:                 MacroRegime
    raw_trigger_state:            TriggerState
    candidate_class:              CandidateClass
    candidate_usability:          UsabilityClass
    zone_quality:                 ZoneQuality


class Layer9Output(BaseModel):
    bar_index:                    int
    authorization_state:          AuthorizationState
    technical_authorization_state: Optional[AuthorizationState]
    macro_regime_applied:         Optional[MacroRegime]
    macro_reducer_fired:          bool
    sanity_failure:               bool
    sanity_cause:                 Optional[AuthorizationSanityCause]


class CandidateChurnEvent(BaseModel):
    candidate_id:  str
    bar_index:     int
    bar_timestamp: str  # ISO-8601 UTC string
    event_type:    CandidateChurnEventType
