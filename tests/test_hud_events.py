"""HUD event contract: RMS level emission and the status transitions the
overlay animates through (listening -> processing -> done), all mocked —
no audio device, STT model, or Ollama involved.
"""

import io
import json
from unittest import mock

import numpy as np

from app.audio import Recorder
from app.config import Config
from app.sidecar import Sidecar


def emitted_events(out: io.StringIO) -> list[dict]:
    return [json.loads(line) for line in out.getvalue().splitlines()]


def test_recorder_reports_block_rms():
    levels: list[float] = []
    recorder = Recorder(on_level=levels.append)
    block = np.full((512, 1), 0.5, dtype=np.float32)
    recorder._callback(block, 512, None, None)
    assert levels == [0.5]


def test_recorder_without_level_callback_still_buffers():
    recorder = Recorder()
    block = np.full((512, 1), 0.25, dtype=np.float32)
    recorder._callback(block, 512, None, None)
    assert recorder.stop().size == 512


def test_sidecar_emits_level_events():
    out = io.StringIO()
    sidecar = Sidecar(Config(db_path=":memory:"), out=out)
    # The pipeline wires the recorder's on_level straight to the sidecar.
    assert sidecar.app.recorder.on_level is not None
    sidecar.app.recorder.on_level(0.25004)
    events = emitted_events(out)
    assert events == [{"event": "level", "rms": 0.25}]
    sidecar.app.shutdown()


def test_dictation_status_transitions_for_hud(tmp_path):
    """The exact sequence the HUD animates: recording -> transcribing -> idle."""
    cfg = Config(db_path=str(tmp_path / "voicely.db"), save_dictations=False)
    out = io.StringIO()
    sidecar = Sidecar(cfg, out=out)
    app = sidecar.app
    with mock.patch.object(app.recorder, "start"), \
         mock.patch.object(app.recorder, "stop",
                           return_value=np.zeros(16000, dtype=np.float32)), \
         mock.patch.object(app.transcriber, "transcribe",
                           return_value="hello world"), \
         mock.patch("app.pipeline.clean_transcript",
                    return_value=("Hello world.", "rules")), \
         mock.patch("app.pipeline.inject_text", return_value="clipboard"):
        sidecar.handle(json.dumps({"id": 1, "cmd": "dictate_start"}))
        sidecar.handle(json.dumps({"id": 2, "cmd": "dictate_stop"}))
    states = [e["state"] for e in emitted_events(out) if e.get("event") == "status"]
    assert states == ["recording", "transcribing", "idle"]
    app.shutdown()


def test_error_status_reaches_hud(tmp_path):
    cfg = Config(db_path=str(tmp_path / "voicely.db"), save_dictations=False)
    out = io.StringIO()
    sidecar = Sidecar(cfg, out=out)
    app = sidecar.app
    with mock.patch.object(app.recorder, "start"), \
         mock.patch.object(app.recorder, "stop",
                           return_value=np.zeros(16000, dtype=np.float32)), \
         mock.patch.object(app.transcriber, "transcribe",
                           return_value="hello world"), \
         mock.patch("app.pipeline.clean_transcript",
                    side_effect=RuntimeError("boom")):
        sidecar.handle(json.dumps({"id": 1, "cmd": "dictate_start"}))
        sidecar.handle(json.dumps({"id": 2, "cmd": "dictate_stop"}))
    states = [e["state"] for e in emitted_events(out) if e.get("event") == "status"]
    assert states == ["recording", "transcribing", "error"]
    app.shutdown()
