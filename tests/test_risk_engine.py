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


def test_access_is_granted_when_evidence_is_strong() -> None:
    payload = DecisionInput(
        biometric=BiometricEvidence(
            face_score=0.94,
            eye_score=0.91,
            voice_score=0.90,
            eye_movement_score=0.88,
        ),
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
            time_policy_allowed=True,
            location_policy_allowed=True,
            failed_attempts_last_10_minutes=0,
        ),
        policy=DecisionPolicy(
            grant_threshold=0.78,
            step_up_threshold=0.55,
            require_face=True,
            require_eye=True,
            require_voice=True,
            require_liveness=True,
            require_eye_movement_for_high_security=True,
            high_security_door=True,
        ),
    )

    result = evaluate_access(payload)

    assert result.decision == AccessDecision.ACCESS_GRANTED
    assert result.granted is True
    assert result.final_score >= 0.78
    assert result.risk_score <= 0.22
    assert "Final confidence meets the access grant threshold." in result.reasons


def test_step_up_is_required_when_voice_is_missing() -> None:
    payload = DecisionInput(
        biometric=BiometricEvidence(
            face_score=0.90,
            eye_score=0.87,
            voice_score=None,
        ),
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
        policy=DecisionPolicy(
            require_face=True,
            require_eye=True,
            require_voice=True,
            require_liveness=True,
        ),
    )

    result = evaluate_access(payload)

    assert result.decision == AccessDecision.STEP_UP_REQUIRED
    assert "voice" in result.required_step_up
    assert result.granted is False


def test_access_is_denied_when_liveness_fails() -> None:
    payload = DecisionInput(
        biometric=BiometricEvidence(
            face_score=0.95,
            eye_score=0.94,
            voice_score=0.93,
        ),
        liveness=LivenessEvidence(
            liveness_passed=False,
            blink_detected=False,
            challenge_passed=False,
            replay_risk=ReplayRisk.LOW,
        ),
        context=ContextEvidence(
            user_status=UserStatus.ACTIVE,
            door_status=DoorStatus.ACTIVE,
            device_trust=DeviceTrust.TRUSTED,
        ),
        policy=DecisionPolicy(
            require_face=True,
            require_eye=True,
            require_voice=True,
            require_liveness=True,
        ),
    )

    result = evaluate_access(payload)

    assert result.decision == AccessDecision.ACCESS_DENIED
    assert result.granted is False
    assert "Liveness verification failed." in result.reasons


def test_lockdown_is_triggered_after_too_many_failed_attempts() -> None:
    payload = DecisionInput(
        biometric=BiometricEvidence(
            face_score=0.92,
            eye_score=0.91,
            voice_score=0.90,
        ),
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
            failed_attempts_last_10_minutes=5,
        ),
        policy=DecisionPolicy(
            max_failed_attempts_before_lockdown=5,
        ),
    )

    result = evaluate_access(payload)

    assert result.decision == AccessDecision.LOCKDOWN_TRIGGERED
    assert result.granted is False
    assert "Too many failed attempts were detected in a short period." in result.reasons


def test_access_is_denied_when_replay_risk_is_high() -> None:
    payload = DecisionInput(
        biometric=BiometricEvidence(
            face_score=0.96,
            eye_score=0.94,
            voice_score=0.92,
        ),
        liveness=LivenessEvidence(
            liveness_passed=True,
            blink_detected=True,
            challenge_passed=True,
            replay_risk=ReplayRisk.HIGH,
        ),
        context=ContextEvidence(
            user_status=UserStatus.ACTIVE,
            door_status=DoorStatus.ACTIVE,
            device_trust=DeviceTrust.TRUSTED,
        ),
        policy=DecisionPolicy(),
    )

    result = evaluate_access(payload)

    assert result.decision == AccessDecision.ACCESS_DENIED
    assert result.granted is False
    assert "Replay risk is high, so the biometric evidence cannot be trusted." in result.reasons


def test_unknown_user_is_not_allowed() -> None:
    payload = DecisionInput(
        biometric=BiometricEvidence(
            face_score=0.98,
            eye_score=0.97,
            voice_score=0.96,
        ),
        liveness=LivenessEvidence(
            liveness_passed=True,
            blink_detected=True,
            challenge_passed=True,
            replay_risk=ReplayRisk.LOW,
        ),
        context=ContextEvidence(
            user_status=UserStatus.UNKNOWN,
            door_status=DoorStatus.ACTIVE,
            device_trust=DeviceTrust.TRUSTED,
        ),
        policy=DecisionPolicy(),
    )

    result = evaluate_access(payload)

    assert result.decision == AccessDecision.USER_NOT_FOUND
    assert result.granted is False


def test_duplicate_biometric_blocks_enrollment() -> None:
    payload = DecisionInput(
        biometric=BiometricEvidence(
            face_score=0.99,
            eye_score=0.98,
            voice_score=0.97,
        ),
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
            duplicate_biometric_detected=True,
        ),
        policy=DecisionPolicy(),
    )

    result = evaluate_access(payload)

    assert result.decision == AccessDecision.BIOMETRIC_DUPLICATE_BLOCKED
    assert result.granted is False


def test_invalid_score_is_rejected() -> None:
    payload = DecisionInput(
        biometric=BiometricEvidence(
            face_score=1.50,
            eye_score=0.90,
            voice_score=0.90,
        ),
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
        policy=DecisionPolicy(),
    )

    try:
        evaluate_access(payload)
    except ValueError as exc:
        assert "face must be between 0 and 1." in str(exc)
    else:
        raise AssertionError("Invalid biometric score was not rejected.")