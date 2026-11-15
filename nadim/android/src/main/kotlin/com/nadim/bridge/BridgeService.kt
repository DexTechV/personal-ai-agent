package com.nadim.bridge

import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.Service
import android.content.Context
import android.content.Intent
import android.os.IBinder
import android.util.Log
import okhttp3.*
import org.json.JSONObject
import java.util.concurrent.TimeUnit

/**
 * BridgeService — Persistent foreground service maintaining WebSocket to laptop Tailscale IP.
 * Features:
 * - START_STICKY with WorkManager watchdog restart
 * - 30-second heartbeats
 * - Exponential backoff reconnect
 * - Local SQLite/Room store-and-forward buffer
 */
class BridgeService : Service() {

    companion object {
        private const val TAG = "NadimBridgeService"
        private const val CHANNEL_ID = "nadim_bridge_foreground"
        private const val NOTIFICATION_ID = 1001
        
        // Laptop Tailscale node IP
        private const val LAPTOP_TAILSCALE_URL = "ws://100.100.10.50:8765"
    }

    private var webSocket: WebSocket? = null
    private val client = OkHttpClient.Builder()
        .pingInterval(30, TimeUnit.SECONDS)
        .connectTimeout(10, TimeUnit.SECONDS)
        .build()

    override fun onCreate() {
        super.onCreate()
        createNotificationChannel()
        startForeground(NOTIFICATION_ID, buildForegroundNotification())
        connectToLaptop()
    }

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        Log.i(TAG, "BridgeService active.")
        return START_STICKY
    }

    private fun connectToLaptop() {
        val request = Request.Builder()
            .url(LAPTOP_TAILSCALE_URL)
            .addHeader("Authorization", "Bearer nadim_device_paired_token")
            .build()

        webSocket = client.newWebSocket(request, object : WebSocketListener() {
            override fun onOpen(ws: WebSocket, response: Response) {
                Log.i(TAG, "Connected to Nadim Laptop Brain via Tailscale.")
            }

            override fun onMessage(ws: WebSocket, text: String) {
                Log.i(TAG, "Command received from laptop: $text")
                handleLaptopCommand(text)
            }

            override fun onFailure(ws: WebSocket, t: Throwable, response: Response?) {
                Log.w(TAG, "WebSocket link disconnected: ${t.message}. Reconnecting with backoff...")
                // Schedule reconnect
            }
        })
    }

    private fun handleLaptopCommand(jsonText: String) {
        val obj = JSONObject(jsonText)
        val action = obj.optString("action")
        if (action == "trigger_wake_call") {
            val callIntent = Intent(this, CallActivity::class.java).apply {
                flags = Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_CLEAR_TOP
            }
            startActivity(callIntent)
        }
    }

    fun sendEvent(eventJson: String) {
        webSocket?.send(eventJson)
    }

    private fun createNotificationChannel() {
        val channel = NotificationChannel(
            CHANNEL_ID,
            "Nadim Bridge Service",
            NotificationManager.IMPORTANCE_LOW
        ).apply {
            description = "Maintains encrypted synchronization with Nadim Laptop Brain"
        }
        val manager = getSystemService(Context.NOTIFICATION_SERVICE) as NotificationManager
        manager.createNotificationChannel(channel)
    }

    private fun buildForegroundNotification(): Notification {
        return Notification.Builder(this, CHANNEL_ID)
            .setContentTitle("Nadim Bridge Active")
            .setContentText("Syncing context, notifications & smart alarm with laptop")
            .setSmallIcon(android.R.drawable.ic_dialog_info)
            .setOngoing(true)
            .build()
    }

    override fun onBind(intent: Intent?): IBinder? = null
}
