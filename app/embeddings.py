"""Text embeddings for the RAG index.

Primary: the local Ollama embeddings API (`embed_model`, default
nomic-embed-text). Fallback: a deterministic hashing bag-of-words embedder
that needs no model at all, so indexing and search keep working fully
offline even without Ollama.

Every stored vector is tagged with the model that produced it; search only
compares vectors from the same model.
"""

import hashlib
import re

import numpy as np
import requests

from .config import Config

HASH_MODEL = "hash-v1-512"
_HASH_DIM = 512
_TOKEN = re.compile(r"[a-z0-9']+")


def hash_embed(texts: list[str], dim: int = _HASH_DIM) -> np.ndarray:
    """Deterministic bag-of-words embedding via feature hashing (unigrams+bigrams)."""
    out = np.zeros((len(texts), dim), dtype=np.float32)
    for i, text in enumerate(texts):
        tokens = _TOKEN.findall(text.lower())
        grams = tokens + [f"{a}_{b}" for a, b in zip(tokens, tokens[1:])]
        for gram in grams:
            digest = hashlib.md5(gram.encode("utf-8")).digest()
            idx = int.from_bytes(digest[:4], "little") % dim
            sign = 1.0 if digest[4] & 1 else -1.0
            out[i, idx] += sign
        norm = float(np.linalg.norm(out[i]))
        if norm > 0:
            out[i] /= norm
    return out


def ollama_embed(texts: list[str], cfg: Config) -> np.ndarray:
    resp = requests.post(
        f"{cfg.ollama_url}/api/embed",
        json={"model": cfg.embed_model, "input": texts},
        timeout=cfg.ollama_timeout_s,
    )
    resp.raise_for_status()
    vectors = np.asarray(resp.json()["embeddings"], dtype=np.float32)
    if vectors.shape[0] != len(texts):
        raise ValueError("Ollama returned a mismatched number of embeddings")
    norms = np.linalg.norm(vectors, axis=1, keepdims=True)
    norms[norms == 0] = 1.0
    return vectors / norms


def embed_texts(texts: list[str], cfg: Config) -> tuple[np.ndarray, str]:
    """Embed texts locally. Returns (unit vectors, model name used)."""
    if not texts:
        return np.zeros((0, _HASH_DIM), dtype=np.float32), HASH_MODEL
    try:
        return ollama_embed(texts, cfg), cfg.embed_model
    except (requests.RequestException, KeyError, ValueError):
        return hash_embed(texts), HASH_MODEL
