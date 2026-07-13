"""Microphone capture: record while the push-to-talk key is held."""

import threading
from collections.abc import Callable
from typing import Any

import numpy as np

# Samples per capture block: 16000 / 512 ~= 31 level callbacks per second,
# inside the 30-60/sec band the HUD animates at.
BLOCKSIZE = 512

LevelCallback = Callable[[float], None]


class Recorder:
    """Buffers 16 kHz mono float32 audio between start() and stop().

    Batch capture (no streaming STT): the full utterance is returned on stop()
    and transcribed in one pass after the key is released.

    `on_level` (optional) receives the RMS amplitude of each captured block —
    a scalar per ~32 ms, never raw audio — so a HUD can animate live.
    """

    def __init__(self, sample_rate: int = 16000,
                 on_level: LevelCallback | None = None):
        self.sample_rate = sample_rate
        self.on_level = on_level
        self._frames: list[np.ndarray] = []
        self._stream: Any = None
        self._lock = threading.Lock()

    def _callback(self, indata, frames, time_info, status):
        mono = indata[:, 0]
        with self._lock:
            self._frames.append(mono.copy())
        if self.on_level is not None:
            rms = float(np.sqrt(np.mean(np.square(mono), dtype=np.float64)))
            self.on_level(rms)

    def start(self) -> None:
        import sounddevice as sd  # deferred: lets tests run without an audio device

        if self._stream is not None:
            # A start() without an intervening stop() (e.g. a duplicate
            # hotkey-press event) would otherwise leak the old PortAudio
            # stream: its native callback thread keeps running, orphaned,
            # still holding the input device.
            self._stream.stop()
            self._stream.close()
            self._stream = None
        with self._lock:
            self._frames = []
        self._stream = sd.InputStream(
            samplerate=self.sample_rate,
            blocksize=BLOCKSIZE,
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
