import pytest

from src.common.enums import (
    AuthorizationSanityCause,
    AuthorizationState,
    CandidateClass,
    DPStatus,
    MacroRegime,
    ReadinessCause,
    ReadinessState,
    TriggerState,
    UsabilityClass,
    ZoneQuality,
)
from src.common.schemas import Layer9Input, Layer9Output
from src.layer9_authorization.engine import evaluate


def _inp(**overrides):
    defaults = dict(
        bar_index=1,
        readiness_state=ReadinessState.READY,
        readiness_cause=ReadinessCause.NONE,
        pre_overlay_readiness_state=ReadinessState.READY,
        pre_overlay_readiness_cause=ReadinessCause.NONE,
        directional_permission=DPStatus.DP_PERMITTED,
        macro_regime=MacroRegime.MACRO_CLEAR,
        raw_trigger_state=TriggerState.CONFIRMED,
        candidate_class=CandidateClass.ACTIVE,
        candidate_usability=UsabilityClass.ACTIVE_TRIGGERABLE,
        zone_quality=ZoneQuality.ZONE_VALID,
    )
    defaults.update(overrides)
    return Layer9Input(**defaults)


# ── 1. Output type ───────────────────────────────────────────────────────────

def test_output_is_layer9_output_with_all_fields():
    """Output is a Layer9Output instance with all required fields present."""
    out = evaluate(_inp())
    assert isinstance(out, Layer9Output)
    assert hasattr(out, "bar_index")
    assert hasattr(out, "authorization_state")
    assert hasattr(out, "technical_authorization_state")
    assert hasattr(out, "macro_regime_applied")
    assert hasattr(out, "macro_reducer_fired")
    assert hasattr(out, "sanity_failure")
    assert hasattr(out, "sanity_cause")


# ── 2. Happy path: AUTHORIZED ────────────────────────────────────────────────

def test_happy_path_authorized():
    """DP_PERMITTED + READY + MACRO_CLEAR → AUTHORIZED, no sanity, no macro fired."""
    out = evaluate(_inp(
        directional_permission=DPStatus.DP_PERMITTED,
        readiness_state=ReadinessState.READY,
        readiness_cause=ReadinessCause.NONE,
        macro_regime=MacroRegime.MACRO_CLEAR,
    ))
    assert out.authorization_state == AuthorizationState.AUTHORIZED
    assert out.sanity_failure is False
    assert out.sanity_cause is None
    assert out.macro_reducer_fired is False
    assert out.technical_authorization_state == AuthorizationState.AUTHORIZED


# ── 3. Happy path: AUTHORIZED_WITH_RESTRICTION ───────────────────────────────

def test_happy_path_authorized_with_restriction():
    """DP_RESTRICTED + RESTRICTED_READY + MACRO_CLEAR → AUTHORIZED_WITH_RESTRICTION."""
    out = evaluate(_inp(
        directional_permission=DPStatus.DP_RESTRICTED,
        readiness_state=ReadinessState.RESTRICTED_READY,
        readiness_cause=ReadinessCause.NONE,
        pre_overlay_readiness_state=ReadinessState.RESTRICTED_READY,
        pre_overlay_readiness_cause=ReadinessCause.NONE,
        macro_regime=MacroRegime.MACRO_CLEAR,
        raw_trigger_state=TriggerState.CONFIRMED,
        candidate_class=CandidateClass.ACTIVE,
    ))
    assert out.authorization_state == AuthorizationState.AUTHORIZED_WITH_RESTRICTION
    assert out.sanity_failure is False
    assert out.sanity_cause is None
    assert out.technical_authorization_state == AuthorizationState.AUTHORIZED_WITH_RESTRICTION


# ── 4. NOT_AUTHORIZED (no sanity) ────────────────────────────────────────────

