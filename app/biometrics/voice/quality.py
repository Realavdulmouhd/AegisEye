from __future__ import annotations

from dataclasses import dataclass

import numpy as np


@dataclass(frozen=True)
class AudioQuality:
    passed: bool
    score: float
    rms: float
    peak: float
    clipping_ratio: float
    active_ratio: float
    reasons: tuple[str, ...]


class VoiceQualityGate:
    def __init__(
        self,
        minimum_rms: float = 0.012,
        maximum_clipping_ratio: float = 0.02,
        minimum_active_ratio: float = 0.30,
        minimum_duration: float = 2.0,
    ) -> None:
        self.minimum_rms = minimum_rms
        self.maximum_clipping_ratio = maximum_clipping_ratio
        self.minimum_active_ratio = minimum_active_ratio
        self.minimum_duration = minimum_duration

    def assess(
        self,
        samples: np.ndarray,
        sample_rate: int,
    ) -> AudioQuality:
        if sample_rate < 8000 or sample_rate > 48000:
            raise ValueError("Unsupported sample rate.")

        signal = np.asarray(samples)

        if signal.ndim != 1 or signal.size == 0:
            raise ValueError("Expected nonempty mono audio.")

        if not np.isfinite(signal).all():
            raise ValueError("Audio contains nonfinite samples.")

        signal = signal.astype(np.float64, copy=False)
        duration = signal.size / sample_rate

        rms = float(np.sqrt(np.mean(np.square(signal))))
        peak = float(np.max(np.abs(signal)))
        clipping_ratio = float(np.mean(np.abs(signal) >= 0.98))

        frame_length = max(1, round(sample_rate * 0.025))
        frame_count = signal.size // frame_length

        if frame_count:
            frames = signal[
                :frame_count * frame_length
            ].reshape(frame_count, frame_length)

            frame_rms = np.sqrt(
                np.mean(np.square(frames), axis=1)
            )

            active_ratio = float(
                np.mean(frame_rms >= self.minimum_rms)
            )
        else:
            active_ratio = 0.0

        reasons: list[str] = []

        if duration < self.minimum_duration:
            reasons.append("Recording is too short.")

        if rms < self.minimum_rms:
            reasons.append("Speech level is too low.")

        if peak > 1.05:
            reasons.append("Audio samples exceed the expected range.")

        if clipping_ratio > self.maximum_clipping_ratio:
            reasons.append("Recording contains excessive clipping.")

        if active_ratio < self.minimum_active_ratio:
            reasons.append("Insufficient audible speech activity.")

        level_score = min(
            1.0,
            rms / max(self.minimum_rms * 4.0, 1e-8),
        )
        activity_score = min(1.0, active_ratio / 0.70)

        score = 0.5 * level_score + 0.5 * activity_score

        if reasons:
            score = min(score, 0.49)

        return AudioQuality(
            passed=not reasons,
            score=round(float(score), 4),
            rms=round(rms, 5),
            peak=round(peak, 5),
            clipping_ratio=round(clipping_ratio, 5),
            active_ratio=round(active_ratio, 4),
            reasons=tuple(reasons),
        )
