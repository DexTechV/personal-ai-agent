"""
run_live.py — Master Live Controller for Project Nadeem (نديم).

Connects Nadeem directly to Daniel's phone & real-world environment:
1. WhatsApp Personal Phone Connection (Baileys Bridge)
2. True Jarvis Chief of Staff Intelligence:
   - Recognizes Daniel as the Boss immediately.
   - Reads & analyzes messages from external contacts (e.g., friends asking to meet up).
   - Briefs Daniel privately on WhatsApp asking for his direction before replying.
   - Dispatches approved replies to contacts on WhatsApp and updates memory.
   - All audio plays as WhatsApp Voice Notes on Daniel's phone — NEVER laptop speakers!
3. Scheduled 6:30 AM College Wake-Up Alarm & Morning Briefing directly to Daniel's WhatsApp.
4. Voice memo understanding (transcription).
5. Persian/Arabic RTL text formatting in terminal via arabic_reshaper & python-bidi.
"""

from __future__ import annotations

import os
import re
import sys
import threading
import time
from pathlib import Path
from typing import Any, Dict, Optional

# Ensure nadim is on sys.path
WORKSPACE_DIR = Path(__file__).resolve().parent
NADIM_DIR = WORKSPACE_DIR / "nadim"
if str(NADIM_DIR) not in sys.path:
    sys.path.insert(0, str(NADIM_DIR))

from core.agent.audit_log import AuditLog
from core.agent.cloud_engine import CloudInferenceClient, load_dotenv_if_present
from core.agent.orchestrator import NadimOrchestrator
from core.agent.policy_engine import PolicyEngine
from core.agent.prompt_builder import PromptBuilder
from core.agent.tool_router import ToolRouter
from core.brief.morning import MorningBriefEngine
from core.channels.telegram import TelegramBridge
from core.channels.whatsapp import WhatsAppBridge
from core.memory.learner import MemoryLearner
from core.memory.store import MemoryStore
from core.tools.finance import BankSMSParser, FinanceLedger
from core.tools.tasks import AcademicEngine
from core.twin.engine import DigitalTwinEngine
from core.twin.send_gate import TwinSendGate
from core.voice.stt import SpeechToTextEngine
from core.voice.tts import TextToSpeechEngine, VoiceRegister


def format_display_text(text: str) -> str:
    """Render Arabic text cleanly in terminal if reshaper is available."""
    if not text:
        return ""
    if re.search(r"[\u0600-\u06FF]", text):
        try:
            import arabic_reshaper
            from bidi.algorithm import get_display
            return get_display(arabic_reshaper.reshape(text))
        except Exception:
            pass
    return text


