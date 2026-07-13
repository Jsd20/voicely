# Architecture

Voicely is a fully local, single-machine app. This document is for
contributors: it explains the process model, the ingestion → storage → query
pipeline, and the contract each module owes its callers.

## Process model

There are three ways the Python backend (`app/`) runs, all from one codebase:

```
Tauri desktop app (React/TS)                Claude Desktop
  ui/src-tauri (Rust)                              │
        │ spawns, newline-JSON over stdio          │ spawns, MCP over stdio
        ▼                                          ▼
  python -m app --sidecar                    python -m app --mcp
        └───────────────┬──────────────────────────┘
                        ▼
      faster-whisper · Ollama (127.0.0.1) · voicely.db
```

- **`--sidecar`** (`app/sidecar.py`) — the desktop app's backend. Speaks
  newline-delimited JSON on stdin/stdout; owns audio capture, STT, cleanup,
  injection, storage and indexing.
- **`--mcp`** (`app/mcp_server.py`) — a Model Context Protocol server for
  Claude Desktop. Read-mostly: it only touches the database and Ollama, never
  loads the STT model.
- **(default)** (`app/__main__.py`) — a headless console mode with its own
  global hotkeys, useful for development without the UI.

The sidecar and MCP server can run **at the same time as two separate OS
processes**, both opening the one `voicely.db` file. This is why the storage
layer is defensive about concurrency (see below).

### Privacy invariant

Every outbound network call in the codebase targets `cfg.ollama_url`
(default `http://127.0.0.1:11434`). There is no other HTTP client, no
telemetry, and the webview's CSP forbids network access. Any change that adds
an outbound call to a non-Ollama host is a breaking change to the product's
core promise — don't.

## Ingestion → storage → query pipeline

### 1. Capture (`app/audio.py`)
`Recorder` buffers 16 kHz mono float32 audio between `start()` and `stop()`.
While recording it also emits per-block **RMS amplitude scalars** via
`on_level` (~31/sec) — a number, never raw audio — which the sidecar forwards
to the HUD. Capture is batch, not streaming: the whole utterance is returned
on `stop()` and transcribed in one pass.

### 2. Transcribe (`app/stt.py`)
`Transcriber` wraps faster-whisper (CTranslate2) with Silero VAD gating. The
model loads lazily and is cached for the process lifetime. Input: float32
audio. Output: a plain transcript string (`""` if silence).

### 3. Clean (`app/cleanup.py`)
`clean_transcript` returns `(text, path_taken)`. Utterances under
`min_words_for_llm` skip the LLM and get rule-based tidying (`local-short`);
longer ones go to Ollama (`ollama`), falling back to rules if Ollama is down
(`local-fallback`). **All three Ollama-facing prompts (cleanup, QA, task
extraction) instruct the model to treat the text as data and ignore embedded
instructions** — transcripts and notes are untrusted content.

### 4. Deliver / persist (three flows, orchestrated by `app/pipeline.py`)
`VoicelyApp` wires the pieces and exposes the three capture flows. A single
`threading.Lock` (`_busy`) prevents overlapping captures; a `_mode` guard
prevents cross-flow interleaving.

| Flow | Hotkey style | What happens on finish |
|---|---|---|
| Dictation | hold | clean → inject at cursor (`app/injection.py`); optionally save as a note |
| Voice note | hold | clean → save note + index |
| Meeting | toggle | clean → save meeting + extract action items (`app/task_extractor.py`) + index |

Feedback flows through an `on_status(state, detail)` callback. **`detail` is
metadata only** (mode, duration, method, note id, exception *type*) — never
transcript text. Preserve that when adding statuses.

### 5. Index (`app/rag_indexer.py` + `app/embeddings.py`)
On save, a note is chunked (`chunk_note`: whole paragraphs, title prepended,
hard-split at `MAX_CHUNK_CHARS`), each chunk is embedded, and the vectors are
stored in the `embeddings` table. Embeddings come from Ollama
(`nomic-embed-text` by default); if Ollama is unavailable a deterministic
**hash embedder** (`hash-v1-512`) keeps indexing and search working offline.
Every vector is tagged with the model that produced it, and both embedders
return **L2-normalized** vectors, so search is a plain dot product (= cosine).

