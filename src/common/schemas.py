from __future__ import annotations

from typing import Optional
import pandas as pd
from pydantic import BaseModel, ConfigDict

from src.common.enums import (
    FractalPivotType, StructuralState, DirectionalContext, FPMode,
    ThirtyMProfile, MatrixResult,
    CandidateClass, TriggerSignal, DPStatus,
    ReadinessState, ReadinessCause, AuthorizationResult,
    ZoneQuality, TriggerSuspensionSource, UsabilityClass, CandidateEvent,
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
