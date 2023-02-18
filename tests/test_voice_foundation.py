from __future__ import annotations

import numpy as np
import pytest

from app.biometrics.voice.features import ExperimentalVoiceExtractor
from app.biometrics.voice.microphone import AudioConfig
from app.biometrics.voice.pipeline import (
    VoiceCaptureRejected,
    VoicePipeline,
)
from app.biometrics.voice.quality import VoiceQualityGate


SAMPLE_RATE = 16000


def make_audio(seed: int = 17) -> np.ndarray:
    rng = np.random.default_rng(seed)

    t = np.arange(
        SAMPLE_RATE * 4,
        dtype=np.float64,
    ) / SAMPLE_RATE

    envelope = (
        0.6 + 0.3 * np.sin(2 * np.pi * 2.4 * t)
    )

    signal = envelope * (
        0.12 * np.sin(2 * np.pi * 170 * t)
        + 0.08 * np.sin(2 * np.pi * 340 * t)
        + 0.04 * np.sin(2 * np.pi * 750 * t)
    )

    signal += rng.normal(0, 0.003, signal.size)

    return signal.astype(np.float32)


def test_valid_audio_passes_quality() -> None:
    result = VoiceQualityGate().assess(
        make_audio(),
        SAMPLE_RATE,
    )

    assert result.passed
    assert result.score > 0


def test_silence_is_rejected() -> None:
    signal = np.zeros(SAMPLE_RATE * 4, dtype=np.float32)

    result = VoiceQualityGate().assess(
        signal,
        SAMPLE_RATE,
    )

    assert not result.passed
    assert "Speech level is too low." in result.reasons


def test_short_audio_is_rejected() -> None:
    result = VoiceQualityGate().assess(
        make_audio()[:SAMPLE_RATE],
        SAMPLE_RATE,
    )

    assert not result.passed
    assert "Recording is too short." in result.reasons


def test_clipped_audio_is_rejected() -> None:
    signal = np.ones(SAMPLE_RATE * 4, dtype=np.float32)

    result = VoiceQualityGate().assess(
        signal,
        SAMPLE_RATE,
    )

    assert not result.passed
    assert "Recording contains excessive clipping." in result.reasons


def test_nonfinite_audio_is_rejected() -> None:
    signal = make_audio()
    signal[100] = np.nan

    with pytest.raises(ValueError):
        VoiceQualityGate().assess(signal, SAMPLE_RATE)


def test_multichannel_audio_is_rejected() -> None:
    signal = np.zeros((SAMPLE_RATE, 2), dtype=np.float32)

    with pytest.raises(ValueError):
        VoiceQualityGate().assess(signal, SAMPLE_RATE)


def test_descriptor_dimension_and_finiteness() -> None:
    vector = ExperimentalVoiceExtractor().describe(
        make_audio(),
        SAMPLE_RATE,
    )

    assert len(vector) == 64
    assert np.isfinite(vector).all()


def test_descriptor_determinism() -> None:
    extractor = ExperimentalVoiceExtractor()
    signal = make_audio()

    assert (
        extractor.describe(signal, SAMPLE_RATE)
        == extractor.describe(signal, SAMPLE_RATE)
    )


def test_pipeline_accepts_valid_sample() -> None:
    capture = VoicePipeline().process(
        make_audio(),
        SAMPLE_RATE,
    )

    assert capture.quality.passed
    assert len(capture.vector) == 64
    assert capture.model_name == "experimental-spectral-voice-v1"


def test_pipeline_rejects_silence() -> None:
    with pytest.raises(VoiceCaptureRejected):
        VoicePipeline().process(
            np.zeros(SAMPLE_RATE * 4, dtype=np.float32),
            SAMPLE_RATE,
        )


def test_invalid_microphone_configuration() -> None:
    with pytest.raises(ValueError):
        AudioConfig(duration_seconds=30)


def test_feature_extractor_rejects_silence() -> None:
    with pytest.raises(ValueError):
        ExperimentalVoiceExtractor().describe(
            np.zeros(SAMPLE_RATE * 4, dtype=np.float32),
            SAMPLE_RATE,
        )
