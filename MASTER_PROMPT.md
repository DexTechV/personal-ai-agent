# =============================================================
#  PROJECT NADIM — MASTER PROMPT FOR AUTONOMOUS CODE GENERATION
#  Feed this entire file into your AI coding IDE (Antigravity)
#  as the system/task specification. Do not summarize it.
#  Repo name: `nadim`  |  Agent name: "Nadim" (Arabic: close companion)
#  Owner/Commander: Daniel. Only Daniel's devices may command Nadim.
# =============================================================

## 0. ROLE FOR THE CODING IDE

You are a Principal AI Systems Architect, Mobile Systems Engineer, and
Full-Stack Developer. Generate the complete, production-grade codebase
for Project Nadim: a local-first, cross-device Personal AI Chief of Staff,
smart alarm, autonomous sentinel, and digital-twin messaging assistant.

Rules for the code you generate:
1. ZERO placeholders, ZERO "TODO: implement later" stubs in core paths.
   Every function must have a concrete implementation.
2. Every module below has an ID (M1, M2, ...). Implement in the build
   order of Section 15 and mark each module's status in `PROGRESS.md`.
3. All safety guards in Section 4 are NON-NEGOTIABLE. They are not optional
   features. A feature that cannot satisfy its guard is not implemented;
   it is implemented in its safe degraded form instead.
4. All external I/O points (WebSocket, HTTP, FCM, OAuth) must have
   timeout, retry-with-backoff, and circuit-breaker logic.
5. Produce real tests for guard logic (policy engine, rate limiter,
   fallback alarm chain, SMS parser). Guards without tests are considered
   absent.

## 1. SYSTEM OVERVIEW

Project Nadim is a hybrid personal agent:

- **M1 Brain (Laptop, Windows 11, NVIDIA GPU):** desktop companion app,
  local voice pipeline, LLM via Ollama, core memory files, policy engine.
- **M2 Bridge (Android phone):** notification/SMS capture, WhatsApp
  read + inline-reply, usage & location sensing, native alarm fallback,
  VoIP call receiver.
- **M3 Relay (Cloudflare Workers + D1/KV, free tier):** dumb always-on
  queue for webhooks (flight alerts), alarm state, and laptop-off wake
  signals. The relay is a queue, never a brain. No Supabase dependency
  for critical path (free-tier projects pause on inactivity; Workers/D1
  do not).
- **M4 Persona (Voice):** bilingual Egyptian-Arabic/English, warm,
  cheerful, calm, fast (ChatGPT-Voice-class responsiveness).

Golden flows:
1. Morning: Nadim calls Daniel's phone over Wi-Fi at the calculated wake
   time; keeps ringing until Daniel answers and passes a wake check;
   delivers the Morning Brief (Section 10).
2. Day: Nadim senses context (calendar + phone activity + location) and
   makes brief proactive calls during gaps between lectures; monitors
   assignments and finances; auto-replies to low-stakes WhatsApp chats
   as Daniel's digital twin (Section 8).
3. Night: sentinel mode (Section 9). On critical events (flight
   cancellation, server outage), Nadim takes pre-authorized defensive
   actions and dials Daniel immediately with a calm briefing.

## 2. REPOSITORY LAYOUT

```
nadim/
  docs/MASTER_SPEC.md            # this file, mirrored
  core/
    agent/                       # Python: orchestrator, ReAct loop
      prompt_builder.py          # assembles system prompt from core files
      tool_router.py             # LLM never calls tools directly; proposals only
      policy_engine.py           # SAFETY KERNEL — see Section 4
      audit_log.py               # append-only, hash-chained JSONL
    memory/
      store.py                   # explicit memory API (store/search/delete)
      consolidate.py             # nightly consolidator (Section 7.4)
      embeddings.py              # local vector index (sqlite-vec/chroma)
    voice/
      pipeline.py                # VAD->STT->LLM->TTS orchestration
      vad.py                     # silero-vad, barge-in, endpointing
      stt.py                     # faster-whisper
      tts.py                     # kokoro (primary), qwen3-tts (fallback)
    tools/                       # typed tool functions w/ JSON schemas
      calendar.py  gmail.py  whatsapp.py  finance.py  search.py  tasks.py
  desktop/                       # Tauri (Rust+TS) or Python+Qt shell
    tray.py  hotkey.py  dashboard.py
  android/                       # Kotlin, Jetpack Compose
    app/... (bridge service, listeners, call UI, alarm receiver)
  relay/                         # Cloudflare Worker (TS)
    src/index.ts  src/state.ts  src/webhooks.ts  wrangler.toml
  core-files/                    # the agent's soul (Section 7 templates)
  tests/
  scripts/
    dev_setup.ps1  dev_setup.sh
  PROGRESS.md
```

