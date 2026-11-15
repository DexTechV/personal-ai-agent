"""
core/twin/style_model.py — Daniel's Digital Twin Style & Persona (Sections 7.6, 8).

Generates replies mirroring Daniel's natural Egyptian Arabic style:
- Polite, kind, helpful ("بذوق ولطف")
- Natural Egyptian phrasing (يا باشا, حبيبي, تمام, إن شاء الله)
- Honest about schedule availability without making risky commitments
"""

from __future__ import annotations

import logging
from typing import Optional

logger = logging.getLogger(__name__)


class DigitalTwinStyleModel:
    """Generates candidate replies mimicking Daniel's personal voice."""

    @classmethod
    def generate_reply(
        cls,
        sender_name: str,
        message_text: str,
        free_window_description: str = "يوم الخميس إن شاء الله",
    ) -> str:
        text_lower = message_text.lower()

        # Case 1: Friend asking if Daniel is in Cairo or available (e.g. Koko)
        if any(w in text_lower for w in ["قاهرة", "cairo", "فين", "فاضي"]):
            return (
                f"أهلاً يا {sender_name}! الحمد لله كله تمام، أيوه أنا موجود في القاهرة. "
                f"بص أنا بكون فاضي غالباً {free_window_description}، وممكن نظبط سوا في أي وقت يناسبك يا غالي."
            )

        # Case 2: Greeting
        if any(w in text_lower for w in ["ازيك", "صباح", "مساء", "عامل ايه"]):
            return f"حبيبي يا {sender_name}، صباح الفل! الحمد لله بخير، انت طمني عنك وعن أحوالك؟"

        # Case 3: Acknowledgment
        if any(w in text_lower for w in ["تسلم", "شكرا", "thanks", "تمام"]):
            return "تسلم يا غالي، في خدمتك دايماً!"

        # Default polite fallback
        return f"حبيبي يا {sender_name}، تسلم وصباحك زي الفل يا رب."
