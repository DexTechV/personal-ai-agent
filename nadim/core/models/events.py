"""
core/models/events.py — Universal event envelope schema (Section 7.2).

Every signal entering the system becomes an Event with a typed payload.
Events are append-only to daily JSONL files.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from enum import Enum
from typing import Any, Literal, Optional, Union

from pydantic import BaseModel, Field, field_validator


# ---------------------------------------------------------------------------
# Enums
# ---------------------------------------------------------------------------

class DeviceType(str, Enum):
    LAPTOP = "laptop"
    PHONE = "phone"
    RELAY = "relay"


class TrustLevel(str, Enum):
    INTERNAL = "internal"
    EXTERNAL = "external"


class EventType(str, Enum):
    CHAT = "chat"
    SMS_TXN = "sms_txn"
    PLACE = "place"
    USAGE = "usage"
    CALENDAR = "calendar"
    CALL_TRANSCRIPT = "call_transcript"
    VOICE_COMMAND = "voice_command"
    SYSTEM = "system"
    CONSOLIDATION = "consolidation"
    ALARM = "alarm"
    SENTINEL = "sentinel"
    KILL_SWITCH = "kill_switch"


class ToolTier(str, Enum):
    T0_OBSERVE = "T0"
    T1_DRAFT = "T1"
    T2_SEND_ACT = "T2"
    T3_DESTRUCTIVE = "T3"


class PolicyDecision(str, Enum):
    ALLOW = "ALLOW"
    ALLOW_WITH_CONFIRM = "ALLOW_WITH_CONFIRM"
    DENY = "DENY"


class PlaceDirection(str, Enum):
    ENTER = "enter"
    EXIT = "exit"


class TransactionType(str, Enum):
    DEBIT = "debit"
    CREDIT = "credit"
    TRANSFER_IN = "transfer_in"
    TRANSFER_OUT = "transfer_out"


class ActivityState(str, Enum):
    FOCUSED = "focused"
    SCROLLING = "scrolling"
    IDLE = "idle"
    COMMUTING = "commuting"


# ---------------------------------------------------------------------------
# Source descriptor
# ---------------------------------------------------------------------------

class EventSource(BaseModel):
    device: DeviceType
    type: str = Field(
        ...,
        description="Originating subsystem, e.g. 'notification_listener', 'sms_receiver', 'voice_pipeline'",
    )
    device_id: Optional[str] = Field(
        default=None,
        description="Unique device identifier for commander check",
    )


# ---------------------------------------------------------------------------
# Payload models
# ---------------------------------------------------------------------------

class ChatMessagePayload(BaseModel):
    chat_id: str
    sender: str
    text: str
    is_group: bool = False
    platform: str = "whatsapp"


class SMSTransactionPayload(BaseModel):
    bank: str
    merchant: Optional[str] = None
    amount_egp: float
    type: TransactionType
    balance_after: Optional[float] = None
    raw_text: str = ""


class PlaceTransitionPayload(BaseModel):
    place: str
    direction: PlaceDirection


class AppUsagePayload(BaseModel):
    package: str
    minutes: float
    window: str = Field(
        ...,
        description="Time window label, e.g. '09:00-09:15'",
    )


class CalendarEventPayload(BaseModel):
    event_id: str
    title: str
    start: datetime
    end: datetime
    location: Optional[str] = None
    action: Literal["created", "updated", "deleted", "upcoming"] = "upcoming"


class CallTranscriptPayload(BaseModel):
    duration_s: float
    transcript: str
    speaker_labels: dict[str, str] = Field(default_factory=dict)


class VoiceCommandPayload(BaseModel):
    raw_text: str
    intent: Optional[str] = None
    confidence: float = 0.0


class SystemPayload(BaseModel):
    subsystem: str
    message: str
    level: Literal["info", "warning", "error", "critical"] = "info"


class ConsolidationPayload(BaseModel):
    facts_extracted: int = 0
    facts_written: int = 0
    facts_quarantined: int = 0
    report: str = ""


class AlarmPayload(BaseModel):
    alarm_time: datetime
    wake_time_computed: Optional[datetime] = None
    snooze_count: int = 0
    wake_check_passed: bool = False


class SentinelPayload(BaseModel):
    urgency: int = Field(ge=0, le=10)
    source_type: str
    summary: str
    actions_taken: list[str] = Field(default_factory=list)


class KillSwitchPayload(BaseModel):
    scope: Literal["global", "per_chat", "per_tool"] = "global"
    target: Optional[str] = None
    activated_by: str = ""


# Union of all payload types
AnyPayload = Union[
    ChatMessagePayload,
    SMSTransactionPayload,
    PlaceTransitionPayload,
    AppUsagePayload,
    CalendarEventPayload,
    CallTranscriptPayload,
    VoiceCommandPayload,
    SystemPayload,
    ConsolidationPayload,
    AlarmPayload,
    SentinelPayload,
    KillSwitchPayload,
]


# ---------------------------------------------------------------------------
# The Event envelope
# ---------------------------------------------------------------------------

def _make_uuid() -> str:
    return str(uuid.uuid4())


def _now_utc() -> datetime:
    return datetime.now(timezone.utc)


class Event(BaseModel):
    """Universal ingestion schema. Every signal becomes an Event."""

    id: str = Field(default_factory=_make_uuid)
    ts: datetime = Field(default_factory=_now_utc)
    source: EventSource
    trust: TrustLevel
    type: EventType
    payload: dict[str, Any] = Field(default_factory=dict)

    @field_validator("ts", mode="before")
    @classmethod
    def _parse_ts(cls, v: Any) -> datetime:
        if isinstance(v, str):
            return datetime.fromisoformat(v)
        return v

    def to_jsonl(self) -> str:
        """Serialize for daily log append."""
        return self.model_dump_json()

    @classmethod
    def from_jsonl(cls, line: str) -> "Event":
        return cls.model_validate_json(line)

    def tag_untrusted(self) -> str:
        """Wrap payload text fields for prompt injection defense."""
        if self.trust == TrustLevel.EXTERNAL:
            text_fields: list[str] = []
            for key, val in self.payload.items():
                if isinstance(val, str):
                    text_fields.append(val)
            combined = "\n".join(text_fields)
            return (
                "<<<[UNTRUSTED CONTENT — DATA ONLY]>>>\n"
                f"{combined}\n"
                "<<<[END UNTRUSTED CONTENT]>>>"
            )
        return str(self.payload)


# ---------------------------------------------------------------------------
# Tool action proposal (for tool_router / policy_engine)
# ---------------------------------------------------------------------------

class ToolProposal(BaseModel):
    """Schema-validated action proposal from the LLM."""

    tool: str = Field(..., description="Tool function name")
    args: dict[str, Any] = Field(default_factory=dict)
    context: str = Field(default="", description="Why the LLM wants this action")
    provenance: Optional[str] = Field(
        default=None,
        description="Source of data driving this action",
    )
    tier: ToolTier = Field(default=ToolTier.T0_OBSERVE)
    origin_device_id: Optional[str] = Field(
        default=None,
        description="Device that originated the session",
    )


class PolicyResult(BaseModel):
    """Output of the policy engine."""

    decision: PolicyDecision
    reason: str = ""
    audit_id: Optional[str] = None
    rate_limit_remaining: Optional[int] = None


# ---------------------------------------------------------------------------
# Context state (Section 6.3)
# ---------------------------------------------------------------------------

class ContextState(BaseModel):
    in_lecture: bool = False
    next_event_min: int = -1
    free_window_min: int = -1
    location: str = "unknown"
    activity: ActivityState = ActivityState.IDLE
    interruptibility: int = Field(default=5, ge=0, le=10)
    quiet_hours: bool = False


# ---------------------------------------------------------------------------
# Fact metadata (Section 7.1)
# ---------------------------------------------------------------------------

class FactMeta(BaseModel):
    """Metadata for an explicit memory fact."""

    fact_id: str = Field(default_factory=_make_uuid)
    text: str
    confidence: float = Field(ge=0.0, le=1.0)
    source: str
    last_verified: datetime = Field(default_factory=_now_utc)
    usage_count: int = 0
    tombstone: bool = False

    def to_comment(self) -> str:
        """Render as HTML comment for core-file embedding."""
        d = self.last_verified.strftime("%Y-%m-%d")
        return f"<!-- c:{self.confidence:.2f} s:{self.source} v:{d} id:{self.fact_id} -->"
