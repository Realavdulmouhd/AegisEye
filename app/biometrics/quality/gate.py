from __future__ import annotations

from dataclasses import dataclass

import cv2
import numpy as np

from app.biometrics.face.detector import FaceBox


@dataclass(frozen=True)
class QualityResult:
    passed: bool
    score: float
    brightness: float
    sharpness: float
    face_ratio: float
    reasons: tuple[str, ...]


class QualityGate:
    def __init__(
        self,
        minimum_brightness: float = 55.0,
        maximum_brightness: float = 210.0,
        minimum_sharpness: float = 60.0,
        minimum_face_ratio: float = 0.035,
    ) -> None:
        self.minimum_brightness = minimum_brightness
        self.maximum_brightness = maximum_brightness
        self.minimum_sharpness = minimum_sharpness
        self.minimum_face_ratio = minimum_face_ratio

    def assess(
        self,
        frame: np.ndarray,
        faces: list[FaceBox],
        eye_count: int,
    ) -> QualityResult:
        if frame is None or frame.size == 0:
            raise ValueError("Cannot assess an empty frame.")

        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)

        brightness = float(np.mean(gray))
        sharpness = float(cv2.Laplacian(gray, cv2.CV_64F).var())

        frame_area = frame.shape[0] * frame.shape[1]
        face_ratio = (
            faces[0].area / frame_area
            if len(faces) == 1
            else 0.0
        )

        reasons: list[str] = []

        if len(faces) != 1:
            reasons.append("Exactly one face must be visible.")

        if brightness < self.minimum_brightness:
            reasons.append("Lighting is too dark.")
        elif brightness > self.maximum_brightness:
            reasons.append("Lighting is too bright.")

        if sharpness < self.minimum_sharpness:
            reasons.append("Image is insufficiently sharp.")

        if face_ratio < self.minimum_face_ratio:
            reasons.append("Face is too small in the frame.")

        if eye_count != 2:
            reasons.append("Both eyes must be clearly detected.")

        score = 1.0

        if reasons:
            score = max(0.0, 1.0 - 0.2 * len(reasons))

        return QualityResult(
            passed=not reasons,
            score=round(score, 3),
            brightness=round(brightness, 2),
            sharpness=round(sharpness, 2),
            face_ratio=round(face_ratio, 4),
            reasons=tuple(reasons),
        )
