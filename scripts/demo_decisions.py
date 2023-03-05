"""
Runs named scenarios through the decision engine and prints each decision.

Every input here is synthetic. Nothing is captured, stored or sent to a
door, so the demo is safe to run anywhere. The scores are illustrative
values, not measurements from any biometric model.

    python -m scripts.demo_decisions
    python -m scripts.demo_decisions forged-nan-score untrusted-device
"""

from __future__ import annotations

import argparse
from collections.abc import Callable, Sequence
from dataclasses import replace
from typing import Any

from app.decision_engine import (
    BiometricEvidence,
    ContextEvidence,
    DecisionInput,
    DecisionPolicy,
    DecisionResult,
    DeviceTrust,
    DoorStatus,
    LivenessEvidence,
    ReplayRisk,
    UserStatus,
    evaluate_access,
)
from app.decision_engine.explanations import build_decision_explanation


def _baseline() -> DecisionInput:
    return DecisionInput(
        biometric=BiometricEvidence(face_score=0.94, eye_score=0.91, voice_score=0.90),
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


def _with_biometric(**changes: Any) -> Callable[[], DecisionInput]:
    return lambda: replace(_baseline(), biometric=replace(_baseline().biometric, **changes))


def _with_liveness(**changes: Any) -> Callable[[], DecisionInput]:
    return lambda: replace(_baseline(), liveness=replace(_baseline().liveness, **changes))


def _with_context(**changes: Any) -> Callable[[], DecisionInput]:
    return lambda: replace(_baseline(), context=replace(_baseline().context, **changes))


SCENARIOS: dict[str, Callable[[], DecisionInput]] = {
    "strong-evidence": _baseline,
    "missing-voice": _with_biometric(voice_score=None),
    "failed-liveness": _with_liveness(liveness_passed=False),
    "high-replay-risk": _with_liveness(replay_risk=ReplayRisk.HIGH),
    "spoof-indicator": _with_liveness(spoof_indicators=["screen_moire"]),
    "untrusted-device": _with_context(device_trust=DeviceTrust.UNTRUSTED),
    "door-in-lockdown": _with_context(door_status=DoorStatus.LOCKDOWN),
    "revoked-user": _with_context(user_status=UserStatus.REVOKED),
    "forged-nan-score": _with_biometric(face_score=float("nan")),
}


def run_scenarios(names: Sequence[str]) -> list[DecisionResult]:
    return [evaluate_access(SCENARIOS[name]()) for name in names]


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run synthetic scenarios through the decision engine.")
    parser.add_argument(
        "scenarios",
        nargs="*",
        metavar="scenario",
        help=f"One or more of: {', '.join(SCENARIOS)}. Default: all of them.",
    )
    args = parser.parse_args(argv)

    unknown = [name for name in args.scenarios if name not in SCENARIOS]
    if unknown:
        parser.error(f"unknown scenario: {', '.join(unknown)}")

    names = args.scenarios or list(SCENARIOS)

    for name, result in zip(names, run_scenarios(names), strict=True):
        print(f"[{name}]")
        print(f"  {build_decision_explanation(result)}")
        if result.required_step_up:
            print(f"  Step-up checks: {', '.join(result.required_step_up)}")
        print()

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
