"""Second-brain storage: Markdown vault (primary) + SQLite metadata index.

Every note is a Markdown file with YAML frontmatter (`id`, `title`, `date`,
`participants`, `tags`) in the vault folder — readable by Obsidian and any
text editor when encryption is off. With `encrypt_at_rest` on (the default)
files are Fernet-encrypted and named `*.md.enc`.

SQLite (`index.db` in the vault) mirrors the notes for fast lookup and holds
the `meetings`, `action_items` and `embeddings` tables. Content columns are
encrypted with the same vault key.
"""

import hashlib
import re
import sqlite3
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

import yaml

from .crypto import VaultCrypto

SCHEMA = """
CREATE TABLE IF NOT EXISTS notes (
    id TEXT PRIMARY KEY,
    title TEXT NOT NULL,
    created TEXT NOT NULL,
    tags TEXT NOT NULL DEFAULT '',
    content BLOB NOT NULL,
    content_hash TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS meetings (
    id TEXT PRIMARY KEY,
    title TEXT NOT NULL,
    date TEXT NOT NULL,
    participants TEXT NOT NULL DEFAULT '',
    transcript BLOB,
    cleaned_transcript BLOB
);
CREATE TABLE IF NOT EXISTS action_items (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    meeting_id TEXT NOT NULL REFERENCES meetings(id),
    assignee TEXT,
    task TEXT NOT NULL,
    due_date TEXT
);
CREATE TABLE IF NOT EXISTS embeddings (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    source_type TEXT NOT NULL,
    source_id TEXT NOT NULL,
    chunk_index INTEGER NOT NULL DEFAULT 0,
    chunk_text BLOB NOT NULL,
    model TEXT NOT NULL,
    content_hash TEXT NOT NULL,
    vector BLOB NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_embeddings_source
    ON embeddings(source_type, source_id);
"""

_FRONTMATTER = re.compile(r"\A---\r?\n(.*?)\r?\n---\r?\n", re.DOTALL)


@dataclass
class Note:
    id: str
    title: str
    date: str  # ISO 8601
    body: str
    participants: list[str] = field(default_factory=list)
    tags: list[str] = field(default_factory=list)

    def to_markdown(self) -> str:
        front = {
            "id": self.id,
            "title": self.title,
            "date": self.date,
            "participants": self.participants,
            "tags": self.tags,
        }
        header = yaml.safe_dump(front, sort_keys=False, allow_unicode=True,
                                default_flow_style=None).strip()
        return f"---\n{header}\n---\n\n{self.body.strip()}\n"

    @classmethod
    def from_markdown(cls, text: str) -> "Note":
        match = _FRONTMATTER.match(text)
        if not match:
            raise ValueError("Note has no YAML frontmatter")
        front = yaml.safe_load(match.group(1)) or {}
        return cls(
            id=str(front.get("id", "")),
            title=str(front.get("title", "")),
            date=str(front.get("date", "")),
            participants=[str(p) for p in front.get("participants") or []],
            tags=[str(t) for t in front.get("tags") or []],
            body=text[match.end():].strip(),
        )


def content_hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def make_note_id(prefix: str = "note", when: datetime | None = None) -> str:
    when = when or datetime.now()
    return f"{prefix}-{when.strftime('%Y%m%d-%H%M%S')}"