class NadeemLiveSystem:
    def __init__(self) -> None:
        load_dotenv_if_present()
        data_dir = WORKSPACE_DIR / "nadim" / "data"
        data_dir.mkdir(parents=True, exist_ok=True)

        self.audit_log = AuditLog(data_dir / "audit.jsonl")
        self.policy = PolicyEngine(allowed_devices=["daniels_laptop", "daniels_phone"])
        self.tools = ToolRouter(self.policy, self.audit_log)
        self.tts = TextToSpeechEngine()
        self.stt = SpeechToTextEngine()
        self.brief_engine = MorningBriefEngine()
        self.cloud = CloudInferenceClient()

        # Daniel's WhatsApp identifiers
        self.daniel_jid = "91302985232609@lid"
        self.alarm_sent_today = False
        self.last_reply_sent: str = ""
        self.recent_chat_history: list = []

        # Memory Store & Continuous Learner
        self.memory_store = MemoryStore(data_dir / "memory.db")
        self.memory_learner = MemoryLearner(self.memory_store, WORKSPACE_DIR / "MEMORY.md")

        # Digital Twin setup
        self.send_gate = TwinSendGate(self.audit_log)
        self.twin = DigitalTwinEngine(self.send_gate)

        # Agent Orchestrator
        self.prompt_builder = PromptBuilder(WORKSPACE_DIR)
        self.orchestrator = NadimOrchestrator(
            prompt_builder=self.prompt_builder,
            tool_router=self.tools,
            cloud_client=self.cloud,
            memory_learner=self.memory_learner,
        )

        # WhatsApp Bridge setup
        self.whatsapp = WhatsAppBridge(
            on_message_callback=self._on_whatsapp_message,
            on_qr_callback=self._on_whatsapp_qr,
            on_status_callback=self._on_whatsapp_status,
        )

        # Telegram Mobile Bridge (optional fallback)
        self.telegram = TelegramBridge(
            on_message_callback=self._on_telegram_message,
            voice_engine=self.tts,
        )

        # Start 6:30 AM Wake-Up Background Scheduler
        self._start_alarm_scheduler()

    def _start_alarm_scheduler(self) -> None:
        def loop():
            while True:
                time.sleep(30)
                now = time.localtime()
                # 6:30 AM trigger
                if now.tm_hour == 6 and now.tm_min == 30 and not self.alarm_sent_today:
                    self.alarm_sent_today = True
                    self.trigger_morning_alarm_whatsapp()
                elif now.tm_hour != 6:
                    self.alarm_sent_today = False

        t = threading.Thread(target=loop, daemon=True)
        t.start()

    def trigger_morning_alarm_whatsapp(self) -> None:
        """Send the 6:30 AM Wake-Up Briefing & Voice Note to Daniel's WhatsApp."""
        if not self.whatsapp.is_connected:
            print("\n[6:30 AM Alarm]: WhatsApp bridge not connected yet. Waiting...")
            return

        brief = self.brief_engine.generate_brief(user_name="Dani")
        msg = f"🌅 *Good Morning Dani! (6:30 AM College Alarm)*\n\n{brief.full_audio_script}"
        self.whatsapp.send_message(self.daniel_jid, msg)
        audio = self.tts.synthesize(brief.full_audio_script)
        if audio.audio_path and os.path.exists(audio.audio_path):
            self.whatsapp.send_voice_note(self.daniel_jid, audio.audio_path)
        print("\n[6:30 AM Alarm]: Sent morning briefing & voice note to Daniel's WhatsApp!")

    def _on_whatsapp_status(self, status: str) -> None:
        print(f"\n[WhatsApp Status Update]: {status}")

    def _on_whatsapp_qr(self, qr_data: str) -> None:
        pass

    def _on_whatsapp_message(self, event: dict) -> None:
        sender = event.get("sender", "unknown")
        sender_name = event.get("sender_name") or sender
        raw_text = event.get("text", "")
        jid = event.get("jid", "")
        is_voice = event.get("is_voice", False)
        audio_file = event.get("audio_file", "")
        is_boss_event = event.get("is_boss", False)
        from_me = event.get("from_me", False)

        # Stop echo loop: strictly ignore any message sent by Nadeem himself
        if (
            raw_text.startswith("🤖")
            or "*Nadeem:*" in raw_text
            or "Nadeem:" in raw_text
            or "نديم:" in raw_text
            or "🚨 *Family Message" in raw_text
            or "🤖 *Nadeem Chief of Staff:*" in raw_text
            or (self.last_reply_sent and self.last_reply_sent.strip() in raw_text.strip())
        ):
            return

        # Transcribe voice note if present
        text = raw_text
        if is_voice and audio_file:
            print(f"\n[Voice Note Detected]: Transcribing {Path(audio_file).name}...")
            transcribed = self.stt.transcribe_file(audio_file)
            if transcribed:
                text = transcribed
                print(f"[Transcribed Speech]: {format_display_text(text)}")
            else:
                text = "Dani sent a voice memo"

        # Boss Detection: ONLY Daniel is the Boss!
        is_from_daniel = bool(
            is_boss_event
            or any(boss_id in str(sender) for boss_id in ["201220505406", "91444266147911", "91302985232609"])
            or any(boss_id in str(jid) for boss_id in ["201220505406", "91444266147911", "91302985232609"])
            or (from_me and not jid.endswith("@g.us"))
        )

        # Ensure Daniel's private JID is updated to his direct self-chat, never a group
        if is_from_daniel and not jid.endswith("@g.us"):
            self.daniel_jid = jid

        display_text = format_display_text(text)
        print(f"\n[Incoming WhatsApp] From: {sender_name} | JID: {jid} | FromDaniel: {is_from_daniel}")
        print(f"[Message]: {display_text}")

        # Index incoming message into recent chats (for digging/summaries)
        if not is_from_daniel:
            self.recent_chat_history.append({
                "sender_name": sender_name,
                "sender": sender,
                "text": text,
                "is_group": is_group,
                "time": time.time(),
            })
            if len(self.recent_chat_history) > 40:
                self.recent_chat_history.pop(0)

        # Case 1: Daniel is chatting with Nadeem (The Boss!)
        # ALWAYS reply to Daniel's private chat — never into groups or other accounts!
        if is_from_daniel:
            clean_cmd = re.sub(r"^(?:nadeem|نديم|/n|!n)\s*", "", text, flags=re.IGNORECASE).strip()
            target_chat = self.daniel_jid

            # Test command: Daniel can test morning brief right now
            if any(w in clean_cmd.lower() for w in ["!test_morning", "!morning", "!wakeup"]):
                print("[Manual Trigger]: Sending 6:30 AM morning briefing test...")
                self.trigger_morning_alarm_whatsapp()
                return

            res = self.orchestrator.process_utterance(
                clean_cmd or text,
                device_id="daniels_phone",
                live_context={"recent_messages": self.recent_chat_history},
            )
            reply = res.get("reply", "") if isinstance(res, dict) else str(res)
            self.last_reply_sent = reply

            print(f"[Nadeem WhatsApp Reply to Daniel]: '{reply}'")

            # 1. Send WhatsApp Text to Daniel's personal chat
            self.whatsapp.send_message(target_chat, f"🤖 *Nadeem:*\n{reply}")

            # 2. Synthesize & Send WhatsApp Voice Note (PTT) to Daniel's personal chat
            audio_res = self.tts.synthesize(reply)
            if audio_res.audio_path and os.path.exists(audio_res.audio_path):
                self.whatsapp.send_voice_note(target_chat, audio_res.audio_path)

            # 3. If Daniel approved replying to an external contact, dispatch it!
            if isinstance(res, dict) and res.get("dispatch_to_contact"):
                dispatch = res["dispatch_to_contact"]
                print(f"[Dispatching Approved Reply to {dispatch['jid']}]: '{dispatch['text']}'")
                self.whatsapp.send_message(dispatch["jid"], dispatch["text"])

            return

        # Case 2: Incoming message from an external contact or group
        is_group = event.get("is_group", False) or "@g.us" in jid
        if is_group:
            print(f"[Group Silenced]: {sender_name}: {format_display_text(text)}")
            return

        # Check family
        is_family = any(w in sender_name.lower() or w in text.lower() for w in ["baba", "mama", "father", "mother", "بابا", "ماما"])
        if is_family:
            alert_text = f"Dani, you have a message from family ({sender_name}): \"{text}\""
            print(f"[Family Alert]: {alert_text}")
            self.whatsapp.send_message(self.daniel_jid, f"🚨 *Family Message (Needs Your Attention):*\nFrom: {sender_name}\n\"{text}\"")
            audio_alert = self.tts.synthesize(f"Dani, you have a message from family ({sender_name}) that needs your personal reply.")
            if audio_alert.audio_path and os.path.exists(audio_alert.audio_path):
                self.whatsapp.send_voice_note(self.daniel_jid, audio_alert.audio_path)
            return

        # 1-on-1 Contact (Chief of Staff: Read first, ask Daniel before doing anything!)
        briefing = self.orchestrator.analyze_incoming_contact_message(
            sender_name=sender_name,
            sender_jid=jid,
            text=text,
        )
        if briefing:
            print(f"[Briefing Daniel]: {briefing}")
            self.whatsapp.send_message(self.daniel_jid, f"🤖 *Nadeem Chief of Staff:*\n{briefing}")
            audio_brief = self.tts.synthesize(briefing)
            if audio_brief.audio_path and os.path.exists(audio_brief.audio_path):
                self.whatsapp.send_voice_note(self.daniel_jid, audio_brief.audio_path)

    def _on_telegram_message(self, text: str, chat_id: int, sender_name: str) -> str:
        text_strip = text.strip()
        if text_strip == "/start":
            return "Hey Dani! Nadeem here. I am connected and ready."
        res = self.orchestrator.process_utterance(text, device_id="daniels_phone")
        return res.get("reply", "") if isinstance(res, dict) else str(res)


