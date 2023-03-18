from __future__ import annotations

from app.decision_engine.evidence import (
    AccessDecision,
    ContextEvidence,
    DecisionPolicy,
    DeviceTrust,
    DoorStatus,
    LivenessEvidence,
    ReplayRisk,
    UserStatus,
)


def evaluate_hard_security_rules(
    context: ContextEvidence,
    liveness: LivenessEvidence,
    policy: DecisionPolicy,
) -> tuple[AccessDecision | None, list[str]]:
    """
    Evaluates rules that can override normal scoring.

    These rules exist because a simple weighted average is not safe enough for
    biometric access control.
    """

    reasons: list[str] = []

    if context.duplicate_biometric_detected:
        return (
            AccessDecision.BIOMETRIC_DUPLICATE_BLOCKED,
            ["Duplicate biometric identity was detected during enrollment."],
        )

    if context.door_status == DoorStatus.LOCKDOWN:
        return (
            AccessDecision.LOCKDOWN_TRIGGERED,
            ["The protected door is currently in lockdown mode."],
        )

    if context.door_status in {DoorStatus.MAINTENANCE, DoorStatus.DISABLED}:
        return (
            AccessDecision.ACCESS_DENIED,
            ["The protected door is not available for authentication."],
        )

    if context.user_status == UserStatus.UNKNOWN:
        return (
            AccessDecision.USER_NOT_FOUND,
            ["No active identity profile was found for this authentication attempt."],
        )

    if context.user_status in {
        UserStatus.PENDING_ENROLLMENT,
        UserStatus.SUSPENDED,
        UserStatus.REVOKED,
    }:
        return (
            AccessDecision.ACCESS_DENIED,
            [f"User status is {context.user_status.value}, so access cannot be granted."],
        )

    if not context.time_policy_allowed:
        return (
            AccessDecision.ACCESS_DENIED,
            ["The current time is outside the allowed access policy."],
        )

    if not context.location_policy_allowed:
        return (
            AccessDecision.ACCESS_DENIED,
            ["The location policy rejected this access attempt."],
        )

    if context.failed_attempts_last_10_minutes >= policy.max_failed_attempts_before_lockdown:
        return (
            AccessDecision.LOCKDOWN_TRIGGERED,
            ["Too many failed attempts were detected in a short period."],
        )

    if liveness.multi_person_detected:
        return (
            AccessDecision.ACCESS_DENIED,
            ["Multiple people were detected in the capture area."],
        )

    if liveness.replay_risk == ReplayRisk.HIGH:
        return (
            AccessDecision.ACCESS_DENIED,
            ["Replay risk is high, so the biometric evidence cannot be trusted."],
        )

    # Spoof indicators are not a hard deny on their own. The fusion step
    # reports them and withholds a direct grant.

    # An explicit liveness failure is evidence of an attack, so it denies
    # whether or not the policy requires liveness.
    if liveness.liveness_passed is False:
        return (
            AccessDecision.ACCESS_DENIED,
            ["Liveness verification failed."],
        )

    if context.device_trust == DeviceTrust.UNTRUSTED:
        reasons.append("The capture device is untrusted, so stronger evidence is required.")

    return None, reasons