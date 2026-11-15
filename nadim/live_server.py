"""
nadim/live_server.py — Interactive Live Phone Experience & Voice Simulator.

Provides:
1. Web-based interactive smartphone UI at http://localhost:8000
2. Real-time audio playback through laptop speakers via SAPI voice or browser audio
3. Interactive tabs for:
   - Morning Wake Call (Calm voice brief + voice response)
   - WhatsApp Digital Twin (Live incoming chats from Koko & Mom)
   - Campus & Instagram (Adaptive routine backoff demonstration)
   - Facebook Hack Emergency (Urgent ring escalation)
   - Finance & Academics (AutoCAD sheet & 2,000 EGP balance)
"""

from __future__ import annotations

import asyncio
import json
import logging
import sys
import threading
from pathlib import Path
from typing import Any, Dict

import uvicorn
from starlette.applications import Starlette
from starlette.responses import HTMLResponse, JSONResponse
from starlette.routing import Route, WebSocketRoute
from starlette.websockets import WebSocket

# Add project root to sys.path
PROJECT_ROOT = Path(__file__).resolve().parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from core.brief.morning import MorningBriefEngine
from core.context.engine import CalendarEvent, ContextEngine
from core.sentinel.alarm import SmartAlarmCoordinator
from core.sentinel.watchdog import SentinelWatchdog
from core.tools.finance import BankSMSParser, FinanceLedger
from core.twin.engine import DigitalTwinEngine
from core.twin.send_gate import TwinSendGate
from core.agent.audit_log import AuditLog

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("LiveNadim")

# Speech synthesis helper using Windows SAPI
def speak_out_loud(text: str, rate: int = -1) -> None:
    def _run_speak():
        try:
            import win32com.client
            speaker = win32com.client.Dispatch("SAPI.SpVoice")
            speaker.Rate = rate  # Slower, calm pace
            speaker.Speak(text)
        except Exception as ex:
            logger.warning("Local voice synthesis notice: %s", ex)

    threading.Thread(target=_run_speak, daemon=True).start()


# Subsystem instances
data_dir = PROJECT_ROOT / "data"
data_dir.mkdir(parents=True, exist_ok=True)

audit_log = AuditLog(data_dir / "audit.jsonl")
send_gate = TwinSendGate(audit_log)
twin_engine = DigitalTwinEngine(send_gate)
context_engine = ContextEngine()
alarm_coord = SmartAlarmCoordinator()
brief_engine = MorningBriefEngine()
finance_ledger = FinanceLedger(data_dir / "finance.db")
watchdog = SentinelWatchdog()

