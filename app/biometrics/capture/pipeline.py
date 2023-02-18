from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from app.biometrics.capture.features import ExperimentalFeatureExtractor
from app.biometrics.eye.detector import EyeDetector
from app.biometrics.face.detector import FaceDetector
from app.biometrics.quality.gate import QualityGate, QualityResult


@dataclass(frozen=True)
class EnrollmentCapture:
    face_vector: list[float]
    eye_vector: list[float]
    quality: QualityResult


class CapturePipeline:
    def __init__(self) -> None:
        self.face_detector = FaceDetector()
        self.eye_detector = EyeDetector()
        self.quality_gate = QualityGate()
        self.extractor = ExperimentalFeatureExtractor()

    def process(self, frame: np.ndarray) -> EnrollmentCapture:
        faces = self.face_detector.detect(frame)

        eyes = (
            self.eye_detector.detect(frame, faces[0])
            if len(faces) == 1
            else []
        )

        quality = self.quality_gate.assess(
            frame,
            faces,
            len(eyes),
        )

        if not quality.passed:
            raise ValueError("; ".join(quality.reasons))

        return EnrollmentCapture(
            face_vector=self.extractor.face(frame, faces[0]),
            eye_vector=self.extractor.eyes(frame, eyes),
            quality=quality,
        )
