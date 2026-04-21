from enum import Enum


class StructuralState(str, Enum):
    """
    Top-level classification of current market structure.
    Classification logic is NOT yet implemented.
    See StructureEngine._classify_structure() for the NotImplementedError placeholder.
    """
    Trend = "Trend"
    Pullback = "Pullback"
    Failed_Pullback = "Failed Pullback"
    Transition = "Transition"
    Range = "Range"
    Chop = "Chop"


class DirectionalContext(str, Enum):
    """
    Directional bias derived from structural state.
    Classification logic is NOT yet implemented.
    """
    Bullish = "Bullish"
    Bearish = "Bearish"
    Neutral = "Neutral"


class FractalPivotType(str, Enum):
    """
    Whether a confirmed fractal pivot is a swing high or swing low.
    """
    HIGH = "HIGH"
    LOW = "LOW"


class FPMode(str, Enum):
    """
    Failed Pullback emission mode for the Structure Engine.

    PRIMARY  : structural_state = Failed Pullback is emitted when FP entry
               conditions are met. full FP state is visible in outputs.
    MODIFIER : structural_state never equals Failed Pullback. Instead,
               failed_pullback_modifier_flag = True is set on the output
               while structural_state remains as the prior non-FP state.
               FP_MODE_MODIFIER must never emit Failed Pullback as
               structural_state (locked schema rule).

    Every StructureEngine instance must be explicitly constructed with one
    of these two values. There is no global default.
    The validation framework runs both modes on the same dataset.
    """
    PRIMARY  = "PRIMARY"
    MODIFIER = "MODIFIER"


class ThirtyMProfile(str, Enum):
    """
    30-minute structure profile classification for Layer 4 MTF analysis.
    """
    P1  = "P1"
    P2  = "P2"
    P3  = "P3"
    P4  = "P4"
    P5  = "P5"
    P6  = "P6"
    P7  = "P7"
    P8  = "P8"
    P9A = "P9A"
    P9B = "P9B"


class MatrixResult(str, Enum):
    """
    Result of the Layer 4 multi-timeframe alignment matrix evaluation.
    """
    PASS     = "PASS"
    CONFLICT = "CONFLICT"


class CandidateClass(str, Enum):
    NONE          = "None"
    OBSERVATIONAL = "Observational"
    ACTIVE        = "Active"
    DORMANT       = "Dormant"


class TriggerSignal(str, Enum):
    T0 = "T0"
    T1 = "T1"
    T2 = "T2"


class DPStatus(str, Enum):
    DP_PERMITTED  = "DP_PERMITTED"
    DP_RESTRICTED = "DP_RESTRICTED"
    DP_BLOCKED    = "DP_BLOCKED"


class ReadinessState(str, Enum):
    NO_SETUP         = "No Setup"
    SETUP_DEVELOPING = "Setup Developing"
    TRIGGER_PENDING  = "Trigger Pending"
    CONTEXT_BLOCKED  = "Context Blocked"
    RESET_PENDING    = "Reset Pending"
    READY            = "Ready"
    RESTRICTED_READY = "Restricted-Ready"


class ReadinessCause(str, Enum):
    NONE                             = "NONE"
    RDY_NO_CANDIDATE                 = "RDY_NO_CANDIDATE"
    RDY_OBSERVATIONAL_ONLY           = "RDY_OBSERVATIONAL_ONLY"
    RDY_TRIGGER_PENDING              = "RDY_TRIGGER_PENDING"
    RDY_30M_DORMANT                  = "RDY_30M_DORMANT"
    RDY_30M_FAILED_PULLBACK          = "RDY_30M_FAILED_PULLBACK"
    RDY_30M_TRANSITION               = "RDY_30M_TRANSITION"
    RDY_30M_RANGE                    = "RDY_30M_RANGE"
    RDY_30M_UNSUPPORTIVE_PULLBACK    = "RDY_30M_UNSUPPORTIVE_PULLBACK"
    RDY_30M_MODIFIER_PERMITTED_BLOCK = "RDY_30M_MODIFIER_PERMITTED_BLOCK"
    RDY_POST_EVENT_RESET             = "RDY_POST_EVENT_RESET"
    RDY_ZONE_INVALID                 = "RDY_ZONE_INVALID"
    RDY_TRIGGER_SUSPENDED            = "RDY_TRIGGER_SUSPENDED"
    RDY_RECOVERY_INCOMPLETE          = "RDY_RECOVERY_INCOMPLETE"
    RDY_DP_BLOCKED                   = "RDY_DP_BLOCKED"
    RDY_SANITY_UNDEFINED_PREDICATE   = "RDY_SANITY_UNDEFINED_PREDICATE"


class CandidateTransition(str, Enum):
    NO_CHANGE          = "NO_CHANGE"
    KEEP_OBSERVATIONAL = "KEEP_OBSERVATIONAL"
    KEEP_ACTIVE        = "KEEP_ACTIVE"
    KEEP_DORMANT       = "KEEP_DORMANT"
    ACTIVE_TO_DORMANT  = "ACTIVE_TO_DORMANT"
    DORMANT_TO_ACTIVE  = "DORMANT_TO_ACTIVE"
    INVALIDATE_ALL     = "INVALIDATE_ALL"


