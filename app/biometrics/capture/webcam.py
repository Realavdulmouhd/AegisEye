from __future__ import annotations

import sys
from dataclasses import dataclass

import cv2
import numpy as np


class CaptureError(RuntimeError):
    pass


def default_backend(platform: str = sys.platform) -> int:
    # DirectShow opens Windows webcams quickly and reliably. Other platforms
    # let OpenCV choose (V4L2 on Linux, AVFoundation on macOS).
    return cv2.CAP_DSHOW if platform == "win32" else cv2.CAP_ANY


@dataclass(frozen=True)
class CaptureConfig:
    camera_index: int = 0
    width: int = 1280
    height: int = 720


class Webcam:
    def __init__(self, config: CaptureConfig) -> None:
        self.config = config
        self.device: cv2.VideoCapture | None = None

    def __enter__(self) -> Webcam:
        self.device = cv2.VideoCapture(
            self.config.camera_index,
            default_backend(),
        )

        if not self.device.isOpened():
            self.device.release()
            self.device = None
            raise CaptureError("Unable to open the selected camera.")

        self.device.set(cv2.CAP_PROP_FRAME_WIDTH, self.config.width)
        self.device.set(cv2.CAP_PROP_FRAME_HEIGHT, self.config.height)
        return self

    def read(self) -> np.ndarray:
        if self.device is None:
            raise CaptureError("Camera is not open.")

        ok, frame = self.device.read()

        if not ok or frame is None or frame.size == 0:
            raise CaptureError("Camera returned an invalid frame.")

        return frame

    def __exit__(self, *_: object) -> None:
        if self.device is not None:
            self.device.release()
            self.device = None
