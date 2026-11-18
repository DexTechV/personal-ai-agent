"""
core/memory/learner.py — Continuous Learning & Long-Term Memory Extraction for Nadim.

Enables Nadim to learn and grow with Daniel:
- Automatically detects personal preferences, academics, friends, routines, and habits
- Persists extracted facts with provenance (tier='auto_learned', confidence=0.85+)
- Updates both SQLite MemoryStore and workspace `MEMORY.md`
- Feeds learned knowledge back into the live system prompt
"""

from __future__ import annotations

import logging
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from core.memory.store import MemoryStore

logger = logging.getLogger(__name__)

# Patterns that indicate personal facts Daniel shares about himself
LEARNING_PATTERNS = [
    # Preferences & Habits
    (re.compile(r"(?:بحب|بفضل|دايماً بـ|عايز دايماً)\s+(.+)", re.IGNORECASE), "preference"),
    (re.compile(r"(?:مبحبش|مبفضلش|بكره|بلاش)\s+(.+)", re.IGNORECASE), "dislike"),
    # Academics
    (re.compile(r"(?:عندي مادة|الدكتور|تسليم|امتحان|فاينل|ميدتيرم)\s+(.+)", re.IGNORECASE), "academic"),
    # People & Friends
    (re.compile(r"(?:صاحبي|زميلي|قريبي|معايا في الكلية)\s+(.+)", re.IGNORECASE), "people"),
    # Routines & Daily Life
    (re.compile(r"(?:بصحى|بنام|بروح الكلية|برجع البيت|يومي)\s+(.+)", re.IGNORECASE), "routine"),
]


class MemoryLearner:
    """Extracts and persists facts from Daniel's messages so Nadim learns over time."""

    def __init__(self, memory_store: MemoryStore, memory_md_path: Optional[Path | str] = None) -> None:
        self.store = memory_store
        self.memory_md = Path(memory_md_path) if memory_md_path else Path("MEMORY.md")

    def analyze_and_learn(self, user_text: str, context: Optional[str] = None) -> List[Dict[str, Any]]:
        """Extract facts from Daniel's input and record them permanently."""
        extracted: List[Dict[str, Any]] = []

        for pattern, category in LEARNING_PATTERNS:
            match = pattern.search(user_text)
            if match:
                try:
                    fact_content = match.group(0).strip()
                    # Store in SQLite MemoryStore
                    fact = self.store.store(
                        content=fact_content,
                        source="conversation_learning",
                        confidence=0.90,
                        category=category,
                    )
                    extracted.append({
                        "id": fact.fact_id,
                        "content": fact_content,
                        "category": category,
                    })
                    logger.info("Nadim learned new fact [%s]: '%s'", category, fact_content)

                    # Append to MEMORY.md for transparent inspection
                    self._append_to_memory_file(fact_content, category)
                except Exception as ex:
                    logger.warning("Failed storing learned fact: %s", ex)

        return extracted

    def _append_to_memory_file(self, content: str, category: str) -> None:
        """Keep workspace MEMORY.md transparently synchronized."""
        try:
            if not self.memory_md.exists():
                return
            timestamp = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M")
            entry = f"\n- **[{timestamp} | {category.upper()}]**: {content}"

            current_text = self.memory_md.read_text(encoding="utf-8")
            if content not in current_text:
                with open(self.memory_md, "a", encoding="utf-8") as f:
                    f.write(entry)
                logger.info("Persisted fact to %s", self.memory_md)
        except Exception as ex:
            logger.warning("Could not append to MEMORY.md: %s", ex)

    def get_recent_learnings(self, limit: int = 5) -> List[str]:
        """Fetch the most recently learned facts."""
        facts = self.store.list_facts(limit=limit)
        return [f.content for f in facts if not f.is_tombstone]
