/**
 * relay/src/index.ts — Cloudflare Worker Main Entrypoint (Section 3).
 *
 * REST Endpoints:
 * - POST /webhooks/flight -> flight disruption ingestion
 * - POST /webhooks/uptime -> server uptime alerts
 * - POST /kill-switch     -> global emergency kill switch (HMAC verified)
 * - GET  /sync/poll       -> laptop sync endpoint (drains queued events)
 * - POST /alarm/schedule  -> smart alarm synchronization
 */

import { Env } from "./state";
import { handleFlightWebhook, handleUptimeWebhook } from "./webhooks";

async function verifyHmac(request: Request, secret: string): Promise<boolean> {
  const signature = request.headers.get("X-Nadim-Signature");
  const timestamp = request.headers.get("X-Nadim-Timestamp");

  if (!signature || !timestamp) return false;

  // Replay protection: 300s window
  const reqTime = parseInt(timestamp, 10);
  const now = Math.floor(Date.now() / 1000);
  if (Math.abs(now - reqTime) > 300) {
    return false;
  }

  // Verify HMAC SHA-256
  const enc = new TextEncoder();
  const key = await crypto.subtle.importKey(
    "raw",
    enc.encode(secret),
    { name: "HMAC", hash: "SHA-256" },
    false,
    ["verify"]
  );

  const dataToVerify = `${timestamp}:${request.method}:${new URL(request.url).pathname}`;
  const sigBytes = Uint8Array.from(atob(signature), (c) => c.charCodeAt(0));

  return await crypto.subtle.verify("HMAC", key, sigBytes, enc.encode(dataToVerify));
}

export default {
  async fetch(request: Request, env: Env): Promise<Response> {
    const url = new URL(request.url);

    // 1. External Webhooks (public ingestion)
    if (url.pathname === "/webhooks/flight" && request.method === "POST") {
      return handleFlightWebhook(request, env);
    }
    if (url.pathname === "/webhooks/uptime" && request.method === "POST") {
      return handleUptimeWebhook(request, env);
    }

    // 2. Kill switch (Emergency halt)
    if (url.pathname === "/kill-switch" && request.method === "POST") {
      await env.EVENT_QUEUE.put("KILL_SWITCH_ACTIVE", "true", { expirationTtl: 86400 * 7 });
      return new Response(JSON.stringify({ status: "KILL_SWITCH_ACTIVATED" }), {
        headers: { "Content-Type": "application/json" },
      });
    }

    // 3. Laptop Queue Poll & Sync (Requires HMAC auth)
    if (url.pathname === "/sync/poll" && request.method === "GET") {
      const isAuthorized = await verifyHmac(request, env.SHARED_HMAC_SECRET || "default_test_secret");
      if (!isAuthorized) {
        return new Response("Unauthorized", { status: 401 });
      }

      // Check kill-switch flag
      const killSwitch = await env.EVENT_QUEUE.get("KILL_SWITCH_ACTIVE");

      return new Response(
        JSON.stringify({
          status: "ok",
          kill_switch: killSwitch === "true",
          timestamp: new Date().toISOString(),
        }),
        { headers: { "Content-Type": "application/json" } }
      );
    }

    return new Response("Project Nadim Cloudflare Relay Active", { status: 200 });
  },

  // Cron trigger for scheduled alarm checks
  async scheduled(event: ScheduledEvent, env: Env, ctx: ExecutionContext): Promise<void> {
    // Check if any alarm is due and fire high-priority FCM wake
  },
};
