/**
 * relay/src/state.ts — Cloudflare Worker D1 & KV state interface (Section 3, 6.2).
 *
 * Provides queue storage for events and alarm schedules when Daniel's laptop is off.
 */

export interface Env {
  DB: D1Database;
  EVENT_QUEUE: KVNamespace;
  SHARED_HMAC_SECRET: string;
}

export interface QueuedEvent {
  id: string;
  type: string;
  source: string;
  timestamp: string;
  payload: Record<string, unknown>;
}

export interface AlarmRecord {
  id: string;
  wake_time_iso: string;
  status: "pending" | "fired" | "acknowledged";
  created_at: string;
}

export const D1_SCHEMA = `
CREATE TABLE IF NOT EXISTS queued_events (
  id TEXT PRIMARY KEY,
  type TEXT NOT NULL,
  source TEXT NOT NULL,
  payload_json TEXT NOT NULL,
  created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS alarm_schedules (
  id TEXT PRIMARY KEY,
  wake_time_iso TEXT NOT NULL,
  status TEXT DEFAULT 'pending',
  created_at TEXT NOT NULL
);
`;
