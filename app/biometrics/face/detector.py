from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np


class DetectionError(RuntimeError):
    pass


@dataclass(frozen=True)
class FaceBox:
    x: int
    y: int
    width: int
    height: int

    @property
    def area(self) -> int:
        return self.width * self.height


class FaceDetector:
    def __init__(self) -> None:
        path = Path(cv2.data.haarcascades) / (  # type: ignore[attr-defined]
            "haarcascade_frontalface_default.xml"
        )

        self.classifier = cv2.CascadeClassifier(str(path))

        if self.classifier.empty():
            raise DetectionError("Face detection model could not be loaded.")

    def detect(self, frame: np.ndarray) -> list[FaceBox]:
        if frame is None or frame.size == 0:
            raise DetectionError("Cannot analyze an empty frame.")

        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        gray = cv2.equalizeHist(gray)

        rectangles = self.classifier.detectMultiScale(
            gray,
            scaleFactor=1.1,
            minNeighbors=6,
            minSize=(80, 80),
        )

        faces = [
            FaceBox(int(x), int(y), int(w), int(h))
            for x, y, w, h in rectangles
        ]

        return sorted(faces, key=lambda face: face.area, reverse=True)