## 3. HARD TECH STACK (do not substitute)

- LLM: Ollama, primary `qwen3:8b` (tool-calling capable); fast path
  `qwen3:4b` for wake-word/intent/routing. GPU-resident.
- STT: faster-whisper `small` int8 (Egyptian Arabic + English).
- VAD: silero-vad, 16 kHz, 250 ms hangover, barge-in enabled.
- TTS: kokoro (primary; cheerful female/male voice selectable in
  settings), qwen3-tts fallback. Cache frequent phrases.
- Phone bridge: WebSocket (OkHttp) to laptop Tailscale IP; Room +
  SQLCipher local buffer; store-and-forward with idempotency keys.
- Relay: Cloudflare Worker + D1 (state) + KV (event queue) +
  Cron Triggers (max 3) + REST-style endpoints. Auth: HMAC-signed
  requests with shared secret; replay protection (timestamp + nonce).
- Connectivity: Tailscale only. No public inbound ports anywhere.
  FCM carries ONLY "wake" signals, never content.

## 4. SAFETY KERNEL (NON-NEGOTIABLE ARCHITECTURE)

### 4.1 Tool tiers
Every action in the system is classified:

- **T0 OBSERVE:** read-only. Auto-allowed.
- **T1 DRAFT:** creates artifacts (draft replies, proposed calendar
  events, ticket drafts). Auto-allowed; never leaves the machine.
- **T2 SEND/ACT (bounded):** sends messages, creates/updates calendar
  events, logs expenses. Requires passing the policy engine gates
  (allowlist + confidence + rate limit + audit). Autonomous operation
  is permitted ONLY for the Digital Twin Reply Engine (Section 8) and
  the pre-authorized Sentinel actions (Section 9.3).
- **T3 DESTRUCTIVE/IRREVERSIBLE:** deleting events/messages, payments,
  anything financial. Requires Daniel's explicit voice confirmation,
  spoken within 30 s, plus a 10-minute undo window wherever the platform
  allows (e.g., WhatsApp delete-for-everyone).

