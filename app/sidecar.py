"""Sidecar mode: newline-delimited JSON over stdio for the Tauri shell.

The Tauri frontend spawns `python -m app --sidecar` and drives the whole
pipeline through it. Hotkeys are registered by Tauri (global-shortcut
plugin); on press/release it sends the matching command here.

Protocol (one JSON object per line, UTF-8):
  request:  {"id": <int>, "cmd": "<name>", "args": {...}}
  response: {"id": <int>, "ok": true, "result": ...}
            {"id": <int>, "ok": false, "error": "<message>"}
  event:    {"event": "status", "state": "...", "detail": "..."}   (unsolicited)
            {"event": "level", "rms": 0.0812}   (~31/sec while recording; feeds
            the HUD's ring/bars — amplitude scalar only, never raw audio)

Status details never contain transcript text (metadata only), matching the
logging policy of the rest of the app.
"""

import json
import sys
import threading
from dataclasses import asdict
from datetime import datetime
from typing import Any, Callable, TextIO

from .config import Config, load_config, save_config
from .note_store import Note, make_note_id
from .pipeline import VoicelyApp
from .qa import LlmUnavailable, answer_question

PROTOCOL_VERSION = 1

# Config keys the UI may change at runtime.
SETTABLE_KEYS = {
    "whisper_model", "whisper_device", "whisper_compute_type", "vad_filter",
    "hotkey", "note_hotkey", "meeting_hotkey", "delivery_method",
    "ollama_url", "ollama_model", "ollama_timeout_s", "min_words_for_llm",
    "save_dictations", "embed_model",
}


