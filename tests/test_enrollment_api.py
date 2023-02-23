from __future__ import annotations

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.database.models.user import User


def enrollment_body(username: str = "api.user", role: str = "EMPLOYEE", vector=None) -> dict:
    return {
        "username": username,
        "full_name": "Synthetic API Identity",
        "role": role,
        "biometrics": [
            {
                "modality": "FACE",
                "model_name": "test-face-vector-v1",
                "quality_score": 0.9,
                "vector": vector if vector is not None else [0.11, 0.42, 0.73, 0.24],
            }
        ],
    }


def user_count(db_session: Session) -> int:
    return db_session.scalar(select(func.count()).select_from(User)) or 0


def test_enrollment_requires_operator_key(client: TestClient, db_session: Session) -> None:
    response = client.post("/api/v1/enrollments", json=enrollment_body())

    assert response.status_code == 401
    assert user_count(db_session) == 0


def test_enrollment_rejects_wrong_operator_key(client: TestClient, db_session: Session) -> None:
    response = client.post(
        "/api/v1/enrollments",
        json=enrollment_body(),
        headers={"X-Operator-Key": "guessed-key"},
    )

    assert response.status_code == 401
    assert user_count(db_session) == 0


def test_enrollment_is_disabled_when_no_operator_key_is_configured(
    client: TestClient,
    db_session: Session,
    operator_headers: dict[str, str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(get_settings(), "operator_api_key_sha256", None)

    response = client.post("/api/v1/enrollments", json=enrollment_body(), headers=operator_headers)

    assert response.status_code == 503
    assert user_count(db_session) == 0


@pytest.mark.parametrize("role", ["OWNER", "ADMIN", "SECURITY_OFFICER", "admin "])
def test_privileged_roles_cannot_be_enrolled_through_the_api(
    client: TestClient,
    db_session: Session,
    operator_headers: dict[str, str],
    role: str,
) -> None:
    response = client.post(
        "/api/v1/enrollments",
        json=enrollment_body(role=role),
        headers=operator_headers,
    )

    assert response.status_code == 403
    assert user_count(db_session) == 0


def test_operator_can_enroll_an_employee(
    client: TestClient,
    db_session: Session,
    operator_headers: dict[str, str],
) -> None:
    response = client.post("/api/v1/enrollments", json=enrollment_body(), headers=operator_headers)

    assert response.status_code == 201
    body = response.json()
    assert body["username"] == "api.user"
    assert body["enrolled_templates"][0]["encrypted"] is True
    assert set(body["enrolled_templates"][0]) == {"modality", "model_name", "quality_score", "encrypted"}
    assert "0.42" not in response.text
    assert user_count(db_session) == 1


def test_duplicate_template_returns_conflict(
    client: TestClient,
    operator_headers: dict[str, str],
) -> None:
    first = client.post("/api/v1/enrollments", json=enrollment_body("first.user"), headers=operator_headers)
    second = client.post("/api/v1/enrollments", json=enrollment_body("second.user"), headers=operator_headers)

    assert first.status_code == 201
    assert second.status_code == 409


def test_duplicate_username_returns_conflict(
    client: TestClient,
    operator_headers: dict[str, str],
) -> None:
    client.post("/api/v1/enrollments", json=enrollment_body("same.user"), headers=operator_headers)
    response = client.post(
        "/api/v1/enrollments",
        json=enrollment_body("same.user", vector=[0.9, 0.8, 0.7]),
        headers=operator_headers,
    )

    assert response.status_code == 409


@pytest.mark.parametrize(
    "vector",
    [[0.1, float("nan"), 0.3], [0.1, float("inf"), 0.3], [0.1] * 5000, [0.1, 0.2]],
)
def test_malformed_vectors_are_rejected(
    client: TestClient,
    db_session: Session,
    operator_headers: dict[str, str],
    vector: list[float],
) -> None:
    # The JSON encoder in httpx refuses NaN, so the body is sent as raw text.
    import json

    body = json.dumps(enrollment_body(vector=vector), allow_nan=True)
    response = client.post(
        "/api/v1/enrollments",
        content=body,
        headers={**operator_headers, "Content-Type": "application/json"},
    )

    assert response.status_code == 422
    assert user_count(db_session) == 0


def test_unknown_modality_is_rejected(client: TestClient, operator_headers: dict[str, str]) -> None:
    body = enrollment_body()
    body["biometrics"][0]["modality"] = "DNA"

    response = client.post("/api/v1/enrollments", json=body, headers=operator_headers)

    assert response.status_code == 422


def test_validation_errors_do_not_echo_submitted_vectors(
    client: TestClient,
    operator_headers: dict[str, str],
) -> None:
    body = enrollment_body(vector=[0.123456, "not-a-number", 0.654321])

    response = client.post("/api/v1/enrollments", json=body, headers=operator_headers)

    assert response.status_code == 422
    assert "0.123456" not in response.text
    assert "not-a-number" not in response.text
    assert response.json()["detail"][0]["loc"] == ["body", "biometrics", 0, "vector", 1]
