from __future__ import annotations

import pandas as pd
from dataclasses import dataclass, field

from src.common.constants import StructureConstants, N_PIVOT_BY_GRANULARITY
from src.common.enums import (
    DirectionalContext,
    FPMode,
    FractalPivotType,
    StructuralState,
)
from src.common.schemas import BOSEvent, FractalPivot, StructureOutput
from src.layer3_structure.atr import calculate_atr
from src.layer3_structure.bos import detect_bos_events
from src.layer3_structure.pivots import detect_confirmed_fractal_pivots


# ---------------------------------------------------------------------------
# Internal per-bar engine state (not exposed to callers)
# ---------------------------------------------------------------------------

@dataclass
class _EngineState:
    """
    Mutable state carried forward bar-by-bar inside StructureEngine.analyze().
    Never exposed outside the engine.
    """
    structural_state:              StructuralState     = StructuralState.Transition
    directional_context:           DirectionalContext  = DirectionalContext.Neutral
    failed_pullback_modifier_flag: bool                = False
    recovery_reference_level:      float | None        = None
    active_external_high:          float | None        = None
    active_external_low:           float | None        = None

    # Tracks how many bars have elapsed since Failed Pullback entry
    # (0 = not in FP; > 0 = bars since FP entry including entry bar)
    fp_bars_elapsed: int = 0

    # Directional context held at the moment of FP entry (to persist through
    # FP window) — this is the "prior Trend direction" referenced in spec 5.2
    fp_prior_direction: DirectionalContext | None = None

    # Violated external level stored at FP entry for recovery_reference_level
    fp_violated_external_level: float | None = None

    # Bar index at which the current Trend episode was entered (-1 = none yet).
    # Used as a secondary cutoff in Transition and Pullback opposing-BOS checks
    # to prevent stale opposing BOS events from blocking a freshly re-entered Trend.
    trend_entry_bar: int = -1

    def emit(self, bar_index: int) -> StructureOutput:
        return StructureOutput(
            bar_index=bar_index,
            structural_state=self.structural_state,
            directional_context=self.directional_context,
            failed_pullback_modifier_flag=self.failed_pullback_modifier_flag,
            recovery_reference_level=self.recovery_reference_level,
            active_external_high=self.active_external_high,
            active_external_low=self.active_external_low,
        )

    def apply_bootstrap(self) -> None:
        """Apply bootstrap output — overrides all other state logic."""
        self.structural_state              = StructuralState.Transition
        self.directional_context           = DirectionalContext.Neutral
        self.failed_pullback_modifier_flag = False
        self.recovery_reference_level      = None
        self.active_external_high          = None
        self.active_external_low           = None
        self.fp_bars_elapsed               = 0
        self.fp_prior_direction            = None
        self.fp_violated_external_level    = None
        self.trend_entry_bar               = -1


# ---------------------------------------------------------------------------
# Structure Engine
# ---------------------------------------------------------------------------

class StructureEngine:
    """
    Layer 3 — Structure Engine.

    Implements the full deterministic state machine defined in spec section
    LAYER 3 — STRUCTURE ENGINE — STATE TRANSITION SPECIFICATION (LOCKED).

    Processes an OHLCV DataFrame bar-by-bar and produces exactly one
    StructureOutput per bar. All state transitions follow the mandatory
    precedence order: Chop > Transition > Range > Failed Pullback > Pullback > Trend.

    Parameters
    ----------
    granularity : OANDA granularity string — used to resolve N_PIVOT from
                  N_PIVOT_BY_GRANULARITY.
    fp_mode     : FPMode.PRIMARY or FPMode.MODIFIER (required — no default).
                  PRIMARY  → structural_state = Failed Pullback emitted on FP entry.
                  MODIFIER → structural_state ≠ Failed Pullback; modifier flag set.
    constants   : StructureConstants instance with all frozen values.
    """

    def __init__(
        self,
        granularity: str,
        fp_mode: FPMode,
        constants: StructureConstants,
    ) -> None:
        if not isinstance(granularity, str) or not granularity:
            raise ValueError("granularity must be a non-empty string.")
        if granularity not in N_PIVOT_BY_GRANULARITY:
            raise ValueError(
                f"Unsupported granularity: {granularity!r}. "
                f"Supported: {sorted(N_PIVOT_BY_GRANULARITY.keys())}"
            )
        if not isinstance(fp_mode, FPMode):
            raise ValueError(f"fp_mode must be an FPMode instance, got: {fp_mode!r}")
        if not isinstance(constants, StructureConstants):
            raise ValueError("constants must be a StructureConstants instance.")

        self.granularity: str               = granularity
        self.fp_mode:     FPMode            = fp_mode
        self.constants:   StructureConstants = constants
        self._span: int = N_PIVOT_BY_GRANULARITY[granularity]

    # -----------------------------------------------------------------------
    # Public interface
    # -----------------------------------------------------------------------

    def analyze(self, df: pd.DataFrame) -> list[StructureOutput]:
        """
        Process an OHLCV DataFrame bar-by-bar and return one StructureOutput
        per bar.

        The engine:
          1. Computes ATR over the full DataFrame (NaN for early bars).
          2. Detects confirmed fractal pivots (requires 'time' column).
          3. For each bar in order:
             a. Determines which confirmed pivots are visible (pivot_index <= bar).
             b. Evaluates significance of visible pivots in order.
             c. Detects BOS events up to this bar from significant pivots.
             d. Checks bootstrap condition.
             e. If not bootstrap, evaluates state machine in precedence order.
             f. Updates active_external_high / active_external_low on BOS bars.
             g. Emits StructureOutput.

        Parameters
        ----------
        df : pd.DataFrame with columns: time, open, high, low, close, volume.
             Must be 0-based integer indexed and chronologically sorted.

        Returns
        -------
        list[StructureOutput] — one entry per bar, length == len(df).

        Raises
        ------
        ValueError          : on missing columns or bad inputs.
        NotImplementedError : if ATR fallback path is reached unexpectedly,
                              or if the significance bootstrap guard fires.
        """
        required = {"time", "open", "high", "low", "close"}
        missing = required - set(df.columns)
        if missing:
            raise ValueError(f"DataFrame missing required columns: {missing}")

        df = df.reset_index(drop=True)
        n_bars = len(df)
        c = self.constants

        # Pre-compute ATR over entire DataFrame
        atr_series: pd.Series = calculate_atr(df, period=c.ATR_LENGTH)

        # If the DataFrame is too short for pivot detection, every bar is bootstrap.
        min_rows_for_pivots = 2 * self._span + 1
        if n_bars < min_rows_for_pivots:
            state = _EngineState()
            state.apply_bootstrap()
            return [state.emit(bar_i) for bar_i in range(n_bars)]

        # Pre-compute all confirmed fractal pivots over the entire DataFrame
        # (a pivot at index i is confirmed when bar i + span is closed)
        all_confirmed: list[FractalPivot] = detect_confirmed_fractal_pivots(df, self._span)

        state = _EngineState()
        outputs: list[StructureOutput] = []

        # Running lists grown bar by bar
        sig_pivots:  list[FractalPivot] = []   # all significant pivots seen so far
        bos_events:  list[BOSEvent]     = []   # all BOS events seen so far

        # Track the most recent SPH and SPL seen (regardless of significance)
        # for use in Trend / Pullback entry logic
        recent_sphs: list[FractalPivot] = []   # significant HIGHs only
        recent_spls: list[FractalPivot] = []   # significant LOWs only

        # Track which confirmed pivot indices we have already evaluated for
        # significance (to avoid re-evaluating on every bar)
        evaluated_pivot_indices: set[int] = set()

        # Track which significant pivot indices have already fired a BOS
        # (owned here; passed into BOS detection logic via pre-evaluated list)
        fired_bos_pivots: set[int] = set()

        for bar_i in range(n_bars):

            # ------------------------------------------------------------------
            # Step 1: Extend significant pivot list with newly visible pivots.
            # A confirmed pivot at index i becomes visible at bar i + span.
            # ------------------------------------------------------------------
            newly_confirmed = [
                p for p in all_confirmed
                if p.pivot_index + self._span <= bar_i
                and p.pivot_index not in evaluated_pivot_indices
            ]

            for pivot in newly_confirmed:
                evaluated_pivot_indices.add(pivot.pivot_index)
                sig_pivot = self._evaluate_significance(
                    pivot, sig_pivots, atr_series, c
                )
                sig_pivots.append(sig_pivot)
                if sig_pivot.is_significant:
                    if sig_pivot.pivot_type == FractalPivotType.HIGH:
                        recent_sphs.append(sig_pivot)
                    else:
                        recent_spls.append(sig_pivot)

            # ------------------------------------------------------------------
            # Bootstrap gate: check pivot counts and ATR availability BEFORE
            # any BOS detection. BOS threshold logic must never run on bars
            # where ATR is NaN or pivot counts are below the minimum.
            # ------------------------------------------------------------------
            sph_count = len(recent_sphs)
            spl_count = len(recent_spls)

            if sph_count < 2 or spl_count < 2 or pd.isna(atr_series.iloc[bar_i]):
                state.apply_bootstrap()
                outputs.append(state.emit(bar_i))
                continue

            # ------------------------------------------------------------------
            # Step 2: Detect BOS events up to and including bar_i from the
            # current set of significant pivots.
            # ATR is confirmed non-NaN and pivot counts >= 2 before this runs.
            # ------------------------------------------------------------------
            new_bos = self._detect_new_bos(
                bar_i, df, sig_pivots, atr_series, c, fired_bos_pivots
            )
            bos_events.extend(new_bos)

            # ------------------------------------------------------------------
            # Step 3: Update active_external_high / active_external_low on
            # BOS confirmation bars (spec: updated only on the bar a new
            # qualifying BOS is confirmed).
            # ------------------------------------------------------------------
            for bos in new_bos:
                if bos.direction == DirectionalContext.Bullish:
                    broken = self._find_sig_pivot_by_index(sig_pivots, bos.broken_pivot_index)
                    if broken is not None:
                        state.active_external_high = broken.price
                elif bos.direction == DirectionalContext.Bearish:
                    broken = self._find_sig_pivot_by_index(sig_pivots, bos.broken_pivot_index)
                    if broken is not None:
                        state.active_external_low = broken.price

            # ------------------------------------------------------------------
            # Step 4: Bootstrap condition check (spec section 2).
            # Final bootstrap gate: if no BOS has fired yet, still bootstrap.
            # ------------------------------------------------------------------
            bos_count = len(bos_events)

            if bos_count == 0:
                state.apply_bootstrap()
                outputs.append(state.emit(bar_i))
                continue

            # ------------------------------------------------------------------
            # Step 5: State machine — evaluate in mandatory precedence order:
            # Chop > Transition > Range > Failed Pullback > Pullback > Trend
            # ------------------------------------------------------------------
            self._evaluate_state(
                bar_i, df, atr_series, state, sig_pivots,
                recent_sphs, recent_spls, bos_events, c
            )

            outputs.append(state.emit(bar_i))

        return outputs

    def analyze_debug(self, df: pd.DataFrame) -> dict:
        """
        DIAGNOSTIC ONLY — not part of the spec interface.
        Returns counts of confirmed pivots, significant HIGH/LOW pivots,
        BOS events, and whether bootstrap ever ends, for test diagnosis.
        Remove once fixture issues are resolved.
        """
        from src.layer3_structure.pivots import detect_confirmed_fractal_pivots as _dcp
        from src.layer3_structure.atr import calculate_atr as _atr
        from src.common.enums import FractalPivotType as _FPT, DirectionalContext as _DC
        required = {"time", "open", "high", "low", "close"}
        missing = required - set(df.columns)
        if missing:
            raise ValueError(f"DataFrame missing required columns: {missing}")
        df = df.reset_index(drop=True)
        c = self.constants
        atr_series = _atr(df, period=c.ATR_LENGTH)
        min_rows = 2 * self._span + 1
        if len(df) < min_rows:
            return {"confirmed_pivots": 0, "sig_highs": 0, "sig_lows": 0,
                    "bos_count": 0, "bootstrap_ever_ends": False}
        all_confirmed = _dcp(df, self._span)
        sig_pivots, recent_sphs, recent_spls, bos_events = [], [], [], []
        evaluated: set[int] = set()
        fired: set[int] = set()
        bootstrap_ever_ends = False
        from src.common.schemas import BOSEvent as _BOE
        for bar_i in range(len(df)):
            newly = [p for p in all_confirmed
                     if p.pivot_index + self._span <= bar_i
                     and p.pivot_index not in evaluated]
            for pivot in newly:
                evaluated.add(pivot.pivot_index)
                sp = self._evaluate_significance(pivot, sig_pivots, atr_series, c)
                sig_pivots.append(sp)
                if sp.is_significant:
                    if sp.pivot_type == _FPT.HIGH:
                        recent_sphs.append(sp)
                    else:
                        recent_spls.append(sp)
            if len(recent_sphs) < 2 or len(recent_spls) < 2 or pd.isna(atr_series.iloc[bar_i]):
                continue
            new_bos = self._detect_new_bos(bar_i, df, sig_pivots, atr_series, c, fired)
            bos_events.extend(new_bos)
            if len(bos_events) > 0:
                bootstrap_ever_ends = True
        return {
            "confirmed_pivots": len(all_confirmed),
            "sig_highs": len(recent_sphs),
            "sig_lows": len(recent_spls),
            "bos_count": len(bos_events),
            "bootstrap_ever_ends": bootstrap_ever_ends,
        }

    # -----------------------------------------------------------------------
    # Significance evaluation (incremental, per new confirmed pivot)
    # -----------------------------------------------------------------------

    def _evaluate_significance(
        self,
        pivot: FractalPivot,
        existing_sig: list[FractalPivot],
        atr_series: pd.Series,
        c: StructureConstants,
    ) -> FractalPivot:
        """
        Evaluate whether a single newly-confirmed pivot is significant.

        Significance rule (spec section 1):
            distance from prior opposite significant pivot >= SIG_MULT * ATR

        Bootstrap handling (spec section 2 + significance guard):
            The engine seeds significance by treating the very first confirmed
            HIGH and the very first confirmed LOW as automatically significant.
            This is the minimal bootstrap required so that significance can
            propagate, and it is consistent with the bootstrap condition
            (which requires >= 2 SPHs and >= 2 SPLs before the state machine
            activates — so seeded pivots contribute to structural bootstrap
            counts without triggering false state transitions).

            The filter_significant_pivots() standalone function retains its
            NotImplementedError guard. The engine uses its own incremental path.
        """
        opposite_type = (
            FractalPivotType.LOW
            if pivot.pivot_type == FractalPivotType.HIGH
            else FractalPivotType.HIGH
        )

        # Find the most recent opposite significant pivot
        prior_opposite: FractalPivot | None = None
        for p in reversed(existing_sig):
            if p.pivot_type == opposite_type and p.is_significant:
                prior_opposite = p
                break

        # Bootstrap seed: ONLY the very first confirmed pivot of each type is
        # auto-significant. A second (or later) pivot of the same type that
        # still has no prior opposite significant pivot is NOT auto-significant.
        if prior_opposite is None:
            already_seeded = any(
                p.pivot_type == pivot.pivot_type and p.is_significant
                for p in existing_sig
            )
            if not already_seeded:
                return pivot.model_copy(update={"is_significant": True})
            return pivot.model_copy(update={"is_significant": False})

        atr_val = atr_series.iloc[pivot.pivot_index]
        if pd.isna(atr_val):
            # ATR not yet available at this pivot's bar — cannot evaluate
            # significance threshold. Mark not-significant; bootstrap condition
            # will gate the state machine until enough significant pivots form.
            return pivot.model_copy(update={"is_significant": False})

        threshold = max(c.SIG_MULT * float(atr_val), 0.0)
        distance  = abs(pivot.price - prior_opposite.price)
        is_sig    = distance >= threshold

        return pivot.model_copy(update={"is_significant": is_sig})

    # -----------------------------------------------------------------------
    # BOS detection (incremental, current bar only)
    # -----------------------------------------------------------------------

    def _detect_new_bos(
        self,
        bar_i: int,
        df: pd.DataFrame,
        sig_pivots: list[FractalPivot],
        atr_series: pd.Series,
        c: StructureConstants,
        fired_bos_pivots: set[int],
    ) -> list[BOSEvent]:
        """
        Detect BOS events that fire on exactly bar_i, updating fired_bos_pivots
        in-place as pivots are consumed.
        """
        close = float(df["close"].iloc[bar_i])
        atr_val = atr_series.iloc[bar_i]

        sig_highs = [
            p for p in sig_pivots
            if p.pivot_type == FractalPivotType.HIGH
            and p.is_significant
            and p.pivot_index < bar_i
            and p.pivot_index not in fired_bos_pivots
        ]
        sig_lows = [
            p for p in sig_pivots
            if p.pivot_type == FractalPivotType.LOW
            and p.is_significant
            and p.pivot_index < bar_i
            and p.pivot_index not in fired_bos_pivots
        ]

        if not sig_highs and not sig_lows:
            return []

        if pd.isna(atr_val):
            raise NotImplementedError(
                f"ATR is NaN at bar {bar_i}. Fixed ATR fallback thresholds are "
                "not declared for this test block. Cannot evaluate BOS threshold. "
                "This path should not be reachable if bootstrap is operating correctly."
            )

        threshold = c.BOS_MULT * float(atr_val)
        new_events: list[BOSEvent] = []

        for pivot in sig_highs:
            if close - pivot.price >= threshold:
                new_events.append(BOSEvent(
                    bar_index=bar_i,
                    direction=DirectionalContext.Bullish,
                    close_price=close,
                    broken_pivot_price=pivot.price,
                    broken_pivot_index=pivot.pivot_index,
                ))
                fired_bos_pivots.add(pivot.pivot_index)

        for pivot in sig_lows:
            if pivot.price - close >= threshold:
                new_events.append(BOSEvent(
                    bar_index=bar_i,
                    direction=DirectionalContext.Bearish,
                    close_price=close,
                    broken_pivot_price=pivot.price,
                    broken_pivot_index=pivot.pivot_index,
                ))
                fired_bos_pivots.add(pivot.pivot_index)

        return new_events

    # -----------------------------------------------------------------------
    # State machine
    # -----------------------------------------------------------------------

    def _evaluate_state(
        self,
        bar_i: int,
        df: pd.DataFrame,
        atr_series: pd.Series,
        state: _EngineState,
        sig_pivots: list[FractalPivot],
        recent_sphs: list[FractalPivot],
        recent_spls: list[FractalPivot],
        bos_events: list[BOSEvent],
        c: StructureConstants,
    ) -> None:
        """
        Evaluate and update engine state for bar_i using mandatory precedence:
            Chop > Transition > Range > Failed Pullback > Pullback > Trend

        Modifies state in place. Does not return a value.
        """
        close = float(df["close"].iloc[bar_i])
        atr_val = float(atr_series.iloc[bar_i]) if not pd.isna(atr_series.iloc[bar_i]) else None

        # Convenience references
        latest_sph = recent_sphs[-1] if recent_sphs else None
        prev_sph   = recent_sphs[-2] if len(recent_sphs) >= 2 else None
        latest_spl = recent_spls[-1] if recent_spls else None
        prev_spl   = recent_spls[-2] if len(recent_spls) >= 2 else None

        # BOS on this bar
        bos_this_bar = [b for b in bos_events if b.bar_index == bar_i]
        bullish_bos_this_bar = [b for b in bos_this_bar if b.direction == DirectionalContext.Bullish]
        bearish_bos_this_bar = [b for b in bos_this_bar if b.direction == DirectionalContext.Bearish]

        # All BOS up to and including this bar
        all_bullish_bos = [b for b in bos_events if b.direction == DirectionalContext.Bullish]
        all_bearish_bos = [b for b in bos_events if b.direction == DirectionalContext.Bearish]

        # ---- PRECEDENCE 1: CHOP ----
        if self._chop_conditions_met(bar_i, bos_events, atr_series, c):
            state.structural_state              = StructuralState.Chop
            state.directional_context           = DirectionalContext.Neutral
            state.failed_pullback_modifier_flag = False
            state.recovery_reference_level      = None
            state.fp_bars_elapsed               = 0
            state.fp_prior_direction            = None
            state.fp_violated_external_level    = None
            return

        # ---- PRECEDENCE 2: TRANSITION ----
        if self._transition_conditions_met(
            bar_i, state, bos_events, latest_sph, prev_sph, latest_spl, prev_spl, c
        ):
            state.structural_state              = StructuralState.Transition
            state.directional_context           = DirectionalContext.Neutral
            state.failed_pullback_modifier_flag = False
            state.recovery_reference_level      = None
            state.fp_bars_elapsed               = 0
            state.fp_prior_direction            = None
            state.fp_violated_external_level    = None
            state.trend_entry_bar               = -1   # reset: Transition ends current Trend episode
            return

        # ---- PRECEDENCE 3: RANGE ----
        if self._range_conditions_met(recent_sphs, recent_spls, atr_series, bar_i, bos_events, c):
            range_high = max(p.price for p in recent_sphs[-c.RANGE_MIN_TOUCH_COUNT:])
            range_low  = min(p.price for p in recent_spls[-c.RANGE_MIN_TOUCH_COUNT:])
            state.structural_state              = StructuralState.Range
            state.directional_context           = DirectionalContext.Neutral
            state.failed_pullback_modifier_flag = False
            state.recovery_reference_level      = None
            # Range entry overrides active_external_high/low (spec section 7.2)
            state.active_external_high = range_high
            state.active_external_low  = range_low
            state.fp_bars_elapsed      = 0
            state.fp_prior_direction   = None
            state.fp_violated_external_level = None
            return

        # ---- PRECEDENCE 4: FAILED PULLBACK ----
        # Entry only from Pullback (spec 5.1)
        if state.structural_state == StructuralState.Pullback or state.fp_bars_elapsed > 0:
            fp_result = self._evaluate_failed_pullback(
                bar_i, close, state, atr_series, bos_events, c
            )
            if fp_result:
                return  # state updated inside method

        # ---- PRECEDENCE 5: PULLBACK ----
        if self._pullback_conditions_met(
            state, latest_sph, latest_spl, bos_events
        ):
            direction = state.directional_context  # carried from Trend
            if state.structural_state == StructuralState.Trend:
                # Entering Pullback from Trend
                if direction == DirectionalContext.Bullish:
                    rl = latest_sph.price if latest_sph else None
                else:
                    rl = latest_spl.price if latest_spl else None
                state.structural_state              = StructuralState.Pullback
                state.failed_pullback_modifier_flag = False
                state.recovery_reference_level      = rl
                state.fp_bars_elapsed               = 0
                state.fp_prior_direction            = None
                state.fp_violated_external_level    = None
            # else: already in Pullback — persist
            return

        # ---- PRECEDENCE 6: TREND ----
        trend_result = self._evaluate_trend(
            state, latest_sph, prev_sph, latest_spl, prev_spl,
            all_bullish_bos, all_bearish_bos
        )
        if trend_result is not None:
            direction, rl = trend_result
            state.structural_state              = StructuralState.Trend
            state.directional_context           = direction
            state.failed_pullback_modifier_flag = False
            state.recovery_reference_level      = rl
            state.fp_bars_elapsed               = 0
            state.fp_prior_direction            = None
            state.fp_violated_external_level    = None
            state.trend_entry_bar               = bar_i  # record when this Trend episode began
            return

        # No new state transition — persist current state unchanged (spec 10)

    # -----------------------------------------------------------------------
    # State condition helpers
    # -----------------------------------------------------------------------

    def _chop_conditions_met(
        self,
        bar_i: int,
        bos_events: list[BOSEvent],
        atr_series: pd.Series,
        c: StructureConstants,
    ) -> bool:
        """
        Spec section 8.1 — ALL must be true:
        1. Within last CHOP_WINDOW bars: >= CHOP_ALT_COUNT alternating BOS events
        2. Each swing magnitude <= CHOP_MAX_SWING_MULT * ATR
        3. No consecutive BOS in same direction
        """
        window_start = max(0, bar_i - c.CHOP_WINDOW + 1)
        recent_bos = [b for b in bos_events if window_start <= b.bar_index <= bar_i]

        if len(recent_bos) < c.CHOP_ALT_COUNT:
            return False

        # Check alternating (no consecutive same direction)
        for i in range(1, len(recent_bos)):
            if recent_bos[i].direction == recent_bos[i - 1].direction:
                return False

        # Check each swing magnitude
        atr_at_bar = atr_series.iloc[bar_i]
        if pd.isna(atr_at_bar):
            return False

        max_allowed = c.CHOP_MAX_SWING_MULT * float(atr_at_bar)
        for bos in recent_bos:
            magnitude = abs(bos.close_price - bos.broken_pivot_price)
            if magnitude > max_allowed:
                return False

        return True

    def _transition_conditions_met(
        self,
        bar_i: int,
        state: _EngineState,
        bos_events: list[BOSEvent],
        latest_sph: FractalPivot | None,
        prev_sph: FractalPivot | None,
        latest_spl: FractalPivot | None,
        prev_spl: FractalPivot | None,
        c: StructureConstants,
    ) -> bool:
        """
        Spec section 6.1 — ANY of:
        1. Opposing BOS against active Trend (>= TRANSITION_BOS_COUNT)
        2. Failed Pullback occurs AND no continuation BOS within FP_CONTINUATION_WINDOW
        3. HH/HL or LL/LH violation via confirmed pivot structure AND FP entry
           conditions are NOT satisfied on the same bar
        """
        # Condition 1: opposing BOS against active Trend.
        # "Opposing" is counted only since the most recent same-direction BOS.
        # BOS from a previous market cycle do not re-trigger Transition after a
        # new same-direction BOS has re-established the current Trend direction.
        if state.structural_state in (StructuralState.Trend, StructuralState.Pullback):
            direction = state.directional_context
            if direction == DirectionalContext.Bullish:
                same_dir = [b for b in bos_events if b.direction == DirectionalContext.Bullish]
                # Use the later of (last same-direction BOS bar, trend_entry_bar) as cutoff.
                # This prevents opposing BOS events that pre-date the current Trend episode
                # from re-triggering Transition after we have already processed them via
                # a prior Transition and then re-entered Trend.
                cutoff = max(same_dir[-1].bar_index if same_dir else -1, state.trend_entry_bar)
                opposing = [
                    b for b in bos_events
                    if b.direction == DirectionalContext.Bearish and b.bar_index > cutoff
                ]
            else:
                same_dir = [b for b in bos_events if b.direction == DirectionalContext.Bearish]
                cutoff = max(same_dir[-1].bar_index if same_dir else -1, state.trend_entry_bar)
                opposing = [
                    b for b in bos_events
                    if b.direction == DirectionalContext.Bullish and b.bar_index > cutoff
                ]
            if len(opposing) >= c.TRANSITION_BOS_COUNT:
                return True

        # Condition 2: FP window expired with no continuation BOS
        if state.fp_bars_elapsed > 0 and state.fp_bars_elapsed > c.FP_CONTINUATION_WINDOW:
            return True

        # Condition 3: HH/HL or LL/LH sequence violation (structure degradation)
        # Bullish degradation: latest_spl < prev_spl OR latest_sph < prev_sph
        # Bearish degradation: latest_spH > prev_sph OR latest_spl > prev_spl
        if state.structural_state == StructuralState.Trend:
            if state.directional_context == DirectionalContext.Bullish:
                if (latest_spl and prev_spl and latest_spl.price < prev_spl.price) or \
                   (latest_sph and prev_sph and latest_sph.price < prev_sph.price):
                    # Only if FP entry conditions are NOT satisfied
                    if not self._fp_entry_conditions_met(state):
                        return True
            elif state.directional_context == DirectionalContext.Bearish:
                if (latest_sph and prev_sph and latest_sph.price > prev_sph.price) or \
                   (latest_spl and prev_spl and latest_spl.price > prev_spl.price):
                    if not self._fp_entry_conditions_met(state):
                        return True

        return False

    def _range_conditions_met(
        self,
        recent_sphs: list[FractalPivot],
        recent_spls: list[FractalPivot],
        atr_series: pd.Series,
        bar_i: int,
        bos_events: list[BOSEvent],
        c: StructureConstants,
    ) -> bool:
        """
        Spec section 7.1 — ALL must be true:
        1. >= RANGE_MIN_TOUCH_COUNT SPHs within RANGE_TOL_MULT * ATR of each other
        2. >= RANGE_MIN_TOUCH_COUNT SPLs within RANGE_TOL_MULT * ATR of each other
        3. No BOS beyond boundaries
        """
        if len(recent_sphs) < c.RANGE_MIN_TOUCH_COUNT:
            return False
        if len(recent_spls) < c.RANGE_MIN_TOUCH_COUNT:
            return False

        atr_at_bar = atr_series.iloc[bar_i]
        if pd.isna(atr_at_bar):
            return False
        tol = c.RANGE_TOL_MULT * float(atr_at_bar)

        # Check SPH cluster: all RANGE_MIN_TOUCH_COUNT most recent SPHs within tol
        cluster_highs = recent_sphs[-c.RANGE_MIN_TOUCH_COUNT:]
        h_max = max(p.price for p in cluster_highs)
        h_min = min(p.price for p in cluster_highs)
        if h_max - h_min > tol:
            return False

        # Check SPL cluster
        cluster_lows = recent_spls[-c.RANGE_MIN_TOUCH_COUNT:]
        l_max = max(p.price for p in cluster_lows)
        l_min = min(p.price for p in cluster_lows)
        if l_max - l_min > tol:
            return False

        # No BOS beyond boundaries SINCE the range cluster was formed.
        # BOS that occurred before the oldest pivot in the current cluster do
        # not invalidate the range — those pivots would not cluster near each
        # other if prior BOS had already broken the boundary.
        range_high = h_max
        range_low  = l_min
        range_start_bar = min(
            min(p.pivot_index for p in cluster_highs),
            min(p.pivot_index for p in cluster_lows),
        )
        for bos in bos_events:
            if bos.bar_index < range_start_bar:
                continue
            if bos.direction == DirectionalContext.Bullish and bos.close_price > range_high:
                return False
            if bos.direction == DirectionalContext.Bearish and bos.close_price < range_low:
                return False

        return True

    def _fp_entry_conditions_met(self, state: _EngineState) -> bool:
        """
        Spec section 5.1 — Failed Pullback entry conditions:
            Bullish case: close < active_external_low by >= BOS_MULT * ATR
            Bearish case: close > active_external_high by >= BOS_MULT * ATR
        This helper checks whether the state is in a condition where FP entry
        is possible (used by Transition condition 3 to determine if FP is
        already being processed this bar).
        Returns True if the current state already has fp_bars_elapsed > 0
        (meaning FP was entered on a prior bar or this bar).
        """
        return state.fp_bars_elapsed > 0

    def _evaluate_failed_pullback(
        self,
        bar_i: int,
        close: float,
        state: _EngineState,
        atr_series: pd.Series,
        bos_events: list[BOSEvent],
        c: StructureConstants,
    ) -> bool:
        """
        Evaluate Failed Pullback entry and continuation window logic.
        Returns True if FP state was applied (caller should return immediately).
        Modifies state in place.

        Spec section 5.1 entry (from Pullback only):
            Bullish Pullback: close < active_external_low by >= BOS_MULT * ATR
            Bearish Pullback: close > active_external_high by >= BOS_MULT * ATR

        Spec section 5.3 exit within FP_CONTINUATION_WINDOW:
            1. BOS in new direction → new Trend
            2. No BOS within window → Transition
            3. Compression → Chop (handled at higher precedence)
        """
        atr_val = atr_series.iloc[bar_i]
        if pd.isna(atr_val):
            raise NotImplementedError(
                f"ATR is NaN at bar {bar_i}. Cannot evaluate FP threshold."
            )
        atr_f = float(atr_val)
        threshold = c.BOS_MULT * atr_f

        direction = state.directional_context

        # --- FP Entry: first bar ---
        if state.fp_bars_elapsed == 0 and state.structural_state == StructuralState.Pullback:
            entering_fp = False
            violated_level: float | None = None

            if direction == DirectionalContext.Bullish and state.active_external_low is not None:
                if state.active_external_low - close >= threshold:
                    entering_fp = True
                    violated_level = state.active_external_low

            elif direction == DirectionalContext.Bearish and state.active_external_high is not None:
                if close - state.active_external_high >= threshold:
                    entering_fp = True
                    violated_level = state.active_external_high

            if entering_fp:
                state.fp_bars_elapsed            = 1
                state.fp_prior_direction         = direction
                state.fp_violated_external_level = violated_level
                state.recovery_reference_level   = violated_level
                self._apply_fp_output(state)
                return True

        # --- FP Window: subsequent bars ---
        if state.fp_bars_elapsed > 0:
            state.fp_bars_elapsed += 1

            # Check for continuation BOS in new direction (spec 5.3 exit 1)
            # "new direction" = opposite of prior trend direction
            if state.fp_prior_direction == DirectionalContext.Bullish:
                new_dir_bos = [b for b in bos_events if b.direction == DirectionalContext.Bearish and b.bar_index == bar_i]
            else:
                new_dir_bos = [b for b in bos_events if b.direction == DirectionalContext.Bullish and b.bar_index == bar_i]

            if new_dir_bos:
                # Transition to new Trend in the new direction
                new_direction = (
                    DirectionalContext.Bearish
                    if state.fp_prior_direction == DirectionalContext.Bullish
                    else DirectionalContext.Bullish
                )
                state.structural_state              = StructuralState.Trend
                state.directional_context           = new_direction
                state.failed_pullback_modifier_flag = False
                state.recovery_reference_level      = None
                state.fp_bars_elapsed               = 0
                state.fp_prior_direction            = None
                state.fp_violated_external_level    = None
                return True

            # Check window expiry (spec 5.3 exit 2)
            if state.fp_bars_elapsed > c.FP_CONTINUATION_WINDOW:
                state.structural_state              = StructuralState.Transition
                state.directional_context           = DirectionalContext.Neutral
                state.failed_pullback_modifier_flag = False
                state.recovery_reference_level      = None
                state.fp_bars_elapsed               = 0
                state.fp_prior_direction            = None
                state.fp_violated_external_level    = None
                return True

            # Still inside window, no new BOS — persist FP state
            self._apply_fp_output(state)
            return True

        return False

    def _apply_fp_output(self, state: _EngineState) -> None:
        """
        Apply Failed Pullback outputs per spec section 5.2 and fp_mode.

        FP_MODE_PRIMARY:
            structural_state = Failed Pullback
            failed_pullback_modifier_flag = False (not set in PRIMARY)

        FP_MODE_MODIFIER:
            structural_state != Failed Pullback (remains as Pullback)
            failed_pullback_modifier_flag = True

        For both modes:
            directional_context = prior Trend direction (fp_prior_direction)
            recovery_reference_level = violated external level
        """
        prior_dir = state.fp_prior_direction or state.directional_context

        if self.fp_mode == FPMode.PRIMARY:
            state.structural_state              = StructuralState.Failed_Pullback
            state.failed_pullback_modifier_flag = False
        else:  # MODIFIER
            state.structural_state              = StructuralState.Pullback
            state.failed_pullback_modifier_flag = True

        state.directional_context        = prior_dir
        state.recovery_reference_level   = state.fp_violated_external_level

    def _pullback_conditions_met(
        self,
        state: _EngineState,
        latest_sph: FractalPivot | None,
        latest_spl: FractalPivot | None,
        bos_events: list[BOSEvent],
    ) -> bool:
        """
        Spec section 4.1:
            Bullish Pullback: current state = Bullish Trend or Bullish Pullback,
                SPL forms AFTER latest SPH, SPL price >= active_external_low,
                no Bearish BOS since current Trend episode began.
            Bearish Pullback: current state = Bearish Trend or Bearish Pullback,
                SPH forms AFTER latest SPL, SPH price <= active_external_high,
                no Bullish BOS since current Trend episode began.

        Handles both entry (from Trend) and persistence (from Pullback).
        The caller distinguishes entry vs persistence via state.structural_state.
        """
        if state.structural_state not in (StructuralState.Trend, StructuralState.Pullback):
            return False

        direction = state.directional_context

        if direction == DirectionalContext.Bullish:
            if latest_spl is None or latest_sph is None:
                return False
            if latest_spl.pivot_index <= latest_sph.pivot_index:
                return False  # SPL must form AFTER latest SPH
            # Block only when SPL is strictly below active_external_low.
            # If SPL == active_external_low (same pivot that set the level),
            # the level has not been violated yet — Pullback is still valid.
            if state.active_external_low is not None and latest_spl.price < state.active_external_low:
                return False
            # Only opposing BOS SINCE the current Trend episode (max of last
            # same-direction BOS bar and trend_entry_bar) disqualify Pullback.
            bull_bos = [b for b in bos_events if b.direction == DirectionalContext.Bullish]
            cutoff = max(bull_bos[-1].bar_index if bull_bos else -1, state.trend_entry_bar)
            recent_bearish = [
                b for b in bos_events
                if b.direction == DirectionalContext.Bearish and b.bar_index > cutoff
            ]
            if recent_bearish:
                return False
            return True

        elif direction == DirectionalContext.Bearish:
            if latest_sph is None or latest_spl is None:
                return False
            if latest_sph.pivot_index <= latest_spl.pivot_index:
                return False  # SPH must form AFTER latest SPL
            if state.active_external_high is not None and latest_sph.price > state.active_external_high:
                return False
            bear_bos = [b for b in bos_events if b.direction == DirectionalContext.Bearish]
            cutoff = max(bear_bos[-1].bar_index if bear_bos else -1, state.trend_entry_bar)
            recent_bullish = [
                b for b in bos_events
                if b.direction == DirectionalContext.Bullish and b.bar_index > cutoff
            ]
            if recent_bullish:
                return False
            return True

        return False

    def _evaluate_trend(
        self,
        state: _EngineState,
        latest_sph: FractalPivot | None,
        prev_sph: FractalPivot | None,
        latest_spl: FractalPivot | None,
        prev_spl: FractalPivot | None,
        all_bullish_bos: list[BOSEvent],
        all_bearish_bos: list[BOSEvent],
    ) -> tuple[DirectionalContext, float | None] | None:
        """
        Spec section 3.1:
            Bullish Trend: >= 1 Bullish BOS, latest SPH > prev SPH,
                           latest SPL > prev SPL
            Bearish Trend: >= 1 Bearish BOS, latest SPL < prev SPL,
                           latest SPH < prev SPH

        Returns (DirectionalContext, recovery_reference_level) or None.
        """
        # Bullish Trend
        if (all_bullish_bos
                and latest_sph is not None and prev_sph is not None
                and latest_spl is not None and prev_spl is not None
                and latest_sph.price > prev_sph.price
                and latest_spl.price > prev_spl.price):
            return (DirectionalContext.Bullish, None)

        # Bearish Trend
        if (all_bearish_bos
                and latest_spl is not None and prev_spl is not None
                and latest_sph is not None and prev_sph is not None
                and latest_spl.price < prev_spl.price
                and latest_sph.price < prev_sph.price):
            return (DirectionalContext.Bearish, None)

        return None

    # -----------------------------------------------------------------------
    # Utility
    # -----------------------------------------------------------------------

    @staticmethod
    def _find_sig_pivot_by_index(
        sig_pivots: list[FractalPivot],
        pivot_index: int,
    ) -> FractalPivot | None:
        for p in sig_pivots:
            if p.pivot_index == pivot_index and p.is_significant:
                return p
        return None