def test_not_authorized_trigger_pending_no_sanity():
    """DP_PERMITTED + TRIGGER_PENDING → NOT_AUTHORIZED with no sanity failure."""
    out = evaluate(_inp(
        readiness_state=ReadinessState.TRIGGER_PENDING,
        readiness_cause=ReadinessCause.RDY_TRIGGER_PENDING,
        pre_overlay_readiness_state=ReadinessState.TRIGGER_PENDING,
        pre_overlay_readiness_cause=ReadinessCause.RDY_TRIGGER_PENDING,
        raw_trigger_state=TriggerState.NO_TRIGGER,
        candidate_class=CandidateClass.ACTIVE,
    ))
    assert out.authorization_state == AuthorizationState.NOT_AUTHORIZED
    assert out.sanity_failure is False
    assert out.sanity_cause is None


# ── 5. Macro RESTRICTED fires ────────────────────────────────────────────────

def test_macro_restricted_fires_on_authorized():
    """DP_PERMITTED + READY + MACRO_RESTRICTED → AUTHORIZED_WITH_RESTRICTION, macro_reducer_fired=True."""
    out = evaluate(_inp(
        directional_permission=DPStatus.DP_PERMITTED,
        readiness_state=ReadinessState.READY,
        readiness_cause=ReadinessCause.NONE,
        macro_regime=MacroRegime.MACRO_RESTRICTED,
    ))
    assert out.authorization_state == AuthorizationState.AUTHORIZED_WITH_RESTRICTION
    assert out.macro_reducer_fired is True
    assert out.technical_authorization_state == AuthorizationState.AUTHORIZED


# ── 6. Macro BLOCKED fires ───────────────────────────────────────────────────

def test_macro_blocked_fires():
    """DP_PERMITTED + READY + MACRO_BLOCKED → NOT_AUTHORIZED, macro_reducer_fired=True."""
    out = evaluate(_inp(
        directional_permission=DPStatus.DP_PERMITTED,
        readiness_state=ReadinessState.READY,
        readiness_cause=ReadinessCause.NONE,
        macro_regime=MacroRegime.MACRO_BLOCKED,
    ))
    assert out.authorization_state == AuthorizationState.NOT_AUTHORIZED
    assert out.macro_reducer_fired is True


# ── 7. Macro CAUTION: no effect ──────────────────────────────────────────────

def test_macro_caution_no_effect():
    """DP_PERMITTED + READY + MACRO_CAUTION → AUTHORIZED, macro_reducer_fired=False."""
    out = evaluate(_inp(
        directional_permission=DPStatus.DP_PERMITTED,
        readiness_state=ReadinessState.READY,
        readiness_cause=ReadinessCause.NONE,
        macro_regime=MacroRegime.MACRO_CAUTION,
    ))
    assert out.authorization_state == AuthorizationState.AUTHORIZED
    assert out.macro_reducer_fired is False


# ── 8. Macro RESTRICTED on AUTHORIZED_WITH_RESTRICTION: no change ────────────

def test_macro_restricted_on_authorized_with_restriction_no_change():
    """AUTHORIZED_WITH_RESTRICTION + MACRO_RESTRICTED → no change, macro_reducer_fired=False."""
    out = evaluate(_inp(
        directional_permission=DPStatus.DP_RESTRICTED,
        readiness_state=ReadinessState.RESTRICTED_READY,
        readiness_cause=ReadinessCause.NONE,
        pre_overlay_readiness_state=ReadinessState.RESTRICTED_READY,
        pre_overlay_readiness_cause=ReadinessCause.NONE,
        macro_regime=MacroRegime.MACRO_RESTRICTED,
        raw_trigger_state=TriggerState.CONFIRMED,
        candidate_class=CandidateClass.ACTIVE,
    ))
    assert out.authorization_state == AuthorizationState.AUTHORIZED_WITH_RESTRICTION
    assert out.macro_reducer_fired is False


# ── 9. Macro BLOCKED on NOT_AUTHORIZED ───────────────────────────────────────

def test_macro_blocked_on_not_authorized():
    """NOT_AUTHORIZED + MACRO_BLOCKED → NOT_AUTHORIZED, macro_reducer_fired=False (no change)."""
    out = evaluate(_inp(
        directional_permission=DPStatus.DP_PERMITTED,
        readiness_state=ReadinessState.TRIGGER_PENDING,
        readiness_cause=ReadinessCause.RDY_TRIGGER_PENDING,
        pre_overlay_readiness_state=ReadinessState.TRIGGER_PENDING,
        pre_overlay_readiness_cause=ReadinessCause.RDY_TRIGGER_PENDING,
        macro_regime=MacroRegime.MACRO_BLOCKED,
        raw_trigger_state=TriggerState.NO_TRIGGER,
        candidate_class=CandidateClass.ACTIVE,
    ))
    assert out.authorization_state == AuthorizationState.NOT_AUTHORIZED
    assert out.macro_reducer_fired is False


