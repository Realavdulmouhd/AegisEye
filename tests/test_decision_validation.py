"""Malformed, forged and borderline evidence must never become a grant."""

from __future__ import annotations

import math
from dataclasses import replace

import pytest

from app.decision_engine import (
    AccessDecision,
    BiometricEvidence,
    ContextEvidence,
    DecisionInput,
    DecisionPolicy,
    DeviceTrust,
    DoorStatus,
    LivenessEvidence,
    ReplayRisk,
    UserStatus,
    evaluate_access,
)
from app.decision_engine.risk_engine import clamp_score


def strong_payload() -> DecisionInput:
    return DecisionInput(
        biometric=BiometricEvidence(face_score=0.95, eye_score=0.93, voice_score=0.92),
        liveness=LivenessEvidence(
            liveness_passed=True,
            blink_detected=True,
            challenge_passed=True,
            replay_risk=ReplayRisk.LOW,
        ),
        context=ContextEvidence(
            user_status=UserStatus.ACTIVE,
            door_status=DoorStatus.ACTIVE,
            device_trust=DeviceTrust.TRUSTED,
        ),
        policy=DecisionPolicy(require_eye=True),
    )


def test_strong_payload_is_granted() -> None:
    assert evaluate_access(strong_payload()).decision == AccessDecision.ACCESS_GRANTED


@pytest.mark.parametrize("bad", [math.nan, math.inf, -math.inf])
def test_nonfinite_scores_fail_closed(bad: float) -> None:
    payload = strong_payload()
    payload = replace(payload, biometric=replace(payload.biometric, face_score=bad))

    result = evaluate_access(payload)

    assert result.decision == AccessDecision.SYSTEM_ERROR_SAFE_DENY
    assert result.granted is False
    assert result.final_score == 0.0
    assert result.risk_score == 1.0


@pytest.mark.parametrize("bad", [True, "0.99", [0.9]])
def test_non_numeric_scores_fail_closed(bad: object) -> None:
    payload = strong_payload()
    payload = replace(payload, biometric=replace(payload.biometric, voice_score=bad))

    assert evaluate_access(payload).decision == AccessDecision.SYSTEM_ERROR_SAFE_DENY


def test_out_of_range_score_fails_closed_with_reason() -> None:
    payload = strong_payload()
    payload = replace(payload, biometric=replace(payload.biometric, face_score=1.5))

    result = evaluate_access(payload)

    assert result.decision == AccessDecision.SYSTEM_ERROR_SAFE_DENY
    assert any("face" in reason for reason in result.reasons)


def test_string_liveness_flag_fails_closed() -> None:
    payload = strong_payload()
    payload = replace(payload, liveness=replace(payload.liveness, liveness_passed="yes"))

    assert evaluate_access(payload).decision == AccessDecision.SYSTEM_ERROR_SAFE_DENY


def test_plain_string_enum_fails_closed() -> None:
    payload = strong_payload()
    payload = replace(payload, context=replace(payload.context, user_status="ACTIVE"))

    assert evaluate_access(payload).decision == AccessDecision.SYSTEM_ERROR_SAFE_DENY


def test_negative_failed_attempts_fail_closed() -> None:
    payload = strong_payload()
    payload = replace(
        payload,
        context=replace(payload.context, failed_attempts_last_10_minutes=-3),
    )

    assert evaluate_access(payload).decision == AccessDecision.SYSTEM_ERROR_SAFE_DENY


@pytest.mark.parametrize(
    ("grant", "step_up"),
    [(0.0, 0.0), (0.5, 0.7), (1.2, 0.5), (math.nan, 0.5), (0.8, -0.1)],
)
def test_invalid_policy_thresholds_fail_closed(grant: float, step_up: float) -> None:
    payload = strong_payload()
    payload = replace(
        payload,
        policy=replace(payload.policy, grant_threshold=grant, step_up_threshold=step_up),
    )

    assert evaluate_access(payload).decision == AccessDecision.SYSTEM_ERROR_SAFE_DENY


def test_zero_lockdown_limit_fails_closed() -> None:
    payload = strong_payload()
    payload = replace(
        payload,
        policy=replace(payload.policy, max_failed_attempts_before_lockdown=0),
    )

    assert evaluate_access(payload).decision == AccessDecision.SYSTEM_ERROR_SAFE_DENY


