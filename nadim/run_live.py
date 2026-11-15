"""
run_live.py — Master Live Terminal Controller for Project Nadim.

Connects Nadim directly to Daniel's phone & real-world environment:
1. WhatsApp Personal Phone Connection (via OpenJarvis Baileys Bridge QR scan)
2. Live Audio Voice Output (Egyptian Arabic neural speech via edge-tts)
3. Morning Wake-Up VoIP Call Simulation (Aloud with calm persona)
4. Emergency Sentinel Alert (Facebook hack warning with voice register shift)
5. Cloud LLM Integration (Google Gemini / OpenAI)
"""

from __future__ import annotations

import os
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
from core.agent.policy_engine import PolicyEngine
from core.agent.prompt_builder import PromptBuilder
from core.agent.tool_router import ToolRouter
from core.agent.orchestrator import NadimOrchestrator
from core.brief.morning import MorningBriefEngine
from core.channels.whatsapp import WhatsAppBridge
from core.tools.finance import FinanceLedger, BankSMSParser
from core.tools.tasks import AcademicEngine
from core.twin.engine import DigitalTwinEngine
from core.twin.send_gate import TwinSendGate
from core.voice.tts import TextToSpeechEngine, VoiceRegister


class NadimLiveSystem:
    def __init__(self) -> None:
        load_dotenv_if_present()
        log_path = Path.home() / ".nadim" / "audit.jsonl"
        log_path.parent.mkdir(parents=True, exist_ok=True)
        self.audit_log = AuditLog(log_path)
        self.policy = PolicyEngine(allowed_devices=["daniels_laptop", "daniels_phone"])
        self.tools = ToolRouter(self.policy, self.audit_log)
        self.tts = TextToSpeechEngine()
        self.brief_engine = MorningBriefEngine()
        self.cloud = CloudInferenceClient()

        # Twin setup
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
        )

    def _on_whatsapp_status(self, status: str) -> None:
        print(f"\n[WhatsApp Status Update]: {status}")

    def _on_whatsapp_qr(self, qr_data: str) -> None:
        print("\n[WhatsApp Pairing]: QR code updated! Scan using WhatsApp on your phone.")

    def _on_whatsapp_message(self, event: dict) -> None:
        sender = event.get("sender", "unknown")
        text = event.get("text", "")
        jid = event.get("jid", "")
        print(f"\n[Incoming WhatsApp] From: {sender} | JID: {jid}")
        print(f"[Message]: {text}")

        # Process through Digital Twin
        # Check if sender is family or friend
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
            alert_text = f"رسالة مهمة من {sender}: {text}"
            print(f"[Alerting Daniel]: {alert_text}")
            self.tts.speak(f"يا داني، في رسالة مهمة وصلتك من {sender} محتاجة ردك الشخصي.", wait=False)


def banner() -> None:
    print(r"""
 ====================================================================
    PROJECT NADIM — Personal AI Chief of Staff & Digital Twin
    (Authentic Egyptian Arabic Voice • Cloud Intelligence • WhatsApp)
 ====================================================================
    """)


def print_menu() -> None:
    print("""
Select an action:
  [1] Connect WhatsApp to Phone (Scan QR Code with WhatsApp App)
  [2] Morning Wake-Up Briefing (Live Egyptian Voice Call through Speakers)
  [3] Sentinel Security Alert (Simulate Facebook Hack Urgent Call)
  [4] Talk with Nadim (Live Voice Chat with Cloud Brain)
  [5] Run Full Story Simulation (Daniel's 4 Golden Chapters)
  [6] Send Test WhatsApp Message
  [0] Exit
    """)


def run_morning_call(nadim: NadimLiveSystem) -> None:
    print("\n--- [2] Initiating Morning Wake-Up Call ---")
    print("Preparing Daniel's daily briefing...")
    brief = nadim.brief_engine.generate_brief(
        user_name="داني",
        first_lecture_time="8:00",
        second_lecture_time="10:00 لـ 12:00",
        koko_handled=True,
        remaining_balance_egp=2000.0,
        autocad_sheet_incomplete=True,
        traffic_condition="زحمة متوسطة على الدائري",
    )

    print("\n" + "="*60)
    print("NADIM MORNING BRIEFING SCRIPT:")
    print("="*60)
    print(brief.full_arabic_script)
    print("="*60)

    print("\n[Nadim Voice]: Speaking morning briefing aloud through speakers...")
    nadim.tts.speak(brief.full_arabic_script, register=VoiceRegister.CALM_PEER, wait=True)
    print("[Nadim Voice]: Morning briefing completed successfully!")


