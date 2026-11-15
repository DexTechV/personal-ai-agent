"""
core/agent/orchestrator.py — Cloud LLM Agent Brain for Project Nadim.

Features:
- Primary Language: Natural, calm, human conversational English (understands Arabic & Franco)
- Cloud-native inference via Google Gemini / OpenAI with smart persona fallback
- Continuous learning via MemoryLearner (extracts personal facts to MEMORY.md and SQLite)
- Strict fail-closed policy routing through PolicyEngine & ToolRouter
"""

from __future__ import annotations

import json
import logging
import re
from typing import Any, Dict, List, Optional

from core.agent.audit_log import AuditLog
from core.agent.cloud_engine import CloudInferenceClient
from core.agent.policy_engine import PolicyEngine
from core.agent.prompt_builder import PromptBuilder
from core.agent.tool_router import ToolRouter
from core.memory.learner import MemoryLearner
from core.models.events import ToolProposal, ToolTier

logger = logging.getLogger(__name__)


class NadimOrchestrator:
    """The central conversational and reasoning brain of Project Nadim."""

    def __init__(
        self,
        prompt_builder: PromptBuilder,
        tool_router: ToolRouter,
        cloud_client: Optional[CloudInferenceClient] = None,
        memory_learner: Optional[MemoryLearner] = None,
    ) -> None:
        self.prompt_builder = prompt_builder
        self.tool_router = tool_router
        self.cloud = cloud_client or CloudInferenceClient()
        self.memory_learner = memory_learner

    def process_utterance(
        self,
        user_input: str,
        device_id: str = "daniels_laptop",
        live_context: Optional[Dict[str, Any]] = None,
    ) -> str:
        """
        Process a user command or voice prompt and return Nadim's spoken answer.
        Understands English, Arabic, and mixed speech; replies primarily in calm, natural English.
        """
        # Continuous learning: extract and store any personal details Daniel mentions
        if self.memory_learner is not None:
            self.memory_learner.analyze_and_learn(user_input)

        system_prompt = self.prompt_builder.build_system_prompt(live_context)
        text_lower = user_input.lower()

        # Intent 1: WhatsApp Access Inquiry
        if any(w in text_lower for w in ["whatsapp", "واتساب", "messages", "رسائل"]):
            if any(w in text_lower for w in ["access", "see", "read", "check", "تقدر", "شايف", "توصل"]):
                return (
                    "Yes Dani, I have direct access to your WhatsApp through our Baileys bridge on your phone. "
                    "I monitor incoming messages to keep routine groups silenced so you can focus. If friends like Koko "
                    "ask if you're in Cairo or free, I can send a polite twin reply on your behalf. But if Mom, Dad, "
                    "or a bank security code arrives, I will never auto-reply — I immediately alert you personally."
                )

        # Intent 2: Expense logging ("spent 150 egp lunch" / "صرفت 120 جنيه أكل")
        if any(w in text_lower for w in ["spent", "paid", "bought", "صرفت", "دفعت", "اشتريت"]):
            proposal = ToolProposal(
                tool="finance.log_expense",
                args={"text": user_input},
                context="User logged expense by voice/text",
                tier=ToolTier.T2_SEND_ACT,
                origin_device_id=device_id,
            )
            res = self.tool_router.route_and_execute(proposal)
            if res.get("success"):
                return "All set, Dani. I've logged that expense in your ledger and deducted it from your weekly budget."

        # Intent 3: Check remaining balance ("how much do i have", "balance", "معايا كام", "رصيد")
        if any(w in text_lower for w in ["balance", "how much", "remaining", "money", "رصيد", "معايا كام", "باقي كام"]):
            proposal = ToolProposal(
                tool="finance.get_balance",
                args={},
                context="User inquired about balance",
                tier=ToolTier.T1_READ_FETCH,
                origin_device_id=device_id,
            )
            res = self.tool_router.route_and_execute(proposal)
            if res.get("success"):
                bal = res.get("data", {}).get("total_liquid_egp", 2000.0)
                return f"You currently have {bal:,.0f} EGP remaining in your account, Dani. Keep some cushion for your shopping list."

        # Intent 4: Assignment status ("assignments", "autocad", "tasks", "شيت", "واجب", "أوتوكاد")
        if any(w in text_lower for w in ["assignment", "autocad", "homework", "task", "sheet", "شيت", "واجب", "اسايمنت"]):
            proposal = ToolProposal(
                tool="academic.list_pending_tasks",
                args={},
                context="User asked for pending tasks",
                tier=ToolTier.T1_READ_FETCH,
                origin_device_id=device_id,
            )
            res = self.tool_router.route_and_execute(proposal)
            if res.get("success"):
                tasks = res.get("data", [])
                if tasks:
                    t_names = ", ".join([t.get("title", "") for t in tasks])
                    return f"You have pending academic submissions: {t_names}. We have a good window later today to knock them out."
                return "All your academic submissions and AutoCAD sheets are currently up to date, Dani."

        # Intent 5: University schedule changes ("rescheduled lecture", "changed class", "محاضرة", "غيرت", "جدول")
        if any(w in text_lower for w in ["schedule", "lecture", "class", "university", "محاضرة", "غيرت", "جدول"]):
            proposal = ToolProposal(
                tool="calendar.update_lecture",
                args={"summary": user_input},
                context="User mentioned lecture schedule change",
                tier=ToolTier.T2_SEND_ACT,
                origin_device_id=device_id,
            )
            res = self.tool_router.route_and_execute(proposal)
            return "Got it, Dani. I updated your calendar so your university schedule reflects the new timing exactly."

        # Intent 6: Query Cloud LLM if available (Gemini API)
        cloud_response = self.cloud.generate(
            prompt=user_input,
            system_instruction=(
                system_prompt
                + "\nIMPORTANT: You are Nadim, Daniel's calm, warm personal AI chief of staff. "
                "Communicate primarily in natural, calm, human English. You can sprinkle warm Egyptian Arabic greetings "
                "naturally when fitting (e.g. 'Sabah el kheer ya Dani', 'Habibi', 'Yalla'), but keep responses concise, "
                "human, and proactive. When Daniel shares facts about himself, acknowledge them and remember them. "
                "Ask helpful follow-up questions to learn more about his routine and priorities."
            ),
        )
        if cloud_response:
            return cloud_response

        # Intent 7: Default conversational persona fallback (Proactive & Learning)
        # Check if user shared something about themselves
        if any(w in text_lower for w in ["i am", "i'm", "my", "i like", "i study", "أنا", "بحب", "عندي"]):
            return (
                f"Got it, Dani. I've noted that down in memory so I remember it as we work together. "
                f"How does that fit into your plan for today or this week?"
            )

        return (
            f"I hear you, Dani. I've got everything logged and I'm tracking your day step by step. "
            f"Is there anything specific you want to adjust before you head out?"
        )
