package com.hwhealth.forwarder

import org.json.JSONObject
import org.junit.Assert.assertEquals
import org.junit.Test

class PayloadTest {
    @Test
    fun toJson_containsAllFields() {
        val p = Payload(
            device = "huawei-watch-gt4",
            collectedAt = 123,
            day = "2026-08-11",
            status = "ok",
            metrics = listOf(
                Metric("steps", 1, 2, 100, "count"),
                Metric("sleep", 3, 4, 3600000, "ms"),
            ),
        )
        val o = JSONObject(p.toJson())
        assertEquals("huawei-watch-gt4", o.getString("device"))
        assertEquals(123L, o.getLong("collectedAt"))
        assertEquals("ok", o.getString("status"))
        assertEquals(2, o.getJSONArray("metrics").length())
        assertEquals("sleep", o.getJSONArray("metrics").getJSONObject(1).getString("type"))
        assertEquals(3600000L, o.getJSONArray("metrics").getJSONObject(1).getLong("value"))
    }

    @Test
    fun toJson_emptyMetrics() {
        val p = Payload("d", 1, "2026-08-11", "no_permission", emptyList())
        val o = JSONObject(p.toJson())
        assertEquals(0, o.getJSONArray("metrics").length())
    }
}
