from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from app.biometrics.voice.features import ExperimentalVoiceExtractor
from app.biometrics.voice.microphone import AudioConfig, Microphone
from app.biometrics.voice.quality import AudioQuality, VoiceQualityGate


class VoiceCaptureRejected(ValueError):
    pass


@dataclass(frozen=True)
class VoiceCapture:
    vector: list[float]
    quality: AudioQuality
    model_name: str = "experimental-spectral-voice-v1"


class VoicePipeline:
    def __init__(self) -> None:
        self.quality_gate = VoiceQualityGate()
        self.extractor = ExperimentalVoiceExtractor()

    def process(
        self,
        samples: np.ndarray,
        sample_rate: int,
    ) -> VoiceCapture:
        quality = self.quality_gate.assess(
            samples,
            sample_rate,
        )

        if not quality.passed:
            raise VoiceCaptureRejected(
                "; ".join(quality.reasons)
            )

        vector = self.extractor.describe(
            samples,
            sample_rate,
        )

        return VoiceCapture(
            vector=vector,
            quality=quality,
        )

    def capture(
        self,
        config: AudioConfig | None = None,
    ) -> VoiceCapture:
        settings = config or AudioConfig()
        samples = Microphone(settings).record()

        try:
            return self.process(
                samples,
                settings.sample_rate,
            )
        finally:
            samples.fill(0)
