"""
core/twin/category_router.py — Inbound message classification (Section 8.3).

Categories:
- ALLOWED auto (T2): greetings, acknowledgments, logistics pings ("are you in cairo?"),
  presence replies, polite scheduling queries within Daniel's free times.
- NEVER auto (routes to T1 or prompts Daniel):
  - Mom & Dad (Family is T0: always prompts Daniel to reply personally)
  - Money, transactions, debts
  - Concrete academic homework answers / test questions
  - Emotional conflict, serious relationship discussions
  - Group chats where Daniel is @mentioned with high-stakes requests
"""

from __future__ import annotations

import logging
import re
from enum import Enum
from typing import Optional, Tuple

logger = logging.getLogger(__name__)


class MessageCategory(str, Enum):
    GREETING = "greeting"
    LOGISTICS_PING = "logistics_ping"       # e.g. "انت في القاهرة؟", "وصلت؟"
    ACKNOWLEDGMENT = "acknowledgment"       # "تمام", "تسلم", "ok"
    FAMILY = "family"                       # Parents / direct family
    FINANCIAL = "financial"                 # Money, transfers, prices
    ACADEMIC_CHEATING = "academic_cheating" # "ابعثلي إجابة كويز", homework solutions
    RELATIONSHIP_CONFLICT = "conflict"
    UNKNOWN_HIGH_STAKES = "high_stakes"


class CategoryRouter:
    """Classifies incoming WhatsApp messages using rule-based heuristics FIRST."""

    # Words signaling blocked categories
    FINANCE_KEYWORDS = ["فلوس", "تحويل", "جنيه", "حساب", "ادفع", "سلف", "egp", "money", "pay", "transfer"]
    ACADEMIC_KEYWORDS = ["حل الكويز", "إجابة الامتحان", "انقل منك", "حل الشيت"]
    CONFLICT_KEYWORDS = ["خناقة", "زعلان", "مش هكلمك", "مشكلة", "angry", "upset"]

    # Words signaling safe low-stakes categories
    GREETING_KEYWORDS = ["صباح الخير", "مساء الخير", "ازيك", "عامل ايه", "يا برو", "hello", "hi", "hey"]
    LOGISTICS_KEYWORDS = ["انت في القاهرة", "انت فين", "فاضي امتى", "وصلت ولا لسه", "where are you", "in cairo"]

    @classmethod
    def classify(
        cls,
        sender_name: str,
        sender_relation: str,
        text: str,
        is_group: bool = False,
    ) -> Tuple[MessageCategory, bool, str]:
        """
        Returns (Category, is_allowed_for_twin_auto_reply, explanation).
        Rules strictly fail-closed.
        """
        text_lower = text.lower()

        # 1. Family check: Mom and Dad NEVER get automated twin replies
        if sender_relation.lower() in ["mother", "father", "mom", "dad", "mama", "baba"]:
            return (
                MessageCategory.FAMILY,
                False,
                f"Direct family member ({sender_name}) — Daniel must answer personally.",
            )

        # 2. Financial filter
        if any(w in text_lower for w in cls.FINANCE_KEYWORDS):
            return (
                MessageCategory.FINANCIAL,
                False,
                "Message mentions financial/money topics — automated reply strictly forbidden.",
            )

        # 3. Academic cheating / quiz solution filter
        if any(w in text_lower for w in cls.ACADEMIC_KEYWORDS):
            return (
                MessageCategory.ACADEMIC_CHEATING,
                False,
                "Message asks for exam/quiz answers — automated reply forbidden.",
            )

        # 4. Conflict / emotional filter
        if any(w in text_lower for w in cls.CONFLICT_KEYWORDS):
            return (
                MessageCategory.RELATIONSHIP_CONFLICT,
                False,
                "Conflict or emotional topic detected — requires human Daniel.",
            )

        # 5. Group chat check
        if is_group:
            # Most group chat messages are low priority and should be silenced
            return (
                MessageCategory.UNKNOWN_HIGH_STAKES,
                False,
                "Group chat broadcast — silenced unless directly requiring Daniel.",
            )

        # 6. Logistics ping (e.g. Koko asking if Daniel is in Cairo or free)
        if any(w in text_lower for w in cls.LOGISTICS_KEYWORDS):
            return (
                MessageCategory.LOGISTICS_PING,
                True,
                "Logistics inquiry (location/availability) — eligible for warm polite twin reply.",
            )

        # 7. Greetings
        if any(w in text_lower for w in cls.GREETING_KEYWORDS):
            return (
                MessageCategory.GREETING,
                True,
                "Standard greeting — eligible for polite twin reply.",
            )

        # Fail-closed default
        return (
            MessageCategory.UNKNOWN_HIGH_STAKES,
            False,
            "Unclassified message category — defaulting to Daniel's review.",
        )
