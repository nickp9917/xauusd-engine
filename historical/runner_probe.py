import pandas as pd
from src.layer3_structure.engine import StructureEngine, FPMode, DirectionalContext
from src.common.constants import make_test_block_1_constants
from src.layer4_mtf.engine import evaluate as l4_eval, MTFInput
from src.layer6_candidate.engine import evaluate as l6_eval, Layer6Input, Layer6CandidateState
from src.layer7_trigger.engine import evaluate as l7_eval, Layer7Input, Layer7TriggerState, Direction, ZoneState
from src.layer8_readiness.engine import evaluate as l8_eval, Layer8Input
from src.layer5_exec.engine import TriggerSignal
from src.common.enums import DPStatus, ZoneQuality, TriggerSuspensionSource

df = pd.read_csv("data/raw/xauusd_5m_latest.csv")
df["time"] = pd.to_datetime(df["time"])

# L3
l3_engine = StructureEngine("M5", FPMode.PRIMARY, make_test_block_1_constants())
l3_out = l3_engine.analyze(df)
last = l3_out[-1]

# L4
snapshot = MTFInput(daily=last, h4=last, h1=last, m30=last)
mtf_out = l4_eval(snapshot, DirectionalContext.Bullish, FPMode.PRIMARY)

# L6
l6_input = Layer6Input(
    mtf_output=mtf_out,
    trigger=TriggerSignal.T0,
    dp_status=DPStatus.DP_PERMITTED,
    zone_quality=ZoneQuality.ZONE_VALID,
    trigger_suspension_source=TriggerSuspensionSource.NONE,
    prior_candidate=Layer6CandidateState(),
    hard_block_active=False,
    shock_block_active=False,
)
l6_out = l6_eval(l6_input)

# L7
l7_input = Layer7Input(
    bar_index=last.bar_index,
    direction=Direction.LONG,
    candidate_class=l6_out.updated_candidate.candidate_class,
    candidate_usability=l6_out.usability,
    active_class_eligible=False,
    higher_structure_support_intact=True,
    four_hour_directionally_compatible=mtf_out.four_hour_directionally_compatible,
    one_hour_directionally_compatible=mtf_out.one_hour_directionally_compatible,
    zone_state=ZoneState.ZONE_STRONG,
    five_minute_structural_state_current=last.structural_state,
    five_minute_structural_state_prior=last.structural_state,
    five_minute_directional_context_current=last.directional_context,
    five_minute_directional_context_prior=last.directional_context,
    five_minute_failed_pullback_trigger_permitted=False,
    explicit_candidate_invalidation_active=False,
    execution_consumed_trigger=False,
    prior_trigger_state=Layer7TriggerState(),
    transition_boundary_approach_active=False,
)
l7_out = l7_eval(l7_input)

# L8
l8_input = Layer8Input(
    bar_index=last.bar_index,
    candidate_class=l6_out.updated_candidate.candidate_class,
    candidate_usability=l6_out.usability,
    zone_quality=ZoneQuality.ZONE_VALID,
    raw_trigger_state=l7_out.trigger_state_raw,
    resolved_30m_profile=mtf_out.resolved_30m_profile,
    directional_permission=DPStatus.DP_PERMITTED,
    recovery_requirement_attached=False,
    recovery_requirement_satisfied=False,
    post_event_reset_incomplete=False,
    current_bar_close=float(df.iloc[-1]["close"]),
    candidate_invalidation_boundary=None,
    recovery_reference_level=None,
)

l8_out = l8_eval(l8_input)

print(l8_out)
