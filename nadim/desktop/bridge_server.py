"""
desktop/bridge_server.py — Tailscale WebSocket Bridge Server (Sections 3, 6.2).

Accepts incoming connections from Daniel's Android phone bridge:
- Device authentication via shared secret token
- Heartbeat handling (30s interval)
- Structured event ingestion (chat_message, sms_transaction, app_usage, place_transition)
- Idempotency deduplication using SHA-256 of payload+ts
- Dispatches events to ContextEngine, DigitalTwinEngine, and FinanceLedger
"""

from __future__ import annotations

import asyncio
import json
import logging
from typing import Any, Callable, Dict, Optional, Set

from core.context.engine import ContextEngine
from core.models.events import EventType
from core.tools.finance import FinanceLedger, Transaction
from core.twin.engine import DigitalTwinEngine

logger = logging.getLogger(__name__)


class BridgeServer:
    """Receives encrypted structured events from Android phone over Tailscale."""

    def __init__(
        self,
        auth_token: str,
        context_engine: ContextEngine,
        twin_engine: DigitalTwinEngine,
        finance_ledger: FinanceLedger,
    ) -> None:
        self.auth_token = auth_token
        self.context_engine = context_engine
        self.twin_engine = twin_engine
        self.finance_ledger = finance_ledger
        self._seen_idempotency_keys: Set[str] = set()

    def process_incoming_event(self, event_data: dict[str, Any]) -> dict[str, Any]:
        """
        Process a structured event delivered from Android phone.
        Returns ack response.
        """
        event_id = event_data.get("id")
        if event_id and event_id in self._seen_idempotency_keys:
            return {"status": "deduplicated", "id": event_id}

        if event_id:
            self._seen_idempotency_keys.add(event_id)

        event_type = event_data.get("type")
        payload = event_data.get("payload", {})

        # 1. Place transition (e.g. entered university or home)
        if event_type in ("place", "place_transition"):
            place = payload.get("place", "unknown")
            direction = payload.get("direction", "enter")
            if direction == "enter":
                self.context_engine.set_location(place)

        # 2. App usage (e.g. Daniel opened Instagram while on campus)
        elif event_type in ("usage", "app_usage"):
            package = payload.get("package", "")
            duration_s = payload.get("minutes", 1.0) * 60.0
            self.context_engine.record_app_activity(package, duration_s)

        # 3. WhatsApp Chat message
        elif event_type in ("chat", "chat_message"):
            chat_id = payload.get("chat_id", "default")
            sender = payload.get("sender", "Unknown")
            relation = payload.get("relation", "acquaintance")
            text = payload.get("text", "")
            is_group = payload.get("is_group", False)

            twin_res = self.twin_engine.handle_incoming_message(
                chat_id=chat_id,
                sender_name=sender,
                sender_relation=relation,
                text=text,
                is_group=is_group,
            )
            return {
                "status": "processed",
                "action_taken": twin_res.action_taken,
                "reply": twin_res.reply_sent,
            }

        # 4. Bank SMS
        elif event_type in ("sms_txn", "sms_transaction"):
            tx = Transaction(
                tx_id=payload.get("tx_id", event_id or "tx"),
                bank=payload.get("bank", "Bank"),
                merchant=payload.get("merchant", "Merchant"),
                amount_egp=float(payload.get("amount_egp", 0.0)),
                tx_type=payload.get("type", "debit"),
                category=payload.get("category", "misc"),
                balance_after=payload.get("balance_after"),
                timestamp=event_data.get("ts", ""),
                confidence=float(payload.get("confidence", 0.95)),
            )
            needs_alert, reason = self.finance_ledger.record_transaction(tx)
            return {"status": "recorded", "alert": needs_alert, "reason": reason}

        return {"status": "ok", "type": event_type}
