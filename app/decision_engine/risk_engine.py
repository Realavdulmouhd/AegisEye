from __future__ import annotations

import math

from app.decision_engine.evidence import (
    BiometricEvidence,
    ContextEvidence,
    DeviceTrust,
    LivenessEvidence,
    ReplayRisk,
)
from app.decision_engine.validation import require_unit_interval


def clamp_score(value: float) -> float:
    # min() and max() return the first argument when compared with NaN, which
    # used to turn a NaN score into full confidence.
    if not math.isfinite(value):
        return 0.0 if math.isnan(value) or value < 0 else 1.0

    return max(0.0, min(1.0, value))


def validate_score(name: str, value: float | None) -> None:
    if value is None:
        return

    require_unit_interval(name, value)


def validate_biometric_scores(evidence: BiometricEvidence) -> None:
    for name, score in evidence.available_scores().items():
        validate_score(name, score)


def weighted_identity_confidence(evidence: BiometricEvidence) -> float:
    """
    Calculates identity confidence from available biometric scores.

    Missing evidence does not receive fake credit. Only available scores are
    weighted. Required missing modalities are handled by the fusion engine.
    """

    validate_biometric_scores(evidence)

    weights = {
        "face": 0.25,
        "eye": 0.20,
        "voice": 0.20,
        "eye_movement": 0.15,
        "fingerprint": 0.10,
        "gait": 0.10,
    }

    scores = evidence.available_scores()

    if not scores:
        return 0.0

    total_weight = sum(weights[name] for name in scores)
    weighted_sum = sum(scores[name] * weights[name] for name in scores)

    return clamp_score(weighted_sum / total_weight)


def liveness_confidence(liveness: LivenessEvidence) -> float:
    """
    Converts liveness evidence into a confidence score.

    Unknown liveness should not be treated as passed. For secure access,
    uncertainty must increase risk.
    """

    score = 0.5

    if liveness.liveness_passed is True:
        score += 0.25
    elif liveness.liveness_passed is False:
        score -= 0.35

    if liveness.blink_detected is True:
        score += 0.10
    elif liveness.blink_detected is False:
        score -= 0.10

    if liveness.challenge_passed is True:
        score += 0.15
    elif liveness.challenge_passed is False:
        score -= 0.25

    if liveness.multi_person_detected:
        score -= 0.30

    if liveness.spoof_indicators:
        score -= min(0.40, 0.15 * len(liveness.spoof_indicators))

    if liveness.replay_risk == ReplayRisk.LOW:
        score += 0.05
    elif liveness.replay_risk == ReplayRisk.MEDIUM:
        score -= 0.15
    elif liveness.replay_risk == ReplayRisk.HIGH:
        score -= 0.45
    elif liveness.replay_risk == ReplayRisk.UNKNOWN:
        score -= 0.05

    return clamp_score(score)


def context_confidence(context: ContextEvidence) -> float:
    """
    Scores contextual trust.

    This does not replace policy checks. Hard policy failures are handled in
    the policy engine before the final decision is made.
    """

    score = 0.75

    if context.device_trust == DeviceTrust.TRUSTED:
        score += 0.15
    elif context.device_trust == DeviceTrust.LIMITED:
        score -= 0.05
    elif context.device_trust == DeviceTrust.UNTRUSTED:
        score -= 0.25
    else:
        score -= 0.10

    if not context.time_policy_allowed:
        score -= 0.40

    if not context.location_policy_allowed:
        score -= 0.40

    if context.failed_attempts_last_10_minutes > 0:
        score -= min(0.35, context.failed_attempts_last_10_minutes * 0.07)

    return clamp_score(score)


def calculate_final_confidence(
    biometric: BiometricEvidence,
    liveness: LivenessEvidence,
    context: ContextEvidence,
) -> float:
    identity = weighted_identity_confidence(biometric)
    live = liveness_confidence(liveness)
    ctx = context_confidence(context)

    return clamp_score(
        identity * 0.55
        + live * 0.30
        + ctx * 0.15
    )


def calculate_risk_score(final_confidence: float) -> float:
    """
    Risk is represented as the inverse of final confidence.

    Higher confidence means lower risk.
    """

    return clamp_score(1.0 - final_confidence)