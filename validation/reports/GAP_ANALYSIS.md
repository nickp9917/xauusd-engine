# Gap Analysis — Next Highest-Value Unproven Behaviors
Generated: 2026-04-10

---

## Top 10 Unproven Behaviors by Implementation Relevance

### 1. DP_BLOCKED readiness path
**Why it matters:** Completes the three-way DP fork (PERMITTED / RESTRICTED / BLOCKED) in Table E Tier 3. BLOCKED is the only DP state that produces CONTEXT_BLOCKED directly from Table E before any overlay runs, making it structurally distinct from all currently-proven paths. Without it, the DP input contract is only two-thirds verified.
**Layer(s):** L6 (active_class_eligible=False), L8 (Table E Tier 3)
**Best test type:** Replay with external-input override (top-level `directional_permission: "DP_BLOCKED"`)
**Minimum proof condition:** At least one Active-candidate bar where `candidate_class = Active`, `resolved_30m_profile = P1`, `directional_permission = DP_BLOCKED`, and `readiness_state = CONTEXT_BLOCKED` with `readiness_cause = RDY_DP_BLOCKED`. Note: DP_BLOCKED also sets `active_class_eligible=False` in L6, which may prevent ACTIVE creation; design must account for carry-forward ACTIVE from a prior bar before DP flips.

---

### 2. Post-event reset incomplete (Overlay 1 → RESET_PENDING)
**Why it matters:** Overlay 1 has highest precedence in the overlay chain — it fires before zone, suspension, and recovery overlays. RESET_PENDING is the only readiness state not yet reachable in any dataset. It represents a real post-execution gating mechanism that prevents immediate re-entry after an event. Unproven overlay precedence creates unverified ordering risk.
**Layer(s):** L8 (overlays.py Overlay 1)
**Best test type:** Replay with external-input override (extend replay to support `post_event_reset_incomplete` per bar or top-level)
**Minimum proof condition:** At least one bar with `candidate_class = Active` (or Observational/Dormant) and `post_event_reset_incomplete = True` producing `readiness_state = RESET_PENDING` with `readiness_cause = RDY_POST_EVENT_RESET`.

---

### 3. Recovery incomplete base path (Overlay 4 → CONTEXT_BLOCKED) — **PROVEN by DS_011**
**Why it matters:** The recovery requirement overlay is the most structurally complex overlay — it requires a ratio computation with a zero-denominator sanity guard. The base path (ratio >= 0.1 → CONTEXT_BLOCKED) is the critical gating behavior that prevents authorization while a candidate has not recovered sufficiently from its invalidation boundary. This is a live safety mechanism, not a theoretical edge case.
**Layer(s):** L8 (overlays.py Overlay 4, recovery.py)
**Proven by:** DS_011 — DP_RESTRICTED + recovery_attached=True + recovery_satisfied=False + recovery_reference_level=2085.1 + candidate_invalidation_boundary=2050.0; bars 223–225 produce CONTEXT_BLOCKED/RDY_RECOVERY_INCOMPLETE; ratios 0.6011/0.4587/0.3105 all ≥ 0.1; recovery_exception_applied=False.

---

### 4. Recovery incomplete exception path (Overlay 4 → RESTRICTED_READY) — **PROVEN by DS_012**
**Why it matters:** Builds on gap #3. The exception path is the only mechanism that allows authorization despite an incomplete recovery requirement — when the price has moved sufficiently close to the reference level (ratio < 0.1). This is a high-stakes branch: false negatives block valid setups; false positives authorize prematurely. The exception threshold (0.1000) must be verified against exact ratio arithmetic.
**Layer(s):** L8 (overlays.py Overlay 4, recovery.py `exception_condition_satisfied`)
**Proven by:** DS_012 — recovery_reference_level=2094.0, candidate_invalidation_boundary=2050.0, denom=44.0; bar 225 (close=2096.0) ratio=2.0/44.0=0.0455 < 0.1 strictly; final=RESTRICTED_READY/RDY_RECOVERY_INCOMPLETE; recovery_exception_applied=True; authorization=AUTHORIZED_WITH_RESTRICTION. Bars 223–224 (ratios 0.6818/0.5682) concurrently proved base path within same dataset.

---

### 5. Trigger suspension and Overlay 3 (CONTEXT_BLOCKED via RDY_TRIGGER_SUSPENDED) — **PROVEN by DS_013**
**Why it matters:** Trigger suspension is an interlocking path spanning L7 (trigger enters SUSPENDED state when zone is invalid on confirmation bar) and L8 (Overlay 3 converts readiness to CONTEXT_BLOCKED). Neither half has been exercised. The suspension state gates re-triggering logic and is a core part of the zone-interaction model. Suspension resolution (zone clears → NO_TRIGGER reset) is the complementary path.
**Layer(s):** L7 (Steps 5b and 6), L8 (Overlay 3), L6 (usability: ACTIVE_SUSPENDED)
**Proven by:** DS_013 — trigger_suspension_source=TRIGGER_ENGINE_MODE_UNUSABLE on bar 223; zone_quality=ZONE_VALID throughout; BULLISH_SHIFT fires but usability=ACTIVE_SUSPENDED → L7 Step 5b → trigger=SUSPENDED; L8 Overlay 3 → CONTEXT_BLOCKED/RDY_TRIGGER_SUSPENDED; overlay_applied=True; 17 bars suspended (223–239). Suspension resolution (Case A via zone_invalid→valid transition) is a remaining gap.

---

