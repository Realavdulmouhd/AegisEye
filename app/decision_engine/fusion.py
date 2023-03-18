from __future__ import annotations

from app.decision_engine.evidence import (
    AccessDecision,
    DecisionInput,
    DecisionResult,
    DeviceTrust,
    ReplayRisk,
)
from app.decision_engine.policy_engine import evaluate_hard_security_rules
from app.decision_engine.risk_engine import (
    calculate_final_confidence,
    calculate_risk_score,
)
from app.decision_engine.validation import InvalidEvidenceError, validate_decision_input


def _missing_required_modalities(payload: DecisionInput) -> list[str]:
    missing: list[str] = []

    if payload.policy.require_face and payload.biometric.face_score is None:
        missing.append("face")

    if payload.policy.require_eye and payload.biometric.eye_score is None:
        missing.append("eye")

    if payload.policy.require_voice and payload.biometric.voice_score is None:
        missing.append("voice")

    if (
        payload.policy.require_eye_movement_for_high_security
        and payload.biometric.eye_movement_score is None
    ):
        missing.append("eye_movement")

    if payload.policy.require_liveness and payload.liveness.liveness_passed is None:
        missing.append("liveness")

    return missing


def _build_evidence_summary(payload: DecisionInput) -> dict[str, object]:
    return {
        "biometric_scores": payload.biometric.available_scores(),
        "liveness": {
            "liveness_passed": payload.liveness.liveness_passed,
            "blink_detected": payload.liveness.blink_detected,
            "challenge_passed": payload.liveness.challenge_passed,
            "multi_person_detected": payload.liveness.multi_person_detected,
            "spoof_indicators": payload.liveness.spoof_indicators,
            "replay_risk": payload.liveness.replay_risk.value,
        },
        "context": {
            "user_status": payload.context.user_status.value,
            "door_status": payload.context.door_status.value,
            "device_trust": payload.context.device_trust.value,
            "time_policy_allowed": payload.context.time_policy_allowed,
            "location_policy_allowed": payload.context.location_policy_allowed,
            "failed_attempts_last_10_minutes": payload.context.failed_attempts_last_10_minutes,
            "admin_override_active": payload.context.admin_override_active,
            "duplicate_biometric_detected": payload.context.duplicate_biometric_detected,
        },
        "policy": {
            "grant_threshold": payload.policy.grant_threshold,
            "step_up_threshold": payload.policy.step_up_threshold,
            "require_face": payload.policy.require_face,
            "require_eye": payload.policy.require_eye,
            "require_voice": payload.policy.require_voice,
            "require_liveness": payload.policy.require_liveness,
            "high_security_door": payload.policy.high_security_door,
            "require_eye_movement_for_high_security": (
                payload.policy.require_eye_movement_for_high_security
            ),
        },
    }


def _safe_deny(reason: str) -> DecisionResult:
    return DecisionResult(
        decision=AccessDecision.SYSTEM_ERROR_SAFE_DENY,
        final_score=0.0,
        risk_score=1.0,
        reasons=[reason],
    )


def _direct_grant_blockers(payload: DecisionInput) -> list[str]:
    """
    Conditions under which a high score is still not enough to open the door.

    Each one returns the step-up check that would resolve it.
    """

    blockers: list[str] = []

    if payload.liveness.spoof_indicators or payload.liveness.challenge_passed is not True:
        blockers.append("liveness_challenge")

    if payload.liveness.replay_risk == ReplayRisk.UNKNOWN:
        blockers.append("replay_check")

    if payload.context.device_trust != DeviceTrust.TRUSTED:
        blockers.append("trusted_device")

    return blockers


def evaluate_access(payload: DecisionInput) -> DecisionResult:
    """
    Produces the final AegisEye access decision.

    The engine follows this order:

    1. Validate every input field. Malformed input is a safe deny.
    2. Evaluate hard security rules.
    3. Check required missing evidence.
    4. Calculate final confidence and risk.
    5. Decide grant, step-up, deny, or admin review.
    6. Return an explainable decision object.

    The function never raises. Any unexpected error becomes
    SYSTEM_ERROR_SAFE_DENY so that a caller cannot fail open by mishandling
    an exception.
    """

    try:
        validate_decision_input(payload)
    except InvalidEvidenceError as exc:
        return _safe_deny(f"Decision input was rejected: {exc}")
    except Exception:  # noqa: BLE001 - a payload of the wrong shape must fail closed
        return _safe_deny("Decision input was rejected: it is not a complete DecisionInput.")

    try:
        return _evaluate_valid_input(payload)
    except Exception:  # noqa: BLE001 - the engine must fail closed on any error
        return _safe_deny("The decision engine failed while evaluating the evidence.")