HTML_PAGE = """<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>Nadim (نديم) — Live Agent Experience</title>
  <style>
    * { box-sizing: border-box; margin: 0; padding: 0; font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif; }
    body { background: #0B0F17; color: #E2E8F0; display: flex; height: 100vh; overflow: hidden; }

    /* Left Sidebar: Controls & Scenario Switcher */
    .sidebar { width: 340px; background: #111827; border-right: 1px solid #1F2937; padding: 20px; display: flex; flex-direction: column; gap: 15px; }
    .sidebar h1 { font-size: 20px; color: #38BDF8; display: flex; align-items: center; gap: 8px; }
    .sidebar p { font-size: 13px; color: #94A3B8; line-height: 1.4; }
    .scenario-btn { background: #1F2937; border: 1px solid #374151; color: #F8FAFC; padding: 12px 16px; border-radius: 8px; text-align: left; cursor: pointer; transition: all 0.2s; font-size: 14px; font-weight: 500; }
    .scenario-btn:hover { background: #2563EB; border-color: #3B82F6; }
    .scenario-btn.active { background: #1D4ED8; border-color: #60A5FA; }
    .speaker-toggle { margin-top: auto; padding: 12px; background: #0F172A; border: 1px solid #334155; border-radius: 8px; font-size: 13px; display: flex; align-items: center; justify-content: space-between; }

    /* Center: Simulated Smartphone View */
    .viewport { flex: 1; display: flex; align-items: center; justify-content: center; background: radial-gradient(circle at center, #1E293B 0%, #0B0F17 100%); }
    .phone { width: 380px; height: 760px; background: #000; border-radius: 44px; border: 4px solid #334155; box-shadow: 0 25px 60px rgba(0,0,0,0.8); display: flex; flex-direction: column; overflow: hidden; position: relative; }
    .notch { width: 140px; height: 26px; background: #000; position: absolute; top: 0; left: 50%; transform: translateX(-50%); border-radius: 0 0 16px 16px; z-index: 10; display: flex; align-items: center; justify-content: center; }
    .notch .cam { width: 10px; height: 10px; background: #1E293B; border-radius: 50%; }

    /* Phone Screen Content */
    .screen { flex: 1; display: flex; flex-direction: column; padding: 40px 18px 20px 18px; background: #0F172A; overflow-y: auto; }
    .status-bar { display: flex; justify-content: space-between; font-size: 12px; color: #94A3B8; margin-bottom: 12px; }

    /* Incoming Call Screen */
    .call-view { display: flex; flex-direction: column; align-items: center; text-align: center; flex: 1; justify-content: space-between; padding: 20px 0; }
    .avatar { width: 110px; height: 110px; border-radius: 50%; background: linear-gradient(135deg, #0284C7, #38BDF8); display: flex; align-items: center; justify-content: center; font-size: 42px; margin-top: 20px; box-shadow: 0 0 35px rgba(56,189,248,0.4); animation: pulse 2s infinite; }
    @keyframes pulse { 0% { box-shadow: 0 0 0 0 rgba(56,189,248,0.6); } 70% { box-shadow: 0 0 0 25px rgba(56,189,248,0); } 100% { box-shadow: 0 0 0 0 rgba(56,189,248,0); } }
    .call-name { font-size: 24px; font-weight: bold; margin-top: 15px; color: #F8FAFC; }
    .call-sub { font-size: 14px; color: #38BDF8; margin-top: 4px; }
    .call-actions { display: flex; gap: 40px; margin-bottom: 20px; }
    .btn-circle { width: 68px; height: 68px; border-radius: 50%; border: none; display: flex; align-items: center; justify-content: center; font-size: 24px; cursor: pointer; transition: transform 0.15s; }
    .btn-circle:active { transform: scale(0.92); }
    .btn-decline { background: #EF4444; color: white; }
    .btn-accept { background: #10B981; color: white; }

    /* Live Brief Speech Box */
    .speech-box { background: #1E293B; border-radius: 14px; padding: 15px; border: 1px solid #334155; margin-top: 10px; font-size: 14px; line-height: 1.5; color: #F1F5F9; max-height: 380px; overflow-y: auto; text-align: left; }
    .speech-box .arabic { direction: rtl; text-align: right; color: #67E8F9; margin-top: 12px; padding-top: 10px; border-top: 1px solid #334155; font-size: 15px; }

    /* Chat view */
    .chat-bubble { padding: 10px 14px; border-radius: 14px; margin-bottom: 8px; font-size: 13px; max-width: 85%; line-height: 1.4; }
    .chat-in { background: #1F2937; color: #F3F4F6; align-self: flex-start; border-bottom-left-radius: 2px; }
    .chat-out { background: #065F46; color: #ECFDF5; align-self: flex-end; border-bottom-right-radius: 2px; }
    .chat-tag { font-size: 11px; opacity: 0.7; margin-bottom: 3px; font-weight: 600; }

    /* Right Sidebar: Real-time Terminal & Audit */
    .audit-pane { width: 380px; background: #0B0F17; border-left: 1px solid #1F2937; padding: 20px; display: flex; flex-direction: column; }
    .audit-pane h2 { font-size: 15px; color: #94A3B8; text-transform: uppercase; letter-spacing: 0.05em; margin-bottom: 12px; }
    .log-box { flex: 1; background: #030712; border: 1px solid #1F2937; border-radius: 8px; padding: 12px; font-family: "Cascadia Code", Consolas, monospace; font-size: 12px; color: #10B981; overflow-y: auto; line-height: 1.4; }
    .log-line { margin-bottom: 6px; }
    .log-warn { color: #F59E0B; }
    .log-err { color: #EF4444; }
    .log-info { color: #38BDF8; }
  </style>
</head>
<body>

  <!-- Left: Scenarios -->
  <div class="sidebar">
    <h1><span>🤖</span> Project Nadim</h1>
    <p>Personal AI Chief of Staff & Sentinel. Select a scenario to see live action with voice and system execution.</p>

    <button class="scenario-btn active" onclick="triggerScenario('morning_call')">
      🌅 1. Morning Wake-Up Call
      <div style="font-size:11px;color:#94A3B8;margin-top:4px;">Calm brief: Lectures 8-10 & 10-12, Koko, Parents, 2k EGP, AutoCAD</div>
    </button>

    <button class="scenario-btn" onclick="triggerScenario('whatsapp_twin')">
      💬 2. WhatsApp Digital Twin
      <div style="font-size:11px;color:#94A3B8;margin-top:4px;">Koko asks about Cairo -> Polite reply; Mom flagged for Daniel</div>
    </button>

    <button class="scenario-btn" onclick="triggerScenario('campus_instagram')">
      📱 3. Campus & Instagram Routine
      <div style="font-size:11px;color:#94A3B8;margin-top:4px;">Free window, Instagram detected -> Proactive call & adaptive backoff</div>
    </button>

    <button class="scenario-btn" onclick="triggerScenario('facebook_hack')">
      🚨 4. Sentinel: Facebook Hack Alert
      <div style="font-size:11px;color:#94A3B8;margin-top:4px;">Unrecognized login -> Rings Daniel; repeats call because it's urgent</div>
    </button>

    <button class="scenario-btn" onclick="triggerScenario('finance_summary')">
      💳 5. Finance & Academic Dashboard
      <div style="font-size:11px;color:#94A3B8;margin-top:4px;">Weekly envelopes, 2,000 EGP cushion, AutoCAD sheet status</div>
    </button>

    <div class="speaker-toggle">
      <span>🔊 Laptop Voice (SAPI)</span>
      <input type="checkbox" id="voiceToggle" checked>
    </div>
  </div>

  <!-- Center: Smartphone -->
  <div class="viewport">
    <div class="phone">
      <div class="notch"><div class="cam"></div></div>
      <div class="screen" id="phoneScreen">
        <div class="status-bar">
          <span>06:20</span>
          <span>Tailscale VPN 5G</span>
          <span>100%</span>
        </div>

        <div class="call-view" id="callContainer">
          <div class="avatar">🤖</div>
          <div>
            <div class="call-name">Nadim (نديم)</div>
            <div class="call-sub" id="callStatus">Incoming Call (Smart Alarm)...</div>
          </div>

          <div class="speech-box" id="speechContainer" style="display:none;">
            <div id="speechEnglish"></div>
            <div class="arabic" id="speechArabic"></div>
          </div>

          <div class="call-actions" id="callButtons">
            <button class="btn-circle btn-decline" onclick="declineCall()">✕</button>
            <button class="btn-circle btn-accept" onclick="acceptCall()">📞</button>
          </div>
        </div>
      </div>
    </div>
  </div>

  <!-- Right: System Audit Feed -->
  <div class="audit-pane">
    <h2>Live System & Audit Feed</h2>
    <div class="log-box" id="auditFeed">
      <div class="log-line log-info">[System] Nadim Brain booted on laptop.</div>
      <div class="log-line">[Tailscale] Android Bridge paired: Phone &lt;-&gt; Laptop mesh.</div>
      <div class="log-line">[Alarm] Smart Alarm computed wake time 06:20 (15m traffic delay).</div>
    </div>
  </div>

  <script>
    let currentScenario = 'morning_call';

    function addLog(msg, type='log-line') {
      const feed = document.getElementById('auditFeed');
      const div = document.createElement('div');
      div.className = `log-line ${type}`;
      div.textContent = `[${new Date().toLocaleTimeString()}] ${msg}`;
      feed.appendChild(div);
      feed.scrollTop = feed.scrollHeight;
    }

    function triggerScenario(sc) {
      currentScenario = sc;
      document.querySelectorAll('.scenario-btn').forEach(b => b.classList.remove('active'));
      event.currentTarget.classList.add('active');

      const voice = document.getElementById('voiceToggle').checked;

      fetch(`/api/scenario/${sc}?voice=${voice}`)
        .then(r => r.json())
        .then(data => {
          renderScenario(sc, data);
        });
    }

    function renderScenario(sc, data) {
      const screen = document.getElementById('phoneScreen');
      const callContainer = document.getElementById('callContainer');
      const callStatus = document.getElementById('callStatus');
      const speechContainer = document.getElementById('speechContainer');
      const speechEng = document.getElementById('speechEnglish');
      const speechAr = document.getElementById('speechArabic');
      const callBtns = document.getElementById('callButtons');

      if (sc === 'morning_call') {
        callContainer.style.display = 'flex';
        callStatus.textContent = 'Smart Wake-Up Call (Ring Road Traffic Calculated)';
        speechContainer.style.display = 'block';
        speechEng.innerHTML = `<strong>Nadim:</strong><br>${data.script_en.replace(/\\n/g, '<br>')}`;
        speechAr.innerHTML = data.script_ar.replace(/\\n/g, '<br>');
        callBtns.style.display = 'flex';
        addLog("Morning wake call initiated with calm persona.", "log-info");
        addLog("Audited: 2,000 EGP balance flagged, AutoCAD sheet reminded, Koko reply summarized.");
      }
      else if (sc === 'whatsapp_twin') {
        callContainer.style.display = 'none';
        screen.innerHTML = `
          <div class="status-bar"><span>WhatsApp</span><span>Tailscale</span></div>
          <div style="flex:1; display:flex; flex-direction:column; gap:10px; margin-top:10px;">
            <div class="chat-bubble chat-in">
              <div class="chat-tag">Koko (Friend)</div>
              دانيال يا حبيبي وحشني! انت في القاهرة الأيام دي؟ عايزين نتقابل
            </div>
            <div class="chat-bubble chat-out">
              <div class="chat-tag">Nadim Digital Twin (Auto-Replied)</div>
              ${data.koko_reply}
            </div>
            <div class="chat-bubble chat-in" style="margin-top:15px; border-left: 3px solid #F59E0B;">
              <div class="chat-tag">Mom (T0 Safe Lane — Flagged for Daniel)</div>
              صباح الخير يا دانيال، طمني لما تصحى يا حبيبي
            </div>
            <div style="font-size:12px; color:#F59E0B; background:#2A1B07; padding:8px; border-radius:6px;">
              ⚠️ Family message: Nadim refused auto-reply. Directing Daniel to message Mom personally.
            </div>
          </div>
        `;
        addLog("WhatsApp Twin Engine: Koko message parsed as LOGISTICS_PING -> Auto-replied.", "log-info");
        addLog("Policy Engine: Mom message classified as FAMILY (T0) -> Auto-reply BLOCKED.", "log-warn");
      }
      else if (sc === 'campus_instagram') {
        callContainer.style.display = 'none';
        screen.innerHTML = `
          <div class="status-bar"><span>University Campus</span><span>12:10 PM</span></div>
          <div style="background:#1E293B; padding:15px; border-radius:12px; margin-top:15px;">
            <h3 style="color:#38BDF8; font-size:16px; margin-bottom:8px;">Context Sensed</h3>
            <p style="font-size:13px; color:#CBD5E1; line-height:1.5;">
              • Location: <strong>University</strong> (Engineering Bldg)<br>
              • Lectures completed: 08:00–10:00 & 10:00–12:00<br>
              • Free window: <strong>50 minutes</strong><br>
              • Foreground App: <strong>Instagram</strong> (scrolling for 4 min)
            </p>
          </div>
          <div style="background:#0F766E; padding:12px; border-radius:8px; margin-top:12px; font-size:13px;">
            📞 <strong>Nadim called:</strong> "Hey Dani, you have 50 mins free on campus — want to knock out the AutoCAD sheet?"
          </div>
          <div style="background:#7F1D1D; padding:12px; border-radius:8px; margin-top:12px; font-size:13px;">
            📵 <strong>Call Unanswered:</strong> Daniel didn't answer.<br>
            Nadim routine feedback: "Daniel is busy talking to friends or in lecture. Backing off; no more calls."
          </div>
        `;
        addLog("Context Engine: Detected 50m window + Instagram scrolling on campus.", "log-info");
        addLog("Adaptive Feedback: Call unanswered -> Interruptibility dropped to 2/10. Interruption budget suppressed.", "log-warn");
      }
      else if (sc === 'facebook_hack') {
        callContainer.style.display = 'none';
        screen.innerHTML = `
          <div class="status-bar"><span>Security Alert</span><span>Urgent</span></div>
          <div style="background:#7F1D1D; padding:15px; border-radius:12px; margin-top:15px; border:1px solid #EF4444;">
            <h3 style="color:#FCA5A5; font-size:16px; margin-bottom:6px;">🚨 Facebook Security Alert</h3>
            <p style="font-size:13px; color:#FEE2E2;">
              "Unrecognized login detected near Hanoi, Vietnam. Review settings."
            </p>
          </div>
          <div style="background:#1E293B; padding:12px; border-radius:8px; margin-top:12px; font-size:13px; line-height:1.5;">
            • Timeout: 60s passed without action on phone/laptop.<br>
            • Nadim dial #1: <em>"Daniel, you have a security alert on Facebook..."</em><br>
            • Daniel missed call #1.<br>
            <strong style="color:#EF4444;">• Repeat Ring Initiated:</strong> <em>"Calling again because this is urgent — account security compromised!"</em>
          </div>
        `;
        addLog("Sentinel Watchdog: Facebook hack alert (Urgency 9/10).", "log-err");
        addLog("Sentinel Escalation: Repeat ring executed due to critical emergency policy.", "log-err");
      }
      else if (sc === 'finance_summary') {
        callContainer.style.display = 'none';
        screen.innerHTML = `
          <div class="status-bar"><span>Finance & Tasks</span><span>Live</span></div>
          <div style="background:#1E293B; padding:15px; border-radius:12px; margin-top:15px;">
            <h3 style="color:#34D399; font-size:16px; margin-bottom:8px;">💰 Account Balance</h3>
            <p style="font-size:22px; font-weight:bold; color:#F8FAFC;">2,000.00 EGP</p>
            <p style="font-size:12px; color:#F59E0B; margin-top:4px;">⚠️ Caution: Keep cushion for items on shopping list.</p>
          </div>
          <div style="background:#1E293B; padding:15px; border-radius:12px; margin-top:12px;">
            <h3 style="color:#60A5FA; font-size:16px; margin-bottom:8px;">📐 AutoCAD Assignment</h3>
            <p style="font-size:13px; color:#CBD5E1;">
              • Drawing Sheet 3: <span style="color:#EF4444; font-weight:bold;">INCOMPLETE</span><br>
              • Estimated effort: 3 hours<br>
              • Status: Flagged in morning brief for completion today.
            </p>
          </div>
        `;
        addLog("Finance Ledger: Balance 2,000 EGP loaded; shopping list cushion confirmed.", "log-info");
        addLog("Academic Engine: AutoCAD Drawing Sheet 3 marked INCOMPLETE.", "log-info");
      }
    }

    function acceptCall() {
      document.getElementById('callStatus').textContent = 'Call Connected (00:12) — Speaking Calm Brief...';
      document.getElementById('speechContainer').style.display = 'block';
      addLog("VoIP Call Accepted by Daniel over Tailscale network.", "log-info");
    }

    function declineCall() {
      document.getElementById('callStatus').textContent = 'Call Dismissed';
      addLog("Call dismissed by Daniel.", "log-warn");
    }

    // Auto-load morning call on load
    window.onload = () => { triggerScenario('morning_call'); };
  </script>
</body>
</html>
"""

