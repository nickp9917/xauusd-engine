import pytest

from src.common.enums import AuthorizationState, DPStatus, ReadinessState
from src.layer9_authorization.reducer import evaluate_technical


# ── Truth table tests ────────────────────────────────────────────────────────

def test_dp_permitted_ready_authorized():
    """DP_PERMITTED + READY → AUTHORIZED"""
    result = evaluate_technical(DPStatus.DP_PERMITTED, ReadinessState.READY)
    assert result == AuthorizationState.AUTHORIZED


def test_dp_restricted_restricted_ready_authorized_with_restriction():
    """DP_RESTRICTED + RESTRICTED_READY → AUTHORIZED_WITH_RESTRICTION"""
    result = evaluate_technical(DPStatus.DP_RESTRICTED, ReadinessState.RESTRICTED_READY)
    assert result == AuthorizationState.AUTHORIZED_WITH_RESTRICTION


def test_dp_permitted_restricted_ready_not_authorized():
    """DP_PERMITTED + RESTRICTED_READY → NOT_AUTHORIZED"""
    result = evaluate_technical(DPStatus.DP_PERMITTED, ReadinessState.RESTRICTED_READY)
    assert result == AuthorizationState.NOT_AUTHORIZED


def test_dp_restricted_ready_not_authorized():
    """DP_RESTRICTED + READY → NOT_AUTHORIZED"""
    result = evaluate_technical(DPStatus.DP_RESTRICTED, ReadinessState.READY)
    assert result == AuthorizationState.NOT_AUTHORIZED


def test_dp_blocked_ready_not_authorized():
    """DP_BLOCKED + READY → NOT_AUTHORIZED"""
    result = evaluate_technical(DPStatus.DP_BLOCKED, ReadinessState.READY)
    assert result == AuthorizationState.NOT_AUTHORIZED


def test_dp_blocked_restricted_ready_not_authorized():
    """DP_BLOCKED + RESTRICTED_READY → NOT_AUTHORIZED"""
    result = evaluate_technical(DPStatus.DP_BLOCKED, ReadinessState.RESTRICTED_READY)
    assert result == AuthorizationState.NOT_AUTHORIZED


def test_dp_permitted_trigger_pending_not_authorized():
    """DP_PERMITTED + TRIGGER_PENDING → NOT_AUTHORIZED"""
    result = evaluate_technical(DPStatus.DP_PERMITTED, ReadinessState.TRIGGER_PENDING)
    assert result == AuthorizationState.NOT_AUTHORIZED


def test_dp_permitted_context_blocked_not_authorized():
    """DP_PERMITTED + CONTEXT_BLOCKED → NOT_AUTHORIZED"""
    result = evaluate_technical(DPStatus.DP_PERMITTED, ReadinessState.CONTEXT_BLOCKED)
    assert result == AuthorizationState.NOT_AUTHORIZED


def test_dp_permitted_setup_developing_not_authorized():
    """DP_PERMITTED + SETUP_DEVELOPING → NOT_AUTHORIZED"""
    result = evaluate_technical(DPStatus.DP_PERMITTED, ReadinessState.SETUP_DEVELOPING)
    assert result == AuthorizationState.NOT_AUTHORIZED


def test_dp_permitted_no_setup_not_authorized():
    """DP_PERMITTED + NO_SETUP → NOT_AUTHORIZED"""
    result = evaluate_technical(DPStatus.DP_PERMITTED, ReadinessState.NO_SETUP)
    assert result == AuthorizationState.NOT_AUTHORIZED


def test_dp_permitted_reset_pending_not_authorized():
    """DP_PERMITTED + RESET_PENDING → NOT_AUTHORIZED"""
    result = evaluate_technical(DPStatus.DP_PERMITTED, ReadinessState.RESET_PENDING)
    assert result == AuthorizationState.NOT_AUTHORIZED


def test_dp_restricted_trigger_pending_not_authorized():
    """DP_RESTRICTED + TRIGGER_PENDING → NOT_AUTHORIZED"""
    result = evaluate_technical(DPStatus.DP_RESTRICTED, ReadinessState.TRIGGER_PENDING)
    assert result == AuthorizationState.NOT_AUTHORIZED


def test_dp_restricted_context_blocked_not_authorized():
    """DP_RESTRICTED + CONTEXT_BLOCKED → NOT_AUTHORIZED"""
    result = evaluate_technical(DPStatus.DP_RESTRICTED, ReadinessState.CONTEXT_BLOCKED)
    assert result == AuthorizationState.NOT_AUTHORIZED


def test_dp_blocked_trigger_pending_not_authorized():
    """DP_BLOCKED + TRIGGER_PENDING → NOT_AUTHORIZED"""
    result = evaluate_technical(DPStatus.DP_BLOCKED, ReadinessState.TRIGGER_PENDING)
    assert result == AuthorizationState.NOT_AUTHORIZED


def test_return_type_is_always_authorization_state():
    """Return type is always AuthorizationState for any input combination."""
    for dp in DPStatus:
        for rs in ReadinessState:
            result = evaluate_technical(dp, rs)
            assert isinstance(result, AuthorizationState), (
                f"Expected AuthorizationState for ({dp}, {rs}), got {type(result)}"
            )
