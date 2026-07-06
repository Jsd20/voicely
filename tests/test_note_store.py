"""Note store tests: markdown round-trip, encryption at rest, meetings/action items."""

from pathlib import Path

import pytest

from app.crypto import MAGIC, VaultCrypto
from app.note_store import Note, NoteStore, make_note_id


@pytest.fixture
def store(tmp_path):
    crypto = VaultCrypto(tmp_path / "vault.key", enabled=True)
    s = NoteStore(tmp_path / "vault", crypto)
    yield s
    s.close()


def sample_note(note_id="note-20260706-120000"):
    return Note(
        id=note_id,
        title="Team sync",
        date="2026-07-06T12:00:00",
        participants=["Alice", "Bob"],
        tags=["meeting", "team-sync"],
        body="We agreed to ship the beta on Friday.\n\nBudget review moved to August.",
    )


def test_markdown_roundtrip():
    note = sample_note()
    parsed = Note.from_markdown(note.to_markdown())
    assert parsed == note


def test_markdown_has_yaml_frontmatter():
    md = sample_note().to_markdown()
    assert md.startswith("---\n")
    assert "title: Team sync" in md
    assert "participants:" in md and "Alice" in md


def test_save_and_get_note(store):
    note = sample_note()
    store.save_note(note)
    loaded = store.get_note(note.id)
    assert loaded is not None
    assert loaded.title == note.title
    assert loaded.body == note.body
    assert loaded.tags == note.tags


def test_note_file_encrypted_at_rest(store):
    note = sample_note()
    path = store.save_note(note)
    raw = Path(path).read_bytes()
    assert path.name.endswith(".md.enc")
    assert raw.startswith(MAGIC)
    assert b"ship the beta" not in raw  # plaintext must not leak to disk
    assert store.load_note_file(note.id) == note


def test_db_content_encrypted_at_rest(store):
    store.save_note(sample_note())
    store.close()
    raw = (store.vault_dir / "index.db").read_bytes()
    assert b"ship the beta" not in raw


def test_plaintext_when_encryption_off(tmp_path):
    crypto = VaultCrypto(tmp_path / "vault.key", enabled=False)
    store = NoteStore(tmp_path / "vault", crypto)
    path = store.save_note(sample_note())
    assert path.suffix == ".md"
    assert "ship the beta" in path.read_text(encoding="utf-8")
    store.close()


def test_sync_from_vault_imports_external_edits(store):
    note = sample_note()
    store.save_note(note)
    # Simulate an external edit written straight to the vault folder.
    other = sample_note("note-20260707-090000")
    other.body = "External edit about quarterly planning."
    store.note_path(other.id).write_bytes(
        store.crypto.encrypt(other.to_markdown().encode("utf-8")))
    assert store.sync_from_vault() == 1
    loaded = store.get_note(other.id)
    assert loaded is not None and "quarterly planning" in loaded.body


def test_meeting_and_action_items(store):
    note = store.save_meeting(
        "Sprint planning", "raw transcript", "Cleaned transcript.",
        participants=["Alice", "Bob"],
    )
    assert note.id.startswith("meeting-")
    items = [
        {"assignee": "Alice", "task": "Draft the spec", "due_date": "2026-07-10"},
        {"assignee": None, "task": "Book a room", "due_date": None},
    ]
    updated = store.set_action_items(note.id, items)
    assert updated is not None
    assert "- [ ] **Alice:** Draft the spec by 2026-07-10" in updated.body
    assert "- [ ] Book a room" in updated.body
    assert store.get_action_items(note.id) == items
    # Re-setting items must replace, not append.
    updated = store.set_action_items(note.id, items[:1])
    assert updated.body.count("- [ ]") == 1
    assert len(store.get_action_items(note.id)) == 1


def test_make_note_id_format():
    assert make_note_id().startswith("note-")
    assert len(make_note_id()) == len("note-20260706-120000")
