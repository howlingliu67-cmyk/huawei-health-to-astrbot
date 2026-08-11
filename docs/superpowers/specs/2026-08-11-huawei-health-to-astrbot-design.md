# 华为运动健康数据 → AstrBot 推送：设计文档

日期：2026-08-11　状态：待用户评审

## 1. 目标与非目标

把华为手表在"华为运动健康 App"中的 5 类数据（步数、心率、血氧、睡眠时长、小睡时长）每 10 分钟经手机转发器上报到 PC 服务，PC 服务入库后主动推送给 AstrBot（OpenAPI），由 AstrBot 发往已配置的 IM 平台。

非目标：体温、ECG/压力等扩展数据；Web UI；历史全量迁移；多用户；OpenClaw 接入（仅预留 MCP 出口）。

## 2. 决策记录

| 决策点 | 选择 | 理由 |
|---|---|---|
| 数据源链路 | 华为运动健康 → GoSync（免费）→ Health Connect → 自建 Android 转发器 | 免费、无需华为企业资质、数据在手机本地 |
| 目标平台 | AstrBot 优先（v4.27.2，本机已装） | 用户确认；OpenClaw 二期 |
| 数据范围 | 步数、心率、血氧、睡眠时长、小睡时长 | 用户确认；体温明确排除 |
| 获取频率 | 手机每 10 分钟读取并上报 | 用户要求 |
| 推送策略 | PC 每 10 分钟推送最新指标摘要（默认）；可改定时日报/异常告警 | 用户确认 |
| 技术栈 | Kotlin 转发器 + Python 3.12 / FastAPI / SQLite | 简洁优先；单一 PC 服务 |

## 3. 架构

```mermaid
flowchart LR
    W[华为手表] --> A[华为运动健康 App]
    A -->|GoSync 同步| H[Health Connect 手机本地]
    H -->|每10分钟读取| F[Android 转发器 App]
    F -->|同Wi-Fi HTTP POST| P[PC 服务 FastAPI+SQLite]
    P -->|主动推送| B[AstrBot OpenAPI]
    B --> IM[IM 平台]
    P -.预留.-> M[MCP 出口 → OpenClaw 二期]
```

方向：手机为客户端（主动 POST），PC 为服务端；手机无需开端口。

## 4. 组件设计

### 4.1 Android 转发器（Kotlin，最小 App）

- 职责：申请 Health Connect 读权限（步数、心率、血氧、睡眠），每 10 分钟（WorkManager）读取当日数据，聚合后 POST 到 PC。
- 接口：`POST {PC_URL}/api/ingest`
- 容错：断网时本地缓存，下次补传；无授权时上报 `status: "no_permission"`。
- 部署注意：侧载 APK；iQOO 电池优化中设为不限制后台；Health Connect 授权勿撤销。

### 4.2 PC 服务（sync-server，Python）

- `POST /api/ingest`：接收转发器数据，SQLite 增量入库（幂等去重）。
- 表结构：
  - `metrics(metric TEXT, start_ts INTEGER, end_ts INTEGER, value REAL, unit TEXT, source TEXT, ingested_at INTEGER, UNIQUE(metric, start_ts, end_ts))`
  - `sync_log(id INTEGER PRIMARY KEY, run_ts INTEGER, status TEXT, detail TEXT)`
- 推送模块：每 10 分钟聚合"最新指标摘要"，POST AstrBot `/api/v1/im/messages`（`X-API-Key`）。
- 配置：端口、AstrBot BaseURL、API Key、推送间隔、消息模板。

### 4.3 AstrBot（本机 v4.27.2）

- 已确认支持 OpenAPI v1（v4.18+ 引入）。需要：开启 OpenAPI、创建 API Key（scope 含 im）。
- 推送目标：`/api/v1/im/messages`；具体消息目标字段以实现时对照 v4.27.2 OpenAPI schema 为准。

### 4.4 通信与网络（国内网络）

- 默认：手机与 PC 连同一路由器（局域网），转发器 `POST http://<PC局域网IP>:8000/api/ingest`；PC 服务监听 `0.0.0.0`，Windows 防火墙放行该端口。局域网流量不经过公网，国内网络无影响。
- 兜底：手机不在家/无网时转发器本地缓存，回到 Wi-Fi 后补传（按 UNIQUE 键幂等）。
- 跨网（可选，二期）：Tailscale 组虚拟局域网（手机+PC 各装 App，免公网 IP、免备案、自带加密）；或 frp/WireGuard（需一台公网服务器）。不推荐把 PC 服务直接暴露公网（家庭宽带多无公网 IP，且有安全风险）。
- 国内注意事项：Health Connect 读写为手机本地行为，不依赖 Google 云；GoSync 面向华为生态、国内可用；构建期依赖使用国内镜像（PyPI 清华/阿里、Maven 阿里云）；PC → AstrBot 走 localhost，无外网依赖。
- 安全：MVP 局域网内 HTTP + 简单 token（请求头校验）即可；跨网走 Tailscale 自带加密，不额外做 TLS。

