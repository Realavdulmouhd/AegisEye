from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np

from app.biometrics.face.detector import DetectionError, FaceBox


@dataclass(frozen=True)
class EyeBox:
    x: int
    y: int
    width: int
    height: int


class EyeDetector:
    def __init__(self) -> None:
        path = Path(cv2.data.haarcascades) / (  # type: ignore[attr-defined]
            "haarcascade_eye_tree_eyeglasses.xml"
        )

        self.classifier = cv2.CascadeClassifier(str(path))

        if self.classifier.empty():
            raise DetectionError("Eye detection model could not be loaded.")

    def detect(
        self,
        frame: np.ndarray,
        face: FaceBox,
    ) -> list[EyeBox]:
        if frame is None or frame.size == 0:
            raise DetectionError("Cannot analyze an empty frame.")

        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)

        upper_height = max(1, int(face.height * 0.60))

        roi = gray[
            face.y:face.y + upper_height,
            face.x:face.x + face.width,
        ]

        if roi.size == 0:
            return []

        rectangles = self.classifier.detectMultiScale(
            roi,
            scaleFactor=1.08,
            minNeighbors=5,
            minSize=(15, 15),
        )

        candidates = [
            EyeBox(
                face.x + int(x),
                face.y + int(y),
                int(w),
                int(h),
            )
            for x, y, w, h in rectangles
        ]

        midpoint = face.x + face.width / 2
        left = [
            eye for eye in candidates
            if eye.x + eye.width / 2 < midpoint
        ]
        right = [
            eye for eye in candidates
            if eye.x + eye.width / 2 >= midpoint
        ]

        if not left or not right:
            return []

        left_eye = max(left, key=lambda eye: eye.width * eye.height)
        right_eye = max(right, key=lambda eye: eye.width * eye.height)

        return [left_eye, right_eye]
