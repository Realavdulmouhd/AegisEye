from __future__ import annotations

import argparse
import sys

import cv2

from app.biometrics.voice.microphone import (
    AudioConfig,
    Microphone,
    MicrophoneError,
)
from app.biometrics.voice.pipeline import (
    VoiceCaptureRejected,
    VoicePipeline,
)


def capture_visual(camera_index: int):
    from app.biometrics.capture.pipeline import CapturePipeline
    from app.biometrics.capture.webcam import (
        CaptureConfig,
        Webcam,
    )

    pipeline = CapturePipeline()

    print("Camera: press SPACE to validate, Q to cancel.")

    try:
        with Webcam(
            CaptureConfig(camera_index=camera_index)
        ) as camera:
            while True:
                frame = camera.read()

                preview = frame.copy()

                cv2.putText(
                    preview,
                    "SPACE: Capture | Q: Cancel",
                    (20, 35),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.7,
                    (255, 255, 255),
                    2,
                )

                cv2.imshow("AegisEye Multi-Modal Capture", preview)

                key = cv2.waitKey(1) & 0xFF

                if key in (ord("q"), 27):
                    raise KeyboardInterrupt

                if key != 32:
                    continue

                try:
                    capture = pipeline.process(frame)
                except ValueError as exc:
                    print(f"Visual quality rejected: {exc}")
                    continue

                print(
                    f"Face/eye capture accepted: "
                    f"quality={capture.quality.score:.3f}"
                )

                return capture
    finally:
        cv2.destroyAllWindows()


def main() -> int:
    parser = argparse.ArgumentParser(
        description="AegisEye experimental voice enrollment"
    )

    parser.add_argument(
        "--mode",
        choices=("validate", "voice", "multimodal"),
        default="validate",
    )
    parser.add_argument("--camera", type=int, default=0)
    parser.add_argument("--device", type=int)
    parser.add_argument("--list-devices", action="store_true")

    args = parser.parse_args()

    if args.list_devices:
        try:
            devices = Microphone.devices()
        except MicrophoneError as exc:
            print(f"Cannot list devices: {exc}", file=sys.stderr)
            return 1
        for index, name in devices:
            print(f"{index}: {name}")
        return 0

    username = None
    full_name = None

    if args.mode != "validate":
        print("Experimental biometric enrollment.")
        print("Templates are not validated for authentication.")

        username = input("Username: ").strip()
        full_name = input("Full name: ").strip()

        if not username or not full_name:
            print("Username and full name are required.")
            return 1

    consent = input(
        "Consent to local microphone capture and "
        "experimental biometric processing? [yes/no]: "
    ).strip().lower()

    if consent != "yes":
        print("Capture cancelled.")
        return 0

    try:
        visual = None

        if args.mode == "multimodal":
            visual = capture_visual(args.camera)

        print("\nSpeak naturally for four seconds.")
        print("Keep a consistent distance from the microphone.")

        input("Press ENTER to begin recording.")

        voice = VoicePipeline().capture(
            AudioConfig(device=args.device)
        )

        print("\nVoice quality accepted.")
        print(f"Score: {voice.quality.score:.4f}")
        print(f"RMS: {voice.quality.rms:.5f}")
        print(f"Speech activity: {voice.quality.active_ratio:.2%}")
        print(f"Feature dimensions: {len(voice.vector)}")

        if args.mode == "validate":
            print("Validation complete. Nothing stored.")
            return 0

        print("\nReady to store encrypted descriptors.")

        consent_to_store = input(
            "Consent to encrypted template storage? [yes/no]: "
        ).strip().lower()

        if consent_to_store != "yes":
            print("Enrollment cancelled.")
            return 0

        from app.database.session import SessionLocal
        from app.schemas.enrollment import (
            EnrollmentRequest,
            PrototypeBiometricVector,
        )
        from app.services.enrollment_service import EnrollmentService

        biometrics = [
            PrototypeBiometricVector(
                modality="VOICE",
                model_name=voice.model_name,
                quality_score=voice.quality.score,
                vector=voice.vector,
            )
        ]

        if visual is not None:
            biometrics.extend(
                [
                    PrototypeBiometricVector(
                        modality="FACE",
                        model_name="experimental-dct-face-v1",
                        quality_score=visual.quality.score,
                        vector=visual.face_vector,
                    ),
                    PrototypeBiometricVector(
                        modality="EYE",
                        model_name="experimental-dct-eye-v1",
                        quality_score=visual.quality.score,
                        vector=visual.eye_vector,
                    ),
                ]
            )

        if username is None or full_name is None:
            print("Username and full name are required.")
            return 1

        request = EnrollmentRequest(
            username=username,
            full_name=full_name,
            role="EMPLOYEE",
            biometrics=biometrics,
        )

        with SessionLocal() as db:
            response = EnrollmentService(db).enroll_user(request)

        print("\nEnrollment completed.")
        print(f"Username: {response.username}")
        print(f"User ID: {response.user_id}")
        print(
            "Protected modalities: "
            + ", ".join(item.modality for item in biometrics)
        )
        return 0

    except KeyboardInterrupt:
        print("\nCapture cancelled.")
        return 130

    except (VoiceCaptureRejected, MicrophoneError) as exc:
        print(f"\nCapture rejected: {exc}", file=sys.stderr)
        return 1

    except Exception as exc:
        print(
            f"\nEnrollment failed: {type(exc).__name__}: {exc}",
            file=sys.stderr,
        )
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
