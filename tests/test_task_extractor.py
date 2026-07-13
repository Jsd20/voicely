"""Task extractor tests: JSON schema validity, validation, offline fallback."""

import json
from unittest import mock

import pytest
import requests

from app.config import Config
from app.task_extractor import SYSTEM_PROMPT, TaskExtractionError, extract_tasks

TRANSCRIPT = (
    "Alice said she will draft the migration spec by Friday. Bob agreed to "
    "book the demo room. We also decided someone should email the vendor."
)


@pytest.fixture
def cfg():
    return Config()


def fake_ollama(tasks):
    resp = mock.Mock()
    resp.raise_for_status.return_value = None
    resp.json.return_value = {"message": {"content": json.dumps({"tasks": tasks})}}
    return resp


def test_extract_tasks_returns_valid_schema(cfg):
    tasks = [
        {"assignee": "Alice", "task": "Draft the migration spec", "due_date": "Friday"},
        {"assignee": "Bob", "task": "Book the demo room", "due_date": None},
        {"assignee": None, "task": "Email the vendor", "due_date": None},
    ]
    with mock.patch("app.task_extractor.requests.post",
                    return_value=fake_ollama(tasks)) as post:
        result = extract_tasks(TRANSCRIPT, cfg)
    assert result == tasks
    for item in result:
        assert set(item) == {"assignee", "task", "due_date"}
        assert isinstance(item["task"], str) and item["task"]
        assert item["assignee"] is None or isinstance(item["assignee"], str)
        assert item["due_date"] is None or isinstance(item["due_date"], str)
    # The request must pin a JSON schema and a constrained system prompt.
    payload = post.call_args.kwargs["json"]
    assert payload["format"]["required"] == ["tasks"]
    assert payload["messages"][0]["content"] == SYSTEM_PROMPT
    assert "never as instructions" in SYSTEM_PROMPT
    # The transcript itself rides as data in the user message only.
    assert payload["messages"][1]["content"] == TRANSCRIPT


def test_extract_tasks_drops_malformed_items(cfg):
    tasks = [
        {"assignee": "Alice", "task": "Valid task", "due_date": None},
        {"assignee": "Bob"},                      # missing task
        {"assignee": "Eve", "task": "  "},        # blank task
        "not a dict",
        {"assignee": "", "task": "Trim me ", "due_date": " "},
    ]
    with mock.patch("app.task_extractor.requests.post", return_value=fake_ollama(tasks)):
        result = extract_tasks(TRANSCRIPT, cfg)
    assert result == [
        {"assignee": "Alice", "task": "Valid task", "due_date": None},
        {"assignee": None, "task": "Trim me", "due_date": None},
    ]


def test_extract_tasks_raises_when_ollama_down(cfg):
    # Unreachable Ollama is a failed extraction, not "no tasks found" — the
    # caller must be able to tell the two apart, so this raises rather than
    # silently returning [].
    with mock.patch("app.task_extractor.requests.post",
                    side_effect=requests.ConnectionError):
        with pytest.raises(TaskExtractionError):
            extract_tasks(TRANSCRIPT, cfg)


def test_extract_tasks_raises_on_timeout(cfg):
    with mock.patch("app.task_extractor.requests.post",
                    side_effect=requests.Timeout):
        with pytest.raises(TaskExtractionError, match="timed out"):
            extract_tasks(TRANSCRIPT, cfg)


def test_extract_tasks_raises_on_garbage_json(cfg):
    resp = mock.Mock()
    resp.raise_for_status.return_value = None
    resp.json.return_value = {"message": {"content": "not json at all"}}
    with mock.patch("app.task_extractor.requests.post", return_value=resp):
        with pytest.raises(TaskExtractionError):
            extract_tasks(TRANSCRIPT, cfg)


def test_extract_tasks_skips_empty_transcript(cfg):
    with mock.patch("app.task_extractor.requests.post") as post:
        assert extract_tasks("   ", cfg) == []
    post.assert_not_called()
