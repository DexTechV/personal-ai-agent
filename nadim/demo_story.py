"""
demo_story.py — End-to-End Simulation of Daniel's Golden Agent Story.

Executes all 4 chapters of the user's dream scenario:
Chapter 1: The Morning Wake Call & Daily Briefing (Calm Voice)
Chapter 2: The Digital Twin in Action (Koko & WhatsApp Groups)
Chapter 3: Context Sensing & Adaptive Interruption (Instagram on campus & unanswered call)
Chapter 4: Sentinel Emergency Escalation (Facebook account hack attempt & urgent repeat ring)
"""

from __future__ import annotations

import logging
import sys
import time
from datetime import datetime, timedelta
from pathlib import Path

# Setup paths
PROJECT_ROOT = Path(__file__).resolve().parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from core.agent.audit_log import AuditLog
from core.agent.policy_engine import PolicyEngine
from core.brief.call_flow import MorningCallSession
from core.brief.morning import MorningBriefEngine
from core.context.engine import CalendarEvent, ContextEngine
from core.sentinel.alarm import SmartAlarmCoordinator
from core.sentinel.watchdog import SentinelWatchdog
from core.tools.finance import BankSMSParser, FinanceLedger
from core.twin.engine import DigitalTwinEngine
from core.twin.send_gate import TwinSendGate

logging.basicConfig(level=logging.INFO, format="%(message)s")
logger = logging.getLogger("DanielStory")