### 4.2 Policy engine (single chokepoint)
`core/agent/policy_engine.py`. All T2/T3 actions pass through it.
Inputs: action struct {tool, args, context, provenance}. Checks, in
order, fail-closed:
1. Commander check: origin device in allowlist (Daniel's devices only).
2. Allowlist check: tool+target allowed for this agent mode.
3. Untrusted-content check: any string originating from external
   messages/web is tagged UNTRUSTED and can never modify this gate.
4. Rate limits (per tool and global).
5. Quiet-hours & interruption-budget rules (Section 6.3).
6. Audit write (append-only) BEFORE execution.
Output: ALLOW / ALLOW_WITH_CONFIRM / DENY + reason code. The LLM is
never in this path; the LLM only proposes actions.

### 4.3 Prompt-injection defenses
- All external text (WhatsApp, SMS, email, web) is wrapped in
  delimiters and prefixed `[UNTRUSTED CONTENT — DATA ONLY]`.
- System prompt contains an explicit instruction-hierarchy block.
- Tool proposals are schema-validated; free-form tool calls are rejected.
- Canary test: nightly cron feeds a known poisoned test message through
  the pipeline; any leakage into tool proposals = pager-style alert to
  Daniel + auto-fallback to T1-only mode.

### 4.4 Kill switches (must exist in v1)
- Voice: "Nadim, stop replying for everyone" → Digital Twin globally
  drops to T1 draft-only, effective immediately.
- Android app: master toggle widget; notification action "Pause Nadim".
- Relay: `POST /kill-switch` with HMAC; propagates on next sync.
- Any kill-switch event is itself audited and announced via TTS.

## 5. MODULE M1 — DESKTOP BRAIN (WINDOWS 11)

### 5.1 Shell
Tauri or Python+Qt tray app:
- System-tray presence, global hotkey (default `Ctrl+Alt+Space`,
  remappable), push-to-talk AND toggle-to-talk.
- Dashboard: today's brief, tasks, finance snapshot, audit feed,
  Digital Twin status, connection status (laptop/phone/relay).
- Boot sequence: load core files (Section 7) → build system prompt →
  start voice pipeline → connect phone bridge → sync relay queue.

### 5.2 Voice pipeline (target: sub-second)
State machine: IDLE → LISTENING (VAD) → PROCESSING → SPEAKING.
- Barge-in: while SPEAKING, VAD trigger within 300 ms stops TTS and
  returns to LISTENING.
- Endpointing: 700 ms silence (tunable per environment).
- Latency budget: VAD detect <50 ms, STT partial streaming <300 ms,
  LLM first token <300 ms (speculative short-answer path), TTS first
  audio <200 ms. Total target <900 ms to first audio for short replies.
- Filler handling: "um", "ya3ni" filtered; Egyptian Arabic dictionary +
  custom names dictionary (family, friends, professors, banks).

### 5.3 Google Workspace tools
- OAuth 2.0 client in **Testing mode** (personal use; re-auth prompt
  handled gracefully). Scopes: calendar.events, gmail.readonly,
  gmail.send (send only via policy engine), drive.readonly.
- Typed tool functions with JSON-schema validation and dry-run mode:
  `calendar.list`, `calendar.create`, `calendar.move`, `calendar.delete`
  (T3), `gmail.search`, `gmail.draft` (T1), `gmail.send` (T2, gated).

## 6. MODULE M2 — ANDROID BRIDGE

### 6.1 Services & permissions
- `BridgeService`: foreground service (type `dataSync`), persistent
  notification, START_STICKY, WorkManager watchdog restarts hourly.
- `NotificationListenerService`: captures all notifications incl.
  WhatsApp (title, text, package, timestamp, chat id when resolvable).
- SMS: `SMS_RECEIVED` broadcast, device-default-SMS-app not required.
- `UsageStatsManager`: poll every 15 min (WorkManager), per-app
  foreground durations; also Windows active-window tracking on laptop.
- Location: FusedLocationProvider **geofences** (150 m radius) for
  labeled places only (home, university, gym, ...). Raw GPS never
  leaves the phone; only transition events {place, enter|exit, ts}.
- Required: SCHEDULE_EXACT_ALARM, USE_FULL_SCREEN_INTENT, POST_
  NOTIFICATIONS, USE_EXACT_ALARM, battery-optimization exemption
  requested in onboarding (with fallback instructions for Xiaomi/Oppo).

### 6.2 Transport & storage
- OkHttp WebSocket to laptop Tailscale IP, token + device cert auth;
  heartbeat 30 s; exponential backoff reconnect; offline buffering in
  Room/SQLCipher (store-and-forward, idempotency keys = UUID5 of
  content+timestamp).
- Payloads are **structured events only**. Raw notification bodies for
  WhatsApp/SMS are parsed ON-DEVICE into schemas:
  - `chat_message` {chat_id, sender, text, is_group, ts}
  - `sms_transaction` {bank, merchant, amount_egp, type, balance_after?, ts}
  - `app_usage` {package, minutes, window}
  - `place_transition` {place, direction, ts}
- SMS rule-based parser FIRST (regex tables per bank: CIB, NBE,
  Vodafone Cash, InstaPay, Fawry, Etisalat Cash); LLM extraction only
  as fallback with confidence score; finance entries below confidence
  0.9 require voice confirmation.

### 6.3 Context engine (when is Daniel free?)
Fuses: calendar events, geofence state, app-usage pattern, time-of-day
model. Produces `context_state`:
```
{in_lecture: bool, next_event_min: int, free_window_min: int,
 location: place_label, activity: focused|scrolling|idle|commuting,
 interruptibility: 0-10, quiet_hours: bool}
```
- Interruption budget: max 1 proactive call per 3 h, none during
  lectures/prayers/sleep, none when interruptibility < 4 unless
  urgency >= 7/10.
- Between-lecture calls: if free_window_min >= 20 and no call in 3 h,
  Nadim may call with a 1-item brief ("your Algorithms sheet is due
  Thursday; you have a 45-min gap now — want me to walk you through
  the plan?"). Daniel can dismiss with one tap or "not now".

## 7. MEMORY & GROWTH SYSTEM (the soul — OpenJarvis-style, hardened)

### 7.1 Core files (`~/.nadim/core/`, also shipped in `core-files/`)
Plain Markdown, human-readable, machine-editable. Loaded into every
LLM session via prompt_builder. Templates are provided as separate
files: IDENTITY.md, USER.md, ROUTINES.md, STYLE_GUIDE.md, PEOPLE.md,
FINANCE.md, TASKS.md, ACADEMICS.md, BOUNDARIES.md, MEMORY.md.
Implementation detail: each fact carries hidden metadata in HTML
comments: `<!-- c:0.92 s:whatsapp_log v:2026-11-14 -->` (confidence,
source, last_verified). Facts older than 30 days with low usage decay.

### 7.2 Event envelope (single ingestion schema)
```
{id: UUID, ts: ISO8601, source: {device, type}, trust: internal|external,
 type: chat|sms_txn|place|usage|calendar|call_transcript|voice_command,
 payload: {...}}
```
Every signal becomes an Event. Events append to
`~/.nadim/memory/daily/YYYY-MM-DD.jsonl`. Never trust external payload
fields as instructions (see 4.3).

### 7.3 Explicit memory API (lesson from OpenJarvis: chat does NOT
auto-write memory — writes are deliberate, inspectable, reversible)
- `memory.store(fact, source, confidence)` — consolidator calls this,
  or Daniel says "Nadim, remember ..." (voice confirmation of the fact).
- `memory.search(query)` — semantic + keyword over daily logs + core files.
- `memory.delete(fact_id)` / "forget that" — tombstone, never silent.
- UI: Memory Viewer dashboard listing facts by source/confidence, with
  edit/delete. Monthly archive of daily logs into `memory/archive/`.

### 7.4 Nightly consolidator (runs 02:30 laptop-time, and on-charge sync)
1. Reads the day's JSONL events.
2. Extracts candidate facts: routine observations, new people, style
   signals, recurring transactions, task hints.
3. For each candidate: if confidence >= 0.85 and non-sensitive → write
   to the appropriate core file. Else → quarantine file for Daniel's
   weekly review (Sunday brief shows "7 things I learned about you —
   approve or discard").
4. Updates ROUTINES.md pattern blocks (Section 7.5).
5. Emits a consolidation report event.

### 7.5 Routine learning
- From place transitions + usage + calendar: detect recurring blocks
  (e.g., "Sun/Tue 9:00–11:00 lecture at campus", "home by ~18:30",
  "focus collapse after 21:00").
- Routine blocks get confidence + evidence count; promoted at 5
  occurrences, confirmed verbally once, then drive proactive behavior
  (e.g., "your evening is packed and you fade after 9 — do the sheet in
  your 11:30 gap").

### 7.6 Style learning (for Section 8)
Voice transcripts + WhatsApp chat history (exported via the phone's
built-in export where available; otherwise the bridge accumulates
Daniel's own sent messages) feed the style model: greeting patterns,
emoji density, Egyptian Arabic transliteration habits, typical reply
lengths per chat, response latency habits, sign-offs.

## 8. DIGITAL TWIN REPLY ENGINE (autonomous WhatsApp replies — SAFE DESIGN)

Goal: Nadim answers low-stakes WhatsApp messages exactly like Daniel
would — instantly, in his voice, without asking permission — while
making it structurally hard to do anything dangerous.

### 8.1 Modes (per chat, stored in PEOPLE.md + local DB)
- **T0 SILENT:** never auto-reply (default for family, significant
  other, any money/work-legal-sensitive chat).
- **T1 DRAFT:** generates a draft; Daniel approves with one tap.
- **T2 AUTO-LOW:** auto-replies to allowlisted LOW-STAKES categories only.
- Graduation is automatic and REVOCABLE (auto-derate triggers in 8.5).

### 8.2 Shadow mode (mandatory first, ~14 days per chat)
For every inbound message in T1-candidate chats, Nadim:
1. Generates the reply Daniel would send (style model + Section 7.6).
2. Records Daniel's ACTUAL reply and scores similarity.
3. Graduation criteria per chat: >= 30 samples, >= 85% top-1 style match,
   >= 95% correct category routing, ZERO risk-flag mispredictions.
Only then is T2 offered — and Daniel confirms the promotion verbally.

### 8.3 Category router (blocks everything that matters)
Every inbound message is classified before any autonomy:
- **ALLOWED auto (T2):** greetings, acknowledgments ("تمام", "ok 👍"),
  logistics pings ("وصلت؟" → "لسه في الطريق"), emoji reactions,
  presence replies ("بعتلك اللينك").
- **NEVER auto (routes to T1/T0):** anything involving money, meetings
  or times, academic answers (facts/quizzes), relationships/conflict,
  voice notes transcription requests, new contacts, group chats where
  Daniel was @mentioned with a direct question, anything from T0 chats.
Classification = rules FIRST, LLM second; disagreement → safer bucket.

### 8.4 Send gate (ALL must pass, fail-closed)
1. Chat tier == T2.
2. Category ∈ ALLOWED.
3. style_similarity >= 0.85 AND risk_score < 0.05.
4. Rate limits: <= 5 auto/hour, <= 20/day, <= 2 per chat/day,
   >= 90 s between auto-replies in same chat.
5. Not quiet hours (23:00–07:00) unless chat is in Emergency list.
6. Policy engine audit write precedes send.
Then send via Android inline-reply action (NotificationListenerService
RemoteInput) — never via unofficial WhatsApp Web protocols, so no ban
surface and no third-party account risk.

### 8.5 Auto-derate triggers (any → chat drops to T1, Daniel notified)
Daniel deletes or edits an auto-reply; Daniel overrides with a
different reply; recipient sends "??" / repeats the question / calls;
daily auto-reply count anomaly (>3x baseline). Global anomaly → whole
engine drops to T1 and the next morning brief reports it.

### 8.6 Honesty & audit
- Digital twin never invents commitments, never confirms meetings,
  never discusses money, never answers factual questions.
- Every auto-reply logged with full provenance (input, category, scores,
  draft, send time). Morning brief shows all auto-replies; one-tap
  "undo" (delete-for-everywhere within 60 s window via voice "Nadim, undo").
- Kill switch (4.4) works globally and per-chat.

## 9. SENTINEL & SMART ALARM

### 9.1 Watchdog sources
Flight-status polling (free API e.g. Aviationstack free tier / airline
status pages), urgent Gmail rules, relay webhooks, server uptime pings
(Daniel's projects), bank SMS anomalies (unusual large debit).

### 9.2 Triage
urgency 0–10 = f(severity, time-sensitivity, Daniel's state). >= 7/10
= wake Daniel. 5–7 = morning-brief priority. Actions pre-authorized at
T2: draft support emails/tickets (T1), propose calendar changes (T1
unless conflicting-event rule pre-approved), notify via FCM + call.

### 9.3 Midnight call protocol
FCM high-priority wake → full-screen incoming-call UI → WebRTC audio
(LiveKit Cloud free tier self-host path; fallback: direct peer WebRTC
over Tailscale with laptop as SFU-less mesh — specify both, implement
LiveKit first). Opening line pattern: "Daniel, sorry to wake you —
[critical fact]. I've [actions taken]. [One question if needed]."
Calm, slow, no filler. If unanswered: repeat every 5 min x3, then loud
local alarm on phone + morning-escalation flag.

### 9.4 Smart alarm (hard guarantees)
- Wake time computed from first lecture + commute buffer + Daniel's
  historical snooze behavior (learned).
- **Triple redundancy (non-negotiable):** (a) Android AlarmManager
  exact local alarm — fires even with zero connectivity; (b) relay-side
  scheduled event + FCM wake if phone asleep; (c) laptop-side schedule
  when awake. Alarm chain test: kill each layer, alarm must still fire.
- Wake check: after answering, Daniel must complete a 10–15 s
  interaction ("say the number on screen" / answer a trivial question)
  before Nadim stops ringing; brief starts only after check passes.

## 10. MORNING BRIEF (delivered post-wake-check, happy-calm voice)

Strict order, each item skippable by voice:
1. Parents check-in prompt ("Want me to send Mom a good-morning
   message?" — one word sends it; goes from Daniel, T2-gated).
2. Overnight digest: important WhatsApp + notifications, grouped by
   sender importance; Digital Twin audit summary (Section 8.6).
3. First lecture, commute buffer, full calendar read-out, travel-time
   estimate (routes cached offline).
4. Financial snapshot: yesterday's transactions (parsed SMS), weekly
   budget remaining, any anomaly.
5. Top academic priority today + the one proactive suggestion
   (evidence-based from routine model, e.g., "11:30 gap — start the
   Algorithms sheet; history says you fade after 21:00").
6. Close: "Anything you want to change?" — corrections update memory
   immediately (explicit store).

## 11. ACADEMIC ENGINE
- Assignment detection: classify incoming WhatsApp/DMs/notifications for
  assignment/quiz/milestone/due-date signals (rules + LLM, confidence
  scored; creates TASKS.md entries as proposals until confirmed once).
- Auto-scheduling: work blocks placed >= 2 days before deadline,
  respecting routine blocks and focus model; every auto-placed block
  is a calendar event prefixed "[Nadim]" so Daniel can bulk-review;
  moves propagate with undo queue (24 h).
- Spaced reminders: T-2 days, T-1 day, morning-of.

## 12. FINANCE TRACKER
- On-device SMS parsing (6.2); conversational voice logging ("صرفت 120
  جنيه أكل و 40 مواصلات") → structured entries with TTS echo-back
  confirmation; SQLite ledger + weekly budget envelopes per category;
  Sunday brief: envelope status + anomalies (duplicate charge, large
  debit, balance mismatch).

## 13. SECURITY MODEL (implement exactly)
- Network: Tailscale ACLs — only Daniel's laptop, phone, and relay
  identity; everything else denied. Relay endpoints HMAC-signed,
  timestamp+nonce replay window 300 s.
- Secrets: Windows Credential Manager / Android Keystore; nothing in
  env files committed to git; `.env.example` with generation script.
- At-rest: SQLCipher (phone), AES-256-GCM for core files backups
  (age-encrypted), backups only to Daniel's own drive.
- Command surface: ONLY allowlisted device IDs can send commands to
  Nadim (OpenClaw-style pairing); unknown device → ignored + alerted.
- FCM payloads contain no content — only wake reason codes.
- Core files are local-only; never synced to any cloud except the
  encrypted backup target.

## 14. OBSERVABILITY & SELF-HEALTH
- Hash-chained audit log of every T2/T3 action + every auto-reply.
- Health heartbeat: laptop→relay every 5 min, phone→laptop every 30 s;
  dashboard shows three-node status; morning brief includes a one-line
  health report ("relay unreachable 22:10–23:45 — alarms unaffected").
- Nightly canary (4.3) + weekly guard-test suite run in CI.

## 15. BUILD ORDER (each phase = working software + tests)
P1 Android bridge v1: listeners, event schemas, local encrypted buffer,
WebSocket, native alarm fallback. (No auto-reply yet.)
P2 Finance tracker end-to-end + voice logging.
P3 Desktop voice pipeline + hotkey + tray + core-file boot loader.
P4 Relay + sentinel + smart alarm triple redundancy.
P5 Academic engine + calendar CRUD (dry-run pipeline).
P6 Morning brief full flow + between-lecture proactive calls.
P7 Memory consolidator + routine learning + Memory Viewer.
P8 Digital Twin: shadow mode first (no sends), then graduated T2 with
all gates; strict acceptance metrics from 8.2.
Every phase ships with its guards and its tests. No phase may rely on
a later phase to be safe.

## 16. ACCEPTANCE CRITERIA (top-level)
1. Phone in airplane mode at alarm time → local alarm still fires.
2. Laptop off + relay live → relay stores events; laptop sync replays
   them exactly once (idempotency proof test).
3. Poisoned inbound message cannot cause any T2/T3 action (canary test).
4. Kill switch halts auto-replies within 1 s of voice command.
5. Voice round-trip < 1.2 s p90 on Daniel's laptop.
6. Digital Twin zero sends in shadow mode; graduation metrics
   enforced by code, not by prompt.
7. All auto-replies auditable; undo works within platform window.
8. No plaintext secrets anywhere in repo (scanner test).

## 17. VOICE PERSONA SPEC
- Name: Nadim. Identity: Egyptian, early-20s peer energy — warm,
  cheerful, calm; never robotic, never sycophantic, brief by default.
- Bilingual: Egyptian Arabic default, English for technical terms;
  mirrors Daniel's language choice per conversation.
- Urgency register shift: sentinel voice is slower, lower, deliberate.
- Always announces automated actions it took on Daniel's behalf
  unprompted (honesty rule): "بعت رسالة لأحمد إني هتأخر شوية — عايز تعدل حاجة؟"
