"""Configuration loading for Voicely."""

import json
from dataclasses import dataclass, fields
from pathlib import Path

DEFAULT_CONFIG_PATH = Path(__file__).resolve().parent.parent / "config.json"


@dataclass
class Config:
    whisper_model: str = "tiny.en"
    whisper_device: str = "cpu"
    whisper_compute_type: str = "int8"
    vad_filter: bool = True
    hotkey: str = "control + shift + space"
    delivery_method: str = "clipboard"  # "clipboard" or "sendinput"
    ollama_url: str = "http://127.0.0.1:11434"
    ollama_model: str = "llama3.1:8b"
    ollama_timeout_s: float = 30.0
    min_words_for_llm: int = 10
    sample_rate: int = 16000
    cloud_formatter_enabled: bool = False  # off by default; core path is fully local
    cloud_formatter_url: str = ""


def load_config(path: str | Path | None = None) -> Config:
    """Load config.json, falling back to defaults for missing keys."""
    path = Path(path) if path else DEFAULT_CONFIG_PATH
    data = {}
    if path.exists():
        data = json.loads(path.read_text(encoding="utf-8"))
    known = {f.name for f in fields(Config)}
    return Config(**{k: v for k, v in data.items() if k in known})