### 6. DEG_SEVERE trigger invalidation
**Why it matters:** The most consequential trigger lifecycle event beyond aging: an immediate kill when H4 compatibility is lost or when next-deterioration risk fires. This is the primary mechanism protecting against entry into a deteriorating macro structure. No trigger kill path other than AGED_OUT has been proven end-to-end.
**Layer(s):** L7 (degradation.py, engine.py Step 7)
**Best test type:** Replay with external-input override (synthetic per-bar H4 override to `four_hour_directionally_compatible = False` while trigger is Confirmed)
**Minimum proof condition:** At least one bar where trigger_state_raw transitions from CONFIRMED to NO_TRIGGER with `diagnostic_reason = TRG_INVALIDATE` and `degradation_class = DEG_SEVERE`.

---

### 7. Dormancy path and dormancy termination
**Why it matters:** The DORMANT candidate class and its termination of a live trigger (TRG_DORMANCY_TERMINATION) represent a multi-bar lifecycle transition — Active → Dormant when profile exits P1-P3, trigger gets killed on same bar. This is structurally important: the candidate remains tracked but the trigger is unconditionally reset. No dataset has produced a DORMANT bar.
**Layer(s):** L6 (candidate class transitions), L7 (Step 1: dormancy termination)
**Best test type:** Synthetic dataset (design 30M profile to exit P1 → P5/P6/P7 naturally through OHLC, triggering dormancy)
**Minimum proof condition:** At least one bar showing `candidate_class = Dormant`; if trigger was CONFIRMED on prior bar, `diagnostic_reason = TRG_DORMANCY_TERMINATION` and trigger resets to NO_TRIGGER.

---

### 8. Non-severe persistence invalidation (two-bar kill)
**Why it matters:** The two-consecutive non-severe degradation rule is the only trigger kill path that is time-delayed across bars (requires state from prior bar). It exercises the `non_severe_degradation_active_prior_bar` carry-forward field, which has never been set to True in any certified dataset. Bugs in this cross-bar state transfer would be silent.
**Layer(s):** L7 (engine.py Step 7, degradation.py)
**Best test type:** Adversarial handcrafted case (craft bars where H1 repeatedly fails compatibility while H4 holds → DEG_MILD two bars in a row)
**Minimum proof condition:** Bar A: trigger CONFIRMED, DEG_MILD fires, trigger survives; `non_severe_degradation_active_prior_bar = True` in carry-forward. Bar B: DEG_MILD fires again → trigger kills with `diagnostic_reason = TRG_INVALIDATE`.

---

### 9. MACRO_CAUTION (no-op confirmation)
**Why it matters:** MACRO_CAUTION is defined in the enum and is a documented regime but `apply_macro` explicitly treats it as a pass-through (same as MACRO_CLEAR). This no-op must be confirmed: a regime that claims to be a "caution" but silently does nothing needs a positive test to verify it does not accidentally reduce authorization. This is an integrity check, not an extension.
**Layer(s):** L9 (macro.py)
**Best test type:** Replay with external-input override (`macro_regime: "MACRO_CAUTION"` on the authorization bars from DS_004 OHLC)
**Minimum proof condition:** `macro_regime = MACRO_CAUTION` on bars where `technical = AUTHORIZED`; final state remains `AUTHORIZED`; `macro_reducer_fired = False`.

---

### 10. L9 sanity: readiness/trigger conflict
**Why it matters:** The L9 sanity checks are the final structural integrity gate before authorization emits. The readiness/trigger conflict check (e.g., READY but trigger != CONFIRMED) has never fired in any dataset. Sanity failures suppress authorization and emit a sanity cause — an unproven safety mechanism that could hide bugs if it silently never fires in real conditions.
**Layer(s):** L9 (sanity.py `check_readiness_trigger_conflict`, `check_trigger_class_mismatch`)
**Best test type:** Direct unit/integration test (construct Layer9Input with contradictory field values; verify SANITY_READINESS_TRIGGER_CONFLICT returned)
**Minimum proof condition:** `readiness_state = READY` + `raw_trigger_state = NO_TRIGGER` → `sanity_failure = True` + `sanity_cause = SANITY_READINESS_TRIGGER_CONFLICT` + `authorization_state = NOT_AUTHORIZED`.

---

## Recommended Next Testing Order (8 items)

| Order | Item | Rationale |
|-------|------|-----------|
| 1 | **DP_BLOCKED path** (DS_008) | Zero new infrastructure needed — top-level input override already supported. Closes the DP three-way fork. Single replay run. |
| 2 | **MACRO_CAUTION no-op** (DS_009) | Same — zero new infrastructure. Closes the macro four-way fork. Single replay run. |
| 3 | **Extend replay for `post_event_reset_incomplete`, then DS_010** | Overlay 1 is highest-precedence; proving it first verifies the overlay ordering anchor before proving lower-precedence overlays. Small replay extension. |
| 4 | **Extend replay for recovery inputs, then DS_011 (base) + DS_012 (exception)** | Recovery overlay is the most complex in Layer 8. Base and exception can be proven in sequence with same infrastructure. Ratio arithmetic must be verified. |
| 5 | **Extend replay for per-bar `zone_quality`, then DS_013 (suspension + Overlay 3) + DS_014 (resolution)** | Zone suspension and resolution are coupled behaviors that must be proven as a pair. Overlay 3 proof comes as a side-effect. |
| 6 | **L9 sanity unit tests** | No new replay infrastructure — pure Python unit tests against `evaluate_sanity`. Fast, high-confidence, covers three distinct sanity causes. |
| 7 | **DEG_SEVERE invalidation** (requires H4 override or handcrafted synthetic) | Assess whether per-bar H4 override is needed in replay or whether a natural OHLC sequence can drop H4 compatibility. If former, small replay extension. |
| 8 | **Dormancy path + termination** (synthetic dataset) | Most complex to engineer naturally through OHLC — requires 30M to exit P1-P3 after Active candidate established. Design after infrastructure extensions are stable. |
