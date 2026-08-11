import sqlite3
import threading
import time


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


class Db:
    def __init__(self, path: str):
        self.conn = sqlite3.connect(path, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA journal_mode=WAL")
        self.conn.executescript(SCHEMA)
        self.conn.commit()
        self._lock = threading.Lock()

    def query(self, sql: str, params: tuple = ()) -> list[sqlite3.Row]:
        with self._lock:
            return self.conn.execute(sql, params).fetchall()

    def execute(self, sql: str, params: tuple = ()) -> int:
        with self._lock:
            cur = self.conn.execute(sql, params)
            self.conn.commit()
            return cur.rowcount

    def ingest(self, payload: dict) -> tuple[int, int]:
        inserted = 0
        for m in payload.get("metrics", []):
            inserted += self.execute(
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
        skipped = len(payload.get("metrics", [])) - inserted
        self.log("ingest", f"device={payload.get('device')} status={payload.get('status')} "
                          f"inserted={inserted} skipped={skipped}")
        return inserted, skipped

    def log(self, status: str, detail: str) -> None:
        self.execute(
            "INSERT INTO sync_log(run_ts, status, detail) VALUES (?,?,?)",
            (int(time.time() * 1000), status, detail),
        )

    def close(self) -> None:
        self.conn.close()
