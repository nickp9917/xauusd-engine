from __future__ import annotations

from src.common.enums import AuthorizationState, AuthorizationSanityCause
from src.common.schemas import Layer9Input, Layer9Output
from src.layer9_authorization.sanity import evaluate_sanity
from src.layer9_authorization.reducer import evaluate_technical
from src.layer9_authorization.macro import apply_macro


def evaluate(inp: Layer9Input) -> Layer9Output:
    # Step 1: Sanity check
    sanity_cause = evaluate_sanity(inp)
    if sanity_cause is not None:
        return Layer9Output(
            bar_index=inp.bar_index,
            authorization_state=AuthorizationState.NOT_AUTHORIZED,
            technical_authorization_state=None,
            macro_regime_applied=None,
            macro_reducer_fired=False,
            sanity_failure=True,
            sanity_cause=sanity_cause,
        )

    # Step 2: Technical reducer
    technical = evaluate_technical(inp.directional_permission, inp.readiness_state)

    # Step 3: Macro reducer
    final = apply_macro(technical, inp.macro_regime)
    macro_fired = final != technical

    return Layer9Output(
        bar_index=inp.bar_index,
        authorization_state=final,
        technical_authorization_state=technical,
        macro_regime_applied=inp.macro_regime,
        macro_reducer_fired=macro_fired,
        sanity_failure=False,
        sanity_cause=None,
    )
