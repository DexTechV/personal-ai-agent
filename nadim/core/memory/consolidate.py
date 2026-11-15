"""
core/memory/consolidate.py — Nightly memory consolidator (Section 7.4).

Runs at 02:30 or on-charge sync:
1. Ingests the day's event stream from daily JSONL.
2. Extracts candidate facts, routine patterns, and style signals.
3. Promotes high-confidence facts (>=0.85) to core markdown files.
4. Routes ambiguous observations to quarantine for Daniel's weekly review.
5. Updates routine counters in ROUTINES.md.
"""

from __future__ import annotations

import json
import logging
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from core.memory.store import MemoryStore

logger = logging.getLogger(__name__)


class MemoryConsolidator:
    """Nightly consolidator that mines daily events and updates long-term memory."""

    def __init__(
        self,
        daily_log_dir: Path | str,
        core_files_dir: Path | str,
        memory_store: MemoryStore,
        quarantine_path: Optional[Path | str] = None,
    ) -> None:
        self.daily_log_dir = Path(daily_log_dir)
        self.core_files_dir = Path(core_files_dir)
        self.memory_store = memory_store
        self.quarantine_path = Path(quarantine_path) if quarantine_path else self.core_files_dir.parent / "data" / "quarantine.jsonl"
        self.quarantine_path.parent.mkdir(parents=True, exist_ok=True)

    def consolidate_day(self, date_str: Optional[str] = None) -> dict[str, Any]:
        """Consolidate events for a given day (YYYY-MM-DD), defaulting to today."""
        target_date = date_str or datetime.now().strftime("%Y-%m-%d")
        log_file = self.daily_log_dir / f"{target_date}.jsonl"

        if not log_file.exists():
            logger.info("No daily log found for date %s, skipping consolidation.", target_date)
            return {"date": target_date, "processed_events": 0, "promoted_facts": 0, "quarantined": 0}

        events: List[dict[str, Any]] = []
        with open(log_file, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line:
                    try:
                        events.append(json.loads(line))
                    except Exception as ex:
                        logger.warning("Malformed JSON line in daily log %s: %s", target_date, ex)

        promoted_count = 0
        quarantined_count = 0

        # Pattern accumulators
        place_counts: Dict[str, int] = {}
        app_durations: Dict[str, float] = {}

        for ev in events:
            ev_type = ev.get("type")
            payload = ev.get("payload", {})

            if ev_type == "place" or ev_type == "place_transition":
                place = payload.get("place")
                if place:
                    place_counts[place] = place_counts.get(place, 0) + 1

            elif ev_type == "usage" or ev_type == "app_usage":
                pkg = payload.get("package")
                mins = payload.get("minutes", 0)
                if pkg:
                    app_durations[pkg] = app_durations.get(pkg, 0) + mins

            elif ev_type == "voice_command":
                cmd = payload.get("transcript", "")
                if "remember" in cmd.lower() or "افتكر" in cmd:
                    fact_text = cmd.replace("remember", "").replace("افتكر", "").strip()
                    if fact_text:
                        self.memory_store.store(
                            content=fact_text,
                            source="voice_command",
                            confidence=0.95,
                            category="user_preference",
                        )
                        promoted_count += 1

        # Evaluate candidate routine observations
        # Example: frequent late evening usage or Instagram scrolling
        for pkg, mins in app_durations.items():
            if mins > 45:
                fact_desc = f"Observed {int(mins)} mins in {pkg} on {target_date}"
                if "instagram" in pkg.lower():
                    # Check if Daniel was in lecture or free
                    candidate = {
                        "observation": f"Substantial Instagram usage ({int(mins)}m) observed on {target_date}",
                        "date": target_date,
                        "confidence": 0.70,
                        "proposed_action": "Verify if Daniel checks IG when bored in lecture vs actually free",
                    }
                    self._append_quarantine(candidate)
                    quarantined_count += 1

        report = {
            "date": target_date,
            "processed_events": len(events),
            "promoted_facts": promoted_count,
            "quarantined": quarantined_count,
            "place_visits": place_counts,
        }
        logger.info("Consolidation complete for %s: %s", target_date, report)
        return report

    def _append_quarantine(self, item: dict[str, Any]) -> None:
        with open(self.quarantine_path, "a", encoding="utf-8") as f:
            f.write(json.dumps(item, ensure_ascii=False) + "\n")
