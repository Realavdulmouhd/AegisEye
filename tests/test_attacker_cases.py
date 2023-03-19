"""Brute force, concurrency and failing hardware, all with synthetic data and fakes."""

from __future__ import annotations

import threading
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import sessionmaker

from app.api.security import FailedAttemptLimiter, operator_limiter
from app.biometrics.capture import webcam as webcam_module
from app.biometrics.capture.webcam import CaptureConfig, CaptureError, Webcam
from app.biometrics.face import detector as face_module
from app.biometrics.face.detector import DetectionError, FaceDetector
from app.biometrics.voice import microphone as microphone_module
from app.biometrics.voice.microphone import AudioConfig, Microphone, MicrophoneError
from app.database import models  # noqa: F401
from app.database.base import Base
from app.database.models.biometric_template import BiometricTemplate
from app.database.models.user import User
from app.schemas.enrollment import EnrollmentRequest, PrototypeBiometricVector
from app.services.enrollment_service import EnrollmentError, EnrollmentService


class FakeClock:
    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now


def test_limiter_blocks_after_repeated_failures_and_recovers() -> None:
    clock = FakeClock()
    limiter = FailedAttemptLimiter(max_failures=3, window_seconds=60, clock=clock)

    for _ in range(3):
        assert not limiter.is_blocked("10.0.0.1")
        limiter.record_failure("10.0.0.1")

    assert limiter.is_blocked("10.0.0.1")
    assert not limiter.is_blocked("10.0.0.2")

    clock.now += 61
    assert not limiter.is_blocked("10.0.0.1")


def test_limiter_success_clears_failures() -> None:
    limiter = FailedAttemptLimiter(max_failures=2, window_seconds=60, clock=FakeClock())
    limiter.record_failure("client")
    limiter.reset("client")
    limiter.record_failure("client")

    assert not limiter.is_blocked("client")


def test_api_returns_429_after_repeated_bad_keys(
    client: TestClient,
    operator_headers: dict[str, str],
) -> None:
    operator_limiter.clear()
    body = {"reason": "Access withdrawn"}
    try:
        statuses = [
            client.post("/api/v1/users/x.user/revoke", json=body, headers={"X-Operator-Key": "wrong"}).status_code
            for _ in range(operator_limiter.max_failures + 1)
        ]
        # Even the correct key is refused while the client is blocked.
        blocked = client.post("/api/v1/users/x.user/revoke", json=body, headers=operator_headers)
    finally:
        operator_limiter.clear()

    assert statuses[:-1] == [401] * operator_limiter.max_failures
    assert statuses[-1] == 429
    assert blocked.status_code == 429


def test_concurrent_enrollment_of_one_template_stores_it_once(tmp_path: Path) -> None:
    engine = create_engine(
        f"sqlite+pysqlite:///{tmp_path / 'race.db'}",
        connect_args={"check_same_thread": False, "timeout": 30},
    )
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    barrier = threading.Barrier(4)
    outcomes: list[str] = []
    lock = threading.Lock()

    def enroll(index: int) -> None:
        request = EnrollmentRequest(
            username=f"racer.{index}",
            full_name="Synthetic Racer",
            biometrics=[PrototypeBiometricVector(modality="FACE", quality_score=0.9, vector=[0.5, 0.25, 0.125])],
        )
        barrier.wait()
        with factory() as session:
            try:
                EnrollmentService(session).enroll_user(request)
                result = "enrolled"
            except EnrollmentError:
                result = "rejected"
        with lock:
            outcomes.append(result)

    threads = [threading.Thread(target=enroll, args=(n,)) for n in range(4)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    with factory() as session:
        templates = session.scalar(select(func.count()).select_from(BiometricTemplate))
        users = session.scalar(select(func.count()).select_from(User))
    engine.dispose()

    assert sorted(outcomes) == ["enrolled", "rejected", "rejected", "rejected"]
    assert templates == 1
    assert users == 1


def test_unavailable_camera_raises_capture_error(monkeypatch: pytest.MonkeyPatch) -> None:
    class ClosedCamera:
        released = False

        def __init__(self, *_: object) -> None:
            pass

        def isOpened(self) -> bool:  # noqa: N802 - OpenCV method name
            return False

        def release(self) -> None:
            ClosedCamera.released = True

    monkeypatch.setattr(webcam_module.cv2, "VideoCapture", ClosedCamera)

    with pytest.raises(CaptureError), Webcam(CaptureConfig(camera_index=7)):
        pass

    assert ClosedCamera.released


def test_camera_returning_no_frame_raises_and_releases(monkeypatch: pytest.MonkeyPatch) -> None:
    class BrokenCamera:
        released = False

        def __init__(self, *_: object) -> None:
            pass

        def isOpened(self) -> bool:  # noqa: N802
            return True

        def set(self, *_: object) -> bool:
            return True

        def read(self) -> tuple[bool, None]:
            return False, None

        def release(self) -> None:
            BrokenCamera.released = True

    monkeypatch.setattr(webcam_module.cv2, "VideoCapture", BrokenCamera)

    with pytest.raises(CaptureError), Webcam(CaptureConfig()) as camera:
        camera.read()

    assert BrokenCamera.released


class _FakePortAudioError(Exception):
    pass


def _fake_sounddevice(**functions: object) -> SimpleNamespace:
    return SimpleNamespace(PortAudioError=_FakePortAudioError, **functions)


def test_missing_microphone_raises_microphone_error(monkeypatch: pytest.MonkeyPatch) -> None:
    def no_device(**_: object) -> None:
        raise _FakePortAudioError("no input device")

    fake = _fake_sounddevice(check_input_settings=no_device)
    monkeypatch.setattr(microphone_module, "_sounddevice", lambda: fake)

    with pytest.raises(MicrophoneError):
        Microphone(AudioConfig()).record()


def test_truncated_recording_is_rejected(monkeypatch: pytest.MonkeyPatch) -> None:
    fake = _fake_sounddevice(
        check_input_settings=lambda **_: None,
        rec=lambda *_, **__: np.zeros((10, 1), dtype=np.float32),
    )
    monkeypatch.setattr(microphone_module, "_sounddevice", lambda: fake)

    with pytest.raises(MicrophoneError):
        Microphone(AudioConfig()).record()


def test_audio_library_that_cannot_start_raises_microphone_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import builtins

    real_import = builtins.__import__

    def failing_import(name: str, *args: object, **kwargs: object) -> object:
        if name == "sounddevice":
            raise OSError("PortAudio library not found")
        return real_import(name, *args, **kwargs)  # type: ignore[arg-type]

    monkeypatch.setattr(builtins, "__import__", failing_import)

    with pytest.raises(MicrophoneError):
        Microphone(AudioConfig()).record()


def test_missing_detector_model_raises_detection_error(monkeypatch: pytest.MonkeyPatch) -> None:
    class EmptyClassifier:
        def __init__(self, *_: object) -> None:
            pass

        def empty(self) -> bool:
            return True

    monkeypatch.setattr(face_module.cv2, "CascadeClassifier", EmptyClassifier)

    with pytest.raises(DetectionError):
        FaceDetector()
