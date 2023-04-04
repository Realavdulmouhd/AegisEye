from __future__ import annotations

import pytest

from app.decision_engine import AccessDecision
from scripts.demo_decisions import SCENARIOS, main, run_scenarios

EXPECTED = {
    "strong-evidence": AccessDecision.ACCESS_GRANTED,
    "missing-voice": AccessDecision.STEP_UP_REQUIRED,
    "failed-liveness": AccessDecision.ACCESS_DENIED,
    "high-replay-risk": AccessDecision.ACCESS_DENIED,
    "spoof-indicator": AccessDecision.STEP_UP_REQUIRED,
    "untrusted-device": AccessDecision.STEP_UP_REQUIRED,
    "door-in-lockdown": AccessDecision.LOCKDOWN_TRIGGERED,
    "revoked-user": AccessDecision.ACCESS_DENIED,
    "forged-nan-score": AccessDecision.SYSTEM_ERROR_SAFE_DENY,
}


def test_every_scenario_has_an_expected_outcome() -> None:
    assert set(SCENARIOS) == set(EXPECTED)


@pytest.mark.parametrize(("name", "decision"), sorted(EXPECTED.items()))
def test_scenario_outcomes(name: str, decision: AccessDecision) -> None:
    (result,) = run_scenarios([name])

    assert result.decision == decision


def test_only_strong_evidence_is_granted() -> None:
    granted = [name for name, result in zip(SCENARIOS, run_scenarios(list(SCENARIOS)), strict=True) if result.granted]

    assert granted == ["strong-evidence"]


def test_cli_prints_explanations(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["forged-nan-score"]) == 0

    out = capsys.readouterr().out
    assert "SYSTEM_ERROR_SAFE_DENY" in out
    assert "Reason:" in out


def test_cli_rejects_unknown_scenario() -> None:
    with pytest.raises(SystemExit):
        main(["no-such-scenario"])
