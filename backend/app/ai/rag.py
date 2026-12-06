"""RAG over support_docs/*.md.

Each markdown section (## heading) is one chunk. Retrieval is hybrid: BM25 keyword score + embedding
similarity (fastembed, runs locally, no API key). If the embedding model can't be loaded (e.g. offline
first run) it silently falls back to BM25 only.
"""
import hashlib
import logging
import math
import re
from collections import Counter
from dataclasses import dataclass

import numpy as np

from ..config import get_settings

log = logging.getLogger("rag")

_STOP = set("a an the is are was were be to of in on for and or my i me it this that with can do does how what when where why if so as at by from you your have has had not no".split())


def _tok(text: str) -> list[str]:
    return [t for t in re.findall(r"[a-z0-9₹]+", text.lower()) if t not in _STOP]


@dataclass
class Chunk:
    source: str
    title: str
    heading: str
    text: str


def _load_chunks() -> list[Chunk]:
    chunks: list[Chunk] = []
    for path in sorted(get_settings().support_docs_dir.glob("*.md")):
        raw = path.read_text(encoding="utf-8")
        title = (re.match(r"#\s+(.+)", raw) or [None, path.stem])[1]
        for part in re.split(r"\n(?=##\s)", raw):
            part = part.strip()
            m = re.match(r"##\s+(.+)", part)
            heading = m.group(1).strip() if m else "Overview"
            # drop the "# Title" / "## Heading" line itself; it is stored separately
            body = re.sub(r"^#{1,2}\s+.+\n?", "", part, count=1).strip()
            if len(body) < 20:
                continue
            chunks.append(Chunk(path.name, title, heading, body))
    return chunks


class KnowledgeBase:
    def __init__(self):
        self.chunks = _load_chunks()
        self.docs_tokens = [_tok(f"{c.title} {c.heading} {c.heading} {c.text}") for c in self.chunks]
        self.df = Counter(t for toks in self.docs_tokens for t in set(toks))
        self.avgdl = sum(len(t) for t in self.docs_tokens) / max(len(self.docs_tokens), 1)
        self.embedder = None
        self.vectors: np.ndarray | None = None
        self._try_embeddings()

    # ---- embeddings (optional) ----
    def _try_embeddings(self):
        s = get_settings()
        if not s.enable_embeddings or not s.embedding_model.strip():
            log.info("RAG: %d chunks, embeddings disabled (using keyword search).", len(self.chunks))
            return
        try:
            from fastembed import TextEmbedding

            s.rag_cache_dir.mkdir(exist_ok=True)
            self.embedder = TextEmbedding(model_name=s.embedding_model, cache_dir=str(s.rag_cache_dir / "models"))
            texts = [f"{c.title} - {c.heading}\n{c.text}" for c in self.chunks]
            key = hashlib.md5("".join(texts).encode()).hexdigest()
            cache = s.rag_cache_dir / f"vectors_{key}.npy"
            if cache.exists():
                self.vectors = np.load(cache)
            else:
                self.vectors = np.array(list(self.embedder.embed(texts)))
                np.save(cache, self.vectors)
            log.info("RAG: %d chunks, embeddings ready", len(self.chunks))
        except Exception as e:  # noqa: BLE001 - any failure means "keyword only"
            self.embedder = None
            self.vectors = None
            log.warning("RAG: embeddings unavailable (%s). Using keyword search only.", e)

    # ---- scoring ----
    def _bm25(self, q: list[str]) -> np.ndarray:
        n, k1, b = len(self.chunks), 1.5, 0.75
        scores = np.zeros(n)
        for i, toks in enumerate(self.docs_tokens):
            tf = Counter(toks)
            for t in q:
                if t in tf:
                    idf = math.log(1 + (n - self.df[t] + 0.5) / (self.df[t] + 0.5))
                    scores[i] += idf * tf[t] * (k1 + 1) / (tf[t] + k1 * (1 - b + b * len(toks) / self.avgdl))
        return scores

    def search(self, query: str, k: int = 3) -> list[dict]:
        q = _tok(query)
        kw = self._bm25(q) if q else np.zeros(len(self.chunks))
        score = kw / (kw.max() or 1)
        if self.embedder is not None and self.vectors is not None:
            qv = np.array(next(iter(self.embedder.embed([query]))))
            sim = self.vectors @ qv / (np.linalg.norm(self.vectors, axis=1) * np.linalg.norm(qv) + 1e-9)
            sim = (sim - sim.min()) / ((sim.max() - sim.min()) or 1)
            score = 0.6 * sim + 0.4 * score
        order = np.argsort(-score)[:k]
        return [
            {"source": self.chunks[i].title, "section": self.chunks[i].heading, "content": self.chunks[i].text, "score": round(float(score[i]), 3)}
            for i in order
            if score[i] > 0.05
        ]


_kb: KnowledgeBase | None = None


def get_kb() -> KnowledgeBase:
    global _kb
    if _kb is None:
        _kb = KnowledgeBase()
    return _kb
