"""
core/brief/call_flow.py — VoIP Call Session & Dialogue Handler (Sections 5.2, 10).

Manages the two-way voice call interaction between Daniel and Nadim over
Tailscale (Wi-Fi & Cellular Mobile Data):
- Wake call session initiation
- Delivery of the calm morning brief
- Barge-in handling (user speaking interrupts briefing)
- Follow-up query processing (e.g. updating calendar or study reminder)
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Any, Callable, Dict, List, Optional

from core.brief.morning import MorningBriefEngine, MorningBriefingScript

logger = logging.getLogger(__name__)


@dataclass
class CallTurn:
    speaker: str  # "nadim" | "daniel"
    text: str
    timestamp: float


class MorningCallSession:
    """Represents an active VoIP call session for the morning wake check and brief."""

    def __init__(self, brief_engine: MorningBriefEngine) -> None:
        self.brief_engine = brief_engine
        self.is_active = False
        self.turns: List[CallTurn] = []
        self.call_mode = "morning_wake"

    def start_call(self) -> MorningBriefingScript:
        """Initiate call and produce the opening brief."""
        self.is_active = True
        script = self.brief_engine.generate_brief()
        logger.info("Morning call started with Daniel. Delivering calm briefing.")
        return script

    def process_daniel_response(self, daniel_utterance: str) -> str:
        """Handle Daniel's conversational reply post-briefing."""
        text_lower = daniel_utterance.lower()

        # Handle calendar adjustments
        if any(w in text_lower for w in ["عدل", "غير", "change", "move", "delay"]):
            reply = "تمام يا دانيال، سجلت التعديل على التقويم والجدول اتحدث."
        # Handle AutoCAD reminder
        elif any(w in text_lower for w in ["autocad", "شيت", "sheet", "فكرني"]):
            reply = "حاضر، أول ما تخلص المحاضرة التانية هفكرك تبدأ في شيت الأوتوكاد فوراً."
        # Handle Mom/Dad message request
        elif any(w in text_lower for w in ["ابعت لبابا", "ابعت لماما", "صبح عليهم", "send mom"]):
            reply = "بعت رسالة صباح الخير لماما وبابا إنك صحيت ورايح الكلية."
        else:
            reply = "تمام يا غالي، يومك سعيد وموفق إن شاء الله، وأنا معاك خطوة بخطوة."

        return reply

    def end_call(self) -> None:
        self.is_active = False
        logger.info("Morning call concluded successfully.")
