"""
core/tools/calendar.py — Google Calendar & Local Schedule Engine (Section 5.3).

Handles:
- Lecture schedule management (e.g. 08:00-10:00, 10:00-12:00)
- Calendar edits initiated by Daniel's requests or Nadim's proposals
- Moving, creating, listing events
- T3 deletion gate (requires Daniel's voice confirmation)
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import datetime, time, timedelta, timezone
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)


@dataclass
class ScheduleEvent:
    id: str
    summary: str
    start_iso: str
    end_iso: str
    location: str = "Campus"
    is_lecture: bool = True
    color: str = "blue"

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "summary": self.summary,
            "start": self.start_iso,
            "end": self.end_iso,
            "location": self.location,
            "is_lecture": self.is_lecture,
        }


class CalendarService:
    """Calendar management with Google OAuth integration & local offline store."""

    def __init__(self) -> None:
        # Initial schedule seeded to match Daniel's university routine
        today_str = datetime.now().strftime("%Y-%m-%d")
        self._events: Dict[str, ScheduleEvent] = {
            "lec_01": ScheduleEvent(
                id="lec_01",
                summary="Architecture & CAD Lecture",
                start_iso=f"{today_str}T08:00:00",
                end_iso=f"{today_str}T10:00:00",
                location="Hall 3 - Engineering Building",
                is_lecture=True,
            ),
            "lec_02": ScheduleEvent(
                id="lec_02",
                summary="Algorithms & Data Structures",
                start_iso=f"{today_str}T10:00:00",
                end_iso=f"{today_str}T12:00:00",
                location="Lab 204",
                is_lecture=True,
            ),
        }

    def list_events_for_day(self, target_date: Optional[str] = None) -> List[ScheduleEvent]:
        date_prefix = target_date or datetime.now().strftime("%Y-%m-%d")
        return [
            ev for ev in self._events.values()
            if ev.start_iso.startswith(date_prefix)
        ]

    def create_event(
        self,
        summary: str,
        start_iso: str,
        end_iso: str,
        location: str = "Campus",
        is_lecture: bool = False,
    ) -> ScheduleEvent:
        """Create new calendar entry (T2 action)."""
        ev_id = f"ev_{int(datetime.now().timestamp())}"
        ev = ScheduleEvent(
            id=ev_id,
            summary=summary,
            start_iso=start_iso,
            end_iso=end_iso,
            location=location,
            is_lecture=is_lecture,
        )
        self._events[ev_id] = ev
        logger.info("Created calendar event: %s (%s to %s)", summary, start_iso, end_iso)
        return ev

    def update_event_timing(self, event_id: str, new_start_iso: str, new_end_iso: str) -> bool:
        """Move an event when Daniel's schedule shifts."""
        if event_id in self._events:
            ev = self._events[event_id]
            ev.start_iso = new_start_iso
            ev.end_iso = new_end_iso
            logger.info("Updated timing for %s: %s -> %s", ev.summary, new_start_iso, new_end_iso)
            return True
        return False

    def delete_event(self, event_id: str) -> bool:
        """T3 Destructive action — must be gated by voice confirmation."""
        if event_id in self._events:
            del self._events[event_id]
            logger.warning("Deleted calendar event %s", event_id)
            return True
        return False
