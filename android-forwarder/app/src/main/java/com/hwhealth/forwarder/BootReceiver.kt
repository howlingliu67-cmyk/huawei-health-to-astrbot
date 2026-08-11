package com.hwhealth.forwarder

import android.app.AlarmManager
import android.app.PendingIntent
import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.util.Log

class BootReceiver : BroadcastReceiver() {
    override fun onReceive(context: Context, intent: Intent) {
        when (intent.action) {
            Intent.ACTION_BOOT_COMPLETED -> {
                try {
                    SyncService.start(context)
                } catch (e: Exception) {
                    Log.w(TAG, "boot start failed, schedule retry: ${e.message}")
                    scheduleRetry(context)
                }
            }
            ACTION_RETRY_START -> {
                try {
                    SyncService.start(context)
                } catch (e: Exception) {
                    Log.w(TAG, "retry start failed: ${e.message}")
                }
            }
        }
    }

    private fun scheduleRetry(context: Context) {
        val am = context.getSystemService(Context.ALARM_SERVICE) as AlarmManager
        val pi = PendingIntent.getBroadcast(
            context,
            0,
            Intent(context, BootReceiver::class.java).setAction(ACTION_RETRY_START),
            PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE,
        )
        am.set(AlarmManager.RTC_WAKEUP, System.currentTimeMillis() + 20_000, pi)
    }

    private companion object {
        const val TAG = "HealthForwarder"
        const val ACTION_RETRY_START = "com.hwhealth.forwarder.RETRY_START"
    }
}
