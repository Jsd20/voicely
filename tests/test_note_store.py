"""Note store tests: single-SQLite persistence, meetings, action items, to-dos."""

import pytest

from app.note_store import Note, NoteStore, make_note_id


@pytest.fixture
def store(tmp_path):
    s = NoteStore(tmp_path / "voicely.db")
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


def test_save_and_get_note(store):
    note = sample_note()
    store.save_note(note)
    loaded = store.get_note(note.id)
    assert loaded == note


def test_everything_in_one_database_file(store, tmp_path):
    store.save_note(sample_note())
    store.save_meeting("Standup", "raw", "clean")
    store.close()
    files = [p.name for p in tmp_path.iterdir()]
    assert files == ["voicely.db"]  # one SQLite file, nothing else


def test_list_notes_newest_first(store):
    store.save_note(sample_note("note-20260706-120000"))
    later = sample_note("note-20260707-090000")
    later.date = "2026-07-07T09:00:00"
    later.title = "Planning"
    store.save_note(later)
    notes = store.list_notes()
    assert [n["id"] for n in notes] == ["note-20260707-090000",
                                        "note-20260706-120000"]
    assert notes[0]["preview"].startswith("We agreed")


def test_delete_note_removes_note_and_embeddings(store):
    note = sample_note()
    store.save_note(note)
    store.conn.execute(
        "INSERT INTO embeddings(source_type, source_id, chunk_index, chunk_text,"
        " model, content_hash, vector) VALUES('note',?,0,'x','m','h',x'00')",
        (note.id,))
    assert store.delete_note(note.id)
    assert store.get_note(note.id) is None
    count = store.conn.execute("SELECT COUNT(*) FROM embeddings").fetchone()[0]
    assert count == 0


def test_keyword_search_matches_title_and_body(store):
    store.save_note(sample_note())
    assert store.keyword_search("team sync") == [("note-20260706-120000", "Team sync")]
    assert store.keyword_search("budget review") != []
    assert store.keyword_search("nonexistent-term") == []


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
    stored = store.get_action_items(note.id)
    assert [{k: t[k] for k in ("assignee", "task", "due_date")}
            for t in stored] == items
    # Re-setting items must replace, not append.
    updated = store.set_action_items(note.id, items[:1])
    assert updated.body.count("- [ ]") == 1
    assert len(store.get_action_items(note.id)) == 1


def test_todo_list_and_done_flag(store):
    note = store.save_meeting("Standup", "raw", "clean")
    store.set_action_items(note.id, [
        {"assignee": "Alice", "task": "Ship it", "due_date": None},
        {"assignee": "Bob", "task": "Review it", "due_date": None},
    ])
    todos = store.list_action_items()
    assert len(todos) == 2
    assert todos[0]["meeting_title"] == "Standup"
    assert store.set_action_item_done(todos[0]["id"])
    assert len(store.list_action_items()) == 1
    assert len(store.list_action_items(include_done=True)) == 2
    done = [t for t in store.list_action_items(include_done=True) if t["done"]]
    assert done[0]["id"] == todos[0]["id"]
    assert not store.set_action_item_done(99999)


def test_make_note_id_format():
    assert make_note_id().startswith("note-")
    assert len(make_note_id()) == len("note-20260706-120000")
