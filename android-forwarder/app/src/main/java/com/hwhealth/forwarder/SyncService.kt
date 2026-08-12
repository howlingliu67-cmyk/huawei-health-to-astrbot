package com.hwhealth.forwarder

import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.Service
import android.content.Context
import android.content.Intent
import android.content.pm.ServiceInfo
import android.os.Build
import android.os.IBinder
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.cancel
import kotlinx.coroutines.delay
import kotlinx.coroutines.isActive
import kotlinx.coroutines.launch

class SyncService : Service() {
    private val scope = CoroutineScope(SupervisorJob() + Dispatchers.Main)
    private var loopStarted = false

    override fun onCreate() {
        super.onCreate()
        createChannel()
    }

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        val n: Notification = Notification.Builder(this, Config.CHANNEL_ID)
            .setContentTitle("华为健康转发器")
            .setContentText("每 10 分钟同步一次健康数据")
            .setSmallIcon(android.R.drawable.stat_notify_sync)
            .setOngoing(true)
            .build()
        if (Build.VERSION.SDK_INT >= 29) {
            startForeground(1, n, ServiceInfo.FOREGROUND_SERVICE_TYPE_SPECIAL_USE)
        } else {
            startForeground(1, n)
        }

        if (intent?.getBooleanExtra(EXTRA_RUN_ONCE, false) == true) {
            scope.launch { runSync() }
        } else if (!loopStarted) {
            loopStarted = true
            scope.launch {
                while (isActive) {
                    runSync()
                    delay(Config.SYNC_INTERVAL_MS)
                }
            }
        }
        return START_STICKY
    }

    private suspend fun runSync() {
        try {
            val reader = HealthReader(this)
            val payload = reader.read()
            Reporter(this).report(payload)
            updateNotification()
        } catch (e: Exception) {
            android.util.Log.e("SyncService", "sync failed", e)
        }
    }

    private fun updateNotification() {
        val text = if (ConnectionStatus.connected) {
            "已连接：${ConnectionStatus.server}"
        } else {
            "未连接：${ConnectionStatus.lastError}"
        }
        val nm = getSystemService(Context.NOTIFICATION_SERVICE) as NotificationManager
        nm.notify(
            1,
            Notification.Builder(this, Config.CHANNEL_ID)
                .setContentTitle("华为健康转发器")
                .setContentText(text)
                .setSmallIcon(android.R.drawable.stat_notify_sync)
                .setOngoing(true)
                .build(),
        )
    }

    private fun createChannel() {
        val nm = getSystemService(Context.NOTIFICATION_SERVICE) as NotificationManager
        nm.createNotificationChannel(
            NotificationChannel(Config.CHANNEL_ID, "同步", NotificationManager.IMPORTANCE_LOW)
        )
    }

    override fun onDestroy() {
        scope.cancel()
        super.onDestroy()
    }

    override fun onBind(intent: Intent?): IBinder? = null

    companion object {
        const val EXTRA_RUN_ONCE = "run_once"

        fun start(context: Context, runOnce: Boolean = false) {
            val i = Intent(context, SyncService::class.java).putExtra(EXTRA_RUN_ONCE, runOnce)
            context.startForegroundService(i)
        }
    }
}
