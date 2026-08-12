package com.hwhealth.forwarder

import android.content.pm.PackageManager
import android.os.Bundle
import android.util.Log
import android.widget.Button
import android.widget.EditText
import android.widget.TextView
import androidx.activity.result.contract.ActivityResultContracts
import androidx.appcompat.app.AppCompatActivity
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.delay
import kotlinx.coroutines.isActive
import kotlinx.coroutines.launch

class MainActivity : AppCompatActivity() {
    private lateinit var status: TextView
    private lateinit var ipInput: EditText
    private lateinit var portInput: EditText
    private lateinit var tokenInput: EditText
    private val scope = CoroutineScope(Dispatchers.Main)
    private var statusJob: Job? = null

    private val permissionLauncher = registerForActivityResult(
        ActivityResultContracts.RequestMultiplePermissions()
    ) { result ->
        if (HealthReader.REQUIRED_PERMISSIONS.all { result[it] == true }) {
            startSync()
        } else {
            status.text = "未获得授权，同步未启动。"
        }
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        setContentView(R.layout.activity_main)
        status = findViewById(R.id.status)
        ipInput = findViewById(R.id.ip_input)
        portInput = findViewById(R.id.port_input)
        tokenInput = findViewById(R.id.token_input)
        ipInput.setText(AppConfig.ip(this))
        portInput.setText(AppConfig.port(this))
        tokenInput.setText(AppConfig.token(this))
        findViewById<Button>(R.id.btn_start).setOnClickListener { saveAndStart() }
        updateStatus()
    }

    override fun onResume() {
        super.onResume()
        statusJob = scope.launch {
            while (isActive) {
                updateStatus()
                delay(2000)
            }
        }
    }

    override fun onPause() {
        statusJob?.cancel()
        super.onPause()
    }

    private fun updateStatus() {
        val cs = ConnectionStatus
        status.text = if (cs.connected) {
            "已连接 PC：${cs.server}\n上次成功：${timeStr(cs.lastOkTs)}（每 16 分钟同步）"
        } else {
            "未连接 PC：${cs.lastError}\n目标：${AppConfig.serverUrl(this)}"
        }
    }

    private fun saveAndStart() {
        AppConfig.save(this, ipInput.text.toString(), portInput.text.toString(), tokenInput.text.toString())
        Log.i(TAG, "config saved, target=${AppConfig.serverUrl(this)}")
        if (HealthReader.REQUIRED_PERMISSIONS.all { granted(it) }) {
            startSync()
        } else {
            permissionLauncher.launch(HealthReader.REQUIRED_PERMISSIONS.toTypedArray())
        }
    }

    private fun startSync() {
        SyncService.start(this)
    }

    private fun granted(p: String) = checkSelfPermission(p) == PackageManager.PERMISSION_GRANTED

    private fun timeStr(ms: Long): String =
        if (ms > 0) SimpleDateFormat("HH:mm", Locale.getDefault()).format(Date(ms)) else "--:--"

    private companion object {
        const val TAG = "HealthForwarder"
    }
}
