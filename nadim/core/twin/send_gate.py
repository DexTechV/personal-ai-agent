"""
core/twin/send_gate.py — Digital Twin Safety Gate (Section 8.4).

Verifies all safety checks before allowing any automated WhatsApp reply:
1. Category must be strictly ALLOWED (low-stakes only).
2. Rate limits enforced per chat and globally:
   - <= 5 auto/hour
   - <= 20 auto/day
   - <= 2 auto per chat/day
   - >= 90s between replies in same chat
3. Not during quiet hours (23:00 - 07:00).
4. Full audit write precedes transmission.
"""

from __future__ import annotations

import logging
import time
from datetime import datetime
from typing import Dict, List, Optional, Tuple

from core.agent.audit_log import AuditLog
from core.twin.category_router import MessageCategory

logger = logging.getLogger(__name__)


class TwinSendGate:
    """Fail-closed gate ensuring automated replies are rate-limited and safe."""

    def __init__(self, audit_log: AuditLog) -> None:
        self.audit_log = audit_log
        self.chat_timestamps: Dict[str, List[float]] = {}  # chat_id -> list of send timestamps
        self.global_timestamps: List[float] = []

    def check_gate(
        self,
        chat_id: str,
        sender_name: str,
        category: MessageCategory,
        reply_text: str,
        is_quiet_hours: bool,
    ) -> Tuple[bool, str]:
        """
        Evaluate if a generated twin reply may be sent.
        Returns (is_allowed, reason).
        """
        now = time.time()

        # Check 1: Quiet hours
        if is_quiet_hours:
            return False, "Quiet hours active — automated replies silenced."

        # Check 2: Category allowance
        if category not in (MessageCategory.GREETING, MessageCategory.LOGISTICS_PING, MessageCategory.ACKNOWLEDGMENT):
            return False, f"Category '{category.value}' is not authorized for autonomous replies."

        # Check 3: Global rate limit (<= 5 per hour, <= 20 per day)
        hour_cutoff = now - 3600
        day_cutoff = now - 86400

        self.global_timestamps = [t for t in self.global_timestamps if t > day_cutoff]
        recent_hour = [t for t in self.global_timestamps if t > hour_cutoff]

        if len(recent_hour) >= 5:
            return False, "Global hourly auto-reply limit reached (5/hour)."
        if len(self.global_timestamps) >= 20:
            return False, "Global daily auto-reply limit reached (20/day)."

        # Check 4: Per-chat rate limit (<= 2 per chat/day, >= 90s cooldown)
        chat_history = self.chat_timestamps.setdefault(chat_id, [])
        chat_history[:] = [t for t in chat_history if t > day_cutoff]

        if len(chat_history) >= 2:
            return False, f"Per-chat daily auto-reply limit reached (2/day for {sender_name})."

        if chat_history and (now - chat_history[-1]) < 90.0:
            return False, f"Cooldown active for {sender_name} (must wait >= 90s between replies)."

        # Check 5: Audit write BEFORE transmission
        self.audit_log.append(
            record_type="digital_twin_send",
            action="whatsapp.inline_reply",
            actor="twin_engine",
            payload={
                "chat_id": chat_id,
                "sender": sender_name,
                "category": category.value,
                "reply": reply_text,
            },
            decision="ALLOW",
            reason="All safety gates passed",
        )

        # Record timestamps
        self.global_timestamps.append(now)
        chat_history.append(now)

        return True, "Passed all safety gates"
