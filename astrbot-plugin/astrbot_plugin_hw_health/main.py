"""华为健康数据同步插件：接收上报入库，并在每次 LLM 请求前注入健康概况。"""

from __future__ import annotations

import asyncio
import subprocess
import sqlite3
import threading
import time
from datetime import datetime, timedelta
from pathlib import Path

import uvicorn
from fastapi import FastAPI, Header, HTTPException
from pydantic import BaseModel

from astrbot.api import logger
from astrbot.api.event import AstrMessageEvent, filter
from astrbot.api.star import Context, Star, StarTools
from astrbot.core.message.components import Plain
from astrbot.core.message.message_event_result import MessageChain
from astrbot.core.provider.provider import Provider

SCHEMA = """
CREATE TABLE IF NOT EXISTS metrics (
    metric TEXT NOT NULL,
    start_ts INTEGER NOT NULL,
    end_ts INTEGER NOT NULL,
    value REAL NOT NULL,
    unit TEXT,
    source TEXT,
    ingested_at INTEGER NOT NULL,
    UNIQUE(metric, start_ts, end_ts)
);
CREATE TABLE IF NOT EXISTS sync_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    run_ts INTEGER NOT NULL,
    status TEXT NOT NULL,
    detail TEXT
);
"""

# ---- LLM 请求注入：包装 Provider.text_chat（含子类覆盖），用户不可见 ----
_hw_plugin: "HwHealthPlugin | None" = None
_orig_methods: dict = {}  # (cls, name) -> 原始方法
_INJECT_TEMPLATE_DEFAULT = (
    "[当前健康状态,你可以根据当前的用户生理状态并参考你的人格和上下文"
    "来判断是否要在输出的提示词中进行个性化改动] {summary}"
)


def _inject_health(system_prompt: str | None) -> str:
    inst = _hw_plugin
    if inst is None or inst.conn is None:
        return system_prompt
    try:
        summary = inst._build_summary()
        if summary:
            inst._log("llm_inject", summary[:80])
            template = str(inst.config.get("inject_template", _INJECT_TEMPLATE_DEFAULT))
            return template.replace("{summary}", summary) + (system_prompt or "")
    except Exception:  # noqa: BLE001 - 注入失败不影响正常对话
        pass
    return system_prompt


def _resolve_orig(self, name: str):
    for cls in type(self).__mro__:
        if (cls, name) in _orig_methods:
            return _orig_methods[(cls, name)]
    return getattr(Provider, name)


async def _patched_text_chat(self, *args, **kwargs):
    kwargs["system_prompt"] = _inject_health(kwargs.get("system_prompt"))
    return await _resolve_orig(self, "text_chat")(self, *args, **kwargs)


async def _patched_text_chat_stream(self, *args, **kwargs):
    kwargs["system_prompt"] = _inject_health(kwargs.get("system_prompt"))
    async for item in _resolve_orig(self, "text_chat_stream")(self, *args, **kwargs):
        yield item


def _patch_class(cls, name: str) -> None:
    if (cls, name) in _orig_methods:
        return
    _orig_methods[(cls, name)] = cls.__dict__[name]
    setattr(cls, name, _patched_text_chat if name == "text_chat" else _patched_text_chat_stream)


def _restore_patches() -> None:
    for (cls, name), orig in _orig_methods.items():
        try:
            setattr(cls, name, orig)
        except Exception:  # noqa: BLE001
            pass
    _orig_methods.clear()


class Metric(BaseModel):
    type: str
    startTs: int
    endTs: int
    value: float
    unit: str | None = None


class Payload(BaseModel):
    device: str
    collectedAt: int
    day: str
    status: str = "ok"
    metrics: list[Metric] = []


class HwHealthPlugin(Star):
    def __init__(self, context: Context, config) -> None:
        super().__init__(context)
        self.config = config
        self.data_dir = StarTools.get_data_dir("astrbot_plugin_hw_health")
        self.conn: sqlite3.Connection | None = None
        self._lock = threading.Lock()
        self._server_task: asyncio.Task | None = None

    async def initialize(self) -> None:
        self.conn = sqlite3.connect(self.data_dir / "sync.db", check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA journal_mode=WAL")
        self.conn.executescript(SCHEMA)
        self.conn.commit()

        port = int(self.config.get("port", 19812))
        server = uvicorn.Server(
            uvicorn.Config(self._build_app(), host="0.0.0.0", port=port, log_level="warning")
        )
        self._server_task = asyncio.create_task(server.serve())

        # 包装 Provider（基类 + 覆盖了 text_chat 的子类），双向请求都携带健康概况
        from astrbot.core.provider.sources.anthropic_source import ProviderAnthropic
        from astrbot.core.provider.sources.gemini_source import ProviderGoogleGenAI
        from astrbot.core.provider.sources.openai_source import ProviderOpenAIOfficial

        global _hw_plugin
        _hw_plugin = self
        for cls in (Provider, ProviderOpenAIOfficial, ProviderGoogleGenAI, ProviderAnthropic):
            if "text_chat" in cls.__dict__:
                _patch_class(cls, "text_chat")
            if "text_chat_stream" in cls.__dict__:
                _patch_class(cls, "text_chat_stream")
        try:
            for inst in self.context.provider_manager.provider_insts:
                for name in ("text_chat", "text_chat_stream"):
                    if name in type(inst).__dict__:
                        _patch_class(type(inst), name)
        except Exception:  # noqa: BLE001
            pass
        logger.info(f"[hw_health] ingest listening on 0.0.0.0:{port}; LLM 注入已启用")
        self._notify_started()

    def _notify_started(self) -> None:
        """PC 启动成功后弹出系统通知（尽力而为，失败不影响运行）。"""
        try:
            script = Path(__file__).parent / "notify.ps1"
            subprocess.Popen(
                [
                    "powershell", "-NoProfile", "-ExecutionPolicy", "Bypass",
                    "-File", str(script),
                    "-Title", "华为健康同步",
                    "-Text", "华为健康同步服务已启动",
                ],
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
        except Exception:  # noqa: BLE001
            pass

    async def terminate(self) -> None:
        global _hw_plugin
        _restore_patches()
        _hw_plugin = None
        if self._server_task:
            self._server_task.cancel()
        if self.conn:
            self.conn.close()
            self.conn = None

    @filter.command("健康", alias={"health", "健康数据"})
    async def push_now(self, event: AstrMessageEvent):
        """立即向目标私聊推送最新健康摘要。"""
        umo = str(self.config.get("umo", "")).strip()
        if not umo:
            yield event.plain_result("未配置推送目标 umo")
            return
        text = self._build_summary()
        if not text:
            yield event.plain_result("暂无健康数据")
            return
        try:
            ok = await self.context.send_message(umo, MessageChain([Plain(text=text)]))
            self._log("manual_push_ok" if ok else "manual_push_failed", text[:120])
            yield event.plain_result("已推送：\n" + text if ok else "推送失败")
        except Exception as e:  # noqa: BLE001
            self._log("manual_push_error", str(e)[:200])
            yield event.plain_result(f"推送失败：{e}")

    @filter.command("全部健康", alias={"allhealth", "全部数据"})
    async def push_all(self, event: AstrMessageEvent):
        """向目标私聊推送 24 小时内的全部健康记录。"""
        umo = str(self.config.get("umo", "")).strip()
        if not umo:
            yield event.plain_result("未配置推送目标 umo")
            return
        cutoff = int((datetime.now().astimezone() - timedelta(hours=24)).timestamp() * 1000)
        rows = self._query(
            "SELECT metric, start_ts, end_ts, value, unit FROM metrics"
            " WHERE start_ts>=? ORDER BY start_ts",
            (cutoff,),
        )
        if not rows:
            yield event.plain_result("24 小时内暂无健康数据")
            return
        nap_max_ms = int(self.config.get("nap_max_ms", 2 * 60 * 60 * 1000))
        labels = {"steps": "步数", "heart_rate": "心率", "blood_oxygen": "血氧"}
        lines = ["【24小时健康数据】"]
        for r in rows:
            t = r["metric"]
            start = self._fmt_ts(r["start_ts"])
            end = self._fmt_ts(r["end_ts"])
            if t == "sleep":
                name = "小睡" if r["value"] < nap_max_ms else "睡眠"
                lines.append(f"{name}: {self._fmt_duration(r['value'])}（{start} - {end}）")
            else:
                v = int(r["value"]) if float(r["value"]).is_integer() else r["value"]
                unit = r["unit"] or ""
                lines.append(f"{labels.get(t, t)}: {v:,} {unit}（{start} - {end}）")
        text = "\n".join(lines)
        try:
            ok = await self.context.send_message(umo, MessageChain([Plain(text=text)]))
            self._log("manual_all_ok" if ok else "manual_all_failed", text[:120])
            yield event.plain_result("已推送全部健康数据" if ok else "推送失败")
        except Exception as e:  # noqa: BLE001
            self._log("manual_all_error", str(e)[:200])
            yield event.plain_result(f"推送失败：{e}")

    def _build_app(self) -> FastAPI:
        app = FastAPI(title="hw-health-ingest")

        @app.post("/api/ingest")
        async def ingest(payload: Payload, x_token: str = Header(default="")):
            if x_token != self.config.get("ingest_token", "CHANGE_ME"):
                raise HTTPException(status_code=401, detail="invalid token")
            inserted, skipped = self._ingest(payload.model_dump())
            return {"inserted": inserted, "skipped": skipped, "status": payload.status}

        return app

    def _ingest(self, payload: dict) -> tuple[int, int]:
        inserted = 0
        with self._lock:
            for m in payload.get("metrics", []):
                cur = self.conn.execute(
                    "INSERT OR IGNORE INTO metrics"
                    "(metric, start_ts, end_ts, value, unit, source, ingested_at)"
                    " VALUES (?,?,?,?,?,?,?)",
                    (
                        m["type"],
                        int(m["startTs"]),
                        int(m["endTs"]),
                        float(m["value"]),
                        m.get("unit"),
                        payload.get("device"),
                        int(time.time() * 1000),
                    ),
                )
                inserted += cur.rowcount
            self.conn.commit()
        self._log("ingest", f"device={payload.get('device')} status={payload.get('status')} "
                           f"inserted={inserted}")
        return inserted, len(payload.get("metrics", [])) - inserted

    def _log(self, status: str, detail: str) -> None:
        with self._lock:
            self.conn.execute(
                "INSERT INTO sync_log(run_ts, status, detail) VALUES (?,?,?)",
                (int(time.time() * 1000), status, detail),
            )
            self.conn.commit()

    def _query(self, sql: str, params: tuple = ()) -> list[sqlite3.Row]:
        with self._lock:
            return self.conn.execute(sql, params).fetchall()

    def _build_summary(self) -> str | None:
        now = datetime.now().astimezone()
        cutoff = int((now - timedelta(hours=24)).timestamp() * 1000)
        nap_max_ms = int(self.config.get("nap_max_ms", 2 * 60 * 60 * 1000))

        rows = self._query(
            "SELECT start_ts, end_ts, value FROM metrics"
            " WHERE metric='sleep' AND start_ts>=?",
            (cutoff,),
        )
        main_ms = sum(r["value"] for r in rows if r["value"] >= nap_max_ms)
        nap_ms = sum(r["value"] for r in rows if 0 < r["value"] < nap_max_ms)

        def latest(metric: str) -> float | None:
            rows = self._query(
                "SELECT value FROM metrics WHERE metric=?"
                " ORDER BY ingested_at DESC, end_ts DESC LIMIT 1",
                (metric,),
            )
            return rows[0]["value"] if rows else None

        parts = []
        steps = latest("steps")
        hr = latest("heart_rate")
        spo2 = latest("blood_oxygen")
        if steps is not None:
            parts.append(f"步数 {int(steps):,}")
        if hr is not None:
            parts.append(f"心率 {int(hr)} bpm")
        if spo2 is not None:
            parts.append(f"血氧 {int(spo2)}%")
        if rows:
            parts.append(f"睡眠 {self._fmt_duration(main_ms)}")
            parts.append(f"小睡 {self._fmt_duration(nap_ms)}")
        if not parts:
            return None
        update = self._latest_update_ts()
        return f"最后更新 {update}，消息有15分钟误差 | " + " | ".join(parts)

    def _latest_update_ts(self) -> str:
        rows = self._query("SELECT MAX(ingested_at) m FROM metrics")
        if not rows or rows[0]["m"] is None:
            return "--:--"
        return datetime.fromtimestamp(rows[0]["m"] / 1000).strftime("%H:%M")

    @staticmethod
    def _fmt_duration(ms: float) -> str:
        total_min = max(0, int(ms // 60000))
        h, m = divmod(total_min, 60)
        return f"{h}h{m:02d}m" if h else f"{m}m"

    @staticmethod
    def _fmt_ts(ms: int) -> str:
        return datetime.fromtimestamp(ms / 1000).strftime("%m-%d %H:%M")
