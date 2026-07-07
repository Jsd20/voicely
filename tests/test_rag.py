"""RAG indexer tests: chunking, indexing, similarity + hybrid search (no network).

Ollama embeddings are unavailable in tests (requests.post is blocked), so the
deterministic hashing fallback is exercised — the same path used fully offline.
"""

from unittest import mock

import pytest
import requests

from app.config import Config
from app.embeddings import HASH_MODEL, embed_texts, hash_embed
from app.note_store import Note, NoteStore
from app.rag_indexer import RagIndexer, chunk_note


@pytest.fixture
def cfg():
    return Config()


@pytest.fixture
def store(tmp_path):
    s = NoteStore(tmp_path / "voicely.db")
    yield s
    s.close()


@pytest.fixture
def indexer(store, cfg):
    return RagIndexer(store, cfg)


@pytest.fixture(autouse=True)
def no_network():
    with mock.patch("app.embeddings.requests.post",
                    side_effect=requests.ConnectionError):
        yield


def note(note_id, title, body):
    return Note(id=note_id, title=title, date="2026-07-06T10:00:00", body=body)


NOTES = [
    note("note-1", "Kubernetes migration",
         "We discussed moving the payment service to Kubernetes. "
         "Helm charts need review before the cluster rollout."),
    note("note-2", "Marketing brainstorm",
         "Ideas for the autumn campaign: social media push, newsletter "
         "redesign, and a partner webinar series."),
    note("note-3", "Budget meeting",
         "Quarterly budget review. Cloud spend is up 20 percent; we agreed "
         "to cap the Kubernetes cluster size."),
]


def index_all_notes(store, indexer):
    for n in NOTES:
        store.save_note(n)
        indexer.index_note(n)


def test_hash_embed_deterministic_and_normalized():
    a = hash_embed(["hello world"])
    b = hash_embed(["hello world"])
    assert (a == b).all()
    assert abs(float((a * a).sum()) - 1.0) < 1e-5


def test_embed_falls_back_to_hash_without_ollama(cfg):
    vectors, model = embed_texts(["some text"], cfg)
    assert model == HASH_MODEL
    assert vectors.shape[0] == 1


def test_chunk_note_splits_long_bodies():
    long_body = "\n\n".join(f"Paragraph {i} " + "words " * 40 for i in range(12))
    chunks = chunk_note(note("n", "Long note", long_body))
    assert len(chunks) > 1
    assert all(chunk.startswith("Long note\n") for chunk in chunks)


def test_index_and_search_returns_relevant_note(indexer, store):
    index_all_notes(store, indexer)
    results = indexer.search_notes("kubernetes cluster rollout", top_k=2)
    assert results
    assert results[0].note_id == "note-1"
    assert results[0].score >= results[-1].score
    assert "Kubernetes" in results[0].snippet


def test_index_all_skips_unchanged_notes(indexer, store):
    for n in NOTES:
        store.save_note(n)
    assert indexer.index_all() == len(NOTES)
    assert indexer.index_all() == 0  # nothing changed -> nothing reindexed
    changed = note("note-2", "Marketing brainstorm", "Completely new content.")
    store.save_note(changed)
    assert indexer.index_all() == 1


def test_hybrid_search_boosts_literal_matches(indexer, store):
    index_all_notes(store, indexer)
    results = indexer.search_hybrid("newsletter redesign", top_k=3)
    assert results and results[0].note_id == "note-2"


def test_hybrid_search_surfaces_keyword_only_hits(indexer, store):
    index_all_notes(store, indexer)
    # An unindexed note is invisible to semantic search but has the literal term.
    extra = note("note-4", "Vendor call", "Discussed the Zephyrix-9000 contract.")
    store.save_note(extra)
    results = indexer.search_hybrid("Zephyrix-9000", top_k=5)
    assert any(r.note_id == "note-4" for r in results)


def test_search_empty_index(indexer):
    assert indexer.search_notes("anything") == []
    assert indexer.search_hybrid("anything") == []


def test_search_falls_back_to_hash_rows_on_model_mismatch(indexer, store, cfg):
    """Notes indexed offline (hash) must stay findable once Ollama is back."""
    index_all_notes(store, indexer)  # hash model (network blocked by fixture)

    fake = mock.Mock()
    fake.raise_for_status.return_value = None
    fake.json.return_value = {"embeddings": [[0.1] * 768]}
    with mock.patch("app.embeddings.requests.post", return_value=fake):
        results = indexer.search_notes("kubernetes cluster rollout")
    assert results and results[0].note_id == "note-1"
