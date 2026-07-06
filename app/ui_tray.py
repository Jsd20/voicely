"""System tray UI (PySide6): status icon, notifications, menu, settings dialog.

The pipeline's status callback fires on hotkey worker threads; a Qt signal
marshals it onto the GUI thread. Notifications show metadata only (state,
note ids, durations) — never transcript content.
"""

import subprocess
import sys
import threading
from typing import Any

from PySide6.QtCore import QObject, Qt, Signal
from PySide6.QtGui import QAction, QBrush, QColor, QIcon, QPainter, QPixmap
from PySide6.QtWidgets import (
    QApplication, QCheckBox, QComboBox, QDialog, QDialogButtonBox,
    QFormLayout, QLineEdit, QMenu, QMessageBox, QSpinBox, QSystemTrayIcon,
)

from .config import Config, save_config
from .pipeline import VoicelyApp

STATE_COLORS = {
    "idle": "#4caf50",          # green
    "recording": "#e53935",     # red
    "transcribing": "#fb8c00",  # orange
    "error": "#757575",         # grey
    "loading": "#1e88e5",       # blue
}

WHISPER_MODELS = ["tiny.en", "tiny", "base.en", "base", "small.en", "small",
                  "medium", "large-v3"]


def make_icon(color: str) -> QIcon:
    pixmap = QPixmap(64, 64)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setBrush(QBrush(QColor(color)))
    painter.setPen(Qt.PenStyle.NoPen)
    painter.drawEllipse(8, 8, 48, 48)
    # microphone slot
    painter.setBrush(QBrush(QColor("white")))
    painter.drawRoundedRect(26, 18, 12, 20, 6, 6)
    painter.drawRect(30, 40, 4, 8)
    painter.end()
    return QIcon(pixmap)


class SettingsDialog(QDialog):
    def __init__(self, cfg: Config, parent=None, config_path=None):
        super().__init__(parent)
        self.cfg = cfg
        self.config_path = config_path  # None -> default config.json
        self.setWindowTitle("Voicely settings")
        form = QFormLayout(self)

        self.hotkey = QLineEdit(cfg.hotkey)
        self.note_hotkey = QLineEdit(cfg.note_hotkey)
        self.meeting_hotkey = QLineEdit(cfg.meeting_hotkey)
        form.addRow("Dictation hotkey (hold)", self.hotkey)
        form.addRow("Voice-note hotkey (hold)", self.note_hotkey)
        form.addRow("Meeting hotkey (toggle)", self.meeting_hotkey)

        self.whisper_model = QComboBox()
        self.whisper_model.addItems(WHISPER_MODELS)
        if cfg.whisper_model not in WHISPER_MODELS:
            self.whisper_model.addItem(cfg.whisper_model)
        self.whisper_model.setCurrentText(cfg.whisper_model)
        form.addRow("Whisper model", self.whisper_model)

        self.ollama_model = QLineEdit(cfg.ollama_model)
        form.addRow("Ollama model", self.ollama_model)
        self.embed_model = QLineEdit(cfg.embed_model)
        form.addRow("Embedding model", self.embed_model)

        self.delivery = QComboBox()
        self.delivery.addItems(["clipboard", "sendinput"])
        self.delivery.setCurrentText(cfg.delivery_method)
        form.addRow("Text injection", self.delivery)

        self.min_words = QSpinBox()
        self.min_words.setRange(0, 100)
        self.min_words.setValue(cfg.min_words_for_llm)
        form.addRow("Min words for LLM cleanup", self.min_words)

        self.api_port = QSpinBox()
        self.api_port.setRange(1024, 65535)
        self.api_port.setValue(cfg.api_port)
        form.addRow("Local API port", self.api_port)

        self.encrypt = QCheckBox("Encrypt notes at rest")
        self.encrypt.setChecked(cfg.encrypt_at_rest)
        form.addRow(self.encrypt)
        self.save_dictations = QCheckBox("Save dictations to the vault")
        self.save_dictations.setChecked(cfg.save_dictations)
        form.addRow(self.save_dictations)
        self.cloud = QCheckBox("Cloud formatter (opt-in; off = fully local)")
        self.cloud.setChecked(cfg.cloud_formatter_enabled)
        form.addRow(self.cloud)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        form.addRow(buttons)

    def apply(self) -> Config:
        cfg = self.cfg
        cfg.hotkey = self.hotkey.text().strip()
        cfg.note_hotkey = self.note_hotkey.text().strip()
        cfg.meeting_hotkey = self.meeting_hotkey.text().strip()
        cfg.whisper_model = self.whisper_model.currentText()
        cfg.ollama_model = self.ollama_model.text().strip()
        cfg.embed_model = self.embed_model.text().strip()
        cfg.delivery_method = self.delivery.currentText()
        cfg.min_words_for_llm = self.min_words.value()
        cfg.api_port = self.api_port.value()
        cfg.encrypt_at_rest = self.encrypt.isChecked()
        cfg.save_dictations = self.save_dictations.isChecked()
        cfg.cloud_formatter_enabled = self.cloud.isChecked()
        save_config(cfg, self.config_path)
        return cfg


