"""Sidecar protocol tests: JSON request/response handling for the Tauri shell."""

import json
from unittest import mock

import pytest
import requests

from app.config import Config
from app.sidecar import Sidecar


@pytest.fixture(autouse=True)
def no_network():
    with mock.patch("app.embeddings.requests.post",
                    side_effect=requests.ConnectionError):
        yield


@pytest.fixture
def sidecar(tmp_path):
    cfg = Config(db_path=str(tmp_path / "voicely.db"))
    side = Sidecar(cfg)
    yield side
    side.app.shutdown()


def send(sidecar, cmd, args=None, req_id=1):
    return sidecar.handle(json.dumps({"id": req_id, "cmd": cmd,
                                      "args": args or {}}))


def test_ping(sidecar):
    resp = send(sidecar, "ping")
    assert resp["ok"] and resp["id"] == 1
    assert resp["result"]["version"] == 1


def test_unknown_command_is_an_error_not_a_crash(sidecar):
    resp = send(sidecar, "explode")
    assert resp["ok"] is False and "unknown command" in resp["error"]


def test_malformed_json_is_an_error(sidecar):
    resp = sidecar.handle("{not json")
    assert resp["ok"] is False


def test_save_search_get_delete_note_roundtrip(sidecar):
    saved = send(sidecar, "save_note",
                 {"title": "Roadmap", "content": "Ship the beta in September."})
    assert saved["ok"], saved
    note_id = saved["result"]["note_id"]

    found = send(sidecar, "search", {"query": "beta september"})
    assert found["ok"] and found["result"]["results"]
    assert found["result"]["results"][0]["note_id"] == note_id

    got = send(sidecar, "get_note", {"id": note_id})
    assert got["ok"] and got["result"]["title"] == "Roadmap"

    listed = send(sidecar, "list_notes")
    assert [n["id"] for n in listed["result"]["notes"]] == [note_id]

    deleted = send(sidecar, "delete_note", {"id": note_id})
    assert deleted["ok"] and deleted["result"]["deleted"] is True
    assert send(sidecar, "list_notes")["result"]["notes"] == []


def test_upload_transcript_extracts_tasks(sidecar):
    tasks_json = json.dumps({"tasks": [
        {"assignee": "Bob", "task": "Send the press kit", "due_date": None}]})

    def router(url, json=None, timeout=None):
        if url.endswith("/api/chat") and "format" in json:
            resp = mock.Mock()
            resp.status_code = 200
            resp.raise_for_status.return_value = None
            resp.json.return_value = {"message": {"content": tasks_json}}
            return resp
        raise requests.ConnectionError  # cleanup falls back locally

    with mock.patch("app.cleanup.requests.post", side_effect=router), \
         mock.patch("app.task_extractor.requests.post", side_effect=router):
        resp = send(sidecar, "upload_transcript",
                    {"title": "Launch sync",
                     "text": "um Bob will send the press kit to the agency "
                             "sometime next week after the launch happens"})
    assert resp["ok"], resp
    assert resp["result"]["tasks"][0]["task"] == "Send the press kit"

    todos = send(sidecar, "list_tasks")
    assert todos["result"]["tasks"][0]["assignee"] == "Bob"

    task_id = todos["result"]["tasks"][0]["id"]
    assert send(sidecar, "set_task_done", {"id": task_id})["ok"]
    assert send(sidecar, "list_tasks")["result"]["tasks"] == []


def test_ask_with_mocked_ollama(sidecar):
    send(sidecar, "save_note", {"content": "The beta ships in September."})
    fake = mock.Mock()
    fake.status_code = 200
    fake.raise_for_status.return_value = None
    fake.json.return_value = {"message": {"content": "September."}}
    with mock.patch("app.qa.requests.post", return_value=fake):
        resp = send(sidecar, "ask", {"question": "When does the beta ship?"})
    assert resp["ok"] and resp["result"]["answer"] == "September."
    assert resp["result"]["sources"]


def test_config_get_and_guarded_set(sidecar, tmp_path, monkeypatch):
    import app.config as config_mod
    monkeypatch.setattr(config_mod, "DEFAULT_CONFIG_PATH",
                        tmp_path / "config.json")
    resp = send(sidecar, "get_config")
    assert resp["result"]["config"]["min_words_for_llm"] == 10

    resp = send(sidecar, "set_config", {"values": {"min_words_for_llm": 5}})
    assert resp["ok"] and resp["result"]["config"]["min_words_for_llm"] == 5

    resp = send(sidecar, "set_config", {"values": {"db_path": "evil.db"}})
    assert resp["ok"] is False and "not settable" in resp["error"]


def test_status_events_are_emitted(tmp_path):
    import io

    cfg = Config(db_path=str(tmp_path / "voicely.db"))
    out = io.StringIO()
    side = Sidecar(cfg, out=out)
    side._emit_status("recording", "dictation")
    event = json.loads(out.getvalue())
    assert event == {"event": "status", "state": "recording",
                     "detail": "dictation"}
    side.app.shutdown()