def test_spoof_indicators_block_direct_grant() -> None:
    payload = strong_payload()
    payload = replace(
        payload,
        liveness=replace(payload.liveness, spoof_indicators=["screen_moire"]),
    )

    result = evaluate_access(payload)

    assert result.decision != AccessDecision.ACCESS_GRANTED
    assert result.granted is False


def test_untrusted_device_blocks_direct_grant() -> None:
    payload = strong_payload()
    payload = replace(
        payload,
        context=replace(payload.context, device_trust=DeviceTrust.UNTRUSTED),
    )

    result = evaluate_access(payload)

    assert result.decision == AccessDecision.STEP_UP_REQUIRED
    assert result.granted is False


def test_admin_override_flag_does_not_raise_confidence() -> None:
    base = evaluate_access(strong_payload())
    payload = strong_payload()
    payload = replace(payload, context=replace(payload.context, admin_override_active=True))

    assert evaluate_access(payload).final_score == base.final_score


def test_clamp_score_treats_nan_as_zero() -> None:
    assert clamp_score(math.nan) == 0.0
    assert clamp_score(2.0) == 1.0
    assert clamp_score(-1.0) == 0.0


def test_untrusted_device_is_named_in_the_reasons() -> None:
    payload = strong_payload()
    payload = replace(
        payload,
        context=replace(payload.context, device_trust=DeviceTrust.UNTRUSTED),
    )

    result = evaluate_access(payload)

    assert "trusted_device" in result.required_step_up
    assert any("untrusted" in reason for reason in result.reasons)


def test_spoof_indicators_are_reported_once() -> None:
    payload = strong_payload()
    payload = replace(
        payload,
        liveness=replace(payload.liveness, spoof_indicators=["screen_moire"]),
    )

    reasons = evaluate_access(payload).reasons

    assert sum("screen_moire" in reason for reason in reasons) == 1


@pytest.mark.parametrize("part", ["biometric", "liveness", "context", "policy"])
def test_missing_evidence_object_fails_closed(part: str) -> None:
    payload = replace(strong_payload(), **{part: None})

    assert evaluate_access(payload).decision == AccessDecision.SYSTEM_ERROR_SAFE_DENY


def test_non_payload_fails_closed() -> None:
    assert evaluate_access("not a payload").decision == AccessDecision.SYSTEM_ERROR_SAFE_DENY  # type: ignore[arg-type]


def test_unknown_replay_risk_withholds_direct_grant() -> None:
    payload = strong_payload()
    payload = replace(payload, liveness=replace(payload.liveness, replay_risk=ReplayRisk.UNKNOWN))

    result = evaluate_access(payload)

    assert result.decision == AccessDecision.STEP_UP_REQUIRED
    assert "replay_check" in result.required_step_up


def test_unknown_device_withholds_direct_grant() -> None:
    payload = strong_payload()
    payload = replace(payload, context=replace(payload.context, device_trust=DeviceTrust.UNKNOWN))

    result = evaluate_access(payload)

    assert result.decision == AccessDecision.STEP_UP_REQUIRED
    assert "trusted_device" in result.required_step_up


def test_failed_challenge_withholds_direct_grant() -> None:
    payload = strong_payload()
    payload = replace(payload, liveness=replace(payload.liveness, challenge_passed=False))

    result = evaluate_access(payload)

    assert result.granted is False
    assert "liveness_challenge" in result.required_step_up


def test_explicit_liveness_failure_denies_even_when_not_required() -> None:
    payload = strong_payload()
    payload = replace(
        payload,
        liveness=replace(payload.liveness, liveness_passed=False),
        policy=replace(payload.policy, require_liveness=False),
    )

    assert evaluate_access(payload).decision == AccessDecision.ACCESS_DENIED


def test_policy_must_require_an_identity_modality() -> None:
    payload = DecisionInput(
        biometric=BiometricEvidence(gait_score=1.0),
        liveness=strong_payload().liveness,
        context=strong_payload().context,
        policy=DecisionPolicy(require_face=False, require_eye=False, require_voice=False),
    )

    assert evaluate_access(payload).decision == AccessDecision.SYSTEM_ERROR_SAFE_DENY
