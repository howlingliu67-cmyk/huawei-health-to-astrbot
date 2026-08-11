import asyncio
import httpx

from .db import Db


class AstrBotClient:
    def __init__(self, base_url: str, api_key: str, umo: str, db: Db):
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.umo = umo
        self.db = db

    async def push(self, text: str, retries: int = 3) -> bool:
        body = {
            "umo": self.umo,
            "message": [{"type": "text", "text": text}],
        }
        for attempt in range(1, retries + 1):
            try:
                async with httpx.AsyncClient(timeout=15) as client:
                    r = await client.post(
                        f"{self.base_url}/api/v1/im/messages",
                        headers={"X-API-Key": self.api_key},
                        json=body,
                    )
                if r.status_code == 200:
                    self.db.log("push_ok", text[:120])
                    return True
                self.db.log("push_failed", f"http={r.status_code} {r.text[:120]}")
            except Exception as e:  # noqa: BLE001 - 网络异常统一重试
                self.db.log("push_error", str(e)[:200])
            if attempt < retries:
                await asyncio.sleep(attempt * 2)
        return False
