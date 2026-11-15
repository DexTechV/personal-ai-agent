"""
core/sentinel/triage.py — Urgency Triage & Emergency Escalation (Section 9.2).

Urgency scoring: 0–10 scale:
- 0–4: Low/informational (daily digest / quiet log)
- 5–6: Medium priority (morning brief focus)
- 7–8: High priority (wake Daniel or notify promptly)
- 9–10: Critical Sentinel emergency (account takeover / hack, flight cancellation, server down)
  -> Triggers repeated urgent calls with lower, slower, deliberate voice!
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from enum import Enum
from typing import Optional

logger = logging.getLogger(__name__)


class AlertSeverity(str, Enum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL_EMERGENCY = "critical_emergency"


@dataclass
class SentinelAlert:
    alert_id: str
    source: str
    title: str
    description: str
    urgency_score: int  # 0 to 10
    requires_immediate_call: bool
    requires_repeat_rings: bool
    action_taken: str


class SentinelTriage:
    """Evaluates incoming alerts and determines wake/call escalation rules."""

    @classmethod
    def score_alert(
        cls,
        source: str,
        title: str,
        description: str,
        user_has_taken_action: bool = False,
    ) -> SentinelAlert:
        text = f"{title} {description}".lower()

        # Critical: Security hack / Account takeover (Facebook, Google, Apple ID)
        if any(w in text for w in ["hacked", "hack", "unauthorized login", "password reset", "security alert", "تم اختراق", "تسجيل دخول غير معتاد"]):
            if not user_has_taken_action:
                return SentinelAlert(
                    alert_id="alert_hack_security",
                    source=source,
                    title="Account Security Alert (Potential Hack)",
                    description=description,
                    urgency_score=9,
                    requires_immediate_call=True,
                    requires_repeat_rings=True,
                    action_taken="Initiate high-priority urgent call; repeat if unanswered due to critical security risk.",
                )

        # Critical: Flight cancellation or severe travel disruption
        if any(w in text for w in ["flight cancelled", "cancelled", "flight delay 3h+", "تم إلغاء الرحلة"]):
            return SentinelAlert(
                alert_id="alert_flight_critical",
                source=source,
                title="Critical Travel Disruption",
                description=description,
                urgency_score=8,
                requires_immediate_call=True,
                requires_repeat_rings=True,
                action_taken="Call Daniel immediately with flight rebooking options.",
            )

        # High: Large unexpected financial debit
        if "large debit" in text or "anomalous debit" in text:
            return SentinelAlert(
                alert_id="alert_finance_debit",
                source=source,
                title="Unusual Financial Debit",
                description=description,
                urgency_score=7,
                requires_immediate_call=False,
                requires_repeat_rings=False,
                action_taken="Queue for morning brief top item.",
            )

        # Default low-medium
        return SentinelAlert(
            alert_id="alert_info",
            source=source,
            title=title,
            description=description,
            urgency_score=3,
            requires_immediate_call=False,
            requires_repeat_rings=False,
            action_taken="Logged to daily stream.",
        )
