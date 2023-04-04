# 1. The decision engine validates its input and never raises

## Problem

`evaluate_access` checked only that scores were between 0 and 1. NaN compares false against both bounds, so it passed, and `clamp_score` then turned it into full confidence: a NaN face score was granted access. Booleans and strings were also accepted, and a policy with a zero threshold granted any evidence.

## Options

1. Raise `ValueError` for bad input and let the caller decide.
2. Validate every field and return a recorded denial.

## Decision

Option 2. `validate_decision_input` checks types, finiteness, ranges, enum membership and threshold order. `evaluate_access` returns `SYSTEM_ERROR_SAFE_DENY` for invalid input and for any unexpected exception. `clamp_score` maps NaN to zero as a second line of defence.

## Consequences

A caller cannot fail open by catching an exception too broadly. Every outcome is a `DecisionResult` that can be logged. Bugs in the engine show up as safe denials, so tests have to assert the decision, not only the absence of errors.