def _evaluate_valid_input(payload: DecisionInput) -> DecisionResult:
    evidence_summary = _build_evidence_summary(payload)

    hard_decision, hard_reasons = evaluate_hard_security_rules(
        context=payload.context,
        liveness=payload.liveness,
        policy=payload.policy,
    )

    if hard_decision is not None:
        return DecisionResult(
            decision=hard_decision,
            final_score=0.0,
            risk_score=1.0,
            reasons=hard_reasons,
            evidence_summary=evidence_summary,
        )

    missing = _missing_required_modalities(payload)

    if missing:
        return DecisionResult(
            decision=AccessDecision.STEP_UP_REQUIRED,
            final_score=0.0,
            risk_score=1.0,
            reasons=[
                "Required authentication evidence is missing: "
                + ", ".join(missing)
                + "."
            ],
            required_step_up=missing,
            evidence_summary=evidence_summary,
        )

    final_score = calculate_final_confidence(
        biometric=payload.biometric,
        liveness=payload.liveness,
        context=payload.context,
    )
    risk_score = calculate_risk_score(final_score)

    reasons = [
        "Identity, liveness, context, and policy evidence were evaluated.",
        *hard_reasons,
    ]

    if payload.liveness.replay_risk == ReplayRisk.MEDIUM:
        reasons.append("Replay risk is medium, which lowers liveness confidence.")

    if payload.liveness.spoof_indicators:
        reasons.append(
            "Possible spoofing indicators were observed: "
            + ", ".join(sorted(payload.liveness.spoof_indicators))
            + "."
        )

    blockers = _direct_grant_blockers(payload)

    if final_score >= payload.policy.grant_threshold and blockers:
        reasons.append(
            "Final confidence meets the grant threshold, but direct access is "
            "withheld until the step-up checks pass."
        )

        return DecisionResult(
            decision=AccessDecision.STEP_UP_REQUIRED,
            final_score=final_score,
            risk_score=risk_score,
            reasons=reasons,
            required_step_up=blockers,
            evidence_summary=evidence_summary,
        )

    if final_score >= payload.policy.grant_threshold:
        reasons.append("Final confidence meets the access grant threshold.")

        return DecisionResult(
            decision=AccessDecision.ACCESS_GRANTED,
            final_score=final_score,
            risk_score=risk_score,
            reasons=reasons,
            evidence_summary=evidence_summary,
        )

    if final_score >= payload.policy.step_up_threshold:
        step_up = []

        if payload.biometric.eye_movement_score is None:
            step_up.append("eye_movement")

        if payload.biometric.voice_score is None:
            step_up.append("voice")

        if payload.liveness.challenge_passed is not True:
            step_up.append("liveness_challenge")

        if not step_up:
            step_up.append("admin_review")

        reasons.append("Final confidence is not enough for direct access, but it is enough for step-up authentication.")

        return DecisionResult(
            decision=AccessDecision.STEP_UP_REQUIRED,
            final_score=final_score,
            risk_score=risk_score,
            reasons=reasons,
            required_step_up=step_up,
            evidence_summary=evidence_summary,
        )

    if payload.policy.high_security_door:
        reasons.append("Final confidence is too weak for a high-security door.")

        return DecisionResult(
            decision=AccessDecision.ADMIN_REVIEW_REQUIRED,
            final_score=final_score,
            risk_score=risk_score,
            reasons=reasons,
            evidence_summary=evidence_summary,
        )

    reasons.append("Final confidence is below the minimum step-up threshold.")

    return DecisionResult(
        decision=AccessDecision.ACCESS_DENIED,
        final_score=final_score,
        risk_score=risk_score,
        reasons=reasons,
        evidence_summary=evidence_summary,
    )