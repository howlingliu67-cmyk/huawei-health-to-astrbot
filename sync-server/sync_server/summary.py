from datetime import datetime, timedelta


def latest_value(db, metric: str) -> float | None:
    rows = db.query(
        "SELECT value FROM metrics WHERE metric=? ORDER BY ingested_at DESC, end_ts DESC LIMIT 1",
        (metric,),
    )
    return rows[0]["value"] if rows else None


def build_summary(db, nap_max_ms: int, now: datetime | None = None) -> str | None:
    """聚合最新指标摘要；无任何数据时返回 None。"""
    now = now or datetime.now().astimezone()
    cutoff = int((now - timedelta(hours=24)).timestamp() * 1000)
    rows = db.query(
        "SELECT start_ts, end_ts, value FROM metrics WHERE metric='sleep' AND start_ts>=?",
        (cutoff,),
    )

    main_ms = sum(r["value"] for r in rows if r["value"] >= nap_max_ms)
    nap_ms = sum(r["value"] for r in rows if 0 < r["value"] < nap_max_ms)

    parts = []
    steps = latest_value(db, "steps")
    hr = latest_value(db, "heart_rate")
    spo2 = latest_value(db, "blood_oxygen")
    if steps is not None:
        parts.append(f"步数 {int(steps):,}")
    if hr is not None:
        parts.append(f"心率 {int(hr)} bpm")
    if spo2 is not None:
        parts.append(f"血氧 {int(spo2)}%")
    if rows:
        parts.append(f"睡眠 {fmt_duration(main_ms)}")
        parts.append(f"小睡 {fmt_duration(nap_ms)}")
    if not parts:
        return None
    return f"[{now.strftime('%H:%M')}] " + " | ".join(parts)


def fmt_duration(ms: float) -> str:
    total_min = max(0, int(ms // 60000))
    h, m = divmod(total_min, 60)
    if h:
        return f"{h}h{m:02d}m"
    return f"{m}m"
