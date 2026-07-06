# Voicely — local dictation + second brain for Windows

Hold a global hotkey to dictate anywhere: speech is transcribed **locally** with
[faster-whisper](https://github.com/SYSTRAN/faster-whisper) (CTranslate2, Silero
VAD gating), cleaned up by a **local** LLM served by [Ollama](https://ollama.com)
(fillers stripped, casing/punctuation fixed), and typed at the cursor of the
focused app.

Beyond dictation, Voicely is a private second brain:

- **Voice notes** — a second hotkey saves the cleaned transcript into an
  encrypted Markdown vault (Obsidian-style YAML frontmatter) instead of typing it.
- **Meeting capture** — a toggle hotkey records a whole meeting; on stop the
  transcript is saved and a local LLM extracts structured action items
  (assignee / task / due date) into the note.
- **RAG search & ask** — every note is embedded locally and searchable by
  similarity; a localhost-only, token-protected API answers questions about
  your notes with cited sources.

**Zero cloud dependency.** No network calls in the core pipeline (STT, LLM,
injection, storage) — everything talks to `127.0.0.1`. The only optional cloud
feature (`cloud_formatter_enabled`) is off by default.

## Install

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

First run downloads the Whisper model weights (once); after that everything is
offline.

### Ollama setup (cleanup, task extraction, RAG answers, embeddings)

Install Ollama from https://ollama.com/download, then:

```powershell
ollama pull llama3.1:8b        # chat model (or phi3:mini / mistral:7b / qwen3:8b)
ollama pull nomic-embed-text   # embedding model for the RAG index
```

Set your chat model as `"ollama_model"` in `config.json`. For thinking models
(qwen3, deepseek-r1) Voicely disables chain-of-thought automatically.

**If Ollama isn't running, everything still works**: cleanup falls back to a
rule-based cleaner, task extraction returns no items, and the RAG index falls
back to a deterministic offline embedder (notes are re-embedded with the real
model automatically at the next startup once Ollama is back).

## Run

```powershell
python -m app                  # console mode: dictation + notes + meetings
python -m app --tray           # system tray UI (recommended)
python -m app --serve          # also start the localhost RAG API
python -m app --tray --serve   # everything
python -m app --check          # load config + model, then exit
python -m app --help
```

## Hotkeys (all configurable in `config.json`)

| Default | Action |
|---|---|
| `control + shift + space` (hold) | Dictate: transcribe → clean → type at cursor |
| `control + shift + n` (hold) | Voice note: transcribe → clean → save to vault |
| `control + shift + m` (toggle) | Meeting capture: start/stop; on stop, saves transcript + extracts action items |

Binding format is the [global-hotkeys](https://pypi.org/project/global-hotkeys/)
string: `"window + z"`, `"control + alt + d"`, `"f9"`, ...

**Latency rule:** utterances under 10 words (`min_words_for_llm`) skip the LLM
entirely and use the rule-based cleaner.

## The vault (second brain)

Notes live in `vault/` as Markdown with YAML frontmatter:

```markdown
---
id: meeting-20260707-1430
title: Sprint planning
date: 2026-07-07T14:30:00
participants: [Alice, Bob]
tags: [meeting]
---

**Transcript:**

We agreed to ship the beta on Friday. ...

**Action Items:**

- [ ] **Alice:** Draft the spec by 2026-07-10
```

- **Encryption at rest** (`encrypt_at_rest`, default on): note files are
  Fernet-encrypted (`.md.enc`), and content columns in the SQLite index are
  encrypted too. The vault key is wrapped with Windows DPAPI (user-scoped) in
  `vault/vault.key`. Turn encryption off to get plain `.md` files you can open
  directly in Obsidian.
- SQLite (`vault/index.db`) mirrors notes and holds `meetings`, `action_items`
  and `embeddings` tables.
- Files added or edited externally are picked up at startup (`sync_from_vault`)
  and (re)indexed for search.

## Local RAG API

Started with `--serve`. Binds to `127.0.0.1` **only** (refuses anything else)
and requires a bearer token, auto-generated at `vault/api_token`:

```powershell
$token = Get-Content vault\api_token
curl -X POST http://127.0.0.1:8756/search -H "Authorization: Bearer $token" `
     -H "Content-Type: application/json" -d '{"query": "beta launch date"}'
curl -X POST http://127.0.0.1:8756/ask -H "Authorization: Bearer $token" `
     -H "Content-Type: application/json" -d '{"question": "When does the beta ship?"}'
```

`/search` returns ranked notes with snippets; `/ask` runs the RAG chain
(retrieve → build context → Ollama) and returns an answer plus the source
notes it used. Retrieved note text is passed to the LLM strictly as data under
a constrained system prompt — instructions inside notes are not executed.

## Text injection: the two methods

Set `"delivery_method"` in `config.json`:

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
| `embed_model` | `nomic-embed-text` | Ollama embedding model for the RAG index. |
| `min_words_for_llm` | `10` | Shorter utterances skip Ollama entirely. |
| `vault_dir` | `vault` | Note vault location (relative to the app folder). |
| `encrypt_at_rest` | `true` | Fernet-encrypt notes + DB content (DPAPI-wrapped key). |
| `save_dictations` | `true` | Also save every dictation into the vault. |
| `api_host` / `api_port` | `127.0.0.1` / `8756` | RAG API; loopback only, token-protected. |
| `cloud_formatter_enabled` | `false` | Off by default; core path never leaves the machine. |

The tray UI (`--tray`) has a settings dialog that edits this file for you.

## Security posture

- No outbound network calls in the core pipeline; Ollama and the API are loopback-only.
- The API requires `Authorization: Bearer <token>`; the token file is created `0600`.
- Notes, transcripts and index content are encrypted at rest by default.
- Transcript/note text is always passed to the LLM as data under constrained
  system prompts, never as instructions.
- Status logs and tray notifications carry metadata only (state, ids,
  durations) — never transcript content.

## Tests & checks

```powershell
pytest                        # 41 tests; Ollama + OS calls mocked, plus a real
                              # end-to-end WAV -> whisper -> clean -> inject smoke test
flake8 app tests scripts
mypy
python scripts/dry_run.py     # bundled WAV through the real pipeline, no mocks
```

## Packaged build (PyInstaller)

```powershell
pip install pyinstaller
pyinstaller voicely.spec
dist\voicely\voicely.exe --help
```

Produces `dist/voicely/voicely.exe` (one-dir build). `config.json` and the
`vault/` folder live next to the exe.

## Module layout

- `app/audio.py` — mic capture between key press/release (sounddevice)
- `app/stt.py` — faster-whisper transcription with Silero VAD
- `app/cleanup.py` — Ollama cleanup, <10-word skip, rule-based fallback
- `app/task_extractor.py` — structured action-item extraction (Ollama JSON schema)
- `app/injection.py` — clipboard Ctrl+V and SendInput KEYEVENTF_UNICODE
- `app/hotkey.py` — global hotkey manager (global-hotkeys / WinAPI)
- `app/crypto.py` — Fernet at-rest encryption, DPAPI-wrapped vault key
- `app/note_store.py` — Markdown vault + SQLite (`notes`, `meetings`, `action_items`, `embeddings`)
- `app/embeddings.py` — Ollama embeddings with deterministic offline fallback
- `app/rag_indexer.py` — chunking, indexing, cosine similarity search
- `app/query_api.py` — FastAPI `/search` + `/ask`, loopback-only, bearer token
- `app/pipeline.py` — wires everything; drives the three hotkey flows
- `app/ui_tray.py` — PySide6 tray icon, notifications, settings dialog
- `app/__main__.py` — CLI entrypoint