class TrayController(QObject):
    status_changed = Signal(str, str)

    def __init__(self, cfg: Config, serve_api: bool = False):
        super().__init__()
        self.cfg = cfg
        self.serve_api = serve_api
        self.app_core = VoicelyApp(cfg, self._on_status_threadsafe)
        self.hotkeys: Any = None
        self.api_server: Any = None

        self.tray = QSystemTrayIcon(make_icon(STATE_COLORS["loading"]))
        self.tray.setToolTip("Voicely — loading model...")
        self.menu = QMenu()
        self.status_action = QAction("Loading model...")
        self.status_action.setEnabled(False)
        self.menu.addAction(self.status_action)
        self.menu.addSeparator()

        self.meeting_action = QAction("Start meeting capture")
        self.meeting_action.triggered.connect(self._toggle_meeting)
        self.menu.addAction(self.meeting_action)

        open_vault = QAction("Open vault folder")
        open_vault.triggered.connect(self._open_vault)
        self.menu.addAction(open_vault)

        settings = QAction("Settings...")
        settings.triggered.connect(self._open_settings)
        self.menu.addAction(settings)

        self.menu.addSeparator()
        quit_action = QAction("Quit")
        quit_action.triggered.connect(self._quit)
        self.menu.addAction(quit_action)

        # Keep references so Qt doesn't garbage-collect the actions.
        self._actions = [open_vault, settings, quit_action]
        self.tray.setContextMenu(self.menu)
        self.status_changed.connect(self._on_status)

    # --- lifecycle -----------------------------------------------------------

    def start(self) -> None:
        self.tray.show()
        threading.Thread(target=self._startup_worker, daemon=True).start()

    def _startup_worker(self) -> None:
        try:
            self.app_core.startup()
            if self.serve_api:
                from .query_api import serve_in_thread

                self.api_server = serve_in_thread(
                    self.app_core.store, self.app_core.indexer, self.cfg)
            self.hotkeys = self.app_core.build_hotkeys()
            self.hotkeys.start()
            self._on_status_threadsafe(
                "idle", f"ready — hold {self.cfg.hotkey} to dictate")
        except Exception as exc:
            self._on_status_threadsafe("error", type(exc).__name__)

    def _quit(self) -> None:
        if self.hotkeys is not None:
            self.hotkeys.stop()
        if self.api_server is not None:
            self.api_server.stop()
        self.app_core.shutdown()
        QApplication.quit()

    # --- status plumbing -----------------------------------------------------

    def _on_status_threadsafe(self, state: str, detail: str) -> None:
        self.status_changed.emit(state, detail)  # queued to the GUI thread

    def _on_status(self, state: str, detail: str) -> None:
        self.tray.setIcon(make_icon(STATE_COLORS.get(state, "#757575")))
        text = f"{state}{f' — {detail}' if detail else ''}"
        self.tray.setToolTip(f"Voicely: {text}")
        self.status_action.setText(text)
        self.meeting_action.setText(
            "Stop meeting capture" if self.app_core.meeting_active
            else "Start meeting capture")
        if state == "error":
            self.tray.showMessage("Voicely error", detail,
                                  QSystemTrayIcon.MessageIcon.Warning, 4000)
        elif detail.startswith(("note saved", "meeting saved")):
            self.tray.showMessage("Voicely", detail,
                                  QSystemTrayIcon.MessageIcon.Information, 3000)

    # --- menu actions ---------------------------------------------------------

    def _toggle_meeting(self) -> None:
        threading.Thread(target=self.app_core.toggle_meeting, daemon=True).start()

    def _open_vault(self) -> None:
        vault = self.cfg.vault_path()
        vault.mkdir(parents=True, exist_ok=True)
        if sys.platform == "win32":
            subprocess.Popen(["explorer", str(vault)])
        elif sys.platform == "darwin":
            subprocess.Popen(["open", str(vault)])
        else:
            subprocess.Popen(["xdg-open", str(vault)])

    def _open_settings(self) -> None:
        dialog = SettingsDialog(self.cfg)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            dialog.apply()
            QMessageBox.information(
                None, "Voicely",
                "Settings saved. Restart Voicely to apply hotkey/model changes.")


def run_tray(cfg: Config, serve_api: bool = False) -> int:
    qt_app = QApplication.instance() or QApplication(sys.argv)
    qt_app.setQuitOnLastWindowClosed(False)  # closing dialogs must not exit
    if not QSystemTrayIcon.isSystemTrayAvailable():
        print("No system tray available on this desktop.", file=sys.stderr)
        return 1
    controller = TrayController(cfg, serve_api=serve_api)
    controller.start()
    return qt_app.exec()