def run_sentinel_alert(nadim: NadimLiveSystem) -> None:
    print("\n--- [3] Urgent Sentinel Emergency Alert ---")
    urgent_warning = (
        "يا دانيال! في تنبيه أمني عاجل من فيسبوك. في محاولة اختراق لحسابك من جهاز غريب في روسيا دلوقتي. "
        "أنا رنيت عليك عشان تلحق تأمن حسابك وتغير الباسورد حالا!"
    )
    print(f"\n[Sentinel]: Voice Register shifted to SENTINEL_URGENT (slower, lower, deliberate).")
    print(f"[Alert Text]: {urgent_warning}")
    print("\n[Nadim Voice]: Ringing urgent alert through speakers...")
    nadim.tts.speak(urgent_warning, register=VoiceRegister.SENTINEL_URGENT, wait=True)
    print("[Sentinel]: Emergency alert delivered!")


def run_voice_chat(nadim: NadimLiveSystem) -> None:
    print("\n--- [4] Interactive Chat with Nadim ---")
    print("Type anything in Egyptian Arabic or English (or 'exit' to return).")
    print("Examples:")
    print("  - صرفت 150 جنيه غدا")
    print("  - رصيدي كام دلوقتي؟")
    print("  - عندي شيت إيه النهاردة؟")
    print("  - إيه خطتي لبكرة؟")

    while True:
        try:
            inp = input("\nDaniel > ").strip()
            if not inp or inp.lower() in ["exit", "quit", "0"]:
                break

            reply = nadim.orchestrator.process_utterance(inp)
            print(f"\nNadim > {reply}")
            print("[Nadim Voice]: Speaking response aloud...")
            nadim.tts.speak(reply, wait=True)
        except (KeyboardInterrupt, EOFError):
            break


def run_whatsapp_pairing(nadim: NadimLiveSystem) -> None:
    print("\n--- [1] WhatsApp Phone Pairing Mode ---")
    print("Starting Baileys WhatsApp Bridge...")
    print("Instructions:")
    print("  1. Open WhatsApp on your phone.")
    print("  2. Go to Settings > Linked Devices > Link a Device.")
    print("  3. Point your phone camera at the QR code shown below in terminal.")
    print("  4. Once linked, Nadim is connected directly to your personal WhatsApp!")
    print("\nStarting subprocess now (Press Ctrl+C anytime to stop)...")

    started = nadim.whatsapp.start()
    if not started:
        print("[Error]: Could not start WhatsApp bridge. Ensure Node.js is installed.")
        return

    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        print("\nStopping WhatsApp bridge...")
        nadim.whatsapp.stop()
        print("WhatsApp bridge stopped.")


def run_story_sim() -> None:
    print("\n--- [5] Running Golden Story Simulation ---")
    import demo_story
    demo_story.run_story_simulation()


def main() -> None:
    banner()
    nadim = NadimLiveSystem()

    if len(sys.argv) > 1:
        arg = sys.argv[1].lower()
        if arg in ["morning", "2"]:
            run_morning_call(nadim)
            return
        elif arg in ["sentinel", "3"]:
            run_sentinel_alert(nadim)
            return
        elif arg in ["whatsapp", "1"]:
            run_whatsapp_pairing(nadim)
            return
        elif arg in ["sim", "5"]:
            run_story_sim()
            return

    while True:
        try:
            print_menu()
            choice = input("Enter choice (0-6): ").strip()
            if choice == "1":
                run_whatsapp_pairing(nadim)
            elif choice == "2":
                run_morning_call(nadim)
            elif choice == "3":
                run_sentinel_alert(nadim)
            elif choice == "4":
                run_voice_chat(nadim)
            elif choice == "5":
                run_story_sim()
            elif choice == "6":
                jid = input("Enter WhatsApp phone number with country code (e.g. 2010xxxxxxxx@s.whatsapp.net): ").strip()
                msg = input("Enter message text: ").strip()
                if jid and msg:
                    nadim.whatsapp.send_message(jid, msg)
            elif choice in ["0", "exit", "quit"]:
                print("Exiting Project Nadim. Good day!")
                break
            else:
                print("Invalid choice, please select 0-6.")
        except (KeyboardInterrupt, EOFError):
            print("\nExiting Project Nadim. Good day!")
            break


if __name__ == "__main__":
    main()
