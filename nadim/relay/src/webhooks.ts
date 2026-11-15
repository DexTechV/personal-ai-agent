/**
 * relay/src/webhooks.ts — Webhook Ingestion Handlers (Section 9.1).
 *
 * Ingests external webhook signals:
 * - Airline / Flight cancellation alerts
 * - Server uptime ping failures (Daniel's projects)
 * - Pushes high-priority wake signals without containing sensitive user data
 */

import { Env, QueuedEvent } from "./state";

export async function handleFlightWebhook(request: Request, env: Env): Promise<Response> {
  try {
    const data = await request.json() as Record<string, unknown>;
    const eventId = `flight_${Date.now()}`;

    const event: QueuedEvent = {
      id: eventId,
      type: "flight_status_alert",
      source: "aviation_webhook",
      timestamp: new Date().toISOString(),
      payload: data,
    };

    // Store in KV queue
    await env.EVENT_QUEUE.put(eventId, JSON.stringify(event), { expirationTtl: 86400 });

    return new Response(JSON.stringify({ status: "queued", id: eventId }), {
      headers: { "Content-Type": "application/json" },
    });
  } catch (err) {
    return new Response(JSON.stringify({ error: "Malformed payload" }), { status: 400 });
  }
}

export async function handleUptimeWebhook(request: Request, env: Env): Promise<Response> {
  try {
    const data = await request.json() as Record<string, unknown>;
    const eventId = `uptime_${Date.now()}`;

    const event: QueuedEvent = {
      id: eventId,
      type: "server_uptime_alert",
      source: "uptime_robot",
      timestamp: new Date().toISOString(),
      payload: data,
    };

    await env.EVENT_QUEUE.put(eventId, JSON.stringify(event), { expirationTtl: 86400 });

    return new Response(JSON.stringify({ status: "queued", id: eventId }), {
      headers: { "Content-Type": "application/json" },
    });
  } catch (err) {
    return new Response(JSON.stringify({ error: "Malformed payload" }), { status: 400 });
  }
}
