"""
core/models/schemas.py — All shared Pydantic v2 models for Project Nadim.

Covers: chat_message, sms_transaction, app_usage, place_transition,
tool_proposal, budget_envelope, finance_entry, task/assignment,
calendar_event, and the universal event envelope.
"""

from __future__ import annotations

import uuid
from datetime import datetime, date
from enum import Enum
from typing import Any, Optional

from pydantic import BaseModel, Field, field_validator


# ── Enums ────────────────────────────────────────────────────────────

class ToolTier(str, Enum):
    """Section 4.1 — every action is classified into a tier."""
    T0_OBSERVE = "T0"
    T1_DRAFT = "T1"
    T2_SEND_ACT = "T2"
    T3_DESTRUCTIVE = "T3"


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


class TransactionType(str, Enum):
    DEBIT = "debit"
    CREDIT = "credit"
    TRANSFER_OUT = "transfer_out"
    TRANSFER_IN = "transfer_in"
    PAYMENT = "payment"
    WITHDRAWAL = "withdrawal"
    DEPOSIT = "deposit"
    PURCHASE = "purchase"
    REFUND = "refund"


class PlaceDirection(str, Enum):
    ENTER = "enter"
    EXIT = "exit"


class PolicyDecision(str, Enum):
    ALLOW = "ALLOW"
    ALLOW_WITH_CONFIRM = "ALLOW_WITH_CONFIRM"
    DENY = "DENY"


class DigitalTwinMode(str, Enum):
    """Section 8.1 — per-chat auto-reply tier."""
    T0_SILENT = "T0_SILENT"
    T1_DRAFT = "T1_DRAFT"
    T2_AUTO_LOW = "T2_AUTO_LOW"


class TaskStatus(str, Enum):
    PROPOSED = "proposed"
    CONFIRMED = "confirmed"
    SCHEDULED = "scheduled"
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"
    OVERDUE = "overdue"


class TaskType(str, Enum):
    ASSIGNMENT = "assignment"
    QUIZ = "quiz"
    MILESTONE = "milestone"
    PROJECT = "project"
    EXAM = "exam"
    OTHER = "other"


class ReminderType(str, Enum):
    T_MINUS_2 = "T-2"
    T_MINUS_1 = "T-1"
    MORNING_OF = "morning_of"


class BankName(str, Enum):
    CIB = "CIB"
    NBE = "NBE"
    VODAFONE_CASH = "Vodafone Cash"
    INSTAPAY = "InstaPay"
    FAWRY = "Fawry"
    ETISALAT_CASH = "Etisalat Cash"
    UNKNOWN = "unknown"


class BudgetCategory(str, Enum):
    FOOD = "food"
    TRANSPORT = "transport"
    ENTERTAINMENT = "entertainment"
    SHOPPING = "shopping"
    BILLS = "bills"
    EDUCATION = "education"
    HEALTH = "health"
    PERSONAL = "personal"
    TRANSFER = "transfer"
    OTHER = "other"


# ── Chat / WhatsApp ─────────────────────────────────────────────────

class ChatMessage(BaseModel):
    """Structured WhatsApp / chat message from the Android bridge (Section 6.2)."""
    chat_id: str = Field(..., description="Unique chat identifier")
    sender: str = Field(..., description="Sender name or phone number")
    text: str = Field(..., description="Message body")
    is_group: bool = Field(False, description="Whether from a group chat")
    ts: datetime = Field(default_factory=datetime.utcnow, description="Timestamp")
    message_id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    reply_to_id: Optional[str] = Field(None, description="ID of message being replied to")
    media_type: Optional[str] = Field(None, description="voice_note, image, video, document, or None")


# ── SMS / Finance ───────────────────────────────────────────────────

