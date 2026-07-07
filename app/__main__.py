"""Voicely entrypoint: python -m app

Push-to-talk dictation (hold the hotkey, speak, release to type at the
cursor), voice notes and meeting capture into a single local SQLite
database. Everything runs locally.

Modes:
  (default)   console mode with its own global hotkeys
  --sidecar   stdio JSON protocol for the Tauri frontend
  --mcp       MCP stdio server for Claude Desktop
  --check     load config and models, print status, exit
"""

import argparse
import sys
import time

from .config import load_config


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m app",
        description="Voicely: fully local push-to-talk dictation and second "
        "brain for Windows (faster-whisper + Ollama + SQLite).",
    )
    parser.add_argument("--config", default=None,
                        help="Path to config.json (default: bundled config.json)")
    parser.add_argument("--check", action="store_true",
                        help="Load config and models, print status, and exit")
    parser.add_argument("--mcp", action="store_true",
                        help="Run the MCP stdio server (for Claude Desktop)")
    parser.add_argument("--sidecar", action="store_true",
                        help="Run the stdio sidecar (for the Tauri UI)")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    cfg = load_config(args.config)

    if args.mcp:
        # stdout belongs to the MCP protocol: print nothing here.
        from .mcp_server import main as mcp_main

        mcp_main(cfg)
        return 0

    if args.sidecar:
        # stdout belongs to the sidecar protocol: print nothing here.
        from .sidecar import main as sidecar_main

        sidecar_main(cfg)
        return 0

    print(f"Voicely — model={cfg.whisper_model}, hotkey='{cfg.hotkey}', "
          f"delivery={cfg.delivery_method}, ollama={cfg.ollama_model} "
          f"(skipped under {cfg.min_words_for_llm} words)")

    if args.check:
        from .stt import Transcriber

        Transcriber(cfg)._ensure_model()
        print("OK: config loaded, whisper model loaded.")
        return 0

    from .pipeline import VoicelyApp

    def on_status(state: str, detail: str) -> None:
        icons = {"idle": "→", "recording": "●", "transcribing": "■", "error": "✗"}
        print(f"{icons.get(state, '·')} [{state}] {detail}", flush=True)

    app = VoicelyApp(cfg, on_status)
    print("Loading whisper model...", flush=True)
    reindexed = app.startup()
    if reindexed:
        print(f"Index: {reindexed} note(s) reindexed.", flush=True)

    hotkeys = app.build_hotkeys()
    hotkeys.start()
    print(f"Ready. Hold '{cfg.hotkey}' to dictate, '{cfg.note_hotkey}' for a "
          f"voice note, '{cfg.meeting_hotkey}' toggles meeting capture; "
          "Ctrl+C to quit.", flush=True)
    try:
        while True:
            time.sleep(0.5)
    except KeyboardInterrupt:
        hotkeys.stop()
        app.shutdown()
        print("Bye.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
