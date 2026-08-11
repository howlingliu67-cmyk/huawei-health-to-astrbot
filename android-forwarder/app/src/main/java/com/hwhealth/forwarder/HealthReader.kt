package com.hwhealth.forwarder

import android.content.Context
import android.content.pm.PackageManager
import android.health.connect.AggregateRecordsRequest
import android.health.connect.HealthConnectException
import android.health.connect.HealthConnectManager
import android.health.connect.LocalTimeRangeFilter
import android.health.connect.ReadRecordsRequestUsingFilters
import android.health.connect.datatypes.HeartRateRecord
import android.health.connect.datatypes.OxygenSaturationRecord
import android.health.connect.datatypes.Record
import android.health.connect.datatypes.SleepSessionRecord
import android.health.connect.datatypes.StepsRecord
import android.os.OutcomeReceiver
import java.time.Instant
import java.time.LocalDateTime
import java.time.LocalDate
import java.time.ZoneId
import java.util.concurrent.Executor
import java.util.concurrent.Executors
import kotlin.coroutines.resume
import kotlin.coroutines.resumeWithException
import kotlin.math.roundToLong
import kotlinx.coroutines.suspendCancellableCoroutine

/**
 * 使用平台框架 API（android.health.connect）读取健康数据，不依赖客户端 SDK，
 * 避免较旧的 SDK 被 Health Connect 标记为“需要更新”而拒绝授权。
 */
class HealthReader(private val context: Context) {
    private val manager: HealthConnectManager =
        context.getSystemService(HealthConnectManager::class.java)
    private val executor: Executor = Executors.newSingleThreadExecutor()

    companion object {
        val REQUIRED_PERMISSIONS: Set<String> = setOf(
            "android.permission.health.READ_STEPS",
            "android.permission.health.READ_HEART_RATE",
            "android.permission.health.READ_SLEEP",
        )
        private const val TAG = "HealthReader"
    }

    private fun granted(permission: String): Boolean =
        context.checkSelfPermission(permission) == PackageManager.PERMISSION_GRANTED

    suspend fun read(): Payload {
        if (REQUIRED_PERMISSIONS.any { !granted(it) }) {
            android.util.Log.w(TAG, "read: missing required permissions")
            return Payload(Config.DEVICE, System.currentTimeMillis(), today(), "no_permission", emptyList())
        }

        val zone = ZoneId.systemDefault()
        val dayStart = LocalDate.now().atStartOfDay(zone).toInstant().toEpochMilli()
        val now = System.currentTimeMillis()
        val range = LocalTimeRangeFilter.Builder()
            .setStartTime(LocalDateTime.ofInstant(Instant.ofEpochMilli(dayStart), zone))
            .setEndTime(LocalDateTime.ofInstant(Instant.ofEpochMilli(now), zone))
            .build()
        val metrics = mutableListOf<Metric>()

        val steps = aggregate(StepsRecord.STEPS_COUNT_TOTAL, range)
        if (steps != null) {
            metrics += Metric("steps", dayStart, now, steps, "count")
        }

        val hr = aggregate(HeartRateRecord.BPM_AVG, range)
        if (hr != null) {
            metrics += Metric("heart_rate", dayStart, now, hr, "bpm")
        }

        // 血氧无聚合指标，取当日记录求平均；未授权则跳过
        if (granted("android.permission.health.READ_OXYGEN_SATURATION")) {
            try {
                val spo2Records = readRecords(
                    OxygenSaturationRecord::class.java,
                    range,
                ).take(1000)
                if (spo2Records.isNotEmpty()) {
                    val avg = spo2Records.map { it.percentage.value }.average().roundToLong()
                    metrics += Metric("blood_oxygen", dayStart, now, avg, "percent")
                }
            } catch (e: Exception) {
                android.util.Log.w(TAG, "blood_oxygen read failed: ${e.message}")
            }
        }

        val sessions = readRecords(SleepSessionRecord::class.java, range)
        for (s in sessions) {
            val dur = s.endTime.toEpochMilli() - s.startTime.toEpochMilli()
            if (dur <= 0) continue
            metrics += Metric(
                "sleep",
                s.startTime.toEpochMilli(),
                s.endTime.toEpochMilli(),
                dur,
                "ms",
            )
        }

        val payload = Payload(Config.DEVICE, now, today(), "ok", metrics)
        android.util.Log.i(TAG, "read: metrics=${metrics.map { it.type }}")
        return payload
    }

    private suspend fun <T : Record> readRecords(
        type: Class<T>,
        range: LocalTimeRangeFilter,
    ): List<T> {
        val request = ReadRecordsRequestUsingFilters.Builder(type)
            .setTimeRangeFilter(range)
            .build()
        return suspendCancellableCoroutine { cont ->
            manager.readRecords(
                request,
                executor,
                object : OutcomeReceiver<android.health.connect.ReadRecordsResponse<T>, HealthConnectException> {
                    override fun onResult(result: android.health.connect.ReadRecordsResponse<T>) {
                        cont.resume(result.records)
                    }

                    override fun onError(error: HealthConnectException) {
                        cont.resumeWithException(error)
                    }
                },
            )
        }
    }

    private suspend fun aggregate(
        type: android.health.connect.datatypes.AggregationType<Long>,
        range: LocalTimeRangeFilter,
    ): Long? {
        val request = AggregateRecordsRequest.Builder<Long>(range)
            .addAggregationType(type)
            .build()
        return suspendCancellableCoroutine { cont ->
            manager.aggregate(
                request,
                executor,
                object : OutcomeReceiver<android.health.connect.AggregateRecordsResponse<Long>, HealthConnectException> {
                    override fun onResult(result: android.health.connect.AggregateRecordsResponse<Long>) {
                        cont.resume(result.get(type))
                    }

                    override fun onError(error: HealthConnectException) {
                        cont.resumeWithException(error)
                    }
                },
            )
        }
    }

    private fun today(): String = LocalDate.now().toString()
}