class SMSTransaction(BaseModel):
    """Parsed financial SMS from Egyptian banks (Section 6.2 / 12)."""
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    bank: BankName = Field(..., description="Source bank / provider")
    merchant: Optional[str] = Field(None, description="Merchant or recipient")
    amount_egp: float = Field(..., ge=0, description="Amount in EGP")
    type: TransactionType = Field(..., description="Debit, credit, etc.")
    balance_after: Optional[float] = Field(None, description="Balance after transaction")
    ts: datetime = Field(default_factory=datetime.utcnow)
    raw_sms: str = Field("", description="Original SMS text for audit")
    confidence: float = Field(1.0, ge=0.0, le=1.0, description="Parse confidence")
    parser_method: str = Field("regex", description="'regex' or 'llm_fallback'")
    confirmed: bool = Field(True, description="False if confidence < 0.9, needs voice confirmation")
    reference_number: Optional[str] = Field(None, description="Transaction reference")
    card_last_four: Optional[str] = Field(None, description="Last 4 digits of card")


class FinanceEntry(BaseModel):
    """A ledger entry — from SMS parsing or voice logging."""
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    amount_egp: float = Field(..., description="Amount in EGP")
    category: BudgetCategory = Field(BudgetCategory.OTHER)
    description: str = Field("")
    type: TransactionType = Field(TransactionType.DEBIT)
    source: str = Field("manual", description="'sms', 'voice', 'manual'")
    ts: datetime = Field(default_factory=datetime.utcnow)
    sms_transaction_id: Optional[str] = Field(None, description="Link to SMSTransaction if from SMS")
    confirmed: bool = Field(True)
    confidence: float = Field(1.0, ge=0.0, le=1.0)


class BudgetEnvelope(BaseModel):
    """Weekly budget envelope for a category."""
    category: BudgetCategory
    week_start: date
    budget_egp: float = Field(..., ge=0)
    spent_egp: float = Field(0.0, ge=0)
    remaining_egp: float = Field(0.0)

    @field_validator("remaining_egp", mode="before")
    @classmethod
    def compute_remaining(cls, v: float, info: Any) -> float:
        data = info.data if hasattr(info, "data") else {}
        budget = data.get("budget_egp", 0)
        spent = data.get("spent_egp", 0)
        return budget - spent


class WeeklyBudgetReport(BaseModel):
    """Sunday brief: envelope status + anomalies."""
    week_start: date
    envelopes: list[BudgetEnvelope] = Field(default_factory=list)
    total_budget_egp: float = 0.0
    total_spent_egp: float = 0.0
    anomalies: list[str] = Field(default_factory=list)


# ── App Usage ────────────────────────────────────────────────────────

class AppUsage(BaseModel):
    """Per-app foreground usage from UsageStatsManager (Section 6.1)."""
    package: str = Field(..., description="App package name")
    minutes: float = Field(..., ge=0)
    window: str = Field("15min", description="Reporting window")
    ts: datetime = Field(default_factory=datetime.utcnow)


# ── Place Transition ─────────────────────────────────────────────────

class PlaceTransition(BaseModel):
    """Geofence transition event (Section 6.1)."""
    place: str = Field(..., description="Label: home, university, gym, ...")
    direction: PlaceDirection
    ts: datetime = Field(default_factory=datetime.utcnow)


# ── Context State ────────────────────────────────────────────────────

class ContextState(BaseModel):
    """Section 6.3 — fused context from multiple signals."""
    in_lecture: bool = False
    next_event_min: int = Field(0, description="Minutes until next calendar event")
    free_window_min: int = Field(0, description="Minutes of current free window")
    location: str = Field("unknown", description="Place label")
    activity: str = Field("idle", description="focused|scrolling|idle|commuting")
    interruptibility: int = Field(5, ge=0, le=10)
    quiet_hours: bool = False


# ── Tool Proposal ────────────────────────────────────────────────────

