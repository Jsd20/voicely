# Voicely — local dictation + second brain for Windows

Hold a global hotkey to dictate anywhere: speech is transcribed **locally** with
[faster-whisper](https://github.com/SYSTRAN/faster-whisper) (CTranslate2, Silero
VAD gating), cleaned up by a **local** LLM served by [Ollama](https://ollama.com)
(fillers stripped, casing/punctuation fixed), and typed at the cursor of the
focused app. While you speak, a small transparent **HUD overlay** (always on
top, click-through) shows the signature instrument ring: it glows brass with
your live mic level while listening, sweeps while transcribing, and flashes
sage when done. The animation is driven by RMS amplitude events (~31/sec) —
raw audio never leaves the backend.

Beyond dictation, Voicely is a private second brain:

- **Voice notes** — a second hotkey saves the cleaned transcript into the local
  database instead of typing it.
- **Meeting capture** — a toggle hotkey records a whole meeting (or upload a
  transcript in the app); on stop the transcript is saved and a local LLM
  extracts structured action items (assignee / task / due date).
- **Search & ask** — every note is embedded locally and searchable by hybrid
  similarity + keyword search; answers come with cited sources.
- **Claude Desktop integration** — an MCP server over stdio lets Claude Desktop
  search your notes, answer questions about them, and manage your action items.
  Same machine only; no network transport.

**Zero cloud dependency.** No network calls in the core pipeline (STT, LLM,
injection, storage) — everything talks to `127.0.0.1`. The only optional cloud
feature (`cloud_formatter_enabled`) is off by default.

## Architecture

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

## Install

### Backend (Python 3.11+)

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

First run downloads the Whisper model weights (once); after that everything is
offline.

### Ollama (cleanup, task extraction, answers, embeddings)

Install Ollama from https://ollama.com/download, then:

```powershell
ollama pull llama3.1:8b        # chat model (or phi3:mini / mistral:7b / qwen3:8b)
ollama pull nomic-embed-text   # embedding model for the RAG index
```

Set your chat model as `"ollama_model"` in `config.json`. For thinking models
(qwen3, deepseek-r1) Voicely disables chain-of-thought automatically.

**If Ollama isn't running, everything still works**: cleanup falls back to a
rule-based cleaner, task extraction returns no items, and the index falls
back to a deterministic offline embedder (notes are re-embedded with the real
model automatically at the next startup once Ollama is back).

### Desktop app (Tauri 2 + React)

Requires Node 20+ and the Rust toolchain (rustup, MSVC Build Tools):

```powershell
cd ui
npm install
npm run tauri dev      # development
npm run tauri build    # installer under ui/src-tauri/target/release/bundle
```

The Tauri shell spawns the Python backend automatically (repo venv first, then
`VOICELY_PYTHON`, then `python` on PATH) and registers the global hotkeys via
the Tauri global-shortcut plugin.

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

Restart Claude Desktop; it launches the server as a subprocess over **stdio**
(no port, no network). Exposed tools:

| Tool | Purpose |
|---|---|
| `search_notes` | Hybrid semantic + keyword search, ranked snippets |
| `ask_knowledge_base` | Cited answer via local Ollama (falls back to raw search) |
| `get_note` | Full note / meeting transcript by id |
| `list_tasks` | Action items from meetings (the to-do list) |
| `complete_task` | Mark an action item done |

## Run (backend directly)

```powershell
python -m app                  # console mode: dictation + notes + meetings
python -m app --sidecar        # stdio JSON protocol (used by the Tauri app)
python -m app --mcp            # MCP stdio server (used by Claude Desktop)
python -m app --check          # load config + model, then exit
```

## Hotkeys (all configurable in the app's Settings view)

| Default | Action |
|---|---|
| `control + shift + space` (hold) | Dictate: transcribe → clean → type at cursor |
| `control + shift + n` (hold) | Voice note: transcribe → clean → save |
| `control + shift + m` (toggle) | Meeting capture: start/stop; on stop, saves transcript + extracts action items |

**Latency rule:** utterances under 10 words (`min_words_for_llm`) skip the LLM
entirely and use the rule-based cleaner.

## Storage

Everything lives in **one SQLite file**, `voicely.db` (next to `config.json`):
`notes`, `meetings`, `action_items` and `embeddings` tables. No Markdown vault,
no sync layer. Protection at rest is the OS's job: user-account isolation, plus
BitLocker if the machine could be lost or shared.

## Text injection: the two methods

Set `"delivery_method"` in `config.json` (or the Settings view):

| Method | How it works | When to use |
|---|---|---|
| `"clipboard"` (default) | Copies text to the clipboard, sends **Ctrl+V** (pywin32), restores your previous clipboard. | Fast for long text; works in nearly every app. |
| `"sendinput"` | Types each character via ctypes `SendInput` + `KEYEVENTF_UNICODE`. | Apps that block paste (terminals, VMs, remote desktops); doesn't touch the clipboard. |

## Config reference (`config.json`)

| Key | Default | Notes |
|---|---|---|
| `whisper_model` | `tiny.en` | Any faster-whisper size: `tiny.en`, `base.en`, `small`, `medium`, `large-v3`. |
| `whisper_compute_type` | `int8` | `int8` is fastest on CPU. |
| `vad_filter` | `true` | Silero VAD gates silence before Whisper. |
| `hotkey` | `control + shift + space` | Push-to-talk (dictation). |
| `note_hotkey` | `control + shift + n` | Push-to-talk (voice note). |
| `meeting_hotkey` | `control + shift + m` | Meeting capture toggle. |
| `delivery_method` | `clipboard` | `clipboard` or `sendinput`. |
| `ollama_model` | `llama3.1:8b` | Chat model for cleanup / tasks / answers. |
| `embed_model` | `nomic-embed-text` | Ollama embedding model for the index. |
| `min_words_for_llm` | `10` | Shorter utterances skip Ollama entirely. |
| `db_path` | `voicely.db` | The single SQLite database (relative to the app folder). |
| `save_dictations` | `true` | Also save every dictation into the knowledge base. |
| `cloud_formatter_enabled` | `false` | Off by default; core path never leaves the machine. |

## Security posture

- No outbound network calls in the core pipeline; Ollama is loopback-only.
- MCP runs over stdio (launched as a subprocess) — nothing listens on a port.
- Transcript/note text is always passed to the LLM as data under constrained
  system prompts, never as instructions — including text retrieved for answers.
- Status logs and UI events carry metadata only (state, ids, durations) —
  never transcript content.
- At-rest protection is delegated to the OS: user-account isolation and
  BitLocker/FileVault where the machine could be lost, stolen or shared.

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

## Module layout

- `app/audio.py` — mic capture between key press/release (sounddevice)
- `app/stt.py` — faster-whisper transcription with Silero VAD
- `app/cleanup.py` — Ollama cleanup, <10-word skip, rule-based fallback
- `app/task_extractor.py` — structured action-item extraction (Ollama JSON schema)
- `app/injection.py` — clipboard Ctrl+V and SendInput KEYEVENTF_UNICODE
- `app/hotkey.py` — global hotkey manager for console mode (global-hotkeys)
- `app/note_store.py` — single-SQLite storage (`notes`, `meetings`, `action_items`, `embeddings`)
- `app/embeddings.py` — Ollama embeddings with deterministic offline fallback
- `app/rag_indexer.py` — chunking, indexing, hybrid similarity + keyword search
- `app/qa.py` — cited question-answering over the knowledge base
- `app/mcp_server.py` — MCP stdio server for Claude Desktop
- `app/sidecar.py` — stdio JSON protocol for the Tauri shell
- `app/pipeline.py` — wires everything; drives the three capture flows
- `app/__main__.py` — CLI entrypoint
- `ui/` — Tauri 2 + React + TypeScript + Tailwind desktop app
