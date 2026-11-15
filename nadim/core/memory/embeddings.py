"""
core/memory/embeddings.py — Local Semantic Vector Index (Section 7.3).

Local-first semantic search over daily logs, core files, and transcripts.
Privacy guarantee: Embeddings are generated locally on Daniel's NVIDIA GPU / CPU;
zero external cloud API exposure.
"""

from __future__ import annotations

import logging
import math
import sqlite3
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

logger = logging.getLogger(__name__)


def _cosine_similarity(vec1: List[float], vec2: List[float]) -> float:
    dot = sum(a * b for a, b in zip(vec1, vec2))
    norm1 = math.sqrt(sum(a * a for a in vec1))
    norm2 = math.sqrt(sum(b * b for b in vec2))
    if norm1 == 0 or norm2 == 0:
        return 0.0
    return dot / (norm1 * norm2)


class LocalSemanticIndex:
    """Manages dense semantic search over memory facts and daily logs."""

    def __init__(self, db_path: Path | str) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._embedder = None
        self._init_embedder()
        self._init_db()

    def _init_embedder(self) -> None:
        try:
            from sentence_transformers import SentenceTransformer
            self._embedder = SentenceTransformer("all-MiniLM-L6-v2")
            logger.info("Loaded local SentenceTransformer model.")
        except Exception:
            # Lightweight bag-of-words / hash fallback
            self._embedder = None
            logger.info("Using lightweight deterministic hash embedding fallback.")

    def _init_db(self) -> None:
        with sqlite3.connect(str(self.db_path)) as conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS embeddings (
                    id TEXT PRIMARY KEY,
                    content TEXT NOT NULL,
                    vector_blob BLOB NOT NULL,
                    created_at TEXT NOT NULL
                )
            """)
            conn.commit()

    def get_embedding(self, text: str) -> List[float]:
        """Compute 64-dim normalized vector."""
        if self._embedder is not None:
            return self._embedder.encode(text).tolist()

        # Deterministic 64-dim pseudo-embedding from text hash
        vec = [0.0] * 64
        for i, word in enumerate(text.lower().split()):
            h = hash(word) % 64
            vec[h] += 1.0
        norm = math.sqrt(sum(x * x for x in vec)) or 1.0
        return [x / norm for x in vec]

    def index_document(self, doc_id: str, content: str) -> None:
        vec = self.get_embedding(content)
        import json
        with sqlite3.connect(str(self.db_path)) as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO embeddings (id, content, vector_blob, created_at)
                VALUES (?, ?, ?, datetime('now'))
                """,
                (doc_id, content, json.dumps(vec)),
            )
            conn.commit()

    def search_semantic(self, query: str, top_k: int = 5) -> List[Tuple[str, str, float]]:
        """Returns list of (doc_id, content, similarity_score)."""
        import json
        query_vec = self.get_embedding(query)
        results: List[Tuple[str, str, float]] = []

        with sqlite3.connect(str(self.db_path)) as conn:
            rows = conn.execute("SELECT id, content, vector_blob FROM embeddings").fetchall()
            for r in rows:
                doc_id, content, blob = r[0], r[1], r[2]
                doc_vec = json.loads(blob)
                sim = _cosine_similarity(query_vec, doc_vec)
                results.append((doc_id, content, sim))

        results.sort(key=lambda x: x[2], reverse=True)
        return results[:top_k]
