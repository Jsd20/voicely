"""Smoke tests: cleanup, the <10-word skip-LLM branch, and injection dispatch.

Ollama and OS keystroke/clipboard calls are mocked — no network, no side effects.
"""

from unittest import mock

import pytest

from app.cleanup import clean_transcript, local_tidy
from app.config import Config
from app.injection import inject_text


@pytest.fixture
def cfg():
    return Config(min_words_for_llm=10, delivery_method="clipboard")


# --- cleanup ------------------------------------------------------------------

def test_local_tidy_strips_filler_word():
    cleaned = local_tidy("um so this is a test")
    assert "um" not in cleaned.lower().split()
    assert cleaned == "So this is a test."


def test_ollama_cleanup_strips_filler_word(cfg):
    raw = "um so basically I think we should uh definitely ship this feature tomorrow morning"
    fake_response = mock.Mock()
    fake_response.json.return_value = {
        "message": {"content": "I think we should definitely ship this feature tomorrow morning."}
    }
    fake_response.raise_for_status.return_value = None
    with mock.patch("app.cleanup.requests.post", return_value=fake_response) as post:
        cleaned, path = clean_transcript(raw, cfg)
    post.assert_called_once()
    assert path == "ollama"
    assert "um" not in cleaned.lower().split()
    assert cleaned == "I think we should definitely ship this feature tomorrow morning."


def test_short_utterance_skips_llm(cfg):
    """The <10-word latency rule: Ollama must not be called at all."""
    raw = "um send the report now"  # 5 words
    with mock.patch("app.cleanup.requests.post") as post:
        cleaned, path = clean_transcript(raw, cfg)
    post.assert_not_called()
    assert path == "local-short"
    assert cleaned == "Send the report now."


def test_long_utterance_falls_back_locally_when_ollama_down(cfg):
    import requests

    raw = "um so this sentence definitely has way more than ten words in it you know"
    with mock.patch("app.cleanup.requests.post", side_effect=requests.ConnectionError):
        cleaned, path = clean_transcript(raw, cfg)
    assert path == "local-fallback"
    assert "um" not in cleaned.lower().split()


# --- injection dispatch -------------------------------------------------------

def test_injection_dispatches_clipboard():
    with mock.patch("app.injection.inject_clipboard") as clip, \
         mock.patch("app.injection.inject_sendinput") as send:
        method = inject_text("hello world", "clipboard")
    clip.assert_called_once_with("hello world")
    send.assert_not_called()
    assert method == "clipboard"


def test_injection_dispatches_sendinput():
    with mock.patch("app.injection.inject_clipboard") as clip, \
         mock.patch("app.injection.inject_sendinput") as send:
        method = inject_text("hello world", "sendinput")
    send.assert_called_once_with("hello world")
    clip.assert_not_called()
    assert method == "sendinput"


def test_injection_rejects_unknown_method():
    with pytest.raises(ValueError):
        inject_text("hello", "carrier-pigeon")


def test_injection_skips_empty_text():
    with mock.patch("app.injection.inject_clipboard") as clip:
        assert inject_text("", "clipboard") == "none"
    clip.assert_not_called()
