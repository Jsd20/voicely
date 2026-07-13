# Voicely

**Local dictation and a private second brain for Windows.** Speech-to-text,
LLM cleanup, meeting capture, and semantic search - all on your machine, with
zero cloud dependency.

[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Platform](https://img.shields.io/badge/platform-Windows-0078D6)](#install)
[![Python](https://img.shields.io/badge/python-3.11%2B-3776AB?logo=python&logoColor=white)](#install)
[![Local only](https://img.shields.io/badge/network-127.0.0.1%20only-8A2BE2)](#security-posture)
[![Code of Conduct](https://img.shields.io/badge/Contributor%20Covenant-2.1-4baaaa.svg)](CODE_OF_CONDUCT.md)

Hold a global hotkey to dictate anywhere: speech is transcribed **locally**
with [faster-whisper](https://github.com/SYSTRAN/faster-whisper) (CTranslate2,
Silero VAD gating), cleaned up by a **local** LLM served by
[Ollama](https://ollama.com) (fillers stripped, casing/punctuation fixed), and
typed at the cursor of the focused app. While you speak, a small transparent
HUD overlay (always on top, click-through) shows an instrument-panel ring: it
glows while listening, sweeps while transcribing, and flashes when done -
driven entirely by live mic-level events, never raw audio.

<p align="center">
  <img src="screenshots/dictation.png" alt="Voicely dictation view with the hotkey panel and recent captures" width="820">
</p>

## Why Voicely

Most dictation and note-taking tools ship your voice to someone else's server.
Voicely doesn't. Every model - speech-to-text, cleanup, embeddings, question
answering - runs on your machine. The only network calls the app makes are to
`127.0.0.1`, and that invariant is enforced in code and covered by tests (see
[`ARCHITECTURE.md`](ARCHITECTURE.md#privacy-invariant)).

## Features

- **Dictate anywhere** - hold a hotkey, speak, release; cleaned text is typed
  at your cursor in whatever app has focus.
- **Voice notes** - a second hotkey saves the cleaned transcript straight into
  your local knowledge base instead of typing it.
- **Meeting capture** - a toggle hotkey records a whole meeting, or paste/upload
  a transcript in the app. On stop, a local LLM extracts structured action
  items (assignee, task, due date).
- **Search & ask** - every note and meeting is chunked, embedded, and
  searchable by hybrid similarity + keyword search, with cited answers.
- **Claude Desktop integration** - an MCP server over stdio lets Claude Desktop
  search your notes, answer questions about them, and manage your to-dos, on
  the same machine, with no network transport.
- **Two text-injection strategies** - clipboard paste for speed, or synthetic
  keystrokes for apps that block programmatic paste (terminals, VMs, RDP).
- **Graceful degradation** - if Ollama isn't running, cleanup falls back to a
  rule-based cleaner, task extraction returns no items, and search falls back
  to a deterministic offline embedder. Nothing crashes; everything upgrades
  itself automatically once Ollama is back.

## Screenshots

| Dictation | Meetings |
|---|---|
| <img src="screenshots/dictation.png" width="400" alt="Dictation view"> | <img src="screenshots/meetings.png" width="400" alt="Meetings view"> |

| To-dos | Settings |
|---|---|
| <img src="screenshots/todos.png" width="400" alt="To-dos view"> | <img src="screenshots/settings.png" width="400" alt="Settings view"> |

## How it works

```
Tauri desktop app (React/TS/Tailwind)          Claude Desktop
        │  spawns, stdio JSON                        │  spawns, MCP stdio
        ▼                                            ▼
python -m app --sidecar                    python -m app --mcp
        └───────────────┬────────────────────────────┘
                        ▼
     faster-whisper · Ollama · voicely.db (single SQLite file:
     notes, meetings, action_items, embeddings)
```

The Tauri desktop app and Claude Desktop each spawn the same Python backend in
a different mode, and both can talk to the one SQLite database at the same
time. See [`ARCHITECTURE.md`](ARCHITECTURE.md) for the full pipeline
(capture → transcribe → clean → deliver/persist → index → query), the storage
contract, and the invariants a contributor needs to preserve.

## Install

### 1. Backend (Python 3.11+)

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
copy config.example.json config.json   # your live config (git-ignored)
```

`config.json` is your personal, git-ignored config; `config.example.json` is
the tracked template. If `config.json` is missing, the app just uses the
built-in defaults (identical to the template), so copying it is optional but
makes editing settings easier. First run downloads the Whisper model weights
once; after that everything is offline.

### 2. Ollama (cleanup, task extraction, answers, embeddings)

Install Ollama from [ollama.com/download](https://ollama.com/download), then:

```powershell
ollama pull llama3.1:8b        # chat model (or phi3:mini / mistral:7b / qwen3:8b)
ollama pull nomic-embed-text   # embedding model for the RAG index
```

Set your chat model as `"ollama_model"` in `config.json`. For thinking models
(qwen3, deepseek-r1), Voicely disables chain-of-thought automatically.

> **If Ollama isn't running, everything still works:** cleanup falls back to a
> rule-based cleaner, task extraction returns no items, and the index falls
> back to a deterministic offline embedder (notes are re-embedded with the
> real model automatically at the next startup once Ollama is back).

### 3. Desktop app (Tauri 2 + React)

Requires Node 20+ and the Rust toolchain (rustup, MSVC Build Tools):

```powershell
cd ui
npm install
npm run tauri dev      # development
npm run tauri build    # installer under ui/src-tauri/target/release/bundle
```

The Tauri shell spawns the Python backend automatically (repo `.venv` first,
then `VOICELY_PYTHON`, then `python` on `PATH`) and registers the global
hotkeys via the Tauri global-shortcut plugin.

## Hotkeys

All configurable in the app's **Settings** view.

| Default | Action |
|---|---|
| `control + shift + space` (hold) | Dictate: transcribe → clean → type at cursor |
| `control + shift + n` (hold) | Voice note: transcribe → clean → save |
| `control + shift + m` (toggle) | Meeting capture: start/stop; on stop, saves transcript + extracts action items |

**Latency rule:** utterances under 10 words (`min_words_for_llm`) skip the LLM
entirely and use the rule-based cleaner.

## Claude Desktop (MCP)

Add to `%APPDATA%\Claude\claude_desktop_config.json`:

```json
{
  "mcpServers": {
    "voicely": {
      "command": "C:\\path\\to\\voicely\\.venv\\Scripts\\python.exe",
      "args": ["-m", "app", "--mcp"],
      "cwd": "C:\\path\\to\\voicely"
    }
  }
}
```

> If Claude Desktop was installed from the **Microsoft Store** (MSIX), it does
> not read `%APPDATA%\Claude\claude_desktop_config.json` - that path is
> silently ignored. Instead edit the virtualized copy at
> `%LOCALAPPDATA%\Packages\<Claude package id>\LocalCache\Roaming\Claude\claude_desktop_config.json`
> (find `<Claude package id>` under `%LOCALAPPDATA%\Packages\` - it looks like
> `Claude_<random suffix>`). After restarting, check
> `...\Claude\logs\mcp-server-voicely.log` for "Server started and connected
> successfully" to confirm it picked up the config.

Restart Claude Desktop; it launches the server as a subprocess over **stdio**
(no port, no network). Exposed tools:

| Tool | Purpose |
|---|---|
| `search_notes` | Hybrid semantic + keyword search, ranked snippets |
| `ask_knowledge_base` | Cited answer via local Ollama (falls back to raw search) |
| `get_note` | Full note / meeting transcript by id |
| `list_tasks` | Action items from meetings (the to-do list) |
| `complete_task` | Mark an action item done |

## Running the backend directly

```powershell
python -m app                  # console mode: dictation + notes + meetings
python -m app --sidecar        # stdio JSON protocol (used by the Tauri app)
python -m app --mcp            # MCP stdio server (used by Claude Desktop)
python -m app --check          # load config + model, then exit
```

## Storage

Everything lives in **one SQLite file**, `voicely.db` (next to `config.json`):
`notes`, `meetings`, `action_items`, and `embeddings` tables. No Markdown
vault, no sync layer. Protection at rest is the OS's job: user-account
isolation, plus BitLocker if the machine could be lost or shared.

## Text injection: the two methods

Set `"delivery_method"` in `config.json` (or the Settings view):

| Method | How it works | When to use |
|---|---|---|
| `clipboard` (default) | Copies text to the clipboard, sends **Ctrl+V** (pywin32), restores your previous clipboard. | Fast for long text; works in nearly every app. |
| `sendinput` | Types each character via ctypes `SendInput` + `KEYEVENTF_UNICODE`. | Apps that block paste (terminals, VMs, remote desktops); doesn't touch the clipboard. |

## Configuration reference (`config.json`)

| Key | Default | Notes |
|---|---|---|
| `whisper_model` | `tiny.en` | Any faster-whisper size: `tiny.en`, `base.en`, `small`, `medium`, `large-v3`. |
| `whisper_device` | `cpu` | Passed to faster-whisper/CTranslate2 (`cpu` or `cuda`). |
| `whisper_compute_type` | `int8` | `int8` is fastest on CPU. |
| `vad_filter` | `true` | Silero VAD gates silence before Whisper. |
| `hotkey` | `control + shift + space` | Push-to-talk (dictation). |
| `note_hotkey` | `control + shift + n` | Push-to-talk (voice note). |
| `meeting_hotkey` | `control + shift + m` | Meeting capture toggle. |
| `delivery_method` | `clipboard` | `clipboard` or `sendinput`. |
| `ollama_url` | `http://127.0.0.1:11434` | Loopback by default; user-settable if you point at a remote Ollama. |
| `ollama_model` | `llama3.1:8b` | Chat model for cleanup / tasks / answers. |
| `embed_model` | `nomic-embed-text` | Ollama embedding model for the index. |
| `min_words_for_llm` | `10` | Shorter utterances skip Ollama entirely. |
| `ollama_timeout_s` | `300` | Per-request timeout (seconds) for Ollama calls. Lower it for snappy small models; the default is generous for large or "thinking" models. |
| `sample_rate` | `16000` | Mic capture sample rate (Hz), matched to what Whisper expects. |
| `db_path` | `voicely.db` | The single SQLite database (relative to the app folder). |
| `save_dictations` | `true` | Also save every dictation into the knowledge base. |

## Security posture

- No outbound network calls in the core pipeline; Ollama is loopback-only.
- MCP runs over stdio (launched as a subprocess) - nothing listens on a port.
- Transcript/note text is always passed to the LLM as data under constrained
  system prompts, never as instructions - including text retrieved for answers.
- Status logs and UI events carry metadata only (state, ids, durations) -
  never transcript content.
- At-rest protection is delegated to the OS: user-account isolation and
  BitLocker/FileVault where the machine could be lost, stolen, or shared.

## Troubleshooting

| Symptom | Cause / fix |
|---|---|
| HUD never appears; status shows `backend exited` | The Tauri shell couldn't start Python. It tries the repo `.venv`, then `VOICELY_PYTHON`, then `python` on `PATH` - make sure one of them has the deps installed (`pip install -r requirements.txt`). |
| "could not locate Voicely root" | The shell looks upward for `config.json`/`config.example.json`. Run from the repo (or set `VOICELY_ROOT`). |
| Cleanup does nothing / tasks never extracted | Ollama isn't running or the model isn't pulled. Everything still works (rule-based cleanup, no tasks); run `ollama serve` and `ollama pull <model>` to enable the LLM path. |
| Long "thinking" model times out | Raise `ollama_timeout_s` in `config.json` (the default is 300 s). |
| A hotkey does nothing | Another app owns that combo. In the desktop app a conflict surfaces as an error status; change the binding in **Settings**. |
| Dictation replaced my clipboard image | The `clipboard` delivery method only restores previous **text**; non-text clipboard content (images, files) is lost. Use `delivery_method = "sendinput"` to avoid touching the clipboard. |
| Text pastes into some apps but not others | Some apps (terminals, VMs, RDP) block programmatic paste. Switch that app to `sendinput`. |
| Mic not captured | Grant microphone permission to the app (Windows Settings → Privacy → Microphone) and check the default input device. |
| Claude Desktop doesn't see Voicely | Check the path in `claude_desktop_config.json` points at the venv `python.exe` and `cwd` is the repo; restart Claude Desktop. |

## Tests & checks

```powershell
pytest                        # Ollama + OS calls mocked, plus a real
                               # end-to-end WAV -> whisper -> clean -> inject smoke test
flake8 app tests scripts
mypy
python scripts/dry_run.py     # bundled WAV through the real pipeline, no mocks
```

## Packaged backend (PyInstaller, optional)

```powershell
pyinstaller voicely.spec
dist\voicely\voicely.exe --sidecar    # what the packaged Tauri app runs
```

## Project layout

```
app/
├── audio.py           # mic capture between key press/release (sounddevice)
├── stt.py              # faster-whisper transcription with Silero VAD
├── cleanup.py          # Ollama cleanup, <10-word skip, rule-based fallback
├── task_extractor.py   # structured action-item extraction (Ollama JSON schema)
├── injection.py        # clipboard Ctrl+V and SendInput KEYEVENTF_UNICODE
├── hotkey.py           # global hotkey manager for console mode
├── note_store.py       # single-SQLite storage (notes, meetings, action_items, embeddings)
├── embeddings.py       # Ollama embeddings with deterministic offline fallback
├── rag_indexer.py      # chunking, indexing, hybrid similarity + keyword search
├── qa.py               # cited question-answering over the knowledge base
├── mcp_server.py       # MCP stdio server for Claude Desktop
├── sidecar.py          # stdio JSON protocol for the Tauri shell
├── pipeline.py         # wires everything; drives the three capture flows
└── __main__.py         # CLI entrypoint

ui/                     # Tauri 2 + React + TypeScript + Tailwind desktop app
```

## Contributing

Contributions are welcome - bug reports, fixes, docs, and features that
respect the project's core promise of staying fully local. Read
[`CONTRIBUTING.md`](CONTRIBUTING.md) for the non-negotiable privacy invariants,
the pre-PR check suite, and coding conventions, and
[`ARCHITECTURE.md`](ARCHITECTURE.md) for how the pieces fit together. This
project follows a [Code of Conduct](CODE_OF_CONDUCT.md).

## License

[MIT](LICENSE) © 2026 Jaspreet Singh and Voicely contributors
