package com.hwhealth.forwarder

import android.content.Context
import android.os.Process
import java.io.File

/** 崩溃时把堆栈写入外部文件（Android/data/.../files/crash.log），便于无 adb 时排查。 */
object CrashLog {
    fun install(context: Context) {
        val dir = context.getExternalFilesDir(null) ?: return
        Thread.setDefaultUncaughtExceptionHandler { _, e ->
            try {
                File(dir, "crash.log").writeText(
                    e.toString() + "\n" +
                        e.stackTrace.joinToString("\n") { "    at $it" }
                )
            } catch (_: Exception) {
                // 日志写不进去也继续终止，避免二次崩溃
            }
            Process.killProcess(Process.myPid())
        }
    }
}