class ToolProposal(BaseModel):
    """LLM proposes an action; routed through policy engine (Section 4.2)."""
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    tool: str = Field(..., description="Tool name, e.g. 'calendar.create'")
    tier: ToolTier = Field(..., description="Classified tier")
    args: dict[str, Any] = Field(default_factory=dict)
    context: dict[str, Any] = Field(default_factory=dict, description="LLM reasoning context")
    provenance: str = Field("llm", description="Origin: llm, rule, user_voice, ...")
    dry_run: bool = Field(False, description="If true, simulate only")
    origin_device: Optional[str] = Field(None, description="Device ID that initiated")
    ts: datetime = Field(default_factory=datetime.utcnow)


class PolicyResult(BaseModel):
    """Output from the policy engine."""
    decision: PolicyDecision
    reason: str = Field("", description="Reason code / explanation")
    proposal_id: str
    ts: datetime = Field(default_factory=datetime.utcnow)


# ── Calendar Event ───────────────────────────────────────────────────

class CalendarEvent(BaseModel):
    """Structured calendar event for Nadim operations."""
    id: Optional[str] = Field(None, description="Google Calendar event ID")
    summary: str
    description: Optional[str] = None
    start: datetime
    end: datetime
    location: Optional[str] = None
    calendar_id: str = Field("primary")
    nadim_managed: bool = Field(False, description="True if prefixed [Nadim]")
    reminders: list[int] = Field(default_factory=list, description="Minutes before event")


# ── Academic Task / Assignment ───────────────────────────────────────

class AcademicTask(BaseModel):
    """Section 11 — assignment/quiz/milestone detected or created."""
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    title: str
    course: Optional[str] = None
    type: TaskType = Field(TaskType.ASSIGNMENT)
    status: TaskStatus = Field(TaskStatus.PROPOSED)
    deadline: Optional[datetime] = None
    detected_from: str = Field("manual", description="whatsapp, gmail, manual")
    detection_confidence: float = Field(1.0, ge=0.0, le=1.0)
    description: Optional[str] = None
    calendar_event_id: Optional[str] = Field(None, description="Linked [Nadim] calendar event")
    work_blocks: list[dict[str, Any]] = Field(default_factory=list, description="Scheduled work blocks")
    reminders_sent: list[ReminderType] = Field(default_factory=list)
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)


class SpacedReminder(BaseModel):
    """A scheduled reminder for an academic task."""
    task_id: str
    reminder_type: ReminderType
    scheduled_at: datetime
    sent: bool = False
    sent_at: Optional[datetime] = None


# ── WhatsApp Reply ───────────────────────────────────────────────────

class WhatsAppReply(BaseModel):
    """Prepared reply for the Digital Twin engine (Section 8)."""
    chat_id: str
    reply_text: str
    original_message_id: str
    mode: DigitalTwinMode
    category: str = Field("unknown", description="Classified category of incoming message")
    style_similarity: float = Field(0.0, ge=0.0, le=1.0)
    risk_score: float = Field(0.0, ge=0.0, le=1.0)
    auto_send: bool = Field(False, description="Whether policy allows auto-send")
    ts: datetime = Field(default_factory=datetime.utcnow)


# ── Event Envelope (Section 7.2) ────────────────────────────────────

class EventSource(BaseModel):
    device: str = Field(..., description="Device ID")
    type: str = Field(..., description="Source type: phone, laptop, relay")


class EventEnvelope(BaseModel):
    """Section 7.2 — universal ingestion schema. Every signal becomes an Event."""
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    ts: datetime = Field(default_factory=datetime.utcnow)
    source: EventSource
    trust: TrustLevel = Field(TrustLevel.EXTERNAL)
    type: EventType
    payload: dict[str, Any] = Field(default_factory=dict)


# ── Voice Logging ────────────────────────────────────────────────────

class VoiceFinanceLog(BaseModel):
    """Parsed result from voice finance logging.
    E.g. 'صرفت 120 جنيه أكل و 40 مواصلات' → multiple entries.
    """
    raw_text: str
    entries: list[FinanceEntry] = Field(default_factory=list)
    confidence: float = Field(1.0, ge=0.0, le=1.0)
    needs_confirmation: bool = Field(False)
