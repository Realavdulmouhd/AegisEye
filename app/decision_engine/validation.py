from __future__ import annotations

import math
from enum import Enum

from app.decision_engine.evidence import (
    BiometricEvidence,
    ContextEvidence,
    DecisionInput,
    DecisionPolicy,
    LivenessEvidence,
    DeviceTrust,
    DoorStatus,
    ReplayRisk,
    UserStatus,
)


class InvalidEvidenceError(ValueError):
    """Raised when decision input is malformed. The engine turns it into a safe deny."""


def require_unit_interval(name: str, value: object) -> None:
    # bool is a subclass of int, so it has to be excluded explicitly.
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise InvalidEvidenceError(f"{name} must be a number between 0 and 1.")

    if not math.isfinite(value) or value < 0 or value > 1:
        raise InvalidEvidenceError(f"{name} must be between 0 and 1.")


def _require_optional_bool(name: str, value: object) -> None:
    if value is not None and not isinstance(value, bool):
        raise InvalidEvidenceError(f"{name} must be true, false or unknown.")


def _require_bool(name: str, value: object) -> None:
    if not isinstance(value, bool):
        raise InvalidEvidenceError(f"{name} must be true or false.")


def _require_enum(name: str, value: object, enum_type: type[Enum]) -> None:
    if not isinstance(value, enum_type):
        raise InvalidEvidenceError(f"{name} must be a {enum_type.__name__} value.")


def _require_count(name: str, value: object, minimum: int) -> None:
    if isinstance(value, bool) or not isinstance(value, int) or value < minimum:
        raise InvalidEvidenceError(f"{name} must be an integer of at least {minimum}.")


def validate_decision_input(payload: DecisionInput) -> None:
    """
    Checks every field the engine reads.

    Evidence reaches the engine from capture devices and other services, so
    the engine cannot assume it is well formed. A NaN score, for example,
    compares false against every bound and would otherwise slip through range
    checks.
    """

    if not isinstance(payload, DecisionInput):
        raise InvalidEvidenceError("payload must be a DecisionInput.")

    for part, part_type in (
        ("biometric", BiometricEvidence),
        ("liveness", LivenessEvidence),
        ("context", ContextEvidence),
        ("policy", DecisionPolicy),
    ):
        if not isinstance(getattr(payload, part), part_type):
            raise InvalidEvidenceError(f"{part} evidence is missing or malformed.")

    biometric = payload.biometric
    for name in ("face", "eye", "voice", "eye_movement", "fingerprint", "gait"):
        value = getattr(biometric, f"{name}_score")
        if value is not None:
            require_unit_interval(name, value)

    liveness = payload.liveness
    _require_optional_bool("liveness_passed", liveness.liveness_passed)
    _require_optional_bool("blink_detected", liveness.blink_detected)
    _require_optional_bool("challenge_passed", liveness.challenge_passed)
    _require_bool("multi_person_detected", liveness.multi_person_detected)
    _require_enum("replay_risk", liveness.replay_risk, ReplayRisk)

    if not isinstance(liveness.spoof_indicators, (list, tuple)) or not all(
        isinstance(item, str) for item in liveness.spoof_indicators
    ):
        raise InvalidEvidenceError("spoof_indicators must be a list of strings.")

    context = payload.context
    _require_enum("user_status", context.user_status, UserStatus)
    _require_enum("door_status", context.door_status, DoorStatus)
    _require_enum("device_trust", context.device_trust, DeviceTrust)
    _require_bool("time_policy_allowed", context.time_policy_allowed)
    _require_bool("location_policy_allowed", context.location_policy_allowed)
    _require_bool("admin_override_active", context.admin_override_active)
    _require_bool("duplicate_biometric_detected", context.duplicate_biometric_detected)
    _require_count(
        "failed_attempts_last_10_minutes",
        context.failed_attempts_last_10_minutes,
        minimum=0,
    )

    policy = payload.policy
    require_unit_interval("grant_threshold", policy.grant_threshold)
    require_unit_interval("step_up_threshold", policy.step_up_threshold)

    # A zero threshold would let any evidence at all reach a grant.
    if policy.step_up_threshold <= 0:
        raise InvalidEvidenceError("step_up_threshold must be greater than 0.")

    if policy.step_up_threshold > policy.grant_threshold:
        raise InvalidEvidenceError("step_up_threshold cannot exceed grant_threshold.")

    for name in (
        "require_face",
        "require_eye",
        "require_voice",
        "require_liveness",
        "require_eye_movement_for_high_security",
        "high_security_door",
    ):
        _require_bool(name, getattr(policy, name))

    # Gait and fingerprint are supporting evidence only. Without a required
    # face, eye or voice score, one weak modality could reach a grant.
    if not (policy.require_face or policy.require_eye or policy.require_voice):
        raise InvalidEvidenceError("policy must require face, eye or voice evidence.")

    _require_count(
        "max_failed_attempts_before_lockdown",
        policy.max_failed_attempts_before_lockdown,
        minimum=1,
    )
