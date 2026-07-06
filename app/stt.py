"""Speech-to-text via faster-whisper (CTranslate2) with Silero VAD gating."""

import numpy as np

from .config import Config


class Transcriber:
    """Wraps a faster-whisper model. The model loads lazily on first use."""

    def __init__(self, cfg: Config):
        self.cfg = cfg
        self._model = None

    def _ensure_model(self):
        if self._model is None:
            from faster_whisper import WhisperModel

            self._model = WhisperModel(
                self.cfg.whisper_model,
                device=self.cfg.whisper_device,
                compute_type=self.cfg.whisper_compute_type,
            )
        return self._model

    def transcribe(self, audio: np.ndarray) -> str:
        """Transcribe 16 kHz mono float32 audio; VAD strips leading/trailing silence."""
        if audio.size == 0:
            return ""
        model = self._ensure_model()
        segments, _info = model.transcribe(
            audio,
            vad_filter=self.cfg.vad_filter,
            vad_parameters={"min_silence_duration_ms": 500},
        )
        return " ".join(seg.text.strip() for seg in segments).strip()
