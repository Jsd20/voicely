"""Application core: wires capture, STT, cleanup, injection and storage.

Drivable from both the console entrypoint (__main__) and the tray UI: all
user feedback goes through an `on_status(state, detail)` callback with states
"idle" | "recording" | "transcribing" | "error". Status details never contain
transcript text (logs/notifications stay metadata-only).

Three global hotkeys:
  - dictation (press-and-hold): transcribe -> clean -> inject at cursor
  - note (press-and-hold): transcribe -> clean -> save to the database + index
  - meeting (toggle): record a whole meeting; on stop, save transcript and
    extract action items into the note ("meeting done" trigger)

In the Tauri frontend the hotkeys are registered by the shell instead
(global-shortcut plugin); it drives the same start/finish methods through
the sidecar protocol.
"""

import threading
from collections.abc import Callable
from datetime import datetime

from .audio import LevelCallback, Recorder
from .cleanup import clean_transcript
from .config import Config
from .hotkey import HotkeyManager
from .injection import inject_text
from .note_store import Note, NoteStore, make_note_id
from .rag_indexer import RagIndexer
from .stt import Transcriber
from .task_extractor import extract_tasks

StatusCallback = Callable[[str, str], None]


class VoicelyApp:
    def __init__(self, cfg: Config, on_status: StatusCallback | None = None,
                 on_level: LevelCallback | None = None):
        self.cfg = cfg
        self.on_status = on_status or (lambda state, detail: None)
        self.recorder = Recorder(cfg.sample_rate, on_level=on_level)
        self.transcriber = Transcriber(cfg)
        self.store = NoteStore(cfg.db_file())
        self.indexer = RagIndexer(self.store, cfg)
        self._busy = threading.Lock()
        self._mode: str | None = None  # "dictation" | "note" | "meeting"
        self.meeting_active = False

    # --- lifecycle ---------------------------------------------------------

    def startup(self) -> int:
        """Load the STT model and catch the embedding index up with the DB."""
        self.transcriber._ensure_model()
        reindexed = self.indexer.index_all()
        self._status("idle", "ready")
        return reindexed

    def build_hotkeys(self) -> HotkeyManager:
        manager = HotkeyManager()
        manager.add(self.cfg.hotkey, self.start_dictation, self.finish_dictation)
        manager.add(self.cfg.note_hotkey, self.start_note, self.finish_note)
        manager.add(self.cfg.meeting_hotkey, self.toggle_meeting)
        return manager

    def shutdown(self) -> None:
        self.store.close()

    def _status(self, state: str, detail: str = "") -> None:
        self.on_status(state, detail)

    # --- recording control ---------------------------------------------------

    def _start(self, mode: str) -> None:
        if self._busy.locked() or self._mode is not None:
            return
        self._mode = mode
        self.recorder.start()
        self._status("recording", mode)

    def _stop_and_transcribe(self, mode: str) -> str | None:
        """Stop the recorder and return the raw transcript (None if not ours)."""
        if self._mode != mode:
            return None
        self._mode = None
        audio = self.recorder.stop()
        seconds = audio.size / self.cfg.sample_rate
        self._status("transcribing", f"{seconds:.1f}s of audio")
        return self.transcriber.transcribe(audio)

    # --- dictation (inject at cursor) ---------------------------------------

    def start_dictation(self) -> None:
        self._start("dictation")

    def finish_dictation(self) -> None:
        with self._busy:
            raw = self._stop_and_transcribe("dictation")
            if raw is None:
                return
            if not raw:
                self._status("idle", "no speech detected")
                return
            try:
                cleaned, path = clean_transcript(raw, self.cfg)
                method = inject_text(cleaned, self.cfg.delivery_method)
                if self.cfg.save_dictations:
                    self._save_note(cleaned, "dictation")
                self._status("idle", f"injected via {method} ({path})")
            except Exception as exc:  # keep the hotkey thread alive
                self._status("error", type(exc).__name__)

    # --- voice notes (save to the database, no injection) -----------------------

    def start_note(self) -> None:
        self._start("note")

    def finish_note(self) -> None:
        with self._busy:
            raw = self._stop_and_transcribe("note")
            if raw is None:
                return
            if not raw:
                self._status("idle", "no speech detected")
                return
            try:
                note = self._save_note(clean_transcript(raw, self.cfg)[0], "note")
                self._status("idle", f"note saved: {note.id}")
            except Exception as exc:
                self._status("error", type(exc).__name__)

    def _save_note(self, cleaned: str, kind: str) -> Note:
        note = Note(
            id=make_note_id(kind),
            title=cleaned[:60].rstrip(".") or kind.capitalize(),
            date=datetime.now().isoformat(timespec="seconds"),
            tags=[kind],
            body=cleaned,
        )
        self.store.save_note(note)
        self.indexer.index_note(note)
        return note

    # --- meetings (toggle; "meeting done" runs task extraction) ----------------

    def toggle_meeting(self) -> None:
        if not self.meeting_active:
            if self._busy.locked() or self._mode is not None:
                return
            self.meeting_active = True
            self._start("meeting")
            return
        self.meeting_active = False
        with self._busy:
            raw = self._stop_and_transcribe("meeting")
            if raw is None:
                return
            if not raw:
                self._status("idle", "no speech detected")
                return
            try:
                note = self.finish_meeting(raw)
                self._status("idle", f"meeting saved: {note.id}")
            except Exception as exc:
                self._status("error", type(exc).__name__)

    def finish_meeting(self, raw: str, title: str | None = None) -> Note:
        """Save a finished meeting: cleaned transcript, action items, index."""
        cleaned, _path = clean_transcript(raw, self.cfg)
        when = datetime.now()
        title = title or f"Meeting {when.strftime('%Y-%m-%d %H:%M')}"
        note = self.store.save_meeting(title, raw, cleaned, when=when)
        items = extract_tasks(cleaned, self.cfg)
        if items:
            note = self.store.set_action_items(note.id, items) or note
        self.indexer.index_note(note)
        return note
