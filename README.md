# 华为健康数据 → AstrBot

作者：QianNong

把华为 Watch GT4 的运动健康数据（步数、心率、血氧、睡眠、小睡）每 10 分钟从手机 Health Connect 读出，经手机转发器上报到 AstrBot 插件（SQLite 入库），插件定时把指标摘要推送到指定 IM 会话。

设计文档见 [docs/superpowers/specs/2026-08-11-huawei-health-to-astrbot-design.md](docs/superpowers/specs/2026-08-11-huawei-health-to-astrbot-design.md)。

## 仓库结构

- `android-forwarder/`：Kotlin 转发器（Health Connect 读取 + 前台服务每 10 分钟上报 + 断网缓存）
- `astrbot-plugin/astrbot_plugin_hw_health/`：AstrBot 插件（接收上报 + SQLite 幂等入库 + 定时推送摘要）
- `sync-server/`：备用独立服务（无 AstrBot 场景；插件方案验证后不再维护）

## 状态（2026-08-12）

- C 阶段（转发器）：代码完成，`assembleDebug` 构建出 `app-debug.apk`，单元测试通过；待真机安装验证。
- D 阶段（AstrBot 插件）：插件已实现并在 AstrBot venv 中自测通过（ingest 幂等 / 401 / 摘要 / 主动发送）；已装入 AstrBot `data/plugins/`，待面板启用。
- E 阶段：待真机联调、稳定性观察。

## Android 转发器

功能：申请 Health Connect 读取权限（步数/心率/血氧/睡眠），前台服务每 10 分钟读取当日数据并 POST 到 PC；断网时写入本地缓存 `pending.jsonl`，下次先补传（PC 端按 UNIQUE 键幂等）。睡眠按会话上报开始/截止时间，插件按阈值区分主睡眠与小睡。

### 构建

仓库路径含中文时，AGP 的 JVM 单元测试在中文路径下无法加载测试类。可建一个 ASCII 目录联接（例如 `C:\Users\<用户名>\dev\hwf-link`，指向仓库根），构建/测试从联接路径执行：

```powershell
cd <项目ASCII联接路径>\android-forwarder
$env:JAVA_HOME='<JDK 17 安装目录>'
.\gradlew.bat assembleDebug testDebugUnitTest
```

产物：`app\build\outputs\apk\debug\app-debug.apk`。wrapper 使用腾讯镜像的 Gradle 8.11.1；`local.properties` 需指向你的 Android SDK 目录（不入库）。

### 配置与安装

- 改服务器地址/token：[Config.kt](android-forwarder/app/src/main/java/com/hwhealth/forwarder/Config.kt)（`SERVER_URL` 为 `http://<PC局域网IP>:19812/api/ingest`、`TOKEN`），需与插件配置的 `ingest_token` 一致。
- 侧载安装 APK 到手机；首次打开点“授权并启动”，在 Health Connect 中允许全部权限。
- iQOO 设置：应用自启动、后台高耗电允许（手机管家），勿撤销 Health Connect 授权。

## AstrBot 插件（推荐）

插件已复制到 AstrBot 的 `core\data\plugins\astrbot_plugin_hw_health`。在管理面板“插件管理”中启用（或重启 AstrBot）后：

- 插件在 AstrBot 进程内监听 `0.0.0.0:19812`，手机直接 `POST http://<PC 局域网 IP>:19812/api/ingest`。
- 推送不需要 OpenAPI Key：插件用 AstrBot 内部 API（`context.send_message`）直接发消息。
- 数据入库在 `core\data\plugin_data\astrbot_plugin_hw_health\sync.db`。

### 插件配置（管理面板插件设置）

| 配置项 | 默认 | 说明 |
|---|---|---|
| `ingest_token` | `CHANGE_ME` | 与手机端 Config.kt 的 TOKEN 一致 |
| `port` | `19812` | 上报接收端口 |
| `umo` | 空 | 推送目标会话，如 `default:FriendMessage:123456789`；可向机器人发送 `/sid` 获取 |
| `push_interval_seconds` | `600` | 推送间隔（秒） |
| `nap_max_ms` | `7200000` | 睡眠会话时长小于该值记为小睡 |

### 防火墙（需管理员 PowerShell 执行一次）

```powershell
netsh advfirewall firewall add rule name="HWHealth Sync Server 19812" dir=in action=allow protocol=TCP localport=19812
```

## 接口契约

`POST http://<PC 局域网 IP>:19812/api/ingest`，Header `X-Token`。示例：

```json
{
  "device": "huawei-watch-gt4",
  "collectedAt": 1789023600000,
  "day": "2026-08-11",
  "status": "ok",
  "metrics": [
    {"type": "steps", "startTs": 1789020000000, "endTs": 1789023600000, "value": 8432, "unit": "count"},
    {"type": "heart_rate", "startTs": 1789020000000, "endTs": 1789023600000, "value": 72, "unit": "bpm"},
    {"type": "blood_oxygen", "startTs": 1789020000000, "endTs": 1789023600000, "value": 98, "unit": "percent"},
    {"type": "sleep", "startTs": 1788994800000, "endTs": 1789020000000, "value": 25200000, "unit": "ms"},
    {"type": "sleep", "startTs": 1789016400000, "endTs": 1789018200000, "value": 1800000, "unit": "ms"}
  ]
}
```

摘要示例：`[10:00] 步数 8,432 | 心率 72 bpm | 血氧 98% | 睡眠 7h00m | 小睡 30m`

## 已知事项

- 小睡已在 Health Connect 中确认为独立睡眠记录；转发器按会话上报起止时间，插件按 `nap_max_ms` 分类。
- 血氧为可选权限：部分 Health Connect 版本授权页不显示血氧，未授权时摘要不含血氧，不影响其余三类数据。
- 插件方案无需 AstrBot OpenAPI Key；只需在插件设置里填推送目标 `umo`。
- 待办：在 AstrBot 面板启用插件；真机安装转发器联调；iQOO 后台白名单。
- 待真机验证：Health Connect 实际数据形态、iQOO 后台存活、连续运行稳定性。
