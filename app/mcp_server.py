"""MCP stdio server: exposes the Voicely knowledge base to Claude Desktop.

Claude Desktop launches this as a subprocess (`python -m app --mcp`) and
speaks the Model Context Protocol over stdin/stdout — same machine only, no
network transport. The server only touches the SQLite database and Ollama;
it never loads the STT model.

stdout belongs to the protocol: never print here.
"""

from typing import Any

from mcp.server.fastmcp import FastMCP

from .config import Config, load_config
from .note_store import NoteStore
from .qa import LlmUnavailable, answer_question
from .rag_indexer import RagIndexer

INSTRUCTIONS = (
    "Voicely is the user's local dictation and meeting-notes app. Use "
    "search_notes to find notes and meeting transcripts, ask_knowledge_base "
    "for a synthesized answer with citations, and list_tasks / complete_task "
    "for meeting action items. All data is local to this machine."
)


def create_server(cfg: Config | None = None) -> FastMCP:
    cfg = cfg or load_config()
    store = NoteStore(cfg.db_file())
    indexer = RagIndexer(store, cfg)
    server = FastMCP("voicely", instructions=INSTRUCTIONS)

    @server.tool()
    def search_notes(query: str, top_k: int = 5) -> dict[str, Any]:
        """Hybrid (semantic + keyword) search over the user's notes and
        meeting transcripts. Returns ranked snippets with note ids."""
        top_k = max(1, min(top_k, 20))
        results = indexer.search_hybrid(query, top_k=top_k)
        return {
            "results": [
                {"note_id": r.note_id, "title": r.title,
                 "score": round(r.score, 4), "snippet": r.snippet}
                for r in results
            ]
        }

    @server.tool()
    def ask_knowledge_base(question: str, top_k: int = 4) -> dict[str, Any]:
        """Answer a question from the user's notes with cited sources,
        using the local Ollama model. Falls back to raw search results if
        the model is unavailable."""
        top_k = max(1, min(top_k, 10))
        try:
            return answer_question(indexer, cfg, question, top_k=top_k)
        except LlmUnavailable:
            return {
                "answer": None,
                "error": "Local LLM (Ollama) is unavailable — raw search "
                         "results included instead.",
                "sources": search_notes(question, top_k)["results"],
            }

    @server.tool()
    def get_note(note_id: str) -> dict[str, Any]:
        """Fetch a full note or meeting note by id."""
        note = store.get_note(note_id)
        if note is None:
            return {"error": f"No note with id {note_id!r}"}
        return {"id": note.id, "title": note.title, "date": note.date,
                "tags": note.tags, "participants": note.participants,
                "content": note.body}

    @server.tool()
    def list_tasks(include_done: bool = False) -> dict[str, Any]:
        """List action items extracted from meetings (the user's to-do
        list), newest first."""
        return {"tasks": store.list_action_items(include_done=include_done)}

    @server.tool()
    def complete_task(task_id: int, done: bool = True) -> dict[str, Any]:
        """Mark an action item as done (or not done)."""
        if not store.set_action_item_done(task_id, done):
            return {"ok": False, "error": f"No task with id {task_id}"}
        return {"ok": True, "task_id": task_id, "done": done}

    return server


def main(cfg: Config | None = None) -> None:
    create_server(cfg).run()  # stdio transport


if __name__ == "__main__":
    main()
