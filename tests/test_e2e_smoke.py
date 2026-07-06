"""End-to-end smoke test: fixture WAV -> VAD -> whisper -> cleanup -> inject.

Runs the real faster-whisper model (tiny.en) on the bundled sample audio.
Network is blocked (cleanup uses the local rule-based fallback) and the OS
injection call is mocked, so the only real I/O is the local model.
"""

import wave
from pathlib import Path
from unittest import mock

import numpy as np
import pytest
import requests

from app.config import Config
from app.injection import inject_text
from app.cleanup import clean_transcript
from app.stt import Transcriber

SAMPLE = Path(__file__).resolve().parent.parent / "assets" / "sample.wav"


def load_wav_16k(path: Path) -> np.ndarray:
    with wave.open(str(path), "rb") as wf:
        rate, channels = wf.getframerate(), wf.getnchannels()
        frames = wf.readframes(wf.getnframes())
    audio = np.frombuffer(frames, dtype=np.int16).astype(np.float32) / 32768.0
    if channels > 1:
        audio = audio.reshape(-1, channels).mean(axis=1)
    if rate != 16000:  # linear resample is fine for a smoke test
        target_len = int(audio.size / rate * 16000)
        audio = np.interp(np.linspace(0, audio.size - 1, target_len),
                          np.arange(audio.size), audio).astype(np.float32)
    return audio


@pytest.mark.skipif(not SAMPLE.exists(), reason="fixture audio missing")
def test_capture_transcribe_clean_inject():
    cfg = Config(whisper_model="tiny.en", delivery_method="clipboard")
    audio = load_wav_16k(SAMPLE)
    assert audio.size > cfg.sample_rate  # at least a second of speech

    raw = Transcriber(cfg).transcribe(audio)
    assert "schedule" in raw.lower() and "meeting" in raw.lower()

    with mock.patch("app.cleanup.requests.post",
                    side_effect=requests.ConnectionError):
        cleaned, path = clean_transcript(raw, cfg)
    assert path in ("ollama", "local-fallback", "local-short")
    words = {w.strip(".,!?").lower() for w in cleaned.split()}
    assert not words & {"um", "uh", "erm"}
    assert cleaned[0].isupper() and cleaned.endswith(".")

    with mock.patch("app.injection.inject_clipboard") as clip:
        method = inject_text(cleaned, cfg.delivery_method)
    assert method == "clipboard"
    clip.assert_called_once_with(cleaned)
