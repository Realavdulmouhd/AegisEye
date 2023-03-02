from __future__ import annotations

import numpy as np


class ExperimentalVoiceExtractor:
    """
    Compact spectral descriptors for enrollment pipeline research.

    This is not a validated speaker identification model.
    """

    def __init__(
        self,
        spectral_bands: int = 16,
        temporal_segments: int = 4,
    ) -> None:
        if spectral_bands < 4 or temporal_segments < 1:
            raise ValueError("Invalid descriptor configuration.")

        self.spectral_bands = spectral_bands
        self.temporal_segments = temporal_segments

    def describe(
        self,
        samples: np.ndarray,
        sample_rate: int,
    ) -> list[float]:
        signal: np.ndarray = np.asarray(samples, dtype=np.float64)

        if signal.ndim != 1 or signal.size < 4096:
            raise ValueError("Audio is too short for feature extraction.")

        if not np.isfinite(signal).all():
            raise ValueError("Audio contains nonfinite samples.")

        if not 8000 <= sample_rate <= 48000:
            raise ValueError("Unsupported sample rate.")

        signal = (signal - np.mean(signal)).astype(np.float64)

        peak = float(np.max(np.abs(signal)))
        if peak < 1e-6:
            raise ValueError("Audio contains no usable signal.")

        signal = signal / peak

        segments = np.array_split(signal, self.temporal_segments)
        descriptor: list[float] = []

        for segment in segments:
            if segment.size < 1024:
                raise ValueError("Audio segment is too short.")

            bands = self._spectral_bands(segment, sample_rate)
            descriptor.extend(bands)

        vector = np.asarray(descriptor, dtype=np.float64)

        if not np.isfinite(vector).all():
            raise ValueError("Invalid voice features.")

        vector -= np.mean(vector)

        norm = float(np.linalg.norm(vector))
        if norm <= 1e-10:
            raise ValueError("Insufficient spectral variation.")

        vector /= norm

        return [float(value) for value in vector]

    def _spectral_bands(
        self,
        segment: np.ndarray,
        sample_rate: int,
    ) -> list[float]:
        window_size = 1024
        hop_size = 512

        frames = np.lib.stride_tricks.sliding_window_view(
            segment,
            window_size,
        )[::hop_size]

        if frames.size == 0:
            raise ValueError("No analysis frames available.")

        window = np.hanning(window_size)

        spectrum = np.abs(
            np.fft.rfft(frames * window, axis=1)
        ) ** 2

        power = np.mean(spectrum, axis=0)
        frequencies = np.fft.rfftfreq(
            window_size,
            d=1.0 / sample_rate,
        )

        upper = min(7000.0, sample_rate * 0.45)
        edges = np.geomspace(
            80.0,
            upper,
            self.spectral_bands + 1,
        )

        values: list[float] = []

        for index in range(self.spectral_bands):
            if index == self.spectral_bands - 1:
                mask = (
                    (frequencies >= edges[index])
                    & (frequencies <= edges[index + 1])
                )
            else:
                mask = (
                    (frequencies >= edges[index])
                    & (frequencies < edges[index + 1])
                )

            energy = float(np.sum(power[mask]))
            values.append(float(np.log1p(energy)))

        return values
