"""Voicely entrypoint: python -m app

Push-to-talk loop: hold the hotkey to record, release to transcribe locally
(faster-whisper), clean up (local Ollama, skipped for short utterances), and
inject the text at the cursor of the focused app.
"""

import argparse
import sys
import threading
import time

from .config import load_config


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m app",
        description="Voicely: fully local push-to-talk dictation for Windows "
        "(faster-whisper + Ollama + global hotkey).",
    )
    parser.add_argument("--config", default=None, help="Path to config.json (default: bundled config.json)")
    parser.add_argument("--check", action="store_true", help="Load config and models, print status, and exit")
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

    from .audio import Recorder
    from .cleanup import clean_transcript
    from .crypto import VaultCrypto
    from .hotkey import PushToTalk
    from .injection import inject_text
    from .note_store import Note, NoteStore, make_note_id
    from .rag_indexer import RagIndexer
    from .stt import Transcriber

    recorder = Recorder(cfg.sample_rate)
    transcriber = Transcriber(cfg)
    vault = cfg.vault_path()
    store = NoteStore(vault, VaultCrypto(vault / "vault.key", cfg.encrypt_at_rest))
    indexer = RagIndexer(store, cfg)
    busy = threading.Lock()

    def save_dictation(cleaned: str) -> None:
        from datetime import datetime

        note = Note(
            id=make_note_id("dictation"),
            title=cleaned[:60].rstrip(".") or "Dictation",
            date=datetime.now().isoformat(timespec="seconds"),
            tags=["dictation"],
            body=cleaned,
        )
        store.save_note(note)
        indexer.index_note(note)

    def on_press():
        if busy.locked():
            return
        recorder.start()
        print("● recording...", flush=True)

    def on_release():
        with busy:
            audio = recorder.stop()
            seconds = audio.size / cfg.sample_rate
            print(f"■ {seconds:.1f}s captured, transcribing...", flush=True)
            raw = transcriber.transcribe(audio)
            if not raw:
                print("(no speech detected)", flush=True)
                return
            cleaned, path = clean_transcript(raw, cfg)
            method = inject_text(cleaned, cfg.delivery_method)
            if cfg.save_dictations:
                save_dictation(cleaned)
            print(f"→ [{path}/{method}] {cleaned}", flush=True)

    print("Loading whisper model...", flush=True)
    transcriber._ensure_model()
    synced = store.sync_from_vault()
    reindexed = indexer.index_all()
    if synced or reindexed:
        print(f"Vault: {synced} note(s) synced, {reindexed} reindexed.", flush=True)
    ptt = PushToTalk(cfg.hotkey, on_press, on_release)
    ptt.start()
    print(f"Ready. Hold '{cfg.hotkey}' to dictate; Ctrl+C to quit.", flush=True)
    try:
        while True:
            time.sleep(0.5)
    except KeyboardInterrupt:
        ptt.stop()
        print("Bye.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