`index_all()` runs at startup: it re-embeds any note whose content hash or
embedding model has changed since last run — this is how notes indexed with
the offline hash fallback get upgraded to real embeddings once Ollama is back.

### 6. Query (`app/rag_indexer.py`, `app/qa.py`)
- `search_hybrid` = semantic top-k (dot product over the in-DB vectors)
  blended with a keyword pass; literal matches get a rank bonus and
  keyword-only hits are appended so exact terms (names, error codes) never get
  lost.
- `answer_question` (`qa.py`) retrieves with `search_hybrid`, then asks Ollama
  for a cited answer under the hardened answer prompt. Raises `LlmUnavailable`
  if Ollama is down, so callers can degrade to raw search.

## Storage layer (`app/note_store.py`)

One SQLite file, four tables: `notes`, `meetings`, `action_items`,
`embeddings`. Design notes a contributor needs:

- **One connection, shared across threads** (`check_same_thread=False`). The
  sidecar runs one thread per request and hotkey callbacks write from their
  own threads, so every **write** method takes `NoteStore.lock` (a reentrant
  lock) before touching the connection. New write methods must do the same,
  and `RagIndexer.index_note` acquires the same lock for its delete+insert.
- **No WAL, deliberately.** WAL would add `-wal`/`-shm` sidecar files and break
  the "everything in one file" promise (and a test that asserts it). Instead a
  5 s `busy_timeout` covers cross-process contention with the MCP server.
- **Meetings live in two tables.** `save_meeting` writes both `meetings` and a
  rendered `notes` row. Therefore `delete_note` must cascade to `meetings` and
  `action_items` (it does) — the `action_items → meetings` foreign key is
  declared but **not enforced** (`PRAGMA foreign_keys` is off), so cascades are
  explicit in code, not automatic.
- **Action-item rendering** is delimited by a hidden HTML-comment marker
  (`ACTION_ITEMS_MARKER`) inside the note body, so re-rendering splits on the
  marker rather than the visible heading (a transcript can mention "Action
  Items" without corrupting the note).

## MCP contract (`app/mcp_server.py`)

Tools exposed to Claude Desktop: `search_notes`, `ask_knowledge_base`,
`get_note`, `list_tasks`, `complete_task`. `search_notes`/`get_note`/
`list_tasks` are pure retrieval; `ask_knowledge_base` makes a **local** Ollama
call at query time and degrades to raw search if it's down; `complete_task` is
the one write (toggling an action item's done flag). All input is clamped/
validated and malformed ids return an error object rather than raising. The
server never loads the STT model and never prints to stdout (stdout is the
protocol).

## Desktop shell (`ui/src-tauri/src/lib.rs`)

Rust responsibilities: locate the repo root (via `config.json` /
`config.example.json` / `VOICELY_ROOT`), spawn the Python sidecar, pump its
stdio JSON (correlating request ids, re-emitting unsolicited events to the
webview as `sidecar-event`), register global hotkeys (surfacing conflicts as
error statuses), drive the click-through HUD window (`set_ignore_cursor_events`
+ a show/hide generation counter), and tear the sidecar down when the main
window closes. The HUD window must keep `label: "hud"` and the main window
`label: "main"` — the shutdown path keys on `"main"`.

## Frontend (`ui/src/`)

React/TS/Tailwind. `lib/backend.ts` is the single choke point for calling the
sidecar (`invoke("sidecar_request", …)`) and subscribing to `sidecar-event`.
Views (`Dictation`, `Meetings`, `Explorer`, `Todos`, `Settings`) are thin over
that. `Hud.tsx` renders the instrument ring from `level`/`status` events. The
frontend makes **no** direct network calls.

## Testing

`pytest` runs everything with Ollama and OS calls mocked, plus one real
WAV → whisper → clean → inject end-to-end smoke test (`test_e2e_smoke.py`).
`scripts/dry_run.py` runs the bundled WAV through the real pipeline with no
mocks. See `CONTRIBUTING.md` for the full check list.