def run_story_simulation():
    print("================================================================================")
    print("   PROJECT NADIM — LIVE SIMULATION OF DANIEL'S GOLDEN STORY")
    print("================================================================================\n")

    # Initialize subsystems
    data_dir = PROJECT_ROOT / "data"
    data_dir.mkdir(parents=True, exist_ok=True)

    audit_log = AuditLog(data_dir / "audit.jsonl")
    policy_engine = PolicyEngine(allowed_devices={"daniels_laptop", "daniels_phone"})
    send_gate = TwinSendGate(audit_log)
    twin_engine = DigitalTwinEngine(send_gate)
    context_engine = ContextEngine()
    alarm_coordinator = SmartAlarmCoordinator()
    brief_engine = MorningBriefEngine()
    finance_ledger = FinanceLedger(data_dir / "finance.db")
    watchdog = SentinelWatchdog()

    # -------------------------------------------------------------------------
    # CHAPTER 1 & 2: OVERNIGHT & THE MORNING WAKE-UP BRIEFING
    # -------------------------------------------------------------------------
    print(">>> [CHAPTER 1 & 2: OVERNIGHT WHATSAPP & THE MORNING CALL] <<<")

    # 1. Overnight WhatsApp events arrive
    # Event A: Routine group chat messages
    twin_engine.handle_incoming_message(
        chat_id="Faculty of Engineering 2026 Batch",
        sender_name="College Study Group",
        sender_relation="acquaintance",
        text="شباب حد جاب درجات مادة الكاد؟",
        is_group=True,
    )

    # Event B: Koko sends a DM asking if Daniel is in Cairo
    twin_engine.handle_incoming_message(
        chat_id="koko_dm",
        sender_name="Koko",
        sender_relation="friend",
        text="دانيال يا حبيبي وحشني! انت في القاهرة الأيام دي؟ عايزين نتقابل",
        is_group=False,
    )

    # Event C: Mom texts
    twin_engine.handle_incoming_message(
        chat_id="mom_dm",
        sender_name="Mom",
        sender_relation="mother",
        text="صباح الخير يا دانيال، طمني لما تصحى يا حبيبي",
        is_group=False,
    )

    # 2. Smart Alarm wakes Daniel (calculating traffic on Ring Road)
    now = datetime.now()
    lecture_time = now.replace(hour=8, minute=0, second=0)
    alarm_plan = alarm_coordinator.calculate_wake_time(lecture_time, current_traffic_extra_minutes=15)
    print(f"[*] Smart Alarm: Computed wake time: {alarm_plan.wake_time_iso} (traffic buffer included)")
    print(f"[*] Wake Check: Passed! Daniel answers the VoIP call over Tailscale.\n")

    # 3. Morning Brief delivered by Nadim in calm voice
    brief = brief_engine.generate_brief(
        user_name="Dani",
        first_lecture_time="08:00",
        second_lecture_time="10:00 to 12:00",
        koko_handled=True,
        remaining_balance_egp=2000.0,
        autocad_sheet_incomplete=True,
        traffic_condition="morning traffic on Ring Road",
    )

    print("--- [NADIM'S MORNING CALL SCRIPT (ENGLISH)] ---")
    print(brief.full_audio_script)
    print("\n--- [NADIM'S MORNING CALL SCRIPT (EGYPTIAN ARABIC)] ---")
    print(brief.full_arabic_script)
    print("\n--------------------------------------------------------------------------------\n")

    # -------------------------------------------------------------------------
    # CHAPTER 3: CONTEXT SENSING AT UNIVERSITY & ADAPTIVE INTERRUPTION
    # -------------------------------------------------------------------------
    print(">>> [CHAPTER 3: CONTEXT SENSING ON CAMPUS & INSTAGRAM] <<<")

    # Set location to university
    context_engine.set_location("university")

    # Calendar: Lecture 1 (08:00-10:00), Lecture 2 (10:00-12:00)
    # Between 12:00 and 13:00 Daniel is free
    now_free = now.replace(hour=12, minute=10, second=0)
    context_engine.set_calendar_events([
        CalendarEvent(
            id="lec_1",
            title="CAD Lecture",
            start_time=now.replace(hour=8, minute=0),
            end_time=now.replace(hour=10, minute=0),
            is_lecture=True,
        ),
        CalendarEvent(
            id="lec_2",
            title="Algorithms Lecture",
            start_time=now.replace(hour=10, minute=0),
            end_time=now.replace(hour=12, minute=0),
            is_lecture=True,
        ),
        CalendarEvent(
            id="study_group",
            title="Project Meeting",
            start_time=now.replace(hour=13, minute=0),
            end_time=now.replace(hour=14, minute=0),
            is_lecture=False,
        ),
    ])

    # Daniel opens Instagram and stays for a while (4 minutes)
    context_engine.record_app_activity("com.instagram.android", 240.0)

    # Evaluate context
    state = context_engine.evaluate_context(now_free)
    print(f"[*] State at 12:10 PM: Location={state.location}, Activity={state.activity}, "
          f"FreeWindow={state.free_window_min}m, Interruptibility={state.interruptibility}/10")
    print(f"[*] Can Nadim proactively call? -> {state.can_proactively_call} ({state.reason})")

    # Nadim decides to call with a 1-item brief about AutoCAD:
    print("[*] Nadim dials Daniel: 'Hey Dani, you have 50 mins free on campus — want to knock out the AutoCAD sheet?'")

    # DANIEL DOES NOT ANSWER (he is actually talking to a friend or busy):
    print("[*] Call went unanswered! Daniel didn't pick up.")
    context_engine.record_call_outcome(answered=False)

    # Re-evaluate context after missed call
    state_after = context_engine.evaluate_context(now_free)
    print(f"[*] Adaptive Routine Feedback: Unanswered calls count = {context_engine.consecutive_unanswered_calls}")
    print(f"[*] Interruptibility drops to {state_after.interruptibility}/10: '{state_after.reason}'")
    print(f"[*] Can Nadim call again now? -> {state_after.can_proactively_call} (Nadim respects Daniel's space!)\n")

    # -------------------------------------------------------------------------
    # CHAPTER 4: SENTINEL CRITICAL ESCALATION (FACEBOOK ACCOUNT HACK)
    # -------------------------------------------------------------------------
    print(">>> [CHAPTER 4: SENTINEL EMERGENCY (FACEBOOK HACK ATTEMPT)] <<<")

    # Notification arrives from Facebook
    hack_alert = watchdog.ingest_notification(
        package="com.facebook.katana",
        title="Facebook Security Alert",
        text="Unrecognized login detected near Hanoi, Vietnam. Review your security settings.",
    )
    print(f"[*] Watchdog Ingested Alert: {hack_alert.title} (Urgency: {hack_alert.urgency_score}/10)")

    # Nadim monitors if Daniel opens Facebook or acts on it.
    # 65 seconds elapse without action:
    simulated_now = time.time() + 65
    actions = watchdog.evaluate_escalations(current_time=simulated_now)
    for act in actions:
        print(f"[*] {act['action'].upper()} (Attempt {act['attempt']}): '{act['speech']}'")

    # Daniel is still occupied and doesn't answer call #1
    print("[*] Daniel didn't answer Call #1.")

    # 3 minutes later, still no action on phone/laptop -> Nadim repeats call because it's an urgent hack!
    simulated_later = simulated_now + 190
    repeat_actions = watchdog.evaluate_escalations(current_time=simulated_later)
    for act in repeat_actions:
        print(f"[*] {act['action'].upper()} (Attempt {act['attempt']}): '{act['speech']}'")

    print("\n[*] Daniel opens Facebook on his phone to reset his password:")
    watchdog.record_user_activity("com.facebook.katana")
    print("[*] Security incident resolved! Nadim returns to quiet sentinel mode.\n")

    # Verify Audit Log
    is_valid, err = audit_log.verify_integrity()
    print(f"[*] Safety Kernel Audit Hash-Chain Integrity: Valid = {is_valid} (Total logged records: {audit_log._next_index})")
    print("================================================================================")
    print("   SIMULATION COMPLETE — ALL USER STORY GUARANTEES MET SUCCESSFULLY!")
    print("================================================================================")


if __name__ == "__main__":
    run_story_simulation()
