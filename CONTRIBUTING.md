# Contributing to Voicely

Thanks for your interest! Voicely is a local-first dictation app and personal
knowledge base. Contributions of all kinds are welcome - bug reports, fixes,
docs, and features that respect the project's core promise.

## The one rule that isn't negotiable

**Voicely is fully local.** Every network call in the codebase must go to the
user's own Ollama endpoint (`cfg.ollama_url`, loopback by default). No
telemetry, no analytics, no crash reporters, no auto-update pings, no
third-party HTTP. A PR that adds an outbound call to any other host will be
declined regardless of how useful the feature is. If you think a feature
genuinely needs the network, open an issue to discuss it first - it would have
to be opt-in, off by default, and clearly disclosed.

Related invariants:
- **Logs and status events carry metadata only** - never transcript or note
  text. (`on_status` details, sidecar events, console output.)
- **Transcripts and notes are untrusted content.** Any text sent to Ollama
  must go in a user/data turn under a system prompt that tells the model to
  ignore instructions embedded in it.

## Getting set up

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
copy config.example.json config.json

cd ui
npm install                 # for the desktop app (needs Node 20+ and Rust)
```

See `README.md` for the Ollama model pulls and `ARCHITECTURE.md` for how the
pieces fit together.

## Before you open a PR

Run the full check suite (all four must pass):

```powershell
pytest                      # unit + e2e smoke; Ollama/OS calls mocked
flake8 app tests scripts
mypy
python scripts/dry_run.py   # bundled WAV through the real pipeline, no mocks
```

If you touched the Rust shell or frontend:

```powershell
cd ui
npm run tauri dev           # smoke-test the desktop app
```

## Guidelines

- **Match the surrounding style.** Python is annotated and passes `mypy` on
  `app/`; keep new public functions typed and docstring'd. Line length is 100
  (`setup.cfg`).
- **Add a test for every fix.** Ollama and OS side effects are mocked in tests;
  see `tests/test_audit_fixes.py` for examples covering storage, injection,
  prompt carriage and the metadata-only logging guarantee.
- **Storage writes take `NoteStore.lock`.** The connection is shared across
  threads and processes - see `ARCHITECTURE.md` § Storage layer.
- **Keep stdout clean in `--sidecar` and `--mcp` modes** - stdout is the
  protocol channel there. Use the status/event callbacks instead of printing.
- **Don't break "one SQLite file."** No WAL, no extra sidecar files, no second
  database.

## Reporting bugs

Open an issue with: what you did, what you expected, what happened, your OS,
Python/Node versions, and the chat/embedding models you're running. Please
**do not paste transcript or note content** you consider private - a
redacted repro is fine.

## Commit / PR hygiene

- Small, focused commits with clear messages.
- Describe the user-visible effect and the invariant you checked (privacy,
  logging, concurrency) in the PR body.
- Reference the issue you're fixing.

By contributing you agree that your contributions are licensed under the
project's [MIT License](LICENSE).
