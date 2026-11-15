"""
run_live.py — Master Live Controller for Project Nadeem (نديم).

Connects Nadeem directly to Daniel's phone & real-world environment:
1. WhatsApp Personal Phone Connection (via OpenJarvis Baileys Bridge QR scan)
2. Telegram Mobile Bot Bridge (Chat & Voice Notes over 4G/5G anywhere)
3. Calm, Natural Human Voice (en-US-BrianNeural / ar-EG-ShakirNeural)
4. Morning Wake-Up VoIP Call Simulation (Aloud with natural persona)
5. Emergency Sentinel Alert (Facebook hack warning with voice register shift)
6. Continuous Learning & Long-Term Memory (extracts facts and updates MEMORY.md)
"""

from __future__ import annotations

import os
import re
import sys
import time
from pathlib import Path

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
from core.voice.tts import TextToSpeechEngine, VoiceRegister


class NadeemLiveSystem:
    def __init__(self) -> None:
        load_dotenv_if_present()
        data_dir = WORKSPACE_DIR / "nadim" / "data"
        data_dir.mkdir(parents=True, exist_ok=True)

        self.audit_log = AuditLog(data_dir / "audit.jsonl")
        self.policy = PolicyEngine(allowed_devices=["daniels_laptop", "daniels_phone"])
        self.tools = ToolRouter(self.policy, self.audit_log)
        self.tts = TextToSpeechEngine()
        self.brief_engine = MorningBriefEngine()
        self.cloud = CloudInferenceClient()

        # Memory Store & Continuous Learner
        self.memory_store = MemoryStore(data_dir / "memory.db")
        self.memory_learner = MemoryLearner(self.memory_store, WORKSPACE_DIR / "MEMORY.md")

        # Digital Twin setup
        self.send_gate = TwinSendGate(self.audit_log)
        self.twin = DigitalTwinEngine(self.send_gate)

        # WhatsApp Bridge setup
        self.whatsapp = WhatsAppBridge(
            on_message_callback=self._on_whatsapp_message,
            on_qr_callback=self._on_whatsapp_qr,
            on_status_callback=self._on_whatsapp_status,
        )

        # Agent Orchestrator
        self.prompt_builder = PromptBuilder(WORKSPACE_DIR)
        self.orchestrator = NadimOrchestrator(
            prompt_builder=self.prompt_builder,
            tool_router=self.tools,
            cloud_client=self.cloud,
            memory_learner=self.memory_learner,
        )

        # Telegram Mobile Bridge
        self.telegram = TelegramBridge(
            on_message_callback=self._on_telegram_message,
            voice_engine=self.tts,
        )
        # Auto-start Telegram if token present in .env
        if self.telegram.bot_token:
            self.telegram.start()

    def _on_whatsapp_status(self, status: str) -> None:
        print(f"\n[WhatsApp Status Update]: {status}")

    def _on_whatsapp_qr(self, qr_data: str) -> None:
        print("\n[WhatsApp Pairing]: QR code updated! Scan using WhatsApp on your phone.")

    def _on_whatsapp_message(self, event: dict) -> None:
        sender = event.get("sender", "unknown")
        text = event.get("text", "")
        jid = event.get("jid", "")
        is_from_daniel = event.get("from_me", False)
        print(f"\n[Incoming WhatsApp] From: {sender} | JID: {jid} | FromDaniel: {is_from_daniel}")
        print(f"[Message]: {text}")

        # Case 1: Daniel is chatting directly with Nadeem on WhatsApp!
        if is_from_daniel:
            clean_cmd = re.sub(r"^(?:nadeem|نديم|/n|!n)\s*", "", text, flags=re.IGNORECASE).strip()
            reply = self.orchestrator.process_utterance(clean_cmd or text, device_id="daniels_phone")
            print(f"[Nadeem WhatsApp Reply to Daniel]: '{reply}'")
            self.whatsapp.send_message(jid, f"🤖 *Nadeem:*\n{reply}")
            return

        # Case 2: Incoming message from an external contact (Digital Twin Mode)
        # Check family
        is_family = any(w in sender.lower() or w in text.lower() for w in ["baba", "mama", "father", "mother", "بابا", "ماما"])
        relation = "parent" if is_family else "friend"
        is_group = "@g.us" in jid

        res = self.twin.handle_incoming_message(
            chat_id=jid,
            sender_name=sender,
            sender_relation=relation,
            text=text,
            is_group=is_group,
        )

        print(f"[Twin Action]: {res.action_taken} — {res.reason}")

        if res.action_taken == "auto_replied" and res.reply_sent:
            print(f"[Auto-Replying via WhatsApp]: '{res.reply_sent}'")
            self.whatsapp.send_message(jid, res.reply_sent)

        elif res.action_taken == "flagged_for_daniel":
            alert_text = f"Message from {sender}: {text}"
            print(f"[Alerting Daniel]: {alert_text}")
            self.tts.speak(f"Dani, you have an important message from {sender} that needs your personal reply.", wait=False)
            if self.telegram.bot_token:
                self.telegram.send_alert_to_daniel(f"Important WhatsApp message from **{sender}**:\n\"{text}\"")

    def _on_telegram_message(self, text: str, chat_id: int, sender_name: str) -> str:
        """Handle messages sent from Daniel's phone via Telegram."""
        text_strip = text.strip()
        if text_strip == "/start":
            return (
                f"Hey {sender_name}! I'm Nadeem (نديم), your personal chief of staff.\n\n"
                "I'm connected to your phone and ready to help. You can talk to me in English or Arabic.\n"
                "Here are some things you can do:\n"
                "- Text or voice chat naturally with me\n"
                "- Type `/morning` to get your morning briefing & schedule\n"
                "- Log expenses (e.g. 'spent 120 egp lunch')\n"
                "- Check balance or assignments\n"
                "- Ask about your WhatsApp messages\n"
                "Tell me about your day or what you're up to!"
            )
        elif text_strip == "/morning":
            brief = self.brief_engine.generate_brief(user_name="Dani")
            return f"🌅 **Morning Briefing:**\n\n{brief.full_audio_script}"
        elif text_strip == "/balance":
            return self.orchestrator.process_utterance("what is my remaining balance")
        elif text_strip == "/tasks":
            return self.orchestrator.process_utterance("what assignments do i have")
        elif text_strip == "/learn":
            learnings = self.memory_learner.get_recent_learnings(limit=8)
            if learnings:
                items = "\n".join([f"• {l}" for l in learnings])
                return f"🧠 **Things I've learned about you so far:**\n\n{items}"
            return "I'm listening and learning as you chat with me! Share what you like or your schedule."

        # General conversational utterance through orchestrator
        return self.orchestrator.process_utterance(text, device_id="daniels_phone")


