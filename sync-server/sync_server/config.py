import os
from dataclasses import dataclass


def _env_int(name: str, default: int) -> int:
    try:
        return int(os.environ.get(name, default))
    except ValueError:
        return default


@dataclass
class Settings:
    host: str = os.environ.get("HOST", "0.0.0.0")
    port: int = _env_int("PORT", 8000)
    ingest_token: str = os.environ.get("INGEST_TOKEN", "CHANGE_ME")
    db_path: str = os.environ.get("DB_PATH", "sync.db")
    astrbot_base_url: str = os.environ.get("ASTRBOT_BASE_URL", "http://127.0.0.1:<端口>")
    astrbot_api_key: str = os.environ.get("ASTRBOT_API_KEY", "")
    astrbot_umo: str = os.environ.get("ASTRBOT_UMO", "")
    push_interval_seconds: int = _env_int("PUSH_INTERVAL_SECONDS", 600)
    # 睡眠会话时长小于该值记为小睡
    nap_max_ms: int = _env_int("NAP_MAX_MS", 2 * 60 * 60 * 1000)
    device: str = os.environ.get("DEVICE", "huawei-watch-gt4")
