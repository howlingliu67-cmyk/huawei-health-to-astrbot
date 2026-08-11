package com.hwhealth.forwarder

data class Metric(
    val type: String,
    val startTs: Long,
    val endTs: Long,
    val value: Long,
    val unit: String,
)

data class Payload(
    val device: String,
    val collectedAt: Long,
    val day: String,
    val status: String,
    val metrics: List<Metric>,
) {
    fun toJson(): String = buildString {
        append("{\"device\":\"").append(device)
            .append("\",\"collectedAt\":").append(collectedAt)
            .append(",\"day\":\"").append(day)
            .append("\",\"status\":\"").append(status)
            .append("\",\"metrics\":[")
        metrics.forEachIndexed { i, m ->
            if (i > 0) append(',')
            append("{\"type\":\"").append(m.type)
                .append("\",\"startTs\":").append(m.startTs)
                .append(",\"endTs\":").append(m.endTs)
                .append(",\"value\":").append(m.value)
                .append(",\"unit\":\"").append(m.unit)
                .append("\"}")
        }
        append("]}")
    }
}
