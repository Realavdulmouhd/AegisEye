from __future__ import annotations

import cv2
import numpy as np
import pytest

from app.biometrics.capture.features import ExperimentalFeatureExtractor
from app.biometrics.face.detector import FaceBox
from app.biometrics.quality.gate import QualityGate


def test_empty_frame_is_rejected() -> None:
    with pytest.raises(ValueError):
        QualityGate().assess(
            np.empty((0, 0, 3), dtype=np.uint8),
            [],
            0,
        )


def test_no_face_is_rejected() -> None:
    frame = np.full((480, 640, 3), 125, dtype=np.uint8)

    result = QualityGate().assess(frame, [], 0)

    assert not result.passed
    assert "Exactly one face must be visible." in result.reasons


def test_multiple_faces_are_rejected() -> None:
    frame = np.full((480, 640, 3), 125, dtype=np.uint8)
    faces = [
        FaceBox(50, 50, 150, 150),
        FaceBox(300, 50, 150, 150),
    ]

    result = QualityGate().assess(frame, faces, 2)

    assert not result.passed


def test_dark_frame_is_rejected() -> None:
    frame = np.full((480, 640, 3), 10, dtype=np.uint8)

    result = QualityGate().assess(
        frame,
        [FaceBox(100, 100, 200, 200)],
        2,
    )

    assert "Lighting is too dark." in result.reasons


def test_blurred_frame_is_rejected() -> None:
    frame = np.full((480, 640, 3), 125, dtype=np.uint8)

    result = QualityGate().assess(
        frame,
        [FaceBox(100, 100, 200, 200)],
        2,
    )

    assert "Image is insufficiently sharp." in result.reasons


def test_missing_eye_is_rejected() -> None:
    rng = np.random.default_rng(7)
    frame = rng.integers(
        80,
        180,
        size=(480, 640, 3),
        dtype=np.uint8,
    )

    result = QualityGate().assess(
        frame,
        [FaceBox(100, 100, 200, 200)],
        1,
    )

    assert "Both eyes must be clearly detected." in result.reasons


def test_valid_quality_metrics_pass() -> None:
    rng = np.random.default_rng(9)
    frame = rng.integers(
        80,
        180,
        size=(480, 640, 3),
        dtype=np.uint8,
    )

    result = QualityGate().assess(
        frame,
        [FaceBox(100, 100, 200, 200)],
        2,
    )

    assert result.passed
    assert result.score == 1.0


def test_experimental_descriptor_is_deterministic() -> None:
    rng = np.random.default_rng(11)
    frame = rng.integers(
        0,
        255,
        size=(240, 240, 3),
        dtype=np.uint8,
    )

    extractor = ExperimentalFeatureExtractor()
    box = FaceBox(20, 20, 160, 160)

    first = extractor.face(frame, box)
    second = extractor.face(frame, box)

    assert len(first) == 64
    assert first == second
    assert np.isfinite(first).all()
