"""SQLite storage for hand histories and bot profiles (spec §7.4).

Small and synchronous: one write per finished hand, reads when building a profile.
One connection, shared by the event loop and FastAPI's worker threads under a lock.
"""

import json
import sqlite3
import threading
import time
from dataclasses import asdict
from pathlib import Path

from app.bots.personality import Personality

from .hands import HandRecord

SCHEMA = """
CREATE TABLE IF NOT EXISTS hands (
    id TEXT PRIMARY KEY,
    source TEXT NOT NULL,
    saved_at REAL NOT NULL,
    data TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS hand_players (
    hand_id TEXT NOT NULL REFERENCES hands(id) ON DELETE CASCADE,
    player TEXT NOT NULL,
    PRIMARY KEY (hand_id, player)
);
CREATE INDEX IF NOT EXISTS hand_players_player ON hand_players(player);
CREATE TABLE IF NOT EXISTS profiles (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    based_on TEXT NOT NULL,
    source TEXT NOT NULL,
    hands INTEGER NOT NULL,
    personality TEXT NOT NULL,
    stats TEXT NOT NULL,
    created_at REAL NOT NULL
);
"""


class Store:
    def __init__(self, path: str | Path = ":memory:") -> None:
        if str(path) != ":memory:":
            Path(path).parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(str(path), check_same_thread=False)
        self.lock = threading.RLock()
        self.db.row_factory = sqlite3.Row
        self.db.execute("PRAGMA foreign_keys = ON")
        self.db.executescript(SCHEMA)

    def close(self) -> None:
        self.db.close()

    # ---- hands ----

    def add_hand(self, hand: HandRecord, replace: bool = False) -> bool:
        """Save a hand. Returns False if a hand with that id is already stored; with
        `replace`, that stored copy is swapped for this one (e.g. a re-import with renames)."""
        with self.lock, self.db:
            if replace:
                had = self.db.execute("SELECT 1 FROM hands WHERE id = ?", (hand.hand_id,)).fetchone()
                self.db.execute("DELETE FROM hand_players WHERE hand_id = ?", (hand.hand_id,))
                self.db.execute("DELETE FROM hands WHERE id = ?", (hand.hand_id,))
            cur = self.db.execute(
                "INSERT OR IGNORE INTO hands (id, source, saved_at, data) VALUES (?, ?, ?, ?)",
                (hand.hand_id, hand.source, time.time(), json.dumps(hand.to_dict())),
            )
            if cur.rowcount == 0:
                return False
            self.db.executemany(
                "INSERT OR IGNORE INTO hand_players (hand_id, player) VALUES (?, ?)",
                [(hand.hand_id, p) for p in hand.players],
            )
        return not (replace and had)

    def hands_for(self, player: str, source: str | None = None) -> list[HandRecord]:
        sql = "SELECT h.data FROM hands h JOIN hand_players p ON p.hand_id = h.id WHERE p.player = ?"
        args: list = [player]
        if source:
            sql += " AND h.source = ?"
            args.append(source)
        sql += " ORDER BY h.saved_at"
        with self.lock:
            rows = self.db.execute(sql, args).fetchall()
        return [HandRecord.from_dict(json.loads(r["data"])) for r in rows]

    def players(self) -> list[dict]:
        """Everyone with stored hands, most hands first."""
        with self.lock:
            rows = self.db.execute(
                "SELECT p.player, COUNT(*) AS hands, GROUP_CONCAT(DISTINCT h.source) AS sources "
                "FROM hand_players p JOIN hands h ON h.id = p.hand_id "
                "GROUP BY p.player ORDER BY hands DESC, p.player"
            ).fetchall()
        return [{"name": r["player"], "hands": r["hands"], "sources": r["sources"].split(",")} for r in rows]

    # ---- profiles ----

    def save_profile(self, name: str, based_on: str, source: str, hands: int, personality: Personality, stats: dict) -> int:
        """Save a profile, replacing any earlier one built from the same player."""
        with self.lock, self.db:
            self.db.execute("DELETE FROM profiles WHERE based_on = ?", (based_on,))
            cur = self.db.execute(
                "INSERT INTO profiles (name, based_on, source, hands, personality, stats, created_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?)",
                (name, based_on, source, hands, json.dumps(asdict(personality)), json.dumps(stats), time.time()),
            )
        return int(cur.lastrowid)

    def profiles(self) -> list[dict]:
        with self.lock:
            rows = self.db.execute("SELECT * FROM profiles ORDER BY created_at DESC, id DESC").fetchall()
        return [self._profile(r) for r in rows]

    def profile(self, profile_id: int) -> dict | None:
        with self.lock:
            row = self.db.execute("SELECT * FROM profiles WHERE id = ?", (profile_id,)).fetchone()
        return self._profile(row) if row else None

    def delete_profile(self, profile_id: int) -> bool:
        with self.lock, self.db:
            return self.db.execute("DELETE FROM profiles WHERE id = ?", (profile_id,)).rowcount > 0

    @staticmethod
    def _profile(row: sqlite3.Row) -> dict:
        return {
            "id": row["id"],
            "name": row["name"],
            "based_on": row["based_on"],
            "source": row["source"],
            "hands": row["hands"],
            "personality": personality_from_dict(json.loads(row["personality"])),
            "stats": json.loads(row["stats"]),
        }


def personality_from_dict(d: dict) -> Personality:
    # JSON turns the sizing dict's float keys into strings.
    return Personality(**{**d, "sizing": {float(k): v for k, v in d["sizing"].items()}})
