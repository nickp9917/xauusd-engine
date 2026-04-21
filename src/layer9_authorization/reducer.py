from src.common.enums import AuthorizationState, DPStatus, ReadinessState


def evaluate_technical(
    directional_permission: DPStatus,
    readiness_state: ReadinessState,
) -> AuthorizationState:
    if directional_permission == DPStatus.DP_PERMITTED and readiness_state == ReadinessState.READY:
        return AuthorizationState.AUTHORIZED
    if directional_permission == DPStatus.DP_RESTRICTED and readiness_state == ReadinessState.RESTRICTED_READY:
        return AuthorizationState.AUTHORIZED_WITH_RESTRICTION
    return AuthorizationState.NOT_AUTHORIZED
