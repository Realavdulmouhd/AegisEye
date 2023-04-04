from __future__ import annotations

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


def test_capture_pipeline_rejects_a_frame_without_a_face() -> None:
    from app.biometrics.capture.pipeline import CapturePipeline

    frame = np.full((480, 640, 3), 128, dtype=np.uint8)

    with pytest.raises(ValueError, match="Exactly one face must be visible."):
        CapturePipeline().process(frame)


def test_eye_descriptor_needs_exactly_two_regions_and_has_fixed_shape() -> None:
    from app.biometrics.eye.detector import EyeBox

    rng = np.random.default_rng(5)
    frame = rng.integers(0, 255, size=(200, 200, 3), dtype=np.uint8)
    extractor = ExperimentalFeatureExtractor()
    right, left = EyeBox(120, 50, 40, 30), EyeBox(30, 50, 40, 30)

    vector = extractor.eyes(frame, [right, left])

    assert len(vector) == 128
    assert np.isfinite(vector).all()
    assert vector == extractor.eyes(frame, [left, right])

    with pytest.raises(ValueError):
        extractor.eyes(frame, [left])


def test_flat_region_is_rejected_by_the_descriptor() -> None:
    frame = np.zeros((100, 100, 3), dtype=np.uint8)

    with pytest.raises(ValueError):
        ExperimentalFeatureExtractor().face(frame, FaceBox(10, 10, 50, 50))
