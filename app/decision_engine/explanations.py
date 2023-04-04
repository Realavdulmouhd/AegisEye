from __future__ import annotations

from app.decision_engine.evidence import DecisionResult


def build_decision_explanation(result: DecisionResult) -> str:
    """
    Builds a readable explanation for demos, logs, dashboard, and defense.

    The decision engine should always be able to explain why it granted,
    denied, escalated, or locked down an attempt.
    """

    if not result.reasons:
        return (
            f"Decision {result.decision.value} was produced with final score "
            f"{result.final_score:.2f} and risk score {result.risk_score:.2f}."
        )

    return (
        f"Decision: {result.decision.value}. "
        f"Final confidence: {result.final_score:.2f}. "
        f"Risk score: {result.risk_score:.2f}. "
        f"Reason: {' '.join(result.reasons)}"
    )