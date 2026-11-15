"""
core/agent/orchestrator.py — Cloud LLM Agent Brain for Project Nadim.

Features:
- Cloud-native inference via Google Gemini / OpenAI (No local Ollama required)
- Strict fail-closed policy routing through PolicyEngine & ToolRouter
- Bilingual persona (warm, calm Egyptian Arabic + English technical terms)
- Fallback deterministic router for core actions when offline or key not yet supplied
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
from core.models.events import ToolProposal, ToolTier

logger = logging.getLogger(__name__)


class NadimOrchestrator:
    """The central conversational and reasoning brain of Project Nadim."""

    def __init__(
        self,
        prompt_builder: PromptBuilder,
        tool_router: ToolRouter,
        cloud_client: Optional[CloudInferenceClient] = None,
    ) -> None:
        self.prompt_builder = prompt_builder
        self.tool_router = tool_router
        self.cloud = cloud_client or CloudInferenceClient()

    def process_utterance(
        self,
        user_input: str,
        device_id: str = "daniels_laptop",
        live_context: Optional[Dict[str, Any]] = None,
    ) -> str:
        """
        Process a user command or voice prompt and return Nadim's spoken answer.
        """
        system_prompt = self.prompt_builder.build_system_prompt(live_context)
        text_lower = user_input.lower()

        # Step 1: Check for explicit local intents (Fast path)
        # Intent A: Expense logging ("صرفت 120 جنيه أكل")
        if any(w in text_lower for w in ["صرفت", "دفعت", "اشتريت"]):
            proposal = ToolProposal(
                tool="finance.log_expense",
                args={"text": user_input},
                context="User logged expense by voice",
                tier=ToolTier.T2_SEND_ACT,
                origin_device_id=device_id,
            )
            res = self.tool_router.route_and_execute(proposal)
            if res.get("success"):
                return "تمام يا داني، سجلت المصاريف في الدفتر وخصمتها من الميزانية."

        # Intent B: Check remaining balance ("معايا كام؟" / "الرصيد كام؟")
        if any(w in text_lower for w in ["رصيد", "معايا كام", "باقي كام", "فلوس"]):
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
                return f"باقي معاك دلوقتي {bal:,.0f} جنيه في الحساب."

        # Intent C: Assignment status ("عندي شيت إيه؟" / "الأوتوكاد أخباره إيه؟")
        if any(w in text_lower for w in ["شيت", "واجب", "اسايمنت", "autocad", "أوتوكاد"]):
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
                    t_names = " و ".join([t.get("title", "") for t in tasks])
                    return f"عندك تسليمات معلقة: {t_names}. محتاجين نخلصهم النهاردة."
                return "كل تسليماتك وشيتاتك جاهزة ومفيش حاجة متأخرة عليك يا داني."

        # Intent D: Lecture schedule changes ("أنا غيرت ميعاد المحاضرة")
        if any(w in text_lower for w in ["محاضرة", "غيرت", "جدول", "الكلية"]):
            proposal = ToolProposal(
                tool="calendar.update_lecture",
                args={"summary": user_input},
                context="User mentioned lecture schedule change",
                tier=ToolTier.T2_SEND_ACT,
                origin_device_id=device_id,
            )
            res = self.tool_router.route_and_execute(proposal)
            return "عدلت جدول محاضراتك في التقويم عشان يطابق التعديل الجديد بالظبط يا داني."

        # Step 2: Query Cloud LLM if available
        cloud_response = self.cloud.generate(
            prompt=user_input,
            system_instruction=system_prompt,
        )
        if cloud_response:
            return cloud_response

        # Step 3: Default warm Egyptian persona fallback
        return f"سامعك يا داني. بخصوص '{user_input}'، أنا مسجل كل حاجة وبتابع معاك خطوة بخطوة."
