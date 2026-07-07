"""MCP server tests: search/ask/tasks tool responses with mocked Ollama.

Tools are invoked through the FastMCP call path (the same one Claude Desktop
hits over stdio), with the network blocked or faked per test.
"""

import json
from unittest import mock

import anyio
import pytest
import requests

from app.config import Config
from app.mcp_server import create_server
from app.note_store import NoteStore
from app.rag_indexer import RagIndexer


@pytest.fixture(autouse=True)
def no_network():
    """Embeddings fall back to the offline hash model in every test."""
    with mock.patch("app.embeddings.requests.post",
                    side_effect=requests.ConnectionError):
        yield


@pytest.fixture
def cfg(tmp_path):
    return Config(db_path=str(tmp_path / "voicely.db"))


@pytest.fixture
def server(cfg):
    store = NoteStore(cfg.db_file())
    indexer = RagIndexer(store, cfg)
    from datetime import datetime

    from app.note_store import Note
    note = Note(id="meeting-20260701-1000", title="Q3 kickoff",
                date="2026-07-01T10:00:00", tags=["meeting"],
                body="We decided to launch the beta in September. "
                     "Alice owns the rollout plan.")
    store.save_meeting("Q3 kickoff", "raw", note.body,
                       when=datetime(2026, 7, 1, 10, 0))
    store.save_note(note)
    indexer.index_note(note)
    store.set_action_items("meeting-20260701-1000", [
        {"assignee": "Alice", "task": "Write rollout plan", "due_date": None},
    ])
    srv = create_server(cfg)
    yield srv
    store.close()


def call(server, tool, args):
    result = anyio.run(server.call_tool, tool, args)
    if isinstance(result, tuple):  # (content blocks, structured output)
        return result[1]
    if isinstance(result, dict):
        return result
    return json.loads(result[0].text)


def test_lists_expected_tools(server):
    tools = {t.name for t in anyio.run(server.list_tools)}
    assert {"search_notes", "ask_knowledge_base", "get_note",
            "list_tasks", "complete_task"} <= tools


def test_search_returns_ranked_snippets(server):
    result = call(server, "search_notes", {"query": "beta launch september"})
    assert result["results"]
    top = result["results"][0]
    assert top["note_id"] == "meeting-20260701-1000"
    assert "beta" in top["snippet"].lower()


def test_ask_returns_cited_answer_with_mocked_ollama(server):
    fake = mock.Mock()
    fake.status_code = 200
    fake.raise_for_status.return_value = None
    fake.json.return_value = {
        "message": {"content": "The beta launches in September (Q3 kickoff)."}}
    with mock.patch("app.qa.requests.post", return_value=fake) as post:
        result = call(server, "ask_knowledge_base",
                      {"question": "When does the beta launch?"})
    assert "September" in result["answer"]
    assert result["sources"][0]["note_id"] == "meeting-20260701-1000"
    # The note text must be wrapped as data under the constrained system prompt.
    messages = post.call_args.kwargs["json"]["messages"]
    assert messages[0]["role"] == "system"
    assert "reference data" in messages[1]["content"]


def test_ask_degrades_to_search_when_ollama_down(server):
    with mock.patch("app.qa.requests.post",
                    side_effect=requests.ConnectionError):
        result = call(server, "ask_knowledge_base", {"question": "beta launch?"})
    assert result["answer"] is None
    assert "unavailable" in result["error"]
    assert result["sources"]  # raw search results still returned


def test_get_note_and_missing_note(server):
    result = call(server, "get_note", {"note_id": "meeting-20260701-1000"})
    assert result["title"] == "Q3 kickoff"
    missing = call(server, "get_note", {"note_id": "nope"})
    assert "error" in missing


def test_list_and_complete_task(server):
    tasks = call(server, "list_tasks", {})["tasks"]
    assert tasks and tasks[0]["task"] == "Write rollout plan"
    done = call(server, "complete_task", {"task_id": tasks[0]["id"]})
    assert done["ok"] is True
    assert call(server, "list_tasks", {})["tasks"] == []
    assert call(server, "list_tasks", {"include_done": True})["tasks"]
