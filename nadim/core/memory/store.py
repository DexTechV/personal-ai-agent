"""
core/memory/store.py — Explicit Memory API (Section 7.3).

Explicit memory store with SQLite + FTS5 search.
Chat does NOT silently auto-write memory. Writes are deliberate, inspectable,
and reversible via tombstones.
"""

from __future__ import annotations

import logging
import sqlite3
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)


class MemoryFact:
    def __init__(
        self,
        fact_id: str,
        content: str,
        source: str,
        confidence: float,
        created_at: str,
        last_verified: str,
        is_tombstone: bool = False,
        category: str = "general",
    ) -> None:
        self.fact_id = fact_id
        self.content = content
        self.source = source
        self.confidence = confidence
        self.created_at = created_at
        self.last_verified = last_verified
        self.is_tombstone = is_tombstone
        self.category = category

    def to_dict(self) -> dict[str, Any]:
        return {
            "fact_id": self.fact_id,
            "content": self.content,
            "source": self.source,
            "confidence": self.confidence,
            "created_at": self.created_at,
            "last_verified": self.last_verified,
            "is_tombstone": self.is_tombstone,
            "category": self.category,
        }


class MemoryStore:
    """Explicit SQLite-backed persistent memory store with FTS5 search."""

    def __init__(self, db_path: Path | str) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_db()

    def _get_connection(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path))
        conn.row_factory = sqlite3.Row
        return conn

    def _init_db(self) -> None:
        with self._get_connection() as conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS facts (
                    fact_id TEXT PRIMARY KEY,
                    content TEXT NOT NULL,
                    source TEXT NOT NULL,
                    confidence REAL NOT NULL,
                    created_at TEXT NOT NULL,
                    last_verified TEXT NOT NULL,
                    is_tombstone INTEGER DEFAULT 0,
                    category TEXT DEFAULT 'general'
                )
            """)
            # FTS5 index for search
            conn.execute("""
                CREATE VIRTUAL TABLE IF NOT EXISTS facts_fts USING fts5(
                    fact_id UNINDEXED,
                    content,
                    category
                )
            """)
            conn.commit()

    def store(
        self,
        content: str,
        source: str,
        confidence: float,
        category: str = "general",
        fact_id: Optional[str] = None,
    ) -> MemoryFact:
        """Store or update an explicit verified fact."""
        fid = fact_id or str(uuid.uuid4())
        now = datetime.now(timezone.utc).isoformat()
        fact = MemoryFact(
            fact_id=fid,
            content=content,
            source=source,
            confidence=confidence,
            created_at=now,
            last_verified=now,
            is_tombstone=False,
            category=category,
        )

        with self._get_connection() as conn:
            conn.execute(
                """
                INSERT INTO facts (fact_id, content, source, confidence, created_at, last_verified, is_tombstone, category)
                VALUES (?, ?, ?, ?, ?, ?, 0, ?)
                ON CONFLICT(fact_id) DO UPDATE SET
                    content=excluded.content,
                    confidence=excluded.confidence,
                    last_verified=excluded.last_verified,
                    is_tombstone=0,
                    category=excluded.category
                """,
                (fact.fact_id, fact.content, fact.source, fact.confidence, fact.created_at, fact.last_verified, fact.category),
            )
            # Update FTS
            conn.execute("DELETE FROM facts_fts WHERE fact_id = ?", (fact.fact_id,))
            conn.execute(
                "INSERT INTO facts_fts (fact_id, content, category) VALUES (?, ?, ?)",
                (fact.fact_id, fact.content, fact.category),
            )
            conn.commit()

        logger.info("Stored fact [%s]: %s (conf: %.2f)", fact.fact_id, fact.content, fact.confidence)
        return fact

    # Alias for compatibility
    add_fact = store

    def search(self, query: str, limit: int = 10) -> List[MemoryFact]:
        """Search memory facts using FTS5 match or fallback substring."""
        results: List[MemoryFact] = []
        with self._get_connection() as conn:
            try:
                # Try FTS5
                rows = conn.execute(
                    """
                    SELECT f.* FROM facts f
                    JOIN facts_fts fts ON f.fact_id = fts.fact_id
                    WHERE facts_fts MATCH ? AND f.is_tombstone = 0
                    ORDER BY rank, f.confidence DESC
                    LIMIT ?
                    """,
                    (query, limit),
                ).fetchall()
            except sqlite3.OperationalError:
                # Fallback to LIKE
                rows = conn.execute(
                    """
                    SELECT * FROM facts
                    WHERE content LIKE ? AND is_tombstone = 0
                    ORDER BY confidence DESC
                    LIMIT ?
                    """,
                    (f"%{query}%", limit),
                ).fetchall()

            for r in rows:
                results.append(
                    MemoryFact(
                        fact_id=r["fact_id"],
                        content=r["content"],
                        source=r["source"],
                        confidence=r["confidence"],
                        created_at=r["created_at"],
                        last_verified=r["last_verified"],
                        is_tombstone=bool(r["is_tombstone"]),
                        category=r["category"],
                    )
                )
        return results

    def delete(self, fact_id: str) -> bool:
        """Mark a fact as tombstoned ('forget that'). Never silent deletion."""
        with self._get_connection() as conn:
            cur = conn.execute(
                "UPDATE facts SET is_tombstone = 1 WHERE fact_id = ?",
                (fact_id,),
            )
            conn.execute("DELETE FROM facts_fts WHERE fact_id = ?", (fact_id,))
            conn.commit()
            if cur.rowcount > 0:
                logger.info("Tombstoned fact %s", fact_id)
                return True
            return False

    def list_all(self, include_tombstones: bool = False) -> List[MemoryFact]:
        """List facts for the Memory Viewer dashboard."""
        results: List[MemoryFact] = []
        with self._get_connection() as conn:
            query = "SELECT * FROM facts WHERE is_tombstone = 0" if not include_tombstones else "SELECT * FROM facts"
            rows = conn.execute(query).fetchall()
            for r in rows:
                results.append(
                    MemoryFact(
                        fact_id=r["fact_id"],
                        content=r["content"],
                        source=r["source"],
                        confidence=r["confidence"],
                        created_at=r["created_at"],
                        last_verified=r["last_verified"],
                        is_tombstone=bool(r["is_tombstone"]),
                        category=r["category"],
                    )
                )
        return results

    def list_facts(self, limit: int = 20) -> List[MemoryFact]:
        """List active verified facts."""
        facts = self.list_all(include_tombstones=False)
        return facts[:limit]
