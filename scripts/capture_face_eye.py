from __future__ import annotations

import argparse
import getpass
import sys

import cv2

from app.biometrics.capture.pipeline import CapturePipeline
from app.biometrics.capture.webcam import CaptureConfig, Webcam


def main() -> int:
    parser = argparse.ArgumentParser(
        description="AegisEye webcam enrollment prototype"
    )
    parser.add_argument("--camera", type=int, default=0)
    parser.add_argument("--enroll", action="store_true")
    args = parser.parse_args()

    pipeline = CapturePipeline()

    print("AegisEye capture ready.")
    print("Press SPACE to validate the current frame.")
    print("Press Q or ESC to exit.")
    print("Raw frames will not be written to disk.")

    try:
        with Webcam(CaptureConfig(camera_index=args.camera)) as webcam:
            while True:
                frame = webcam.read()

                cv2.putText(
                    frame,
                    "SPACE: Validate | Q: Quit",
                    (20, 35),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.7,
                    (255, 255, 255),
                    2,
                )

                cv2.imshow("AegisEye Enrollment Capture", frame)

                key = cv2.waitKey(1) & 0xFF

                if key in (ord("q"), 27):
                    return 0

                if key != 32:
                    continue

                try:
                    capture = pipeline.process(frame)
                except ValueError as exc:
                    print(f"Quality rejected: {exc}")
                    continue

                print("Capture accepted.")
                print(f"Quality score: {capture.quality.score:.3f}")
                print(f"Face descriptor: {len(capture.face_vector)} values")
                print(f"Eye descriptor: {len(capture.eye_vector)} values")

                if not args.enroll:
                    print("Validation complete. No enrollment was written.")
                    return 0

                cv2.destroyAllWindows()

                from app.database.session import SessionLocal
                from app.schemas.enrollment import (
                    EnrollmentRequest,
                    PrototypeBiometricVector,
                )
                from app.services.enrollment_service import EnrollmentService

                username = input("Username: ").strip()
                full_name = input("Full name: ").strip()

                if not username or not full_name:
                    print("Enrollment cancelled: identity fields are required.")
                    return 1

                confirmation = input(
                    "Consent to store encrypted experimental descriptors? [yes/no]: "
                ).strip().lower()

                if confirmation != "yes":
                    print("Enrollment cancelled.")
                    return 0

                request = EnrollmentRequest(
                    username=username,
                    full_name=full_name,
                    role="EMPLOYEE",
                    biometrics=[
                        PrototypeBiometricVector(
                            modality="FACE",
                            model_name="experimental-dct-face-v1",
                            quality_score=capture.quality.score,
                            vector=capture.face_vector,
                        ),
                        PrototypeBiometricVector(
                            modality="EYE",
                            model_name="experimental-dct-eye-v1",
                            quality_score=capture.quality.score,
                            vector=capture.eye_vector,
                        ),
                    ],
                )

                with SessionLocal() as db:
                    response = EnrollmentService(db).enroll_user(request)

                print(f"Enrollment stored: {response.username}")
                print(f"User ID: {response.user_id}")
                print("Protected modalities: FACE, EYE")
                return 0

    except (RuntimeError, ValueError, OSError) as exc:
        print(f"Capture failed: {exc}", file=sys.stderr)
        return 1
    except Exception as exc:
        print(
            f"Enrollment failed: {type(exc).__name__}: {exc}",
            file=sys.stderr,
        )
        return 1
    finally:
        cv2.destroyAllWindows()


if __name__ == "__main__":
    raise SystemExit(main())
