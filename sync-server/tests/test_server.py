import os
import tempfile
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient

from sync_server.config import Settings
from sync_server.main import create_app


TOKEN = "test-token"


@pytest.fixture()
def client():
    tmp = tempfile.mkdtemp()
    s = Settings(db_path=os.path.join(tmp, "t.db"), ingest_token=TOKEN)
    app = create_app(s)
    with TestClient(app) as c:
        yield c


def _payload(status="ok", metrics=None):
    return {
        "device": "huawei-watch-gt4",
        "collectedAt": 1789023600000,
        "day": "2026-08-11",
        "status": status,
        "metrics": metrics or [
            {"type": "steps", "startTs": 1, "endTs": 2, "value": 8432, "unit": "count"},
            {"type": "heart_rate", "startTs": 1, "endTs": 2, "value": 72, "unit": "bpm"},
            {"type": "sleep", "startTs": 3, "endTs": 4, "value": 3600000, "unit": "ms"},
        ],
    }


def test_ingest_rejects_bad_token(client):
    r = client.post("/api/ingest", json=_payload(), headers={"X-Token": "wrong"})
    assert r.status_code == 401


def test_ingest_accepts_and_is_idempotent(client):
    r1 = client.post("/api/ingest", json=_payload(), headers={"X-Token": TOKEN})
    assert r1.status_code == 200
    assert r1.json()["inserted"] == 3
    r2 = client.post("/api/ingest", json=_payload(), headers={"X-Token": TOKEN})
    assert r2.status_code == 200
    assert r2.json()["inserted"] == 0
    assert r2.json()["skipped"] == 3


def test_no_permission_accepted_without_metrics(client):
    r = client.post(
        "/api/ingest", json=_payload(status="no_permission", metrics=[]),
        headers={"X-Token": TOKEN},
    )
    assert r.status_code == 200
    assert r.json()["status"] == "no_permission"


def test_summary_classifies_sleep_and_nap(client):
    base = datetime(2026, 8, 11, 10, 0, tzinfo=timezone(timedelta(hours=8)))
    now = int(base.timestamp() * 1000)
    h = 3600000
    payload = {
        "device": "d", "collectedAt": now, "day": "2026-08-11", "status": "ok",
        "metrics": [
            {"type": "steps", "startTs": now, "endTs": now, "value": 1000, "unit": "count"},
            {"type": "sleep", "startTs": now - 8 * h, "endTs": now - h, "value": 7 * h, "unit": "ms"},
            {"type": "sleep", "startTs": now - 2 * h, "endTs": now - 1.5 * h, "value": 0.5 * h, "unit": "ms"},
        ],
    }
    client.post("/api/ingest", json=payload, headers={"X-Token": TOKEN})
    from sync_server.summary import build_summary
    s = build_summary(client.app.state.db, nap_max_ms=2 * h, now=base)
    assert "睡眠 7h00m" in s
    assert "小睡 30m" in s
    assert "步数 1,000" in s


def test_push_failure_is_logged_and_returns_false(client):
    from sync_server.push import AstrBotClient
    c = AstrBotClient("http://127.0.0.1:1", "k", "umo", client.app.state.db)
    import asyncio
    ok = asyncio.run(c.push("hello", retries=1))
    assert ok is False
    rows = client.app.state.db.query(
        "SELECT status FROM sync_log ORDER BY id DESC LIMIT 1"
    )
    row = rows[0]
    assert row["status"] in ("push_error", "push_failed")
