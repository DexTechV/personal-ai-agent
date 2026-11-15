"""
core/context/engine.py — Context, Interruption & Routine Engine (Section 6.3).

Fuses:
- Calendar events (lectures, labs, exams)
- Geofence transitions (home, university, gym)
- App usage patterns (e.g., active on Instagram while on campus)
- Prior call response history (unanswered calls adaptively lower interruptibility)
- Time-of-day circadian rhythm

Calculates:
- `in_lecture`: bool
- `free_window_min`: int
- `interruptibility`: score 0–10
- `activity`: focused | scrolling | idle | commuting
- `can_proactively_call`: bool respecting 3h budget, quiet hours, and lecture status
"""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass, field
from datetime import datetime, time as dtime, timezone
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)


@dataclass
class CalendarEvent:
    id: str
    title: str
    start_time: datetime
    end_time: datetime
    location: Optional[str] = None
    is_lecture: bool = False


@dataclass
class ContextState:
    in_lecture: bool
    current_lecture_title: Optional[str]
    next_event_title: Optional[str]
    next_event_min: int
    free_window_min: int
    location: str  # "home", "university", "transit", "unknown"
    activity: str  # "focused", "scrolling", "idle", "commuting"
    interruptibility: int  # 0 to 10
    quiet_hours: bool
    can_proactively_call: bool
    reason: str


class ContextEngine:
    """Evaluates Daniel's live context to determine whether Nadim may speak or call."""

    def __init__(
        self,
        quiet_start_hour: int = 23,
        quiet_end_hour: int = 7,
        proactive_call_cooldown_s: int = 3 * 3600,
    ) -> None:
        self.quiet_start_hour = quiet_start_hour
        self.quiet_end_hour = quiet_end_hour
        self.proactive_call_cooldown_s = proactive_call_cooldown_s

        self.last_proactive_call_ts: float = 0.0
        self.consecutive_unanswered_calls: int = 0
        self.recent_app_usage: Dict[str, float] = {}  # package -> seconds active in last 15 min
        self.current_location: str = "home"
        self.calendar_events: List[CalendarEvent] = []
        self.missed_call_timestamps: List[float] = []

    def set_location(self, place: str) -> None:
        """Update current geofence place label."""
        self.current_location = place
        logger.info("Context location updated: %s", place)

    def record_app_activity(self, package_name: str, duration_seconds: float) -> None:
        """Record active application foreground duration."""
        self.recent_app_usage[package_name] = duration_seconds
        logger.debug("Context app usage: %s for %.1fs", package_name, duration_seconds)

    def record_call_outcome(self, answered: bool) -> None:
        """
        Feedback loop for routine learning:
        If Daniel didn't answer a proactive call, Nadim learns that Daniel was
        actually busy (talking to a friend, in lecture, or focused on something important)
        and temporarily suppresses further calls.
        """
        if answered:
            self.consecutive_unanswered_calls = 0
            logger.info("Proactive call was answered. Interruption calibration positive.")
        else:
            self.consecutive_unanswered_calls += 1
            self.missed_call_timestamps.append(time.time())
            logger.info(
                "Call unanswered (count: %d). Daniel is likely occupied; backing off.",
                self.consecutive_unanswered_calls,
            )

    def set_calendar_events(self, events: List[CalendarEvent]) -> None:
        self.calendar_events = sorted(events, key=lambda e: e.start_time)

    def is_quiet_hours(self, now: Optional[datetime] = None) -> bool:
        dt = now or datetime.now()
        h = dt.hour
        if self.quiet_start_hour > self.quiet_end_hour:
            return h >= self.quiet_start_hour or h < self.quiet_end_hour
        return self.quiet_start_hour <= h < self.quiet_end_hour

    def evaluate_context(self, now: Optional[datetime] = None) -> ContextState:
        """
        Evaluate full contextual state and determine interruptibility.
        """
        current_time = now or datetime.now()
        now_ts = time.time()
        quiet = self.is_quiet_hours(current_time)

        # 1. Check current & next calendar event
        in_lecture = False
        current_lecture_title: Optional[str] = None
        next_event_title: Optional[str] = None
        next_event_min = 999
        free_window_min = 999

        for event in self.calendar_events:
            if event.start_time <= current_time <= event.end_time:
                in_lecture = True
                current_lecture_title = event.title
            elif event.start_time > current_time:
                mins_to_start = int((event.start_time - current_time).total_seconds() / 60)
                if mins_to_start < next_event_min:
                    next_event_min = mins_to_start
                    next_event_title = event.title
                    free_window_min = mins_to_start
                break

        # 2. Activity sensing (e.g. Instagram or active phone use)
        ig_duration = 0.0
        for pkg, dur in self.recent_app_usage.items():
            if "instagram" in pkg.lower():
                ig_duration += dur

        activity = "idle"
        if ig_duration > 60:
            activity = "scrolling"
        elif in_lecture:
            activity = "focused"

        # 3. Base Interruptibility calculation (0 to 10)
        # 0 = Do not disturb under any circumstances
        # 10 = Fully free and relaxed
        interruptibility = 7

        if quiet:
            interruptibility = 0
            reason = "Quiet hours"
        elif in_lecture:
            interruptibility = 1
            reason = f"In lecture: {current_lecture_title}"
        elif self.consecutive_unanswered_calls > 0:
            # If Daniel didn't answer earlier, deduct heavily
            interruptibility = max(1, 4 - self.consecutive_unanswered_calls * 2)
            reason = f"Previous call unanswered ({self.consecutive_unanswered_calls}x); Daniel is occupied"
        elif free_window_min < 15:
            interruptibility = 3
            reason = f"Next event starts in {free_window_min}m"
        elif activity == "scrolling" and self.current_location == "university":
            # On campus scrolling Instagram
            # If he has a 20+ min gap and hasn't ignored us, he might be free for a quick 1-item brief
            interruptibility = 6
            reason = f"Free on campus ({free_window_min}m window, checking social)"
        else:
            reason = f"Free window of {free_window_min}m"

        # 4. Proactive call decision
        # Needs:
        # - not quiet hours
        # - not in lecture
        # - free_window_min >= 20
        # - 3-hour cooldown elapsed
        # - interruptibility >= 5
        cooldown_ok = (now_ts - self.last_proactive_call_ts) >= self.proactive_call_cooldown_s
        can_call = (
            not quiet
            and not in_lecture
            and free_window_min >= 20
            and cooldown_ok
            and interruptibility >= 5
        )

        return ContextState(
            in_lecture=in_lecture,
            current_lecture_title=current_lecture_title,
            next_event_title=next_event_title,
            next_event_min=next_event_min,
            free_window_min=free_window_min,
            location=self.current_location,
            activity=activity,
            interruptibility=interruptibility,
            quiet_hours=quiet,
            can_proactively_call=can_call,
            reason=reason,
        )

    def mark_proactive_call_made(self) -> None:
        """Mark that a proactive call was initiated."""
        self.last_proactive_call_ts = time.time()