## 5. 接口契约

转发器 → PC：

```json
{
  "device": "huawei-watch-gt",
  "collectedAt": 1789023600000,
  "day": "2026-08-11",
  "status": "ok",
  "metrics": [
    {"type": "steps", "startTs": 1789023600000, "endTs": 1789023600000, "value": 8432, "unit": "count"}
  ]
}
```

PC → AstrBot：`POST /api/v1/im/messages`，Header `X-API-Key`，请求体按 OpenAPI schema（字段含消息内容与目标会话）。默认消息模板：

```
[10:00] 步数 8,432 | 心率 72 bpm | 血氧 98% | 睡眠 7h12m | 小睡 25m
```

## 6. 错误处理与降级

- 转发器断网：本地缓存，下一轮补传同一日数据（按 UNIQUE 键幂等）。
- PC 推送 AstrBot 失败：重试 3 次并写 `sync_log`；连续失败则静默跳过（避免刷屏），恢复后补推摘要。
- Health Connect 无授权/无数据：转发器上报状态，PC 记录但不推送。
- 重复数据：SQLite UNIQUE 约束 + 幂等处理。

## 7. 测试与验证

- 转发器：聚合逻辑单测；真机联调（Health Connect 数据非空、POST 成功）。
- PC：解析/去重/推送单测；端到端验证一次真实 ingest → SQLite 行数 +1 → AstrBot 收到消息。
- 待实测风险：小睡是否以独立记录出现在 Health Connect（可能并入睡眠会话）；GoSync 的睡眠粒度（可能只有总时长）；iQOO 后台限制。

## 8. 开发顺序（每步带验证）

1. 手机侧准备：装 Health Connect + GoSync，绑定华为账号 → 验证：Health Connect 中 5 类数据可见、非空。
2. 转发器 MVP：读当日数据 + POST → 验证：PC 收到 JSON。
3. PC 服务：ingest + SQLite → 验证：重复上报不产生重复行。
4. AstrBot 推送：创建 API Key，调 `/api/v1/im/messages` → 验证：IM 收到消息。
5. 10 分钟调度与摘要模板 → 验证：连续 3 轮正常。
6. 收尾：iQOO 后台白名单、重试与日志、使用说明。

## 9. 风险清单

- GoSync 覆盖的小睡/睡眠粒度未实测（第 1 步优先验证）。
- 转发器需侧载安装；Health Connect 授权依赖 Google 服务（iQOO 内置 GMS，可用）。
- Health Connect 数据延迟取决于 GoSync 同步频率，10 分钟轮询可能读到略有滞后的数据。
- AstrBot 消息推送的具体目标字段需对照 v4.27.2 实际 schema 调整。

## 10. 实现记录（2026-08-11）

- 小睡已实测确认：在 Health Connect 中是独立睡眠记录。转发器按睡眠会话上报 `startTs/endTs`，PC 端以 `NAP_MAX_MS`（默认 2h，可配）区分主睡眠与小睡。
- Health Connect 客户端依赖实际坐标为 `androidx.health.connect:connect-client:1.1.0`（旧坐标 `androidx.health:health-connect-client` 已停更，最高 1.0.0-alpha03）；1.1.0 要求 compileSdk 36 + AGP 8.9.1+。
- 10 分钟调度采用前台服务（`specialUse` 类型）+ 协程循环，而非 WorkManager（其周期下限 15 分钟，不满足需求）。
- 权限请求使用 1.1.0 的 Activity Result 契约（`PermissionController.createRequestPermissionResultContract()`）。
- 血氧无聚合指标，转发器读取当日记录求平均。
- AstrBot v4.27.2 OpenAPI 实际端口以运行日志为准；`POST /api/v1/im/messages` 请求体为 `{"umo": ..., "message": [{"type":"text","text":...}]}`，Header `X-API-Key`。
- Windows 中文路径下 AGP JVM 单元测试无法加载测试类，需从 ASCII 联接路径运行测试（详见仓库 README）。

## 11. 插件化改造（2026-08-12）

- PC 侧改为 AstrBot 插件 `astrbot_plugin_hw_health`：在 AstrBot 进程内起 uvicorn 监听 `0.0.0.0:19812` 接收手机上报，SQLite 入库（`data/plugin_data/astrbot_plugin_hw_health/sync.db`），推送改用 AstrBot 内部 API（`context.send_message`），不再依赖 OpenAPI Key 与独立服务进程。
- 上报端口统一为 `19812`（手机端 Config.kt 与插件配置一致）。
- 原 `sync-server` 保留为备用方案（无 AstrBot 场景），插件方案验证后不再维护。
- 插件生命周期：`initialize()` 启动 uvicorn 任务与 10 分钟推送循环，`terminate()` 取消任务并关闭数据库。
