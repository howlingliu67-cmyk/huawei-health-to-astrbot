# 华为健康数据同步插件

接收手机转发器（`android-forwarder`）每 10 分钟上报的步数/心率/血氧/睡眠数据，SQLite 幂等入库（`data/plugin_data/astrbot_plugin_hw_health/sync.db`）。

插件加载后会自动包装 AstrBot 的 LLM 请求：**每次对话（用户发消息或 Bot 主动发消息）都会在 system prompt 前自动注入当前健康概况**，格式为 `最后更新 HH:MM，消息有15分钟误差 | 步数 … | 心率 … | …`，用户侧不可见。数据以库中最新入库时间为准。

## 安装

把 `astrbot_plugin_hw_health` 目录复制到 AstrBot 的 `data/plugins/` 下，然后在管理面板“插件管理”中启用（或重启 AstrBot）。

## 配置（管理面板插件设置）

- `ingest_token`：上报鉴权 Token，需与手机端一致（默认 `CHANGE_ME`，部署时自行修改）。
- `port`：上报接收端口（默认 `19812`）。
- `umo`：推送目标会话，如 `default:FriendMessage:123456789`；可向机器人发送 `/sid` 获取。
- `nap_max_ms`：小睡判定阈值（默认 2 小时）。
- `inject_template`：注入提示词文案模板（默认：让模型结合健康状态、人格与上下文判断是否做个性化改动），`{summary}` 会被替换为健康摘要，可自定义措辞。

## 数据流

手机 → `POST http://<PC 局域网 IP>:19812/api/ingest`（Header `X-Token`）→ 插件入库 → 每次 LLM 请求自动注入健康概况。

无需 AstrBot OpenAPI Key：插件直接在 AstrBot 进程内发送消息。

命令查询（保留）：
- `/健康`：立即向目标私聊推送最新摘要。
- `/全部健康`：推送 24 小时内的全部健康记录。
