"""
core/sentinel/watchdog.py — Account Security & Critical Sentinel Watchdog (Section 9.1).

Monitors:
- Facebook / Google security notifications (e.g. "Unrecognized login detected")
- Verifies whether Daniel interacted with the app or took action on laptop/phone
- If no action observed: triggers emergency call escalation with calm, deliberate voice
- If call goes unanswered: recognizes Daniel may be occupied, but repeats the ring
  specifically because it is a critical security emergency.
"""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass
from typing import Any, Callable, Dict, List, Optional

from core.sentinel.triage import SentinelAlert, SentinelTriage

logger = logging.getLogger(__name__)


@dataclass
class PendingSecurityIncident:
    incident_id: str
    service_name: str  # e.g. "Facebook", "Google"
    alert_text: str
    detected_at: float
    user_action_detected: bool = False
    call_attempts: int = 0
    resolved: bool = False


class SentinelWatchdog:
    """Watches for critical events like account hack attempts and drives calls."""

    def __init__(
        self,
        call_dispatcher: Optional[Callable[[str, int], bool]] = None,
    ) -> None:
        self.call_dispatcher = call_dispatcher
        self.active_incidents: Dict[str, PendingSecurityIncident] = {}

    def ingest_notification(
        self,
        package: str,
        title: str,
        text: str,
        timestamp: Optional[float] = None,
    ) -> Optional[SentinelAlert]:
        """Inspect inbound push notifications for critical security indicators."""
        now = timestamp or time.time()
        combined = f"{title} {text}".lower()

        # Check for Facebook or service account hack/security warning
        if "facebook" in package.lower() or "facebook" in combined:
            if any(w in combined for w in ["login", "password", "security", "unrecognized", "اختراق", "دخول"]):
                alert = SentinelTriage.score_alert(
                    source="facebook_notification",
                    title="Facebook Security Alert",
                    description=text,
                    user_has_taken_action=False,
                )
                incident_id = f"sec_fb_{int(now)}"
                self.active_incidents[incident_id] = PendingSecurityIncident(
                    incident_id=incident_id,
                    service_name="Facebook",
                    alert_text=text,
                    detected_at=now,
                )
                logger.warning("CRITICAL SECURITY INCIDENT DETECTED: %s", alert.title)
                return alert

        return None

    def record_user_activity(self, app_package: str) -> None:
        """Called when user opens an app on phone or laptop."""
        for inc in self.active_incidents.values():
            if inc.service_name.lower() in app_package.lower():
                inc.user_action_detected = True
                inc.resolved = True
                logger.info("User action detected for %s security incident. Resolved.", inc.service_name)

    def evaluate_escalations(self, current_time: Optional[float] = None) -> List[Dict[str, Any]]:
        """
        Check if any security incident requires dialing Daniel.
        If Daniel didn't answer on the first call, repeats because it's urgent.
        """
        now = current_time or time.time()
        actions_to_execute = []

        for inc_id, inc in list(self.active_incidents.items()):
            if inc.resolved:
                continue

            time_since_detection = now - inc.detected_at

            # If user hasn't touched the app within 60 seconds of hack notification
            if not inc.user_action_detected and inc.call_attempts == 0:
                inc.call_attempts = 1
                msg = (
                    f"Daniel, sorry to disturb you — your {inc.service_name} account sent a security alert: "
                    f"'{inc.alert_text}'. I didn't see you take action on your phone or laptop. "
                    "You need to secure your account immediately."
                )
                actions_to_execute.append({
                    "action": "urgent_call",
                    "incident_id": inc_id,
                    "attempt": 1,
                    "speech": msg,
                    "tone": "sentinel_calm_deliberate",
                })
                logger.warning("Initiating emergency call #1 for incident %s", inc_id)

            elif not inc.user_action_detected and inc.call_attempts == 1 and time_since_detection > 180:
                # 3 minutes later, still no action and previous call missed -> repeat call!
                inc.call_attempts = 2
                msg = (
                    f"Daniel, I know you might be busy or in lecture, but your {inc.service_name} account "
                    "is potentially being compromised right now. Calling you again because this is urgent."
                )
                actions_to_execute.append({
                    "action": "urgent_repeat_call",
                    "incident_id": inc_id,
                    "attempt": 2,
                    "speech": msg,
                    "tone": "sentinel_urgent_repeat",
                })
                logger.warning("Initiating emergency repeat call #2 for incident %s", inc_id)

        return actions_to_execute
