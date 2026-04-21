# Validation Framework

Deterministic comparison framework for XAU/USD engine output through Layer 9.

## Purpose

The validation framework certifies that the engine's per-bar output exactly matches a set of pre-authored expected outputs. Certification is binary: PASS or FAIL. Mismatches in authoritative fields cause failure; mismatches in audit-only fields are recorded as warnings but never affect certification.

---

## File Layout

```
validation/
  __init__.py                    # Python package marker
  schemas.py                     # All schema definitions
  metrics.py                     # Validator-reconstructed metric computation
  runner.py                      # Comparison engine and public API
  README.md                      # This file
  test_cases/                    # Input scenario definitions (drive the engine)
  expected_outputs/              # Authoritative expected bar outputs
  reports/                       # Generated certification reports (JSON)
```

---

## File Naming Convention

| File | Pattern | Purpose |
|------|---------|---------|
| Input scenario | `TC_<case_id>.input.json` | Bar data that drives the engine |
| Expected output | `TC_<case_id>.expected.json` | Pre-authored correct output |
| Actual output | `TC_<case_id>.actual.json` | Engine-generated output under test |
| Report | `<case_id>_<timestamp>.report.json` | Certification report |

The engine must be run externally to produce `TC_<case_id>.actual.json` from the input file. The runner then compares expected vs. actual.

---

## Authoritative vs Audit-Only Field Classification

### Authoritative fields (mismatch = FAIL)

**candidate_lifecycle:**
- `candidate_present`
- `candidate_class`
- `candidate_invalidation_boundary`
- `recovery_reference_level`
- `candidate_lifecycle_events`

**trigger_state:** all 8 fields
- `trigger_state_raw`, `trigger_age`, `degradation_class`, `diagnostic_reason`,
  `structural_diagnostic_reason`, `execution_diagnostic_reason`,
  `execution_consumed_trigger_rejected`, `execution_consumed_trigger_late`

**readiness:**
- `readiness_state`
- `readiness_cause`

**authorization:**
- `authorization_state`

### Audit-only fields (mismatch = WARN, never fails certification)

**readiness:**
- `pre_overlay_readiness_state`, `pre_overlay_readiness_cause`,
  `overlay_applied`, `recovery_exception_applied`, `overlay_reason`

**authorization:**
- `technical_authorization_state`, `macro_regime_applied`,
  `macro_reducer_fired`, `sanity_failure`, `sanity_cause`

---

## Pass/Fail Aggregation Rules

1. **Field level:** PASS if expected == actual; FAIL if authoritative mismatch; WARN if audit-only mismatch.
2. **Bar level:** PASS if all authoritative field results are PASS. FAIL if any authoritative field is FAIL or bar identity fails.
3. **Case level:** PASS if all bars pass. FAIL if any bar fails.
4. **Certification level:** PASS if all cases pass. FAIL if any case fails.

Bar identity (bar_index + bar_timestamp) must match exactly. A mismatch fails the bar immediately without checking other fields.

Missing bars in actual output → bar FAIL.

Audit-only warnings are recorded in `BarResult.warnings` and never propagate to case or certification result.

---

## Metric Definitions

Metrics are reconstructed exclusively from the expected output files. Implementation-emitted counts are audit-only.

### `candidate_count_total`
Count of distinct `candidate_id` values that appear in any `CND_CREATE` event across all bars across all test cases.

### `density_efficiency_ratio`
Fraction of bars where `candidate_present = True`, across all test cases.
- **Zero-safe:** If `candidate_count_total = 0`, result is `0.0`.

### `trigger_efficiency_ratio`
Fraction of bars with `trigger_state_raw = "Confirmed"` that also have `authorization_state` in `{"Authorized", "Authorized-With-Restriction"}`.
- **Zero-safe:** If no bars have `trigger_state_raw = "Confirmed"`, result is `0.0`.

All ratios are rounded to 4 decimal places.

---

## How to Run

### Single test case comparison

```bash
python -m validation.runner \
  --expected validation/expected_outputs/TC_BASIC_001.expected.json \
  --actual   validation/test_cases/TC_BASIC_001.actual.json
```

### Programmatic API

```python
from validation.runner import compare, compare_all

# Single case
report = compare(
    expected_path="validation/expected_outputs/TC_BASIC_001.expected.json",
    actual_path="validation/test_cases/TC_BASIC_001.actual.json",
)
print(report.certification_result)

# All cases
report = compare_all(
    expected_dir="validation/expected_outputs",
    actual_dir="validation/test_cases",
)
print(report.certification_result)
```

---

## Report Output Location

Reports are written to `validation/reports/` as JSON files:

- Single case: `validation/reports/<test_case_id>_<timestamp>.report.json`
- All cases: `validation/reports/certification_<timestamp>.report.json`

The `behavior_classification` field in the report (`BEHAVIOR_ACCEPTABLE`, `BEHAVIOR_DEGRADED`, `BEHAVIOR_UNSTABLE`) is informational only and never affects the certification result.
