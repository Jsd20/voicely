"""Single-database storage: notes, meetings, action_items and embeddings.

Everything lives in one SQLite file (`voicely.db` by default) — no Markdown
vault, no frontmatter, no sync layer. Content is plaintext; protection at
rest is delegated to the OS (user-account isolation, BitLocker).
"""

import hashlib
import sqlite3
import threading
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS notes (
    id TEXT PRIMARY KEY,
    title TEXT NOT NULL,
    created TEXT NOT NULL,
    tags TEXT NOT NULL DEFAULT '',
    participants TEXT NOT NULL DEFAULT '',
    content TEXT NOT NULL,
    content_hash TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS meetings (
    id TEXT PRIMARY KEY,
    title TEXT NOT NULL,
    date TEXT NOT NULL,
    participants TEXT NOT NULL DEFAULT '',
    transcript TEXT,
    cleaned_transcript TEXT
);
CREATE TABLE IF NOT EXISTS action_items (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    meeting_id TEXT NOT NULL REFERENCES meetings(id),
    assignee TEXT,
    task TEXT NOT NULL,
    due_date TEXT,
    done INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS embeddings (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    source_type TEXT NOT NULL,
    source_id TEXT NOT NULL,
    chunk_index INTEGER NOT NULL DEFAULT 0,
    chunk_text TEXT NOT NULL,
    model TEXT NOT NULL,
    content_hash TEXT NOT NULL,
    vector BLOB NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_embeddings_source
    ON embeddings(source_type, source_id);
"""

# Hidden marker delimiting the rendered action-items section inside a meeting
# note's body. An HTML comment so it never shows in rendered Markdown, and
# unlikely to occur verbatim in a transcript — so re-rendering splits on it
# safely even if the transcript itself contains the "Action Items" heading.
ACTION_ITEMS_MARKER = "\n\n<!-- voicely:action-items -->\n"


@dataclass
class Note:
    id: str
    title: str
    date: str  # ISO 8601
    body: str
    participants: list[str] = field(default_factory=list)
    tags: list[str] = field(default_factory=list)


def content_hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def make_note_id(prefix: str = "note", when: datetime | None = None) -> str:
    when = when or datetime.now()
    return f"{prefix}-{when.strftime('%Y%m%d-%H%M%S')}"


def _split_csv(value: str) -> list[str]:
    return [v for v in value.split(",") if v]


class NoteStore:
    """All app data in one SQLite database."""

    def __init__(self, db_path: str | Path):
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._conn: sqlite3.Connection | None = None
        # The connection is shared across threads (sidecar runs one thread per
        # request; hotkey callbacks write from their own threads). SQLite's
        # serialized mode prevents corruption, but transaction boundaries are
        # per-connection, so writes must not interleave. Serialize them here.
        # Reentrant so composite writers (save_meeting -> save_note) work.
        self.lock = threading.RLock()

    @property
    def conn(self) -> sqlite3.Connection:
        if self._conn is None:
            self._conn = sqlite3.connect(self.db_path, check_same_thread=False)
            # Retry rather than fail immediately if another process (the MCP
            # server) holds a write lock. We keep a single .db file (no WAL) so
            # the "everything in one file" invariant holds.
            self._conn.execute("PRAGMA busy_timeout=5000")
            self._conn.executescript(SCHEMA)
        return self._conn

    def close(self) -> None:
        if self._conn is not None:
            self._conn.close()
            self._conn = None

    # --- notes ------------------------------------------------------------

    def save_note(self, note: Note) -> None:
        with self.lock:
            self.conn.execute(
                "INSERT INTO notes(id, title, created, tags, participants, content, "
                "content_hash) VALUES(?,?,?,?,?,?,?) "
                "ON CONFLICT(id) DO UPDATE SET title=excluded.title, "
                "tags=excluded.tags, participants=excluded.participants, "
                "content=excluded.content, content_hash=excluded.content_hash",
                (note.id, note.title, note.date, ",".join(note.tags),
                 ",".join(note.participants), note.body, content_hash(note.body)),
            )
            self.conn.commit()

    def get_note(self, note_id: str) -> Note | None:
        row = self.conn.execute(
            "SELECT id, title, created, tags, participants, content "
            "FROM notes WHERE id=?", (note_id,),
        ).fetchone()
        if row is None:
            return None
        return Note(id=row[0], title=row[1], date=row[2],
                    tags=_split_csv(row[3]), participants=_split_csv(row[4]),
                    body=row[5])

    def list_note_ids(self) -> list[str]:
        return [r[0] for r in self.conn.execute(
            "SELECT id FROM notes ORDER BY created").fetchall()]

    def list_notes(self, limit: int = 200) -> list[dict]:
        """Newest-first note summaries for the KB explorer."""
        rows = self.conn.execute(
            "SELECT id, title, created, tags, substr(content, 1, 200) "
            "FROM notes ORDER BY created DESC LIMIT ?", (limit,),
        ).fetchall()
        return [{"id": r[0], "title": r[1], "date": r[2],
                 "tags": _split_csv(r[3]), "preview": r[4]} for r in rows]

    def delete_note(self, note_id: str) -> bool:
        """Delete a note and everything derived from it.

        A meeting is stored in both `meetings` and `notes`, so deleting a
        meeting note must also drop the `meetings` row and its `action_items`
        — otherwise the to-do list and meeting list keep showing an item whose
        note is gone. (The `action_items -> meetings` foreign key is not
        enforced at the SQLite level, so we cascade explicitly here.)
        """
        with self.lock:
            cur = self.conn.execute("DELETE FROM notes WHERE id=?", (note_id,))
            self.conn.execute(
                "DELETE FROM embeddings WHERE source_type='note' AND source_id=?",
                (note_id,),
            )
            self.conn.execute(
                "DELETE FROM action_items WHERE meeting_id=?", (note_id,))
            self.conn.execute("DELETE FROM meetings WHERE id=?", (note_id,))
            self.conn.commit()
            return cur.rowcount > 0

    def keyword_search(self, query: str, limit: int = 10) -> list[tuple[str, str]]:
        """Case-insensitive substring match; returns (note_id, title) pairs."""
        pattern = f"%{query.strip()}%"
        rows = self.conn.execute(
            "SELECT id, title FROM notes WHERE title LIKE ? OR content LIKE ? "
            "ORDER BY created DESC LIMIT ?", (pattern, pattern, limit),
        ).fetchall()
        return [(r[0], r[1]) for r in rows]

    # --- meetings & action items -------------------------------------------

    def save_meeting(self, title: str, transcript: str, cleaned: str,
                     participants: list[str] | None = None,
                     when: datetime | None = None) -> Note:
        when = when or datetime.now()
        meeting_id = f"meeting-{when.strftime('%Y%m%d-%H%M')}"
        participants = participants or []
        with self.lock:
            self.conn.execute(
                "INSERT INTO meetings(id, title, date, participants, transcript, "
                "cleaned_transcript) VALUES(?,?,?,?,?,?) "
                "ON CONFLICT(id) DO UPDATE SET title=excluded.title, "
                "transcript=excluded.transcript, "
                "cleaned_transcript=excluded.cleaned_transcript",
                (meeting_id, title, when.isoformat(timespec="seconds"),
                 ",".join(participants), transcript, cleaned),
            )
            self.conn.commit()
        note = Note(
            id=meeting_id, title=title, date=when.isoformat(timespec="seconds"),
            participants=participants, tags=["meeting"],
            body=f"**Transcript:**\n\n{cleaned.strip()}\n",
        )
        self.save_note(note)
        return note

    def list_meetings(self, limit: int = 100) -> list[dict]:
        rows = self.conn.execute(
            "SELECT id, title, date, participants FROM meetings "
            "ORDER BY date DESC LIMIT ?", (limit,),
        ).fetchall()
        return [{"id": r[0], "title": r[1], "date": r[2],
                 "participants": _split_csv(r[3])} for r in rows]

    def set_action_items(self, meeting_id: str, items: list[dict]) -> Note | None:
        """Replace a meeting's action items and render them into its note."""
        with self.lock:
            self.conn.execute(
                "DELETE FROM action_items WHERE meeting_id=?", (meeting_id,))
            for item in items:
                self.conn.execute(
                    "INSERT INTO action_items(meeting_id, assignee, task, due_date) "
                    "VALUES(?,?,?,?)",
                    (meeting_id, item.get("assignee"), item.get("task", ""),
                     item.get("due_date")),
                )
            self.conn.commit()
            note = self.get_note(meeting_id)
            if note is None:
                return None
            lines = []
            for item in items:
                who = f"**{item['assignee']}:** " if item.get("assignee") else ""
                due = f" by {item['due_date']}" if item.get("due_date") else ""
                lines.append(f"- [ ] {who}{item.get('task', '')}{due}")
            # Split on the hidden marker, not on the visible heading, so a
            # transcript that mentions "Action Items" can't truncate the note.
            body = note.body.split(ACTION_ITEMS_MARKER)[0].rstrip()
            if lines:
                section = "**Action Items:**\n\n" + "\n".join(lines)
                note.body = body + ACTION_ITEMS_MARKER + section
            else:
                note.body = body
            self.save_note(note)
            return note

    def get_action_items(self, meeting_id: str) -> list[dict]:
        rows = self.conn.execute(
            "SELECT id, assignee, task, due_date, done FROM action_items "
            "WHERE meeting_id=? ORDER BY id", (meeting_id,),
        ).fetchall()
        return [{"id": r[0], "assignee": r[1], "task": r[2], "due_date": r[3],
                 "done": bool(r[4])} for r in rows]

    def list_action_items(self, include_done: bool = False) -> list[dict]:
        """All action items across meetings, for the to-do view."""
        where = "" if include_done else "WHERE a.done=0 "
        rows = self.conn.execute(
            "SELECT a.id, a.meeting_id, m.title, a.assignee, a.task, "
            f"a.due_date, a.done FROM action_items a "
            f"JOIN meetings m ON m.id = a.meeting_id {where}"
            "ORDER BY a.done, a.id DESC",
        ).fetchall()
        return [{"id": r[0], "meeting_id": r[1], "meeting_title": r[2],
                 "assignee": r[3], "task": r[4], "due_date": r[5],
                 "done": bool(r[6])} for r in rows]

    def set_action_item_done(self, item_id: int, done: bool = True) -> bool:
        with self.lock:
            cur = self.conn.execute(
                "UPDATE action_items SET done=? WHERE id=?",
                (1 if done else 0, item_id),
            )
            self.conn.commit()
            return cur.rowcount > 0