# ── 10. Sanity failure path: SCOPE_VIOLATION ─────────────────────────────────

def test_sanity_failure_scope_violation():
    """Readiness cause inconsistent with state → sanity_failure=True, SCOPE_VIOLATION."""
    out = evaluate(_inp(
        readiness_state=ReadinessState.READY,
        readiness_cause=ReadinessCause.RDY_TRIGGER_PENDING,   # invalid pair
        raw_trigger_state=TriggerState.CONFIRMED,
    ))
    assert out.sanity_failure is True
    assert out.sanity_cause == AuthorizationSanityCause.SANITY_SCOPE_VIOLATION
    assert out.authorization_state == AuthorizationState.NOT_AUTHORIZED
    assert out.technical_authorization_state is None
    assert out.macro_regime_applied is None
    assert out.macro_reducer_fired is False


# ── 11. Sanity failure: TRIGGER_CLASS_MISMATCH ───────────────────────────────

def test_sanity_failure_trigger_class_mismatch():
    """CONFIRMED + OBSERVATIONAL candidate → SANITY_TRIGGER_CLASS_MISMATCH."""
    out = evaluate(_inp(
        candidate_class=CandidateClass.OBSERVATIONAL,
        readiness_state=ReadinessState.SETUP_DEVELOPING,
        readiness_cause=ReadinessCause.RDY_OBSERVATIONAL_ONLY,
        pre_overlay_readiness_state=ReadinessState.SETUP_DEVELOPING,
        pre_overlay_readiness_cause=ReadinessCause.RDY_OBSERVATIONAL_ONLY,
        raw_trigger_state=TriggerState.CONFIRMED,
    ))
    assert out.sanity_failure is True
    assert out.sanity_cause == AuthorizationSanityCause.SANITY_TRIGGER_CLASS_MISMATCH
    assert out.authorization_state == AuthorizationState.NOT_AUTHORIZED
    assert out.technical_authorization_state is None
    assert out.macro_regime_applied is None


# ── 12. Sanity failure: READINESS_TRIGGER_CONFLICT ───────────────────────────

def test_sanity_failure_readiness_trigger_conflict():
    """READY + NO_TRIGGER → SANITY_READINESS_TRIGGER_CONFLICT."""
    out = evaluate(_inp(
        readiness_state=ReadinessState.READY,
        readiness_cause=ReadinessCause.NONE,
        raw_trigger_state=TriggerState.NO_TRIGGER,
        candidate_class=CandidateClass.ACTIVE,
    ))
    assert out.sanity_failure is True
    assert out.sanity_cause == AuthorizationSanityCause.SANITY_READINESS_TRIGGER_CONFLICT
    assert out.authorization_state == AuthorizationState.NOT_AUTHORIZED


# ── 13. pre_overlay fields don't affect logic ────────────────────────────────

def test_pre_overlay_fields_do_not_affect_authorization_logic():
    """
    pre_overlay fields are input echoes; altering them to any valid pair
    does not change the authorization result (only scope-validity of those fields matters).
    """
    out_a = evaluate(_inp(
        pre_overlay_readiness_state=ReadinessState.TRIGGER_PENDING,
        pre_overlay_readiness_cause=ReadinessCause.RDY_TRIGGER_PENDING,
    ))
    out_b = evaluate(_inp(
        pre_overlay_readiness_state=ReadinessState.SETUP_DEVELOPING,
        pre_overlay_readiness_cause=ReadinessCause.RDY_OBSERVATIONAL_ONLY,
    ))
    # Both should produce the same authorization outcome (READY+CONFIRMED+DP_PERMITTED → AUTHORIZED)
    assert out_a.authorization_state == AuthorizationState.AUTHORIZED
    assert out_b.authorization_state == AuthorizationState.AUTHORIZED


