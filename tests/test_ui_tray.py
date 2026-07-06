"""Tray UI tests (offscreen Qt): icon rendering and settings save round-trip."""

import json
import os

import pytest

pytest.importorskip("PySide6")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication  # noqa: E402

from app.config import Config, load_config  # noqa: E402


@pytest.fixture(scope="module")
def qt_app():
    return QApplication.instance() or QApplication([])


def test_make_icon_renders(qt_app):
    from app.ui_tray import STATE_COLORS, make_icon

    for color in STATE_COLORS.values():
        assert not make_icon(color).isNull()


def test_settings_dialog_saves_config(qt_app, tmp_path):
    from app.ui_tray import SettingsDialog

    path = tmp_path / "config.json"
    dialog = SettingsDialog(Config(), config_path=path)
    dialog.hotkey.setText("control + alt + d")
    dialog.delivery.setCurrentText("sendinput")
    dialog.min_words.setValue(7)
    dialog.encrypt.setChecked(False)
    dialog.apply()

    data = json.loads(path.read_text(encoding="utf-8"))
    assert data["hotkey"] == "control + alt + d"
    assert data["delivery_method"] == "sendinput"
    assert data["min_words_for_llm"] == 7
    assert data["encrypt_at_rest"] is False
    assert data["cloud_formatter_enabled"] is False  # opt-in stays off

    cfg = load_config(path)
    assert cfg.hotkey == "control + alt + d"
    assert cfg.min_words_for_llm == 7
