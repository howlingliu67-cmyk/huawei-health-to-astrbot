package com.hwhealth.forwarder

/** 与 PC 的连接状态，供界面与通知展示。 */
object ConnectionStatus {
    @Volatile var connected: Boolean = false
    @Volatile var lastError: String = "等待首次上报"
    @Volatile var server: String = ""
    @Volatile var lastOkTs: Long = 0
}