class NoteStore:
    """Persists notes to the vault folder and mirrors them into SQLite."""

    def __init__(self, vault_dir: str | Path, crypto: VaultCrypto):
        self.vault_dir = Path(vault_dir)
        self.vault_dir.mkdir(parents=True, exist_ok=True)
        self.crypto = crypto
        self.db_path = self.vault_dir / "index.db"
        self._conn: sqlite3.Connection | None = None

    @property
    def conn(self) -> sqlite3.Connection:
        if self._conn is None:
            self._conn = sqlite3.connect(self.db_path, check_same_thread=False)
            self._conn.executescript(SCHEMA)
        return self._conn

    def close(self) -> None:
        if self._conn is not None:
            self._conn.close()
            self._conn = None

    # --- markdown files -------------------------------------------------

    def note_path(self, note_id: str) -> Path:
        suffix = ".md.enc" if self.crypto.enabled else ".md"
        return self.vault_dir / f"{note_id}{suffix}"

    def _write_file(self, note: Note) -> Path:
        path = self.note_path(note.id)
        # Remove the sibling variant so toggling encryption never leaves
        # a stale plaintext/ciphertext copy behind.
        for old in (self.vault_dir / f"{note.id}.md",
                    self.vault_dir / f"{note.id}.md.enc"):
            if old != path and old.exists():
                old.unlink()
        path.write_bytes(self.crypto.encrypt(note.to_markdown().encode("utf-8")))
        return path

    def _read_file(self, path: Path) -> Note:
        return Note.from_markdown(self.crypto.decrypt(path.read_bytes()).decode("utf-8"))

    # --- notes ------------------------------------------------------------

    def save_note(self, note: Note) -> Path:
        path = self._write_file(note)
        self.conn.execute(
            "INSERT INTO notes(id, title, created, tags, content, content_hash) "
            "VALUES(?,?,?,?,?,?) ON CONFLICT(id) DO UPDATE SET title=excluded.title, "
            "tags=excluded.tags, content=excluded.content, "
            "content_hash=excluded.content_hash",
            (note.id, note.title, note.date, ",".join(note.tags),
             self.crypto.encrypt(note.body.encode("utf-8")), content_hash(note.body)),
        )
        self.conn.commit()
        return path

    def get_note(self, note_id: str) -> Note | None:
        row = self.conn.execute(
            "SELECT id, title, created, tags, content FROM notes WHERE id=?",
            (note_id,),
        ).fetchone()
        if row is None:
            return None
        return Note(
            id=row[0], title=row[1], date=row[2],
            tags=[t for t in row[3].split(",") if t],
            body=self.crypto.decrypt(row[4]).decode("utf-8"),
        )

    def list_note_ids(self) -> list[str]:
        return [r[0] for r in self.conn.execute(
            "SELECT id FROM notes ORDER BY created").fetchall()]

    def load_note_file(self, note_id: str) -> Note | None:
        for suffix in (".md", ".md.enc"):
            path = self.vault_dir / f"{note_id}{suffix}"
            if path.exists():
                return self._read_file(path)
        return None

    def sync_from_vault(self) -> int:
        """Import vault files edited/added outside the app into SQLite.

        Returns the number of notes upserted.
        """
        count = 0
        for path in sorted(self.vault_dir.glob("*.md*")):
            if path.suffix not in (".md", ".enc"):
                continue
            try:
                note = self._read_file(path)
            except (ValueError, UnicodeDecodeError):
                continue
            if not note.id:
                continue
            row = self.conn.execute(
                "SELECT content_hash FROM notes WHERE id=?", (note.id,)
            ).fetchone()
            if row is None or row[0] != content_hash(note.body):
                self.save_note(note)
                count += 1
        return count

    # --- meetings & action items -------------------------------------------

    def save_meeting(self, title: str, transcript: str, cleaned: str,
                     participants: list[str] | None = None,
                     when: datetime | None = None) -> Note:
        when = when or datetime.now()
        meeting_id = f"meeting-{when.strftime('%Y%m%d-%H%M')}"
        participants = participants or []
        self.conn.execute(
            "INSERT INTO meetings(id, title, date, participants, transcript, "
            "cleaned_transcript) VALUES(?,?,?,?,?,?) "
            "ON CONFLICT(id) DO UPDATE SET title=excluded.title, "
            "transcript=excluded.transcript, "
            "cleaned_transcript=excluded.cleaned_transcript",
            (meeting_id, title, when.isoformat(timespec="seconds"),
             ",".join(participants),
             self.crypto.encrypt(transcript.encode("utf-8")),
             self.crypto.encrypt(cleaned.encode("utf-8"))),
        )
        self.conn.commit()
        note = Note(
            id=meeting_id, title=title, date=when.isoformat(timespec="seconds"),
            participants=participants, tags=["meeting"],
            body=f"**Transcript:**\n\n{cleaned.strip()}\n",
        )
        self.save_note(note)
        return note

    def set_action_items(self, meeting_id: str, items: list[dict]) -> Note | None:
        """Replace a meeting's action items and render them into its note."""
        self.conn.execute("DELETE FROM action_items WHERE meeting_id=?", (meeting_id,))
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
        section = "**Action Items:**\n\n" + "\n".join(lines) if lines else ""
        body = re.sub(r"\n?\*\*Action Items:\*\*.*\Z", "", note.body, flags=re.DOTALL)
        note.body = (body.strip() + "\n\n" + section).strip()
        self.save_note(note)
        return note

    def get_action_items(self, meeting_id: str) -> list[dict]:
        rows = self.conn.execute(
            "SELECT assignee, task, due_date FROM action_items WHERE meeting_id=? "
            "ORDER BY id", (meeting_id,),
        ).fetchall()
        return [{"assignee": r[0], "task": r[1], "due_date": r[2]} for r in rows]
