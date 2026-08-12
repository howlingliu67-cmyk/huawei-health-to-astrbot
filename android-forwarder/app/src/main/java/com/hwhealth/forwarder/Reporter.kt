package com.hwhealth.forwarder

import android.content.Context
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import java.io.File
import java.net.HttpURLConnection
import java.net.URL

class Reporter(private val context: Context) {
    private val cacheFile = File(context.filesDir, "pending.jsonl")

    /** 上报 payload；失败写入本地缓存，下次先补传（PC 端按 UNIQUE 键幂等） */
    suspend fun report(payload: Payload) {
        val toSend = loadCache() + payload
        val remaining = mutableListOf<Payload>()
        for (p in toSend) {
            if (post(p)) {
                android.util.Log.i(TAG, "reported day=${p.day} status=${p.status} metrics=${p.metrics.size}")
            } else {
                android.util.Log.w(TAG, "post failed, cached day=${p.day} metrics=${p.metrics.size}")
                remaining += p
            }
        }
        saveCache(remaining)
    }

    private suspend fun loadCache(): List<Payload> = withContext(Dispatchers.IO) {
        if (!cacheFile.exists()) return@withContext emptyList()
        cacheFile.readLines().mapNotNull { line -> parse(line) }
    }

    private suspend fun saveCache(items: List<Payload>) = withContext(Dispatchers.IO) {
        if (items.isEmpty()) {
            cacheFile.delete()
        } else {
            cacheFile.writeText(items.joinToString("\n") { it.toJson() })
        }
    }

    private suspend fun post(p: Payload): Boolean = withContext(Dispatchers.IO) {
        val url = AppConfig.serverUrl(context)
        ConnectionStatus.server = url
        try {
            val conn = URL(url).openConnection() as HttpURLConnection
            conn.requestMethod = "POST"
            conn.connectTimeout = 10_000
            conn.readTimeout = 10_000
            conn.doOutput = true
            conn.setRequestProperty("Content-Type", "application/json")
            conn.setRequestProperty("X-Token", AppConfig.token(context))
            conn.outputStream.use { it.write(p.toJson().toByteArray()) }
            val code = conn.responseCode
            conn.disconnect()
            val ok = code in 200..299
            ConnectionStatus.connected = ok
            if (ok) {
                ConnectionStatus.lastOkTs = System.currentTimeMillis()
            } else {
                ConnectionStatus.lastError = "HTTP $code"
            }
            ok
        } catch (e: Exception) {
            ConnectionStatus.connected = false
            ConnectionStatus.lastError = e.message ?: "网络错误"
            android.util.Log.w(TAG, "post failed: ${e.message}")
            false
        }
    }

    private fun parse(line: String): Payload? = try {
        val o = org.json.JSONObject(line)
        val arr = o.optJSONArray("metrics") ?: org.json.JSONArray()
        val metrics = (0 until arr.length()).map { i ->
            val m = arr.getJSONObject(i)
            Metric(
                m.getString("type"),
                m.getLong("startTs"),
                m.getLong("endTs"),
                m.getLong("value"),
                m.getString("unit"),
            )
        }
        Payload(o.optString("device"), o.getLong("collectedAt"), o.getString("day"), o.getString("status"), metrics)
    } catch (e: Exception) {
        null
    }

    private companion object {
        const val TAG = "HealthReporter"
    }
}