def banner() -> None:
    print("=" * 75)
    print("   PROJECT NADEEM (نديم) — Personal AI Chief of Staff & Digital Twin")
    print("   (Calm Human Voice • Jarvis Intelligence • WhatsApp Voice Notes)")
    print("=" * 75)


def print_menu() -> None:
    print("\n--- Project Nadeem Control Center ---")
    print("  [1] Start WhatsApp Phone Pairing Mode (Live on Daniel's WhatsApp)")
    print("  [2] Connect Telegram Bot for Mobile Phone Chat (Optional)")
    print("  [3] Test 6:30 AM Morning Wake-Up Call & Briefing")
    print("  [4] Test Emergency Sentinel Alert (Facebook Hack Protection)")
    print("  [5] Direct Interactive Voice/Text Console")
    print("  [6] View Learned Knowledge (What Nadeem knows about Daniel)")
    print("  [7] Run Full Golden Story Simulation (All 4 Chapters)")
    print("  [0] Exit")


def run_morning_call(nadeem: NadeemLiveSystem) -> None:
    print("\n--- [3] Testing Morning Wake-Up Briefing ---")
    brief = nadeem.brief_engine.generate_brief(user_name="Dani")
    print(f"\nMorning Briefing Text:\n{brief.full_audio_script}")
    print("\nSynthesizing voice briefing...")
    nadeem.tts.speak(brief.full_audio_script, wait=True)


