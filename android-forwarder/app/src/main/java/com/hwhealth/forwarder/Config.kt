package com.hwhealth.forwarder

object Config {
    /** PC 服务地址，与 sync-server 配置保持一致 */
    const val SERVER_URL = "http://<PC局域网IP>:19812/api/ingest"
    /** 与 sync-server 配置的 ingest_token 保持一致 */
    const val TOKEN = "CHANGE_ME"
    const val DEVICE = "huawei-watch-gt4"
    const val SYNC_INTERVAL_MS = 16L * 60 * 1000
    const val CHANNEL_ID = "sync"
}