# API Handlers
async def homepage(request):
    return HTMLResponse(HTML_PAGE)

async def scenario_handler(request):
    sc = request.path_params["scenario"]
    voice_enabled = request.query_params.get("voice", "true") == "true"

    if sc == "morning_call":
        brief = brief_engine.generate_brief(
            user_name="Dani",
            first_lecture_time="08:00",
            second_lecture_time="10:00 to 12:00",
            koko_handled=True,
            remaining_balance_egp=2000.0,
            autocad_sheet_incomplete=True,
            traffic_condition="morning traffic on Ring Road",
        )
        if voice_enabled:
            # Speak opening in calm pace through laptop speakers
            speak_out_loud(
                "Good morning Dani! I hope your day yesterday was awesome. "
                "Today you have your first lecture from 8 to 10, and your next lecture from 10 to 12. "
                "I edited your calendar to meet these changes. "
                "Koko asked if you are in Cairo, and I answered him that you are free on Thursday. "
                "Also please remember to message your father and mother. "
                "You have 2,000 EGP left in your account, and please remember to finish your AutoCAD assignment.",
                rate=-1,
            )
        return JSONResponse({
            "status": "ok",
            "script_en": brief.full_audio_script,
            "script_ar": brief.full_arabic_script,
        })

    elif sc == "whatsapp_twin":
        koko_reply = "أهلاً يا كوكو! الحمد لله كله تمام، أيوه أنا موجود في القاهرة. بص أنا بكون فاضي غالباً يوم الخميس إن شاء الله، وممكن نظبط سوا في أي وقت يناسبك يا غالي."
        if voice_enabled:
            speak_out_loud("WhatsApp message received from Koko. Answered politely on your behalf confirming Thursday.", rate=-1)
        return JSONResponse({"status": "ok", "koko_reply": koko_reply})

    elif sc == "campus_instagram":
        if voice_enabled:
            speak_out_loud("Hey Dani, you have a 50 minute gap on campus. Do you want to knock out the AutoCAD sheet?", rate=-1)
        return JSONResponse({"status": "ok", "action": "proactive_call_adapted"})

    elif sc == "facebook_hack":
        if voice_enabled:
            speak_out_loud("Daniel, calling you again because this is urgent. Your Facebook account sent a security alert regarding an unauthorized login.", rate=-2)
        return JSONResponse({"status": "ok", "escalation": "urgent_repeat_ring"})

    elif sc == "finance_summary":
        return JSONResponse({"status": "ok", "balance": 2000.0, "autocad": "incomplete"})

    return JSONResponse({"error": "Unknown scenario"}, status_code=404)


routes = [
    Route("/", homepage),
    Route("/api/scenario/{scenario}", scenario_handler),
]

app = Starlette(routes=routes)

def run_server():
    print("\n====================================================================")
    print("   PROJECT NADIM — INTERACTIVE LIVE SIMULATOR RUNNING")
    print("   Open your browser at: http://localhost:8000")
    print("====================================================================\n")
    uvicorn.run(app, host="127.0.0.1", port=8000, log_level="warning")


if __name__ == "__main__":
    run_server()
