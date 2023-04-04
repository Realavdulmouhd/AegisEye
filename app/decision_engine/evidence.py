from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum


class ReplayRisk(str, Enum):
    LOW = "LOW"
    MEDIUM = "MEDIUM"
    HIGH = "HIGH"
    UNKNOWN = "UNKNOWN"


class DeviceTrust(str, Enum):
    TRUSTED = "TRUSTED"
    LIMITED = "LIMITED"
    UNTRUSTED = "UNTRUSTED"
    UNKNOWN = "UNKNOWN"


class DoorStatus(str, Enum):
    ACTIVE = "ACTIVE"
    LOCKDOWN = "LOCKDOWN"
    MAINTENANCE = "MAINTENANCE"
    DISABLED = "DISABLED"


class UserStatus(str, Enum):
    ACTIVE = "ACTIVE"
    PENDING_ENROLLMENT = "PENDING_ENROLLMENT"
    SUSPENDED = "SUSPENDED"
    REVOKED = "REVOKED"
    UNKNOWN = "UNKNOWN"


class AccessDecision(str, Enum):
    ACCESS_GRANTED = "ACCESS_GRANTED"
    ACCESS_DENIED = "ACCESS_DENIED"
    STEP_UP_REQUIRED = "STEP_UP_REQUIRED"
    LOCKDOWN_TRIGGERED = "LOCKDOWN_TRIGGERED"
    ADMIN_REVIEW_REQUIRED = "ADMIN_REVIEW_REQUIRED"
    USER_NOT_FOUND = "USER_NOT_FOUND"
    BIOMETRIC_DUPLICATE_BLOCKED = "BIOMETRIC_DUPLICATE_BLOCKED"
    SYSTEM_ERROR_SAFE_DENY = "SYSTEM_ERROR_SAFE_DENY"


@dataclass(frozen=True)
class BiometricEvidence:
    """
    Scores produced by biometric modules.

    Every score must be between 0 and 1.

    A score of None means that modality was not captured or not required for
    the current attempt. The decision engine must handle missing evidence
    explicitly instead of pretending it passed.
    """

    face_score: float | None = None
    eye_score: float | None = None
    voice_score: float | None = None
    eye_movement_score: float | None = None
    fingerprint_score: float | None = None
    gait_score: float | None = None

    def available_scores(self) -> dict[str, float]:
        scores = {
            "face": self.face_score,
            "eye": self.eye_score,
            "voice": self.voice_score,
            "eye_movement": self.eye_movement_score,
            "fingerprint": self.fingerprint_score,
            "gait": self.gait_score,
        }

        return {
            name: score
            for name, score in scores.items()
            if score is not None
        }


@dataclass(frozen=True)
class LivenessEvidence:
    """
    Liveness and presentation-attack evidence.

    This module protects the system from static photos, screen replays,
    recorded audio, synthetic media, and suspicious capture conditions.
    """

    liveness_passed: bool | None = None
    blink_detected: bool | None = None
    challenge_passed: bool | None = None
    multi_person_detected: bool = False
    spoof_indicators: list[str] = field(default_factory=list)
    replay_risk: ReplayRisk = ReplayRisk.UNKNOWN


@dataclass(frozen=True)
class ContextEvidence:
    """
    Context and policy evidence.

    Biometrics alone should not decide access. Door state, user state,
    device trust, time policy, and failure history must influence the result.
    """

    user_status: UserStatus = UserStatus.UNKNOWN
    door_status: DoorStatus = DoorStatus.ACTIVE
    device_trust: DeviceTrust = DeviceTrust.UNKNOWN

    time_policy_allowed: bool = True
    location_policy_allowed: bool = True

    failed_attempts_last_10_minutes: int = 0
    admin_override_active: bool = False
    duplicate_biometric_detected: bool = False


@dataclass(frozen=True)
class DecisionPolicy:
    """
    Door-level decision thresholds and requirements.

    grant_threshold:
        Minimum final confidence required for direct access.

    step_up_threshold:
        Minimum confidence required to ask for extra authentication instead
        of denying immediately.
    """

    grant_threshold: float = 0.78
    step_up_threshold: float = 0.55

    require_face: bool = True
    require_eye: bool = False
    require_voice: bool = True
    require_liveness: bool = True

    require_eye_movement_for_high_security: bool = False

    max_failed_attempts_before_lockdown: int = 5
    high_security_door: bool = False


@dataclass(frozen=True)
class DecisionInput:
    """
    Full decision payload passed into the risk engine.
    """

    biometric: BiometricEvidence
    liveness: LivenessEvidence
    context: ContextEvidence
    policy: DecisionPolicy = field(default_factory=DecisionPolicy)


@dataclass(frozen=True)
class DecisionResult:
    """
    Final access decision returned by the engine.

    final_score is not treated as a magic answer. The decision also depends
    on hard security rules and explainable reasons.
    """

    decision: AccessDecision
    final_score: float
    risk_score: float
    reasons: list[str]
    required_step_up: list[str] = field(default_factory=list)
    evidence_summary: dict[str, object] = field(default_factory=dict)

    @property
    def granted(self) -> bool:
        return self.decision == AccessDecision.ACCESS_GRANTED

    @property
    def explanation(self) -> str:
        return " ".join(self.reasons)