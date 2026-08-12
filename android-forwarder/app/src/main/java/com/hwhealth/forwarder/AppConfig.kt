package com.hwhealth.forwarder

import android.content.Context

/** App 内可编辑的 PC 连接配置（IP/端口/Token）。 */
object AppConfig {
    private const val PREFS = "hw_forwarder"
    const val DEFAULT_IP = "192.168.1.100"
    const val DEFAULT_PORT = "19812"
    const val DEFAULT_TOKEN = "CHANGE_ME"

    fun ip(c: Context) = prefs(c).getString("ip", DEFAULT_IP)!!
    fun port(c: Context) = prefs(c).getString("port", DEFAULT_PORT)!!
    fun token(c: Context) = prefs(c).getString("token", DEFAULT_TOKEN)!!
    fun serverUrl(c: Context) = "http://${ip(c)}:${port(c)}/api/ingest"

    fun save(c: Context, ip: String, port: String, token: String) {
        prefs(c).edit()
            .putString("ip", ip.trim())
            .putString("port", port.trim())
            .putString("token", token.trim())
            .apply()
    }

    private fun prefs(c: Context) =
        c.getSharedPreferences(PREFS, Context.MODE_PRIVATE)
}