def banner() -> None:
    print(r"""
 ====================================================================
    PROJECT NADEEM (نديم) — Personal AI Chief of Staff & Digital Twin
    (Calm Human Voice • Continuous Learning • WhatsApp • Telegram)
 ====================================================================
    """)


def print_menu() -> None:
    print("""
Select an action:
  [1] Connect WhatsApp to Phone (Scan QR Code via WhatsApp App)
  [2] Connect Telegram Bot (Mobile Phone Chat Anywhere on 4G/5G)
  [3] Morning Wake-Up Briefing (Live Spoken Human Voice Call)
  [4] Sentinel Security Alert (Simulate Facebook Hack Urgent Call)
  [5] Talk with Nadeem (Voice / Text Chat with Continuous Learning)
  [6] View Learned Knowledge (What Nadeem knows about Daniel)
  [7] Run Full Golden Story Simulation (All 4 Chapters)
  [0] Exit
    """)


def run_morning_call(nadeem: NadeemLiveSystem) -> None:
    print("\n--- [3] Initiating Morning Wake-Up Call ---")
    print("Preparing Daniel's daily briefing...")
    brief = nadeem.brief_engine.generate_brief(
        user_name="Dani",
        first_lecture_time="08:00",
        second_lecture_time="10:00 to 12:00",
        koko_handled=True,
        remaining_balance_egp=2000.0,
        autocad_sheet_incomplete=True,
        traffic_condition="moderate morning traffic on Ring Road",
    )

    print("\n" + "="*60)
    print("NADEEM MORNING BRIEFING SCRIPT:")
    print("="*60)
    print(brief.full_audio_script)
    print("="*60)

    print("\n[Nadeem Voice]: Speaking morning briefing aloud through speakers...")
    nadeem.tts.speak(brief.full_audio_script, register=VoiceRegister.CALM_PEER, wait=True)
    print("[Nadeem Voice]: Morning briefing completed successfully!")


