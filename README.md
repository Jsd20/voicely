# Voicely — local WhisperFlow-style dictation for Windows

Press-and-hold a global hotkey to dictate anywhere. On release, your speech is
transcribed **locally** with [faster-whisper](https://github.com/SYSTRAN/faster-whisper)
(CTranslate2, Silero VAD gating), cleaned up by a **local** LLM served by
[Ollama](https://ollama.com) (fillers stripped, casing/punctuation fixed), and the
cleaned text is injected at the cursor of whatever app has focus.

No cloud calls in the core path. Batch-after-silence transcription (no streaming).

Architecture inspired by [bubnyukab/whisperflow-windows](https://github.com/bubnyukab/whisperflow-windows)
and [drajb/whisper-local](https://github.com/drajb/whisper-local).

## Install

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

First run downloads the Whisper model weights (once); after that everything is offline.

## Ollama setup (transcript cleanup)

Install Ollama from https://ollama.com/download, then pull the cleanup model:

```powershell
ollama pull llama3.1:8b        # default
# lighter alternatives (set "ollama_model" in config.json):
ollama pull phi3:mini
ollama pull mistral:7b
```

Any locally pulled model works — set its name as `"ollama_model"` (this repo's
`config.json` ships pointing at `qwen3:8b`). For thinking models (qwen3,
deepseek-r1) Voicely disables chain-of-thought automatically to keep latency low.

If Ollama isn't running, Voicely falls back to a built-in rule-based cleaner —
dictation keeps working. **Latency rule:** utterances under 10 words
(`min_words_for_llm`) always skip the LLM and use the rule-based cleaner.

## Run

```powershell
python -m app            # start dictation
python -m app --help
python -m app --check    # load config + whisper model, then exit
```

## Hotkey setup

Default push-to-talk is **Ctrl+Shift+Space**: hold it down to record, release to
transcribe-and-type. Change it in `config.json`:

```json
"hotkey": "control + shift + space"
```

Format is the [global-hotkeys](https://pypi.org/project/global-hotkeys/) binding
string: modifier and key names joined with ` + `, e.g. `"window + z"`,
`"control + alt + d"`, `"f9"`. The hotkey is system-wide (WinAPI), so pick a
combo not used by other apps.

## Text injection: the two methods

Set `"delivery_method"` in `config.json`:

| Method | How it works | When to use |
|---|---|---|
| `"clipboard"` (default) | Copies the text to the clipboard, sends **Ctrl+V** (pywin32), then restores your previous clipboard text. | Fast for long text; works in nearly every app. |
| `"sendinput"` | Types each character with ctypes `SendInput` + `KEYEVENTF_UNICODE`. | Apps that block paste (some terminals, VMs, remote desktops); doesn't touch the clipboard. Slower for long text. |

## Config reference (`config.json`)

| Key | Default | Notes |
|---|---|---|
| `whisper_model` | `tiny.en` | Any faster-whisper size: `tiny.en`, `base`, `small`, `medium`, `large-v3`. Bigger = more accurate, slower. |
| `whisper_compute_type` | `int8` | `int8` is fastest on CPU. |
| `vad_filter` | `true` | Silero VAD gates silence before Whisper. |
| `hotkey` | `control + shift + space` | Push-to-talk combo. |
| `delivery_method` | `clipboard` | `clipboard` or `sendinput`. |
| `ollama_model` | `llama3.1:8b` | Or `phi3:mini`, `mistral:7b`, ... |
| `min_words_for_llm` | `10` | Shorter utterances skip Ollama entirely. |
| `cloud_formatter_enabled` | `false` | Off by default; core path never leaves the machine. |

## Tests & dry run

```powershell
pytest                        # smoke tests (Ollama + OS calls mocked)
python scripts/dry_run.py     # bundled WAV -> VAD -> whisper -> cleanup -> print
```

## Module layout

- `app/audio.py` — mic capture between key press/release (sounddevice)
- `app/stt.py` — faster-whisper transcription with `vad_filter=True`
- `app/cleanup.py` — Ollama cleanup, <10-word skip, rule-based fallback
- `app/injection.py` — clipboard Ctrl+V and SendInput KEYEVENTF_UNICODE
- `app/hotkey.py` — global push-to-talk (global-hotkeys + WinAPI)
- `app/__main__.py` — wiring / main loop
