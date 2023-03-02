from __future__ import annotations

import numpy as np
import pytest

from app.biometrics.capture import webcam
from app.biometrics.eye.detector import EyeDetector
from app.biometrics.face.detector import DetectionError, FaceBox
from app.database.models.door import Door


def test_door_repr_names_the_door() -> None:
    door = Door(door_code="LAB-1", name="Lab entrance")

    assert "LAB-1" in repr(door)
    assert "Lab entrance" in repr(door)


@pytest.mark.parametrize(
    ("platform", "expected"),
    [("win32", "CAP_DSHOW"), ("linux", "CAP_ANY"), ("darwin", "CAP_ANY")],
)
def test_webcam_backend_matches_platform(platform: str, expected: str) -> None:
    import cv2

    assert webcam.default_backend(platform) == getattr(cv2, expected)


def test_eye_detector_rejects_empty_frame() -> None:
    with pytest.raises(DetectionError):
        EyeDetector().detect(np.empty((0, 0, 3), dtype=np.uint8), FaceBox(0, 0, 10, 10))


def test_eye_detector_returns_nothing_for_a_blank_face_region() -> None:
    frame = np.full((240, 320, 3), 128, dtype=np.uint8)

    assert EyeDetector().detect(frame, FaceBox(60, 40, 160, 160)) == []