class Sidecar:
    def __init__(self, cfg: Config, out: TextIO | None = None):
        self.cfg = cfg
        self.out = out or sys.stdout
        self._out_lock = threading.Lock()
        self.app = VoicelyApp(cfg, on_status=self._emit_status,
                              on_level=self._emit_level)
        self._started = False

    # --- output --------------------------------------------------------------

    def _write(self, obj: dict) -> None:
        with self._out_lock:
            self.out.write(json.dumps(obj, ensure_ascii=False) + "\n")
            self.out.flush()

    def _emit_status(self, state: str, detail: str) -> None:
        self._write({"event": "status", "state": state, "detail": detail})

    def _emit_level(self, rms: float) -> None:
        self._write({"event": "level", "rms": round(rms, 4)})

    # --- commands --------------------------------------------------------------

    def _cmd_ping(self, args: dict) -> dict:
        return {"version": PROTOCOL_VERSION, "started": self._started}

    def _cmd_startup(self, args: dict) -> dict:
        """Load the STT model and refresh the embedding index (slow)."""
        reindexed = self.app.startup()
        self._started = True
        return {"reindexed": reindexed}

    def _cmd_dictate_start(self, args: dict) -> dict:
        self.app.start_dictation()
        return {}

    def _cmd_dictate_stop(self, args: dict) -> dict:
        self.app.finish_dictation()
        return {}

    def _cmd_note_start(self, args: dict) -> dict:
        self.app.start_note()
        return {}

    def _cmd_note_stop(self, args: dict) -> dict:
        self.app.finish_note()
        return {}

    def _cmd_meeting_toggle(self, args: dict) -> dict:
        self.app.toggle_meeting()
        return {"recording": self.app.meeting_active}

    def _cmd_upload_transcript(self, args: dict) -> dict:
        """Save an uploaded meeting transcript: clean, extract tasks, index."""
        text = str(args.get("text", "")).strip()
        if not text:
            raise ValueError("text is required")
        title = str(args.get("title", "")).strip() or None
        note, warning = self.app.finish_meeting(text, title=title)
        return {"note_id": note.id, "title": note.title,
                "tasks": self.app.store.get_action_items(note.id),
                "warning": warning}

    def _cmd_search(self, args: dict) -> dict:
        query = str(args.get("query", "")).strip()
        if not query:
            raise ValueError("query is required")
        top_k = max(1, min(int(args.get("top_k", 5)), 20))
        results = self.app.indexer.search_hybrid(query, top_k=top_k)
        return {"results": [
            {"note_id": r.note_id, "title": r.title,
             "score": round(r.score, 4), "snippet": r.snippet}
            for r in results
        ]}

    def _cmd_ask(self, args: dict) -> dict:
        question = str(args.get("question", "")).strip()
        if not question:
            raise ValueError("question is required")
        top_k = max(1, min(int(args.get("top_k", 4)), 10))
        try:
            return answer_question(self.app.indexer, self.cfg, question,
                                   top_k=top_k)
        except LlmUnavailable as exc:
            raise RuntimeError(str(exc))

    def _cmd_list_notes(self, args: dict) -> dict:
        limit = max(1, min(int(args.get("limit", 200)), 1000))
        return {"notes": self.app.store.list_notes(limit=limit)}

    def _cmd_get_note(self, args: dict) -> dict:
        note = self.app.store.get_note(str(args.get("id", "")))
        if note is None:
            raise ValueError("note not found")
        return {"id": note.id, "title": note.title, "date": note.date,
                "tags": note.tags, "participants": note.participants,
                "content": note.body}

    def _cmd_delete_note(self, args: dict) -> dict:
        return {"deleted": self.app.store.delete_note(str(args.get("id", "")))}

    def _cmd_save_note(self, args: dict) -> dict:
        """Save a typed (non-voice) note from the UI and index it."""
        body = str(args.get("content", "")).strip()
        if not body:
            raise ValueError("content is required")
        note_id = str(args.get("id", "")).strip()
        note = self.app.store.get_note(note_id) if note_id else None
        if note is None:
            note = Note(id=note_id or make_note_id("note"), title="",
                        date=datetime.now().isoformat(timespec="seconds"),
                        body="", tags=["note"])
        note.title = str(args.get("title", "")).strip() or body[:60].rstrip(".")
        note.body = body
        if "tags" in args:
            note.tags = [str(t) for t in args.get("tags") or []]
        self.app.store.save_note(note)
        self.app.indexer.index_note(note)
        return {"note_id": note.id, "title": note.title}

    def _cmd_list_meetings(self, args: dict) -> dict:
        return {"meetings": self.app.store.list_meetings()}

    def _cmd_list_tasks(self, args: dict) -> dict:
        include_done = bool(args.get("include_done", False))
        return {"tasks": self.app.store.list_action_items(include_done)}

    def _cmd_set_task_done(self, args: dict) -> dict:
        item_id = int(args.get("id", 0))
        done = bool(args.get("done", True))
        if not self.app.store.set_action_item_done(item_id, done):
            raise ValueError(f"no task with id {item_id}")
        return {"id": item_id, "done": done}

    def _cmd_get_config(self, args: dict) -> dict:
        return {"config": asdict(self.cfg)}

    def _cmd_set_config(self, args: dict) -> dict:
        values = args.get("values", {})
        if not isinstance(values, dict):
            raise ValueError("values must be an object")
        unknown = set(values) - SETTABLE_KEYS
        if unknown:
            raise ValueError(f"not settable: {', '.join(sorted(unknown))}")
        for key, value in values.items():
            setattr(self.cfg, key, value)
        save_config(self.cfg)
        return {"config": asdict(self.cfg)}

    # --- dispatch --------------------------------------------------------------

    def handlers(self) -> dict[str, Callable[[dict], dict]]:
        return {
            name.removeprefix("_cmd_"): getattr(self, name)
            for name in dir(self)
            if name.startswith("_cmd_")
        }

    def handle(self, line: str) -> dict:
        """Parse and execute one request line; always returns a response."""
        req_id: Any = None
        try:
            req = json.loads(line)
            req_id = req.get("id")
            cmd = req.get("cmd", "")
            handler = self.handlers().get(cmd)
            if handler is None:
                raise ValueError(f"unknown command: {cmd!r}")
            result = handler(req.get("args") or {})
            return {"id": req_id, "ok": True, "result": result}
        except Exception as exc:
            return {"id": req_id, "ok": False,
                    "error": f"{type(exc).__name__}: {exc}"}

    def run(self, stdin: TextIO | None = None) -> None:
        """Read requests until EOF. Each request runs in its own thread so
        long operations (transcribe, ask) don't block quick ones."""
        stdin = stdin or sys.stdin
        self._write({"event": "ready", "version": PROTOCOL_VERSION})
        threads: list[threading.Thread] = []
        for line in stdin:
            line = line.strip()
            if not line:
                continue
            thread = threading.Thread(
                target=lambda ln=line: self._write(self.handle(ln)), daemon=True)
            thread.start()
            threads.append(thread)
        for thread in threads:
            thread.join(timeout=10)
        self.app.shutdown()


def main(cfg: Config | None = None) -> None:
    # On Windows, stdio piped to a subprocess (not a real console) defaults to
    # the ANSI codepage, not UTF-8 — silently mojibake-ing non-ASCII text on
    # the way in and, worse, producing invalid UTF-8 on the way out that
    # breaks the Rust side's UTF-8-validating line reader (killing the pipe
    # with an opaque "Invalid argument" on the next write). Force UTF-8 to
    # match the documented protocol.
    sys.stdin.reconfigure(encoding="utf-8", newline="\n")
    sys.stdout.reconfigure(encoding="utf-8", newline="\n")
    Sidecar(cfg or load_config()).run()
