"""Mała baza SQLite: zapamiętuje obejrzane ogłoszenia i zużycie limitu Gemini."""
import sqlite3
from datetime import datetime, timezone
from pathlib import Path


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")


def _today() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d")


class DB:
    def __init__(self, path: Path):
        path.parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(path)
        self.conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS seen (
                key TEXT PRIMARY KEY,
                source TEXT,
                title TEXT,
                url TEXT,
                first_seen TEXT,
                matched INTEGER DEFAULT 0,
                analyzed_images INTEGER DEFAULT 0
            );
            CREATE TABLE IF NOT EXISTS usage (
                day TEXT,
                service TEXT,
                calls INTEGER,
                PRIMARY KEY (day, service)
            );
            """
        )
        cols = [r[1] for r in self.conn.execute("PRAGMA table_info(seen)")]
        if "details" not in cols:
            self.conn.execute("ALTER TABLE seen ADD COLUMN details TEXT")

    def is_seen(self, key: str) -> bool:
        return self.conn.execute("SELECT 1 FROM seen WHERE key=?", (key,)).fetchone() is not None

    def source_count(self, source: str) -> int:
        return self.conn.execute("SELECT COUNT(*) FROM seen WHERE source=?", (source,)).fetchone()[0]

    def mark_seen(self, listing, matched: bool, analyzed_images: int, details: str = ""):
        self.conn.execute(
            "INSERT OR IGNORE INTO seen(key, source, title, url, first_seen, matched, analyzed_images, details) "
            "VALUES (?,?,?,?,?,?,?,?)",
            (listing.key, listing.source, listing.title[:300], listing.url, _now(), int(matched),
             analyzed_images, details[:500]),
        )

    def usage_today(self, service: str) -> int:
        row = self.conn.execute(
            "SELECT calls FROM usage WHERE day=? AND service=?", (_today(), service)
        ).fetchone()
        return row[0] if row else 0

    def add_usage(self, service: str, n: int = 1):
        self.conn.execute(
            "INSERT INTO usage(day, service, calls) VALUES (?,?,?) "
            "ON CONFLICT(day, service) DO UPDATE SET calls = calls + excluded.calls",
            (_today(), service, n),
        )

    def prune(self, keep_days: int = 120):
        self.conn.execute(
            "DELETE FROM seen WHERE first_seen < datetime('now', ?)", (f"-{keep_days} days",)
        )
        self.conn.execute("DELETE FROM usage WHERE day < date('now', '-30 days')")

    def commit(self):
        self.conn.commit()

    def close(self):
        self.conn.commit()
        self.conn.close()