# ── 14. bar_index echoed correctly ───────────────────────────────────────────

def test_bar_index_echoed():
    """bar_index from input is echoed to output."""
    out = evaluate(_inp(bar_index=42))
    assert out.bar_index == 42


def test_bar_index_echoed_sanity_path():
    """bar_index is echoed even on sanity failure path."""
    out = evaluate(_inp(
        bar_index=99,
        readiness_state=ReadinessState.READY,
        readiness_cause=ReadinessCause.RDY_TRIGGER_PENDING,  # invalid pair
        raw_trigger_state=TriggerState.CONFIRMED,
    ))
    assert out.bar_index == 99


# ── 15. macro_regime_applied echoed on non-sanity bars ───────────────────────

def test_macro_regime_applied_echoed():
    """macro_regime_applied is set to input macro_regime on non-sanity paths."""
    out = evaluate(_inp(macro_regime=MacroRegime.MACRO_CAUTION))
    assert out.macro_regime_applied == MacroRegime.MACRO_CAUTION


def test_macro_regime_applied_none_on_sanity():
    """macro_regime_applied is None when sanity failure fires."""
    out = evaluate(_inp(
        readiness_state=ReadinessState.READY,
        readiness_cause=ReadinessCause.RDY_TRIGGER_PENDING,
        raw_trigger_state=TriggerState.CONFIRMED,
    ))
    assert out.macro_regime_applied is None


# ── 16. AUTHORIZED_WITH_RESTRICTION + MACRO_RESTRICTED: macro_reducer_fired=False ──

def test_authorized_with_restriction_macro_restricted_not_fired():
    """AUTHORIZED_WITH_RESTRICTION + MACRO_RESTRICTED → no change → macro_reducer_fired=False."""
    out = evaluate(_inp(
        directional_permission=DPStatus.DP_RESTRICTED,
        readiness_state=ReadinessState.RESTRICTED_READY,
        readiness_cause=ReadinessCause.NONE,
        pre_overlay_readiness_state=ReadinessState.RESTRICTED_READY,
        pre_overlay_readiness_cause=ReadinessCause.NONE,
        macro_regime=MacroRegime.MACRO_RESTRICTED,
        raw_trigger_state=TriggerState.CONFIRMED,
        candidate_class=CandidateClass.ACTIVE,
    ))
    assert out.authorization_state == AuthorizationState.AUTHORIZED_WITH_RESTRICTION
    assert out.macro_reducer_fired is False


# ── 17. DP_BLOCKED + READY → NOT_AUTHORIZED, no sanity failure ──────────────

def test_dp_blocked_ready_not_authorized_no_sanity():
    """DP_BLOCKED + READY → NOT_AUTHORIZED via reducer, sanity_failure=False."""
    out = evaluate(_inp(
        directional_permission=DPStatus.DP_BLOCKED,
        readiness_state=ReadinessState.READY,
        readiness_cause=ReadinessCause.NONE,
    ))
    assert out.authorization_state == AuthorizationState.NOT_AUTHORIZED
    assert out.sanity_failure is False
    assert out.sanity_cause is None


# ── 18. DP_PERMITTED + RESTRICTED_READY → NOT_AUTHORIZED, no sanity failure ─

def test_dp_permitted_restricted_ready_not_authorized_no_sanity():
    """DP_PERMITTED + RESTRICTED_READY → NOT_AUTHORIZED via reducer, sanity_failure=False."""
    out = evaluate(_inp(
        directional_permission=DPStatus.DP_PERMITTED,
        readiness_state=ReadinessState.RESTRICTED_READY,
        readiness_cause=ReadinessCause.NONE,
        pre_overlay_readiness_state=ReadinessState.RESTRICTED_READY,
        pre_overlay_readiness_cause=ReadinessCause.NONE,
        raw_trigger_state=TriggerState.CONFIRMED,
        candidate_class=CandidateClass.ACTIVE,
    ))
    assert out.authorization_state == AuthorizationState.NOT_AUTHORIZED
    assert out.sanity_failure is False
    assert out.sanity_cause is None
