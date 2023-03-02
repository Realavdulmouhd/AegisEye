from __future__ import annotations

from app.core.config import get_settings
from app.database.models.biometric_template import BiometricTemplate
from app.database.models.user import User
from app.database.session import SessionLocal
from app.schemas.enrollment import EnrollmentRequest, PrototypeBiometricVector
from app.services.enrollment_service import EnrollmentService


def main() -> int:
    # This script deletes and recreates a user. It is for local demos only.
    if get_settings().app_env == "production":
        print("Refusing to seed demo data when APP_ENV is production.")
        return 1

    request = EnrollmentRequest(
        username="demo.employee",
        full_name="Demo Employee",
        role="EMPLOYEE",
        biometrics=[
            PrototypeBiometricVector(
                modality="FACE",
                model_name="prototype-face-vector-v1",
                quality_score=0.93,
                vector=[0.12, 0.44, 0.71, 0.28, 0.90, 0.36],
            ),
            PrototypeBiometricVector(
                modality="EYE",
                model_name="prototype-eye-vector-v1",
                quality_score=0.89,
                vector=[0.21, 0.37, 0.62, 0.48, 0.83, 0.19],
            ),
            PrototypeBiometricVector(
                modality="VOICE",
                model_name="prototype-voice-vector-v1",
                quality_score=0.87,
                vector=[0.18, 0.29, 0.77, 0.55, 0.41, 0.66],
            ),
        ],
    )

    with SessionLocal() as db:
        existing_user = db.query(User).filter(User.username == request.username).first()

        if existing_user is not None:
            db.query(BiometricTemplate).filter(
                BiometricTemplate.user_id == existing_user.id
            ).delete()
            db.delete(existing_user)
            db.commit()

        service = EnrollmentService(db)
        response = service.enroll_user(request)

        print("Demo enrollment completed.")
        print(f"User ID: {response.user_id}")
        print(f"Username: {response.username}")
        print(f"Status: {response.status}")
        print("Templates:")
        for template in response.enrolled_templates:
            print(
                f"  - {template.modality} | {template.model_name} | "
                f"quality={template.quality_score} | encrypted={template.encrypted}"
            )

    return 0


if __name__ == "__main__":
    raise SystemExit(main())