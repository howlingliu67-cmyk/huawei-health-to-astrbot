import asyncio
import logging

from .summary import build_summary

log = logging.getLogger("scheduler")


async def push_loop(app) -> None:
    """每 push_interval_seconds 推送一次最新指标摘要。"""
    s = app.state.settings
    while True:
        try:
            text = build_summary(app.state.db, s.nap_max_ms)
            if text and s.astrbot_api_key and s.astrbot_umo:
                ok = await app.state.astrbot.push(text)
                if not ok:
                    log.warning("push failed; will retry next cycle")
        except Exception as e:  # noqa: BLE001 - 调度循环不因单轮错误退出
            log.exception("push cycle error: %s", e)
        await asyncio.sleep(s.push_interval_seconds)
