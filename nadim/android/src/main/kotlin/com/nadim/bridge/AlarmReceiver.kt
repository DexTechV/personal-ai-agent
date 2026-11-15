package com.nadim.bridge

import android.app.KeyguardManager
import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.media.AudioAttributes
import android.media.RingtoneManager
import android.os.PowerManager
import android.util.Log

/**
 * AlarmReceiver — Fail-safe local alarm receiver.
 * Non-negotiable Triple Redundancy Layer 1:
 * Fires even if device is in airplane mode with 0 connectivity.
 */
class AlarmReceiver : BroadcastReceiver() {

    companion object {
        private const val TAG = "NadimAlarmReceiver"
    }

    override fun onReceive(context: Context, intent: Intent) {
        Log.i(TAG, "Exact local alarm triggered! Waking device...")

        // Acquire partial wake lock to turn on screen
        val powerManager = context.getSystemService(Context.POWER_SERVICE) as PowerManager
        val wakeLock = powerManager.newWakeLock(
            PowerManager.FULL_WAKE_LOCK or PowerManager.ACQUIRE_CAUSES_WAKEUP or PowerManager.ON_AFTER_RELEASE,
            "nadim:alarm_wake_lock"
        )
        wakeLock.acquire(3 * 60 * 1000L /* 3 minutes */)

        // Launch full-screen incoming wake call UI
        val callIntent = Intent(context, CallActivity::class.java).apply {
            flags = Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_CLEAR_TOP
            putExtra("is_smart_alarm", true)
        }
        context.startActivity(callIntent)

        // Play alarm ringtone
        try {
            val alertUri = RingtoneManager.getDefaultUri(RingtoneManager.TYPE_ALARM)
            val ringtone = RingtoneManager.getRingtone(context, alertUri)
            ringtone.audioAttributes = AudioAttributes.Builder()
                .setUsage(AudioAttributes.USAGE_ALARM)
                .setContentType(AudioAttributes.CONTENT_TYPE_SONIFICATION)
                .build()
            ringtone.play()
        } catch (e: Exception) {
            Log.e(TAG, "Error playing ringtone", e)
        }
    }
}