def run_sentinel_alert(nadeem: NadeemLiveSystem) -> None:
    print("\n--- [4] Testing Emergency Sentinel Alert ---")
    alert_script = (
        "Dani, urgent alert. Your Facebook session just received an unauthorized password reset request "
        "from an IP in Munich, Germany. I have blocked outbound login confirmations and locked your "
        "browser session. Please verify your identity."
    )
    print(f"\nAlert Script:\n{alert_script}")
    print("\nSynthesizing Sentinel Voice (-15% rate, lower pitch)...")
    nadeem.tts.speak(alert_script, register=VoiceRegister.SENTINEL_URGENT, wait=True)


def run_voice_chat(nadeem: NadeemLiveSystem) -> None:
    print("\n--- [5] Direct Interactive Console ---")
    print("Type anything in English or Arabic (or type 'back' to return to menu):")
    while True:
        try:
            inp = input("\nDani > ").strip()
            if not inp or inp.lower() in ["back", "exit"]:
                break
            res = nadeem.orchestrator.process_utterance(inp)
            reply = res.get("reply", "") if isinstance(res, dict) else str(res)
            print(f"\nNadeem > {reply}")
            nadeem.tts.speak(reply, wait=True)
        except (KeyboardInterrupt, EOFError):
            break


def run_view_learned(nadeem: NadeemLiveSystem) -> None:
    print("\n--- [6] Learned Knowledge & Long-Term Memory ---")
    facts = nadeem.memory_learner.get_recent_learnings(limit=15)
    if facts:
        print("Nadeem has recorded the following personal facts about Daniel:")
        for idx, fact in enumerate(facts, 1):
            print(f"  {idx}. {fact}")
    else:
        print("No personal facts learned yet. Chat with Nadeem on WhatsApp to share preferences or routines!")


def run_whatsapp_pairing(nadeem: NadeemLiveSystem) -> None:
    print("\n--- [1] WhatsApp Phone Pairing Mode ---")
    print("Starting Baileys WhatsApp Bridge...")
    print("Instructions:")
    print("  1. Open WhatsApp on your phone.")
    print("  2. Go to Settings > Linked Devices > Link a Device.")
    print("  3. Point your phone camera at the QR code shown below in terminal.")
    print("  4. Once linked, Nadeem is connected directly to your personal WhatsApp!")
    print("\nStarting subprocess now (Press Ctrl+C anytime to stop)...")

    started = nadeem.whatsapp.start()
    if not started:
        print("[Error]: Could not start WhatsApp bridge. Ensure Node.js is installed.")
        return

    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        print("\nStopping WhatsApp bridge...")
        nadeem.whatsapp.stop()
        print("WhatsApp bridge stopped.")


def run_story_sim() -> None:
    print("\n--- [7] Running Golden Story Simulation ---")
    import demo_story
    demo_story.run_story_simulation()


def main() -> None:
    banner()
    nadeem = NadeemLiveSystem()

    if len(sys.argv) > 1:
        arg = sys.argv[1].lower()
        if arg in ["morning", "3"]:
            run_morning_call(nadeem)
            return
        elif arg in ["sentinel", "4"]:
            run_sentinel_alert(nadeem)
            return
        elif arg in ["whatsapp", "1"]:
            run_whatsapp_pairing(nadeem)
            return
        elif arg in ["sim", "7"]:
            run_story_sim()
            return

    while True:
        try:
            print_menu()
            choice = input("Enter choice (0-7): ").strip()
            if choice == "1":
                run_whatsapp_pairing(nadeem)
            elif choice == "3":
                run_morning_call(nadeem)
            elif choice == "4":
                run_sentinel_alert(nadeem)
            elif choice == "5":
                run_voice_chat(nadeem)
            elif choice == "6":
                run_view_learned(nadeem)
            elif choice == "7":
                run_story_sim()
            elif choice in ["0", "exit", "quit"]:
                print("Exiting Project Nadeem. Have a great day!")
                break
            else:
                print("Invalid choice, please select 0-7.")
        except (KeyboardInterrupt, EOFError):
            print("\nExiting Project Nadeem. Have a great day!")
            break


if __name__ == "__main__":
    main()
