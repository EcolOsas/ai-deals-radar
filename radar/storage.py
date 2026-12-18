"""SQLite persistence for seen items and bookmarks."""

from __future__ import annotations

import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Set, Tuple

from .models import Item


class SeenStore:
    """Tracks previously seen URLs/hashes and user bookmarks in SQLite."""

    def __init__(self, db_path: str | Path) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(str(self.db_path))
        self._conn.row_factory = sqlite3.Row
        self._init_schema()

    def _init_schema(self) -> None:
        with self._conn:
            self._conn.execute(
                """
                CREATE TABLE IF NOT EXISTS seen_items (
                    item_hash TEXT PRIMARY KEY,
                    normalized_url TEXT NOT NULL,
                    title TEXT NOT NULL,
                    category TEXT NOT NULL,
                    source_name TEXT NOT NULL,
                    first_seen_at TEXT NOT NULL,
                    last_seen_at TEXT NOT NULL,
                    bookmarked INTEGER NOT NULL DEFAULT 0
                )
                """
            )
            self._conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_seen_url ON seen_items (normalized_url)"
            )

    def get_seen_keys(self) -> Tuple[Set[str], Set[str]]:
        cur = self._conn.execute("SELECT item_hash, normalized_url FROM seen_items")
        hashes: Set[str] = set()
        urls: Set[str] = set()
        for row in cur.fetchall():
            hashes.add(row["item_hash"])
            urls.add(row["normalized_url"])
        return hashes, urls

    def is_seen(self, item_hash: str, normalized_url: str) -> bool:
        cur = self._conn.execute(
            "SELECT 1 FROM seen_items WHERE item_hash = ? OR normalized_url = ? LIMIT 1",
            (item_hash, normalized_url),
        )
        return cur.fetchone() is not None

    def mark_seen(self, items: Iterable[Item]) -> int:
        now_iso = datetime.now(timezone.utc).isoformat()
        inserted = 0
        with self._conn:
            for item in items:
                cur = self._conn.execute(
                    "SELECT item_hash FROM seen_items WHERE item_hash = ?",
                    (item.item_hash,),
                )
                if cur.fetchone() is None:
                    self._conn.execute(
                        """
                        INSERT INTO seen_items (
                            item_hash, normalized_url, title, category,
                            source_name, first_seen_at, last_seen_at, bookmarked
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, 0)
                        """,
                        (
                            item.item_hash,
                            item.normalized_url,
                            item.title,
                            item.category,
                            item.source_name,
                            now_iso,
                            now_iso,
                        ),
                    )
                    inserted += 1
                else:
                    self._conn.execute(
                        "UPDATE seen_items SET last_seen_at = ? WHERE item_hash = ?",
                        (now_iso, item.item_hash),
                    )
        return inserted

    def set_bookmark(self, item_hash: str, bookmarked: bool = True) -> bool:
        with self._conn:
            cur = self._conn.execute(
                "UPDATE seen_items SET bookmarked = ? WHERE item_hash = ?",
                (1 if bookmarked else 0, item_hash),
            )
            return cur.rowcount > 0

    def list_bookmarks(self) -> List[Dict[str, str]]:
        cur = self._conn.execute(
            """
            SELECT item_hash, normalized_url, title, category, source_name, first_seen_at
            FROM seen_items
            WHERE bookmarked = 1
            ORDER BY first_seen_at DESC
            """
        )
        return [dict(r) for r in cur.fetchall()]

    def total_seen(self) -> int:
        cur = self._conn.execute("SELECT COUNT(*) AS cnt FROM seen_items")
        row = cur.fetchone()
        return int(row["cnt"]) if row else 0

    def close(self) -> None:
        self._conn.close()

    def __enter__(self) -> "SeenStore":
        return self

    def __exit__(self, exc_type, exc_val, exc_tb) -> None:
        self.close()
