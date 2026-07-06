"""Voicely entrypoint: python -m app

Push-to-talk dictation (hold the hotkey, speak, release to type at the
cursor), voice notes and meeting capture into an encrypted local vault,
and an optional localhost RAG API. Everything runs locally.
"""

import argparse
import sys
import time

from .config import load_config


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m app",
        description="Voicely: fully local push-to-talk dictation and second "
        "brain for Windows (faster-whisper + Ollama + encrypted vault).",
    )
    parser.add_argument("--config", default=None,
                        help="Path to config.json (default: bundled config.json)")
    parser.add_argument("--check", action="store_true",
                        help="Load config and models, print status, and exit")
    parser.add_argument("--serve", action="store_true",
                        help="Also start the localhost RAG API (/search, /ask)")
    parser.add_argument("--tray", action="store_true",
                        help="Run with the system tray UI (needs PySide6)")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    cfg = load_config(args.config)

    print(f"Voicely — model={cfg.whisper_model}, hotkey='{cfg.hotkey}', "
          f"delivery={cfg.delivery_method}, ollama={cfg.ollama_model} "
          f"(skipped under {cfg.min_words_for_llm} words)")

    if args.check:
        from .stt import Transcriber

        Transcriber(cfg)._ensure_model()
        print("OK: config loaded, whisper model loaded.")
        return 0

    if args.tray:
        from .ui_tray import run_tray

        return run_tray(cfg, serve_api=args.serve)

    from .pipeline import VoicelyApp

    def on_status(state: str, detail: str) -> None:
        icons = {"idle": "→", "recording": "●", "transcribing": "■", "error": "✗"}
        print(f"{icons.get(state, '·')} [{state}] {detail}", flush=True)

    app = VoicelyApp(cfg, on_status)
    print("Loading whisper model...", flush=True)
    synced, reindexed = app.startup()
    if synced or reindexed:
        print(f"Vault: {synced} note(s) synced, {reindexed} reindexed.", flush=True)

    server = None
    if args.serve:
        from .query_api import serve_in_thread

        server = serve_in_thread(app.store, app.indexer, cfg)
        print(f"API on http://{cfg.api_host}:{cfg.api_port} "
              f"(token: {server.token_path})", flush=True)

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
        if server is not None:
            server.stop()
        app.shutdown()
        print("Bye.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
