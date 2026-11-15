"""
core/twin/engine.py — Digital Twin Reply Engine (Section 8).

Orchestrates incoming WhatsApp messages:
- Silences noisy group chats
- Detects family messages (Mom/Dad) and queues them for Daniel's personal attention
- Identifies friendly contacts (e.g. Koko) asking about Cairo availability
- Automatically sends polite, kind twin replies when gates allow
- Accumulates overnight audit summary for the Morning Brief
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Any, Dict, List, Optional

from core.twin.category_router import CategoryRouter, MessageCategory
from core.twin.send_gate import TwinSendGate
from core.twin.style_model import DigitalTwinStyleModel

logger = logging.getLogger(__name__)


@dataclass
class TwinProcessedMessage:
    chat_id: str
    sender_name: str
    incoming_text: str
    category: MessageCategory
    action_taken: str  # "auto_replied", "silenced_group", "flagged_for_daniel", "drafted"
    reply_sent: Optional[str] = None
    reason: str = ""


class DigitalTwinEngine:
    """The central manager of Daniel's digital twin presence."""

    def __init__(self, send_gate: TwinSendGate) -> None:
        self.send_gate = send_gate
        self.overnight_processed: List[TwinProcessedMessage] = []
        self.pending_family_messages: List[Dict[str, str]] = []

    def handle_incoming_message(
        self,
        chat_id: str,
        sender_name: str,
        sender_relation: str,
        text: str,
        is_group: bool,
        is_quiet_hours: bool = False,
    ) -> TwinProcessedMessage:
        """Process an inbound WhatsApp message according to the safety spec."""
        category, is_allowed, explanation = CategoryRouter.classify(
            sender_name=sender_name,
            sender_relation=sender_relation,
            text=text,
            is_group=is_group,
        )

        # 1. Family: Flag for Daniel's personal reply
        if category == MessageCategory.FAMILY:
            msg = TwinProcessedMessage(
                chat_id=chat_id,
                sender_name=sender_name,
                incoming_text=text,
                category=category,
                action_taken="flagged_for_daniel",
                reason=explanation,
            )
            self.pending_family_messages.append({"sender": sender_name, "text": text})
            self.overnight_processed.append(msg)
            return msg

        # 2. Group chats: silence Routine groups
        if is_group:
            msg = TwinProcessedMessage(
                chat_id=chat_id,
                sender_name=sender_name,
                incoming_text=text,
                category=category,
                action_taken="silenced_group",
                reason="Routine group broadcast silenced",
            )
            self.overnight_processed.append(msg)
            return msg

        # 3. Eligible 1-on-1 contact (e.g. Koko asking if Daniel is in Cairo)
        if is_allowed:
            candidate_reply = DigitalTwinStyleModel.generate_reply(
                sender_name=sender_name,
                message_text=text,
                free_window_description="يوم الخميس إن شاء الله",
            )

            gate_passed, gate_reason = self.send_gate.check_gate(
                chat_id=chat_id,
                sender_name=sender_name,
                category=category,
                reply_text=candidate_reply,
                is_quiet_hours=is_quiet_hours,
            )

            if gate_passed:
                msg = TwinProcessedMessage(
                    chat_id=chat_id,
                    sender_name=sender_name,
                    incoming_text=text,
                    category=category,
                    action_taken="auto_replied",
                    reply_sent=candidate_reply,
                    reason="Auto-replied within safe logistics/greeting tier",
                )
                self.overnight_processed.append(msg)
                logger.info("Twin auto-replied to %s: %s", sender_name, candidate_reply)
                return msg
            else:
                msg = TwinProcessedMessage(
                    chat_id=chat_id,
                    sender_name=sender_name,
                    incoming_text=text,
                    category=category,
                    action_taken="drafted",
                    reply_sent=candidate_reply,
                    reason=f"Drafted only ({gate_reason})",
                )
                self.overnight_processed.append(msg)
                return msg

        # 4. Other / Unknown
        msg = TwinProcessedMessage(
            chat_id=chat_id,
            sender_name=sender_name,
            incoming_text=text,
            category=category,
            action_taken="flagged_for_daniel",
            reason=explanation,
        )
        self.overnight_processed.append(msg)
        return msg

    def get_morning_digest_summary(self) -> dict[str, Any]:
        """Provides summary for Nadim to speak during the morning brief."""
        auto_replied = [m for m in self.overnight_processed if m.action_taken == "auto_replied"]
        groups_silenced = [m for m in self.overnight_processed if m.action_taken == "silenced_group"]
        flagged = [m for m in self.overnight_processed if m.action_taken == "flagged_for_daniel"]

        return {
            "total_messages": len(self.overnight_processed),
            "groups_silenced_count": len(groups_silenced),
            "auto_replied": auto_replied,
            "family_pending": self.pending_family_messages,
            "flagged_count": len(flagged),
        }