def run_sentinel_alert(nadeem: NadeemLiveSystem) -> None:
    print("\n--- [4] Urgent Sentinel Emergency Alert ---")
    urgent_warning = (
        "Daniel! This is an urgent security alert. Your Facebook account reported an unrecognized login "
        "near Hanoi, Vietnam just now. I didn't see you take action on your phone or laptop. "
        "Please secure your account and change your password immediately!"
    )
    print(f"\n[Sentinel]: Voice Register shifted to SENTINEL_URGENT (deliberate, calm, urgent).")
    print(f"[Alert Text]: {urgent_warning}")
    print("\n[Nadeem Voice]: Ringing urgent alert through speakers...")
    nadeem.tts.speak(urgent_warning, register=VoiceRegister.SENTINEL_URGENT, wait=True)
    print("[Sentinel]: Emergency alert delivered!")


def run_voice_chat(nadeem: NadeemLiveSystem) -> None:
    print("\n--- [5] Interactive Chat with Nadeem ---")
    print("Type anything in English, Arabic, or mixed (or 'exit' to return).")
    print("Nadeem will answer with a natural human voice and learn your preferences!")
    print("Examples:")
    print("  - Can you access my WhatsApp messages?")
    print("  - I spent 120 EGP on lunch")
    print("  - What assignments do I have today?")
    print("  - I usually wake up at 7 AM and study engineering")

    while True:
        try:
            inp = input("\nDaniel > ").strip()
            if not inp or inp.lower() in ["exit", "quit", "0"]:
                break

            reply = nadeem.orchestrator.process_utterance(inp)
            print(f"\nNadeem > {reply}")
            print("[Nadeem Voice]: Speaking response aloud...")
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
        print("No personal facts learned yet. Chat with Nadeem to share your preferences, routine, or friends!")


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


def run_telegram_setup(nadeem: NadeemLiveSystem) -> None:
    print("\n--- [2] Connect Telegram Bot for Mobile Phone Chat ---")
    if nadeem.telegram.bot_token:
        print(f"Telegram Bot is currently ACTIVE with configured token.")
        print("To chat from your phone:")
        print("  1. Open Telegram on your phone.")
        print("  2. Search for your bot and send `/start`.")
        print("  3. You can chat with Nadeem anywhere over 4G/5G data!")
        input("\nPress Enter to return to menu...")
        return

    print("To connect Telegram for mobile chat:")
    print("  1. Open Telegram on your phone and search for `@BotFather`.")
    print("  2. Send `/newbot`, choose a name (e.g. 'NadeemDaniBot') and a username.")
    print("  3. Copy the API token BotFather gives you (e.g. 7123456789:AAF...).")
    token = input("Paste your Telegram Bot Token here (or press Enter to skip): ").strip()
    if token:
        nadeem.telegram.bot_token = token
        started = nadeem.telegram.start()
        if started:
            print("Telegram bridge started successfully! Send /start to your bot on your phone.")
            # Save to .env
            env_file = WORKSPACE_DIR / ".env"
            with open(env_file, "a", encoding="utf-8") as f:
                f.write(f"\nTELEGRAM_BOT_TOKEN={token}\n")
            print("Saved TELEGRAM_BOT_TOKEN to .env!")
        else:
            print("Failed to start Telegram bridge with provided token.")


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
            elif choice == "2":
                run_telegram_setup(nadeem)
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
