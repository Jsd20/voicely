"""Microphone capture: record while the push-to-talk key is held."""

import threading
from typing import Any

import numpy as np


class Recorder:
    """Buffers 16 kHz mono float32 audio between start() and stop().

    Batch capture (no streaming STT): the full utterance is returned on stop()
    and transcribed in one pass after the key is released.
    """

    def __init__(self, sample_rate: int = 16000):
        self.sample_rate = sample_rate
        self._frames: list[np.ndarray] = []
        self._stream: Any = None
        self._lock = threading.Lock()

    def _callback(self, indata, frames, time_info, status):
        with self._lock:
            self._frames.append(indata[:, 0].copy())

    def start(self) -> None:
        import sounddevice as sd  # deferred: lets tests run without an audio device

        with self._lock:
            self._frames = []
        self._stream = sd.InputStream(
            samplerate=self.sample_rate,
            channels=1,
            dtype="float32",
            callback=self._callback,
        )
        self._stream.start()

    def stop(self) -> np.ndarray:
        if self._stream is not None:
            self._stream.stop()
            self._stream.close()
            self._stream = None
        with self._lock:
            if not self._frames:
                return np.zeros(0, dtype=np.float32)
            return np.concatenate(self._frames)
