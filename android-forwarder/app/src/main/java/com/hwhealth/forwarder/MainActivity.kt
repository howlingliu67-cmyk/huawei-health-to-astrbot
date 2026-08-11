package com.hwhealth.forwarder

import android.os.Bundle
import android.util.Log
import android.widget.Button
import android.widget.TextView
import androidx.activity.result.contract.ActivityResultContracts
import androidx.appcompat.app.AppCompatActivity
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch

class MainActivity : AppCompatActivity() {
    private lateinit var status: TextView

    private val permissionLauncher = registerForActivityResult(
        ActivityResultContracts.RequestMultiplePermissions()
    ) { result ->
        Log.i(TAG, "permission result: $result")
        if (HealthReader.REQUIRED_PERMISSIONS.all { result[it] == true }) {
            Log.i(TAG, "permission ok, starting sync")
            startSync()
        } else {
            Log.w(TAG, "permission missing: ${HealthReader.REQUIRED_PERMISSIONS.filter { result[it] != true }}")
            status.text = "未获得授权，同步未启动。"
        }
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        CrashLog.install(this)
        setContentView(R.layout.activity_main)
        status = findViewById(R.id.status)
        findViewById<Button>(R.id.btn_start).setOnClickListener { authorizeAndStart() }
        // 已授权时打开 App 自动启动同步，无需点击
        if (HealthReader.REQUIRED_PERMISSIONS.all { granted(it) }) {
            Log.i(TAG, "auto start sync on open")
            startSync()
        }
    }

    private fun authorizeAndStart() {
        CoroutineScope(Dispatchers.Main).launch {
            try {
                if (HealthReader.REQUIRED_PERMISSIONS.all { granted(it) }) {
                    Log.i(TAG, "already granted, starting sync")
                    startSync()
                    return@launch
                }
                Log.i(TAG, "launching permission request")
                permissionLauncher.launch(HealthReader.REQUIRED_PERMISSIONS.toTypedArray())
            } catch (e: Exception) {
                Log.e(TAG, "authorize failed", e)
                status.text = "授权失败：${e.message}"
            }
        }
    }

    private fun startSync() {
        SyncService.start(this)
        status.text = "已启动，每 10 分钟同步一次。可回到桌面，服务会持续运行。"
    }

    private fun granted(permission: String): Boolean =
        checkSelfPermission(permission) == android.content.pm.PackageManager.PERMISSION_GRANTED

    private companion object {
        const val TAG = "HealthForwarder"
    }
}
