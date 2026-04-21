from src.common.enums import AuthorizationState, MacroRegime


def apply_macro(
    technical: AuthorizationState,
    macro_regime: MacroRegime,
) -> AuthorizationState:
    if macro_regime == MacroRegime.MACRO_BLOCKED:
        return AuthorizationState.NOT_AUTHORIZED
    if macro_regime == MacroRegime.MACRO_RESTRICTED and technical == AuthorizationState.AUTHORIZED:
        return AuthorizationState.AUTHORIZED_WITH_RESTRICTION
    # MACRO_CLEAR and MACRO_CAUTION: no effect
    # MACRO_RESTRICTED with non-AUTHORIZED: no effect
    return technical
