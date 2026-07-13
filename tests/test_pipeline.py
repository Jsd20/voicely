"""Pipeline tests: the "meeting done" flow (clean -> save -> tasks -> index).

All Ollama and OS calls are mocked; STT is not invoked (we feed raw text).
"""

import json
from unittest import mock

import pytest

from app.config import Config
from app.pipeline import VoicelyApp

TRANSCRIPT = (
    "um so quick sync about the launch. Alice will finalize the pricing page "
    "by Thursday and Bob agreed to send the press kit to the agency next week. "
    "We also talked about hiring but made no decisions there."
)


@pytest.fixture
def app(tmp_path):
    cfg = Config(db_path=str(tmp_path / "voicely.db"))
    application = VoicelyApp(cfg)
    yield application
    application.shutdown()


@pytest.fixture(autouse=True)
def no_stray_network():
    """Any requests.post not explicitly mocked in a test must fail loudly."""
    import requests as requests_lib

    with mock.patch.object(requests_lib, "post",
                           side_effect=AssertionError("unmocked network call")):
        yield


def ollama_router(url, json=None, timeout=None):
    """Fake Ollama: task extraction gets tasks, embeddings/cleanup get errors."""
    import requests

    if url.endswith("/api/chat") and "format" in json:
        resp = mock.Mock()
        resp.raise_for_status.return_value = None
        resp.json.return_value = {"message": {"content": TASKS_JSON}}
        return resp
    raise requests.ConnectionError  # cleanup + embeddings fall back locally


TASKS_JSON = json.dumps({
    "tasks": [
        {"assignee": "Alice", "task": "Finalize the pricing page", "due_date": "Thursday"},
        {"assignee": "Bob", "task": "Send the press kit to the agency", "due_date": "next week"},
    ]
})


def test_finish_meeting_saves_note_with_action_items(app):
    with mock.patch("app.cleanup.requests.post", side_effect=ollama_router), \
         mock.patch("app.embeddings.requests.post", side_effect=ollama_router), \
         mock.patch("app.task_extractor.requests.post", side_effect=ollama_router):
        note, warning = app.finish_meeting(TRANSCRIPT, title="Launch sync")
        # The saved meeting must be retrievable via similarity search.
        results = app.indexer.search_notes("press kit agency launch")

    assert warning is None
    assert note.id.startswith("meeting-")
    assert note.title == "Launch sync"
    assert "**Transcript:**" in note.body
    assert "um" not in note.body.lower().split()  # cleaned (local fallback)
    assert "- [ ] **Alice:** Finalize the pricing page by Thursday" in note.body
    stored = [{k: t[k] for k in ("assignee", "task", "due_date")}
              for t in app.store.get_action_items(note.id)]
    assert stored == json.loads(TASKS_JSON)["tasks"]
    assert results and results[0].note_id == note.id


def test_finish_meeting_without_tasks_keeps_note(app):
    import requests

    with mock.patch("app.cleanup.requests.post", side_effect=requests.ConnectionError), \
         mock.patch("app.embeddings.requests.post", side_effect=requests.ConnectionError), \
         mock.patch("app.task_extractor.requests.post", side_effect=requests.ConnectionError):
        note, warning = app.finish_meeting("short chat with no outcomes at all today")

    # Extraction failed (Ollama unreachable) rather than legitimately finding
    # no tasks, so the caller must be told via `warning` — not left to infer
    # failure from an empty task list.
    assert warning is not None
    assert "**Action Items:**" not in note.body
    assert app.store.get_note(note.id) is not None
