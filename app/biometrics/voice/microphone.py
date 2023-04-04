from __future__ import annotations

from dataclasses import dataclass
from types import ModuleType

import numpy as np


class MicrophoneError(RuntimeError):
    pass


def _sounddevice() -> ModuleType:
    """
    Imports sounddevice only when the microphone is used.

    The library starts PortAudio at import time and raises on machines with
    no audio system, such as CI runners. Importing it lazily keeps the rest
    of the voice package usable there.
    """

    try:
        import sounddevice
    except Exception as exc:  # noqa: BLE001 - any import failure means no audio
        raise MicrophoneError(
            "The audio library could not start. Check that PortAudio is "
            "installed and that an audio device is available."
        ) from exc

    return sounddevice


@dataclass(frozen=True)
class AudioConfig:
    sample_rate: int = 16000
    duration_seconds: float = 4.0
    device: int | None = None

    def __post_init__(self) -> None:
        if not 8000 <= self.sample_rate <= 48000:
            raise ValueError("Unsupported capture sample rate.")
        if not 1.0 <= self.duration_seconds <= 10.0:
            raise ValueError("Capture duration must be 1-10 seconds.")


class Microphone:
    def __init__(self, config: AudioConfig | None = None) -> None:
        self.config = config or AudioConfig()

    def record(self) -> np.ndarray:
        count = round(
            self.config.sample_rate * self.config.duration_seconds
        )
        sd = _sounddevice()

        try:
            sd.check_input_settings(
                device=self.config.device,
                channels=1,
                samplerate=self.config.sample_rate,
                dtype="float32",
            )

            samples = sd.rec(
                count,
                samplerate=self.config.sample_rate,
                channels=1,
                dtype="float32",
                device=self.config.device,
                blocking=True,
            )
        except (sd.PortAudioError, ValueError) as exc:
            raise MicrophoneError(
                "Microphone recording failed. Check the selected "
                "device, microphone permission, and supported sample rate."
            ) from exc

        if samples is None or samples.shape != (count, 1):
            raise MicrophoneError("Microphone returned incomplete audio.")

        return np.asarray(samples[:, 0], dtype=np.float32).copy()

    @staticmethod
    def devices() -> list[tuple[int, str]]:
        result: list[tuple[int, str]] = []

        for index, item in enumerate(_sounddevice().query_devices()):
            if int(item["max_input_channels"]) > 0:
                result.append((index, str(item["name"])))

        return result
