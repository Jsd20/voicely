"""RAG indexing and hybrid search over the note database.

Notes are split into paragraph chunks, embedded locally (see embeddings.py),
and stored in the SQLite `embeddings` table alongside the notes themselves.
Search is brute-force cosine similarity in numpy — plenty fast for a
personal knowledge base of thousands of chunks, with zero native extensions.
`search_hybrid` blends the semantic ranking with exact keyword matches so
literal terms (names, error codes) are never missed.
"""

from dataclasses import dataclass

import numpy as np

from .config import Config
from .embeddings import HASH_MODEL, embed_texts, hash_embed
from .note_store import Note, NoteStore, content_hash

MAX_CHUNK_CHARS = 1200
KEYWORD_BONUS = 0.15  # rank boost for notes that literally contain the query


def chunk_note(note: Note) -> list[str]:
    """Split a note body into chunks of whole paragraphs, title prepended."""
    chunks: list[str] = []
    current = ""
    for para in note.body.split("\n\n"):
        para = para.strip()
        if not para:
            continue
        if current and len(current) + len(para) + 2 > MAX_CHUNK_CHARS:
            chunks.append(current)
            current = para
        else:
            current = f"{current}\n\n{para}" if current else para
        while len(current) > MAX_CHUNK_CHARS:  # single oversized paragraph
            chunks.append(current[:MAX_CHUNK_CHARS])
            current = current[MAX_CHUNK_CHARS:].strip()
    if current:
        chunks.append(current)
    if not chunks:
        chunks = [note.title or note.id]
    return [f"{note.title}\n{c}" if note.title else c for c in chunks]


@dataclass
class SearchResult:
    note_id: str
    title: str
    score: float
    snippet: str


class RagIndexer:
    def __init__(self, store: NoteStore, cfg: Config):
        self.store = store
        self.cfg = cfg

    def index_note(self, note: Note) -> int:
        """(Re)embed one note. Returns the number of chunks indexed."""
        chunks = chunk_note(note)
        vectors, model = embed_texts(chunks, self.cfg)
        digest = content_hash(note.body)
        # Serialize the delete+insert against other writers sharing this
        # connection (see NoteStore.lock).
        with self.store.lock:
            conn = self.store.conn
            conn.execute(
                "DELETE FROM embeddings WHERE source_type='note' AND source_id=?",
                (note.id,),
            )
            for i, (chunk, vec) in enumerate(zip(chunks, vectors)):
                conn.execute(
                    "INSERT INTO embeddings(source_type, source_id, chunk_index, "
                    "chunk_text, model, content_hash, vector) VALUES(?,?,?,?,?,?,?)",
                    ("note", note.id, i, chunk, model, digest,
                     vec.astype(np.float32).tobytes()),
                )
            conn.commit()
        return len(chunks)

    def index_all(self) -> int:
        """Startup pass: index notes that are new or changed since last run.

        Returns the number of notes (re)indexed.
        """
        conn = self.store.conn
        indexed = {
            row[0]: (row[1], row[2])
            for row in conn.execute(
                "SELECT source_id, content_hash, model FROM embeddings "
                "WHERE source_type='note' AND chunk_index=0"
            )
        }
        # Probe which embedding model is available right now, so notes indexed
        # with the offline hash fallback get upgraded once Ollama is back.
        _, current_model = embed_texts(["voicely model probe"], self.cfg)
        count = 0
        for note_id in self.store.list_note_ids():
            note = self.store.get_note(note_id)
            if note is None:
                continue
            if indexed.get(note_id) != (content_hash(note.body), current_model):
                self.index_note(note)
                count += 1
        return count

    def search_notes(self, query: str, top_k: int = 5) -> list[SearchResult]:
        """Similarity search. Returns the best chunk per note, ranked."""
        query_vec, model = embed_texts([query], self.cfg)
        rows = self.store.conn.execute(
            "SELECT source_id, chunk_text, vector FROM embeddings "
            "WHERE source_type='note' AND model=?", (model,),
        ).fetchall()
        if not rows and model != HASH_MODEL:
            # Index was built with the offline hash fallback; match it.
            query_vec, model = hash_embed([query]), HASH_MODEL
            rows = self.store.conn.execute(
                "SELECT source_id, chunk_text, vector FROM embeddings "
                "WHERE source_type='note' AND model=?", (model,),
            ).fetchall()
        if not rows:
            return []
        matrix = np.frombuffer(b"".join(r[2] for r in rows), dtype=np.float32)
        matrix = matrix.reshape(len(rows), -1)
        scores = matrix @ query_vec[0]
        best: dict[str, tuple[float, str]] = {}
        for (note_id, chunk_text, _), score in zip(rows, scores):
            if note_id not in best or score > best[note_id][0]:
                best[note_id] = (float(score), chunk_text)
        ranked = sorted(best.items(), key=lambda kv: kv[1][0], reverse=True)[:top_k]
        results = []
        for note_id, (score, chunk_text) in ranked:
            note = self.store.get_note(note_id)
            results.append(SearchResult(
                note_id=note_id,
                title=note.title if note else note_id,
                score=score,
                snippet=chunk_text[:500],
            ))
        return results

    def search_hybrid(self, query: str, top_k: int = 5) -> list[SearchResult]:
        """Semantic search blended with keyword matches.

        Notes containing the query literally get a rank bonus; keyword-only
        hits missing from the semantic top-k are appended so exact terms
        always surface.
        """
        results = self.search_notes(query, top_k=top_k * 2)
        keyword_ids = {nid for nid, _ in
                       self.store.keyword_search(query, limit=top_k * 2)}
        for r in results:
            if r.note_id in keyword_ids:
                r.score += KEYWORD_BONUS
        seen = {r.note_id for r in results}
        for note_id in keyword_ids - seen:
            note = self.store.get_note(note_id)
            if note is not None:
                results.append(SearchResult(
                    note_id=note_id, title=note.title,
                    score=KEYWORD_BONUS, snippet=note.body[:500],
                ))
        results.sort(key=lambda r: r.score, reverse=True)
        return results[:top_k]
