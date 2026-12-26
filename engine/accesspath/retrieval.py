"""Hybrid retrieval: BM25 plus static dense embeddings, fused, then reranked on structure.

Dense vectors come from a small static embedding table (one vector per word piece), so encoding is
an average of table rows. It needs only numpy, which is what lets search run in the browser.
"""

from __future__ import annotations

import math
import re
import unicodedata
from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import numpy as np

from .models import Notice, Phase, Window
from .places import find_places, normalise, place_name
from .temporal import overlaps

STOP = set(["a", "an", "and", "are", "at", "be", "by", "can", "do", "for", "from", "i", "in", "is", "it", "me", "my", "of", "on", "or", "the", "there", "this", "to", "what", "when", "where", "which", "will", "with", "you"])  # fmt: skip
CHUNK_WORDS = 90


def words(text: str) -> list[str]:
    return [w[:-1] if len(w) > 4 and w.endswith("s") and not w.endswith("ss") else w
            for w in normalise(text).split() if w not in STOP]  # fmt: skip


@dataclass(frozen=True)
class Chunk:
    doc: str
    text: str


def chunk(notice: Notice) -> list[Chunk]:
    """Pack whole sentences up to a word budget. Each chunk repeats the title and place names."""
    head = f"{notice.title}. {', '.join(place_name(e) for e in notice.entities[:3])}."
    body = f"{notice.text} {notice.alternative or ''}".strip()
    out: list[Chunk] = []
    buf: list[str] = []
    for sentence in re.split(r"(?<=[.!?])\s+|\n+", body):
        if buf and sum(len(s.split()) for s in buf) + len(sentence.split()) > CHUNK_WORDS:
            out.append(Chunk(notice.id, f"{head} {' '.join(buf)}"))
            buf = []
        buf.append(sentence)
    return [*out, Chunk(notice.id, f"{head} {' '.join(buf)}")]


class BM25:
    def __init__(self, docs: list[list[str]], k1: float = 1.4, b: float = 0.7) -> None:
        self.n = len(docs)
        lengths = np.array([len(d) for d in docs], dtype=np.float32)
        norm = k1 * (1 - b + b * lengths / max(float(lengths.mean()) if self.n else 1.0, 1.0))
        postings: dict[str, list[tuple[int, int]]] = {}
        for i, d in enumerate(docs):
            for w, c in Counter(d).items():
                postings.setdefault(w, []).append((i, c))
        self.table: dict[str, tuple[np.ndarray, np.ndarray]] = {}
        for w, p in postings.items():
            idx = np.array([i for i, _ in p])
            tf = np.array([c for _, c in p], dtype=np.float32)
            idf = math.log(1 + (self.n - len(p) + 0.5) / (len(p) + 0.5))
            self.table[w] = idx, idf * tf * (k1 + 1) / (tf + norm[idx])

    def scores(self, query: list[str]) -> np.ndarray:
        s = np.zeros(self.n, dtype=np.float32)
        for w in query:
            if w in self.table:
                idx, value = self.table[w]
                s[idx] += value
        return s


class StaticEmbedder:
    """WordPiece tokenizer plus an embedding table (minishlab/potion-base-2M, MIT licence)."""

    def __init__(self, folder: Path) -> None:
        vocab = (folder / "vocab.txt").read_text(encoding="utf-8").splitlines()
        self.vocab = {w: i for i, w in enumerate(vocab)}
        self.table = np.load(folder / "embeddings.npy").astype(np.float32)

    def tokens(self, text: str) -> list[int]:
        text = unicodedata.normalize("NFD", text.lower())
        text = "".join(c for c in text if unicodedata.category(c) != "Mn")
        out: list[int] = []
        for word in re.findall(r"[a-z0-9]+|[^\sa-z0-9]", text):
            start = 0
            pieces: list[int] = []
            while start < len(word):
                end = len(word)
                while end > start and ("##" if start else "") + word[start:end] not in self.vocab:
                    end -= 1
                if end == start:
                    pieces = []
                    break
                pieces.append(self.vocab[("##" if start else "") + word[start:end]])
                start = end
            out += pieces
        return out

    def encode(self, texts: Iterable[str]) -> np.ndarray:
        rows = []
        for t in texts:
            ids = self.tokens(t)
            v = self.table[ids].mean(axis=0) if ids else np.zeros(self.table.shape[1])
            rows.append(v / (np.linalg.norm(v) or 1.0))
        return np.array(rows, dtype=np.float32)


@lru_cache(maxsize=1)
def embedder() -> StaticEmbedder:
    return StaticEmbedder(Path(__file__).parent / "data" / "embedding")


@dataclass
class Hit:
    notice: Notice
    score: float


class Index:
    """Search over one snapshot. A new snapshot builds a new index, so nothing stale is cached."""

    def __init__(self, notices: list[Notice]) -> None:
        self.notices = {n.id: n for n in notices}
        self.chunks = [c for n in notices for c in chunk(n)]
        self.bm25 = BM25([words(c.text) for c in self.chunks])
        self.vectors = embedder().encode(c.text for c in self.chunks)

    def _collapse(self, scores: np.ndarray) -> dict[str, float]:
        best: dict[str, float] = {}
        for c, s in zip(self.chunks, scores.tolist(), strict=True):
            best[c.doc] = max(best.get(c.doc, -1.0), s)
        return best

    def sparse(self, query: str) -> dict[str, float]:
        return self._collapse(self.bm25.scores(words(query)))

    def dense(self, query: str) -> dict[str, float]:
        return self._collapse(self.vectors @ embedder().encode([query])[0])

    @staticmethod
    def fuse(*lists: dict[str, float], k: int = 20) -> dict[str, float]:
        """Reciprocal rank fusion: combines rankings without calibrating their score scales."""
        out: dict[str, float] = {}
        for scores in lists:
            for rank, doc in enumerate(sorted(scores, key=lambda d: -scores[d])):
                if scores[doc] > 0:
                    out[doc] = out.get(doc, 0.0) + 1 / (k + rank)
        return out

    def search(
        self,
        query: str,
        top: int = 5,
        *,
        mode: str = "temporal",
        window: Window | None = None,
        phases: dict[str, Phase] | None = None,
    ) -> list[Hit]:
        """mode: bm25 | dense | hybrid | rerank | temporal (rerank plus validity in time)."""
        if mode == "bm25":
            scores = self.sparse(query)
        elif mode == "dense":
            scores = self.dense(query)
        else:
            scores = self.fuse(self.sparse(query), self.dense(query))
        if mode in {"rerank", "temporal"}:
            asked = set(find_places(query)[0])
            for doc in scores:
                n = self.notices[doc]
                scores[doc] *= 1 + 1.5 * bool(asked & set(n.entities)) + 0.1 * n.authority
                if asked and n.entities and not asked & set(n.entities):
                    scores[doc] *= 0.6
                if mode == "temporal":
                    scores[doc] *= self._validity(n, window, phases or {})
        ranked = sorted(scores, key=lambda d: (-scores[d], d))[:top]
        return [Hit(self.notices[d], scores[d]) for d in ranked if scores[d] > 0]

    @staticmethod
    def _validity(n: Notice, window: Window | None, phases: dict[str, Phase]) -> float:
        phase = phases.get(n.id)
        if phase in {Phase.EXPIRED, Phase.RESOLVED}:
            return 0.25
        if n.note and "History only" in n.note:
            return 0.4
        if window and n.starts and not overlaps(n, window):
            return 0.5
        return 1.0
