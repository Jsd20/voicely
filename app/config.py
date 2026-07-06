"""Configuration loading for Voicely."""

import json
import sys
from dataclasses import asdict, dataclass, fields
from pathlib import Path


def app_dir() -> Path:
    """Directory holding config.json and the default vault.

    Source checkout: the repo root. PyInstaller build: the folder with the exe.
    """
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent.parent


DEFAULT_CONFIG_PATH = app_dir() / "config.json"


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
    # --- second brain (Phase 2+) ---
    vault_dir: str = "vault"
    encrypt_at_rest: bool = True
    save_dictations: bool = True  # store every dictation as a vault note
    embed_model: str = "nomic-embed-text"
    note_hotkey: str = "control + shift + n"      # push-to-talk that saves a note
    meeting_hotkey: str = "control + shift + m"   # toggle meeting recording
    # --- local API (Phase 4) ---
    api_host: str = "127.0.0.1"  # localhost only; never expose externally
    api_port: int = 8756

    def vault_path(self) -> Path:
        path = Path(self.vault_dir)
        if not path.is_absolute():
            path = DEFAULT_CONFIG_PATH.parent / path
        return path


def load_config(path: str | Path | None = None) -> Config:
    """Load config.json, falling back to defaults for missing keys."""
    path = Path(path) if path else DEFAULT_CONFIG_PATH
    if not path.exists() and getattr(sys, "frozen", False):
        # PyInstaller build: no user config next to the exe yet; use the
        # bundled template from _internal.
        bundled = Path(getattr(sys, "_MEIPASS", "")) / "config.json"
        if bundled.exists():
            path = bundled
    data = {}
    if path.exists():
        data = json.loads(path.read_text(encoding="utf-8"))
    known = {f.name for f in fields(Config)}
    return Config(**{k: v for k, v in data.items() if k in known})


def save_config(cfg: Config, path: str | Path | None = None) -> Path:
    """Write the config back to config.json (pretty-printed, stable order)."""
    path = Path(path) if path else DEFAULT_CONFIG_PATH
    path.write_text(json.dumps(asdict(cfg), indent=2) + "\n", encoding="utf-8")
    return path
