from __future__ import annotations

import cv2
import numpy as np

from app.biometrics.eye.detector import EyeBox
from app.biometrics.face.detector import FaceBox


class ExperimentalFeatureExtractor:
    """
    Produces deterministic image descriptors for pipeline testing.

    These descriptors are not validated identity embeddings and must not
    be used to make physical access decisions.
    """

    @staticmethod
    def _describe(image: np.ndarray) -> list[float]:
        if image is None or image.size == 0:
            raise ValueError("Feature region is empty.")

        gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
        resized = cv2.resize(
            gray,
            (32, 32),
            interpolation=cv2.INTER_AREA,
        )

        normalized = resized.astype(np.float32) / 255.0

        descriptor: np.ndarray = cv2.dct(normalized)[:8, :8].flatten().astype(np.float64)

        norm = float(np.linalg.norm(descriptor))

        if norm <= 1e-8:
            raise ValueError("Feature region has insufficient information.")

        descriptor = descriptor / norm

        return [float(value) for value in descriptor]

    def face(
        self,
        frame: np.ndarray,
        box: FaceBox,
    ) -> list[float]:
        region = frame[
            box.y:box.y + box.height,
            box.x:box.x + box.width,
        ]
        return self._describe(region)

    def eyes(
        self,
        frame: np.ndarray,
        boxes: list[EyeBox],
    ) -> list[float]:
        if len(boxes) != 2:
            raise ValueError("Two eye regions are required.")

        ordered = sorted(boxes, key=lambda box: box.x)
        vectors: list[float] = []

        for box in ordered:
            region = frame[
                box.y:box.y + box.height,
                box.x:box.x + box.width,
            ]
            vectors.extend(self._describe(region))

        return vectors
