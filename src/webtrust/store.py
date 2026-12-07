"""Your own scan history: fingerprints of sites you've confirmed as fake.

Powers U-B16 (shared tracking IDs, phones, wallets) and U-I12 (shared script files), the
Lookyloo-style pivot where one confirmed scam exposes its sibling sites. Stored locally in SQLite.
"""
from __future__ import annotations

import os
import sqlite3
from pathlib import Path
from typing import Iterable, Optional


def default_path() -> str:
    return os.environ.get("WEBTRUST_HISTORY", str(Path.home() / ".webtrust" / "history.db"))


class History:
    def __init__(self, path: Optional[str] = None):
        self.path = path or default_path()
        Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(self.path, check_same_thread=False)
        self.db.execute("CREATE TABLE IF NOT EXISTS fp (key TEXT, site TEXT, flagged INTEGER, seen TEXT DEFAULT CURRENT_TIMESTAMP, PRIMARY KEY(key, site))")
        self.db.commit()

    def record(self, site: str, keys: Iterable[str], flagged: bool) -> None:
        self.db.executemany("INSERT OR REPLACE INTO fp(key, site, flagged) VALUES (?,?,?)", [(k, site, int(flagged)) for k in keys])
        self.db.commit()

    def flagged_match(self, keys: Iterable[str], exclude_site: str) -> Optional[dict]:
        keys = list(keys)
        if not keys:
            return None
        q = f"SELECT key, site FROM fp WHERE flagged=1 AND site != ? AND key IN ({','.join('?' * len(keys))}) LIMIT 1"
        row = self.db.execute(q, [exclude_site, *keys]).fetchone()
        return {"key": row[0], "site": row[1]} if row else None
