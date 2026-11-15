package com.nadim.bridge

import android.app.Notification
import android.app.RemoteInput
import android.content.Intent
import android.os.Bundle
import android.service.notification.NotificationListenerService
import android.service.notification.StatusBarNotification
import android.util.Log
import org.json.JSONObject
import java.util.UUID

/**
 * NadimNotificationListener — Observes incoming WhatsApp messages and triggers safe inline replies.
 * Uses official Android NotificationListenerService and RemoteInput.
 * No unofficial WhatsApp Web APIs — zero ban risk.
 */
class NadimNotificationListener : NotificationListenerService() {

    companion object {
        private const val TAG = "NadimNotification"
        private const val WHATSAPP_PKG = "com.whatsapp"
        
        // Map of chat_id to cached reply action
        val activeReplyActions = mutableMapOf<String, Notification.Action>()
    }

    override fun onNotificationPosted(sbn: StatusBarNotification?) {
        sbn ?: return
        val pkg = sbn.packageName ?: return

        if (pkg != WHATSAPP_PKG) return

        val extras = sbn.notification.extras ?: return
        val title = extras.getString(Notification.EXTRA_TITLE) ?: ""
        val text = extras.getCharSequence(Notification.EXTRA_TEXT)?.toString() ?: ""

        if (text.isEmpty() || title.isEmpty()) return

        // Detect if group chat
        val isGroup = title.contains(":") || sbn.notification.category == Notification.CATEGORY_MESSAGE_GROUP

        // Extract RemoteInput action for inline-reply
        findQuickReplyAction(sbn.notification)?.let { action ->
            activeReplyActions[title] = action
        }

        // Build structured event (raw notification body stays local on phone)
        val eventObj = JSONObject().apply {
            put("id", UUID.randomUUID().toString())
            put("type", "chat_message")
            put("ts", System.currentTimeMillis())
            put("payload", JSONObject().apply {
                put("chat_id", title)
                put("sender", title)
                put("text", text)
                put("is_group", isGroup)
            })
        }

        Log.d(TAG, "Captured WhatsApp message from $title (isGroup: $isGroup)")
        
        // Forward to BridgeService
        val bridgeIntent = Intent(this, BridgeService::class.java).apply {
            putExtra("event_json", eventObj.toString())
        }
        startService(bridgeIntent)
    }

    private fun findQuickReplyAction(notification: Notification): Notification.Action? {
        val actions = notification.actions ?: return null
        for (action in actions) {
            val remoteInputs = action.remoteInputs ?: continue
            for (ri in remoteInputs) {
                if (ri.allowFreeFormInput) {
                    return action
                }
            }
        }
        return null
    }

    /**
     * Executes safe inline reply on behalf of Daniel
     */
    fun sendInlineReply(chatId: String, replyText: String): Boolean {
        val action = activeReplyActions[chatId] ?: return false
        val remoteInputs = action.remoteInputs ?: return false

        val bundle = Bundle()
        for (ri in remoteInputs) {
            bundle.putCharSequence(ri.resultKey, replyText)
        }

        val intent = Intent()
        RemoteInput.addResultsToIntent(remoteInputs, intent, bundle)

        return try {
            action.actionIntent.send(this, 0, intent)
            Log.i(TAG, "Sent inline reply to $chatId: $replyText")
            true
        } catch (e: Exception) {
            Log.e(TAG, "Failed sending inline reply to $chatId", e)
            false
        }
    }
}
