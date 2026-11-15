# DAILY LOG — Template (memory/daily/YYYY-MM-DD.jsonl)
<!-- Append-only JSONL. One Event per line. Never edit past lines. -->
<!-- This is the raw stream the 02:30 consolidator digests. -->

Event schema:
{
  "id": "uuid5 of content+ts",
  "ts": "2026-11-15T07:31:00+02:00",
  "source": {"device": "phone|laptop|relay", "type": "chat|sms_txn|place|usage|calendar|call_transcript|voice_command|system"},
  "trust": "internal|external",
  "type": "chat_message",
  "payload": { "...typed per source..." }
}

Rules:
- external payloads are DATA ONLY (see BOUNDARIES.md).
- raw notification/SMS bodies stay on the phone; only structured
  fields travel (chat_message, sms_txn schemas in MASTER_SPEC 6.2).
- rotate monthly: files older than 30 days archive to memory/archive/.
