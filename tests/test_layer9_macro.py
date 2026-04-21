import pytest

from src.common.enums import AuthorizationState, MacroRegime
from src.layer9_authorization.macro import apply_macro


# ── AUTHORIZED input ─────────────────────────────────────────────────────────

def test_authorized_macro_clear():
    """AUTHORIZED + MACRO_CLEAR → AUTHORIZED (no effect)"""
    assert apply_macro(AuthorizationState.AUTHORIZED, MacroRegime.MACRO_CLEAR) == AuthorizationState.AUTHORIZED


def test_authorized_macro_caution():
    """AUTHORIZED + MACRO_CAUTION → AUTHORIZED (no effect)"""
    assert apply_macro(AuthorizationState.AUTHORIZED, MacroRegime.MACRO_CAUTION) == AuthorizationState.AUTHORIZED


def test_authorized_macro_restricted():
    """AUTHORIZED + MACRO_RESTRICTED → AUTHORIZED_WITH_RESTRICTION"""
    assert apply_macro(AuthorizationState.AUTHORIZED, MacroRegime.MACRO_RESTRICTED) == AuthorizationState.AUTHORIZED_WITH_RESTRICTION


def test_authorized_macro_blocked():
    """AUTHORIZED + MACRO_BLOCKED → NOT_AUTHORIZED"""
    assert apply_macro(AuthorizationState.AUTHORIZED, MacroRegime.MACRO_BLOCKED) == AuthorizationState.NOT_AUTHORIZED


# ── AUTHORIZED_WITH_RESTRICTION input ────────────────────────────────────────

def test_authorized_with_restriction_macro_clear():
    """AUTHORIZED_WITH_RESTRICTION + MACRO_CLEAR → AUTHORIZED_WITH_RESTRICTION (no effect)"""
    assert apply_macro(AuthorizationState.AUTHORIZED_WITH_RESTRICTION, MacroRegime.MACRO_CLEAR) == AuthorizationState.AUTHORIZED_WITH_RESTRICTION


def test_authorized_with_restriction_macro_caution():
    """AUTHORIZED_WITH_RESTRICTION + MACRO_CAUTION → AUTHORIZED_WITH_RESTRICTION (no effect)"""
    assert apply_macro(AuthorizationState.AUTHORIZED_WITH_RESTRICTION, MacroRegime.MACRO_CAUTION) == AuthorizationState.AUTHORIZED_WITH_RESTRICTION


def test_authorized_with_restriction_macro_restricted():
    """AUTHORIZED_WITH_RESTRICTION + MACRO_RESTRICTED → AUTHORIZED_WITH_RESTRICTION (no change)"""
    assert apply_macro(AuthorizationState.AUTHORIZED_WITH_RESTRICTION, MacroRegime.MACRO_RESTRICTED) == AuthorizationState.AUTHORIZED_WITH_RESTRICTION


def test_authorized_with_restriction_macro_blocked():
    """AUTHORIZED_WITH_RESTRICTION + MACRO_BLOCKED → NOT_AUTHORIZED"""
    assert apply_macro(AuthorizationState.AUTHORIZED_WITH_RESTRICTION, MacroRegime.MACRO_BLOCKED) == AuthorizationState.NOT_AUTHORIZED


# ── NOT_AUTHORIZED input ──────────────────────────────────────────────────────

def test_not_authorized_macro_clear():
    """NOT_AUTHORIZED + MACRO_CLEAR → NOT_AUTHORIZED (no effect)"""
    assert apply_macro(AuthorizationState.NOT_AUTHORIZED, MacroRegime.MACRO_CLEAR) == AuthorizationState.NOT_AUTHORIZED


def test_not_authorized_macro_caution():
    """NOT_AUTHORIZED + MACRO_CAUTION → NOT_AUTHORIZED (no effect)"""
    assert apply_macro(AuthorizationState.NOT_AUTHORIZED, MacroRegime.MACRO_CAUTION) == AuthorizationState.NOT_AUTHORIZED


def test_not_authorized_macro_restricted():
    """NOT_AUTHORIZED + MACRO_RESTRICTED → NOT_AUTHORIZED (no effect)"""
    assert apply_macro(AuthorizationState.NOT_AUTHORIZED, MacroRegime.MACRO_RESTRICTED) == AuthorizationState.NOT_AUTHORIZED


def test_not_authorized_macro_blocked():
    """NOT_AUTHORIZED + MACRO_BLOCKED → NOT_AUTHORIZED"""
    assert apply_macro(AuthorizationState.NOT_AUTHORIZED, MacroRegime.MACRO_BLOCKED) == AuthorizationState.NOT_AUTHORIZED


# ── macro_reducer_fired logic ─────────────────────────────────────────────────

def test_macro_reducer_fired_authorized_restricted():
    """AUTHORIZED + MACRO_RESTRICTED: result differs from input → macro fired."""
    technical = AuthorizationState.AUTHORIZED
    result = apply_macro(technical, MacroRegime.MACRO_RESTRICTED)
    assert result != technical  # fired


def test_macro_reducer_not_fired_authorized_clear():
    """AUTHORIZED + MACRO_CLEAR: result same as input → macro did not fire."""
    technical = AuthorizationState.AUTHORIZED
    result = apply_macro(technical, MacroRegime.MACRO_CLEAR)
    assert result == technical  # not fired


def test_macro_reducer_fired_authorized_blocked():
    """AUTHORIZED + MACRO_BLOCKED: result differs from input → macro fired."""
    technical = AuthorizationState.AUTHORIZED
    result = apply_macro(technical, MacroRegime.MACRO_BLOCKED)
    assert result != technical  # fired


def test_macro_reducer_fired_authorized_with_restriction_blocked():
    """AUTHORIZED_WITH_RESTRICTION + MACRO_BLOCKED: result differs → macro fired."""
    technical = AuthorizationState.AUTHORIZED_WITH_RESTRICTION
    result = apply_macro(technical, MacroRegime.MACRO_BLOCKED)
    assert result != technical  # fired


def test_macro_reducer_not_fired_authorized_with_restriction_restricted():
    """AUTHORIZED_WITH_RESTRICTION + MACRO_RESTRICTED: no change → macro not fired."""
    technical = AuthorizationState.AUTHORIZED_WITH_RESTRICTION
    result = apply_macro(technical, MacroRegime.MACRO_RESTRICTED)
    assert result == technical  # not fired
