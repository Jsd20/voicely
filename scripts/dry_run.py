"""End-to-end dry run: bundled WAV -> VAD -> faster-whisper -> cleanup -> print.

Exercises the real pipeline (no mocks) without a microphone or hotkey:
    python scripts/dry_run.py [path/to/audio.wav]
"""

import sys
import wave
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.cleanup import clean_transcript  # noqa: E402
from app.config import load_config  # noqa: E402
from app.stt import Transcriber  # noqa: E402


def load_wav(path: Path, target_rate: int) -> np.ndarray:
    with wave.open(str(path), "rb") as wf:
        rate = wf.getframerate()
        n_channels = wf.getnchannels()
        width = wf.getsampwidth()
        frames = wf.readframes(wf.getnframes())
    if width != 2:
        raise ValueError(f"Expected 16-bit PCM WAV, got sample width {width}")
    audio = np.frombuffer(frames, dtype=np.int16).astype(np.float32) / 32768.0
    if n_channels > 1:
        audio = audio.reshape(-1, n_channels).mean(axis=1)
    if rate != target_rate:  # naive linear resample is fine for a dry run
        duration = audio.size / rate
        target_len = int(duration * target_rate)
        audio = np.interp(
            np.linspace(0, audio.size - 1, target_len), np.arange(audio.size), audio
        ).astype(np.float32)
    return audio


def main() -> int:
    wav_path = Path(sys.argv[1]) if len(sys.argv) > 1 else (
        Path(__file__).resolve().parent.parent / "assets" / "sample.wav"
    )
    cfg = load_config()
    print(f"[1/4] Loading WAV: {wav_path}")
    audio = load_wav(wav_path, cfg.sample_rate)
    print(f"      {audio.size / cfg.sample_rate:.2f}s of audio at {cfg.sample_rate} Hz")

    print(f"[2/4] Transcribing with faster-whisper '{cfg.whisper_model}' "
          f"(vad_filter={cfg.vad_filter}, Silero VAD)...")
    raw = Transcriber(cfg).transcribe(audio)
    print(f"      raw transcript : {raw!r}")

    print(f"[3/4] Cleanup (Ollama '{cfg.ollama_model}', "
          f"skipped under {cfg.min_words_for_llm} words)...")
    cleaned, path = clean_transcript(raw, cfg)
    print(f"      path taken     : {path}")

    print(f"[4/4] FINAL CLEANED STRING: {cleaned}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