class AuthorizationResult(str, Enum):
    AUTHORIZED                  = "Authorized"
    AUTHORIZED_WITH_RESTRICTION = "Authorized with Restriction"
    NOT_AUTHORIZED              = "Not Authorized"


class ZoneQuality(str, Enum):
    ZONE_VALID   = "ZONE_VALID"
    ZONE_INVALID = "ZONE_INVALID"


class TriggerSuspensionSource(str, Enum):
    NONE                        = "NONE"
    ZONE_INVALID                = "ZONE_INVALID"
    TRIGGER_ENGINE_MODE_UNUSABLE = "TRIGGER_ENGINE_MODE_UNUSABLE"


class UsabilityClass(str, Enum):
    NO_CANDIDATE               = "NoCandidate"
    OBSERVATIONAL_NOT_TRIGGERABLE = "Observational-NotTriggerable"
    ACTIVE_TRIGGERABLE         = "Active-Triggerable"
    OBSERVATIONAL_SUSPENDED    = "Observational-Suspended"
    ACTIVE_SUSPENDED           = "Active-Suspended"
    DORMANT_NOT_TRIGGERABLE    = "Dormant-NotTriggerable"


class CandidateEvent(str, Enum):
    NONE       = "NONE"
    CND_EXPIRY = "CND_EXPIRY"


class ZoneState(str, Enum):
    ZONE_STRONG   = "ZONE_STRONG"
    ZONE_DEGRADED = "ZONE_DEGRADED"
    ZONE_INVALID  = "ZONE_INVALID"


class Direction(str, Enum):
    LONG  = "LONG"
    SHORT = "SHORT"


class RawTriggerSignal(str, Enum):
    RAW_TRIGGER_NONE           = "RAW_TRIGGER_NONE"
    RAW_TRIGGER_BULLISH_SHIFT  = "RAW_TRIGGER_BULLISH_SHIFT"
    RAW_TRIGGER_BEARISH_SHIFT  = "RAW_TRIGGER_BEARISH_SHIFT"


class TriggerState(str, Enum):
    NO_TRIGGER = "No Trigger"
    CONFIRMED  = "Trigger Confirmed"
    SUSPENDED  = "Trigger Suspended"
    AGED_OUT   = "Trigger Aged-Out"


class NormalizedTrigger(str, Enum):
    CONFIRMED = "confirmed"
    ABSENT    = "absent"
    SUSPENDED = "suspended"


class DegradationClass(str, Enum):
    NONE             = "NONE"
    DEG_INTERMEDIATE = "DEG_INTERMEDIATE"
    DEG_MILD         = "DEG_MILD"
    DEG_SEVERE       = "DEG_SEVERE"


class TriggerDiagnosticReason(str, Enum):
    TRG_DECAY                          = "TRG_DECAY"
    TRG_INVALIDATE                     = "TRG_INVALIDATE"
    TRG_DORMANCY_TERMINATION           = "TRG_DORMANCY_TERMINATION"
    TRG_CONSUMPTION_AFTER_TRIGGER_DEATH = "TRG_CONSUMPTION_AFTER_TRIGGER_DEATH"


class AuthorizationState(str, Enum):
    AUTHORIZED                  = "Authorized"
    AUTHORIZED_WITH_RESTRICTION = "Authorized-With-Restriction"
    NOT_AUTHORIZED              = "Not-Authorized"


class AuthorizationSanityCause(str, Enum):
    SANITY_SCHEMA_VIOLATION           = "SANITY_SCHEMA_VIOLATION"
    SANITY_SCOPE_VIOLATION            = "SANITY_SCOPE_VIOLATION"
    SANITY_TRIGGER_CLASS_MISMATCH     = "SANITY_TRIGGER_CLASS_MISMATCH"
    SANITY_READINESS_TRIGGER_CONFLICT = "SANITY_READINESS_TRIGGER_CONFLICT"
    SANITY_UNDEFINED_PREDICATE        = "SANITY_UNDEFINED_PREDICATE"


class AuthorizationPolicy(str, Enum):
    AUTH_ALLOWED = "AUTH_ALLOWED"


class MacroRegime(str, Enum):
    MACRO_CLEAR      = "MACRO_CLEAR"
    MACRO_CAUTION    = "MACRO_CAUTION"
    MACRO_RESTRICTED = "MACRO_RESTRICTED"
    MACRO_BLOCKED    = "MACRO_BLOCKED"


class CandidateChurnEventType(str, Enum):
    CND_CREATE          = "CND_CREATE"
    CND_UPGRADE         = "CND_UPGRADE"
    CND_DORMANCY_SHIFT  = "CND_DORMANCY_SHIFT"
    CND_SUPERSESSION    = "CND_SUPERSESSION"
    CND_EXPIRY          = "CND_EXPIRY"
    CND_TERMINALIZATION = "CND_TERMINALIZATION"

class BehavioralControlMode(str, Enum):
    DISABLED = "DISABLED"
    ENABLED  = "ENABLED"

class BehaviorClassification(str, Enum):
    BEHAVIOR_ACCEPTABLE = "BEHAVIOR_ACCEPTABLE"
    BEHAVIOR_DEGRADED   = "BEHAVIOR_DEGRADED"
    BEHAVIOR_UNSTABLE   = "BEHAVIOR_UNSTABLE"
