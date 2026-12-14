"""SQLite storage layer for PyStake business analytics."""

from __future__ import annotations

import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

import pandas as pd

from analytics.events import (
    BusinessEvent,
    SessionEndEvent,
    SessionStartEvent,
)

DB_PATH = Path(__file__).parent.parent / "analytics.db"


def get_connection() -> sqlite3.Connection:
    """Get a SQLite connection with WAL mode and row factory."""
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    conn.execute("PRAGMA journal_mode=WAL;")
    conn.execute("PRAGMA foreign_keys=ON;")
    conn.row_factory = sqlite3.Row
    return conn


@contextmanager
def transaction() -> Iterator[sqlite3.Connection]:
    """Context manager for database transactions."""
    conn = get_connection()
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db() -> None:
    """Initialize database schema."""
    with transaction() as conn:
        # Sessions table
        conn.execute("""
            CREATE TABLE IF NOT EXISTS sessions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                player_id TEXT NOT NULL,
                session_id TEXT NOT NULL UNIQUE,
                started_at TEXT NOT NULL,
                ended_at TEXT,
                initial_balance REAL NOT NULL DEFAULT 0,
                final_balance REAL,
                total_bets REAL NOT NULL DEFAULT 0,
                total_wins REAL NOT NULL DEFAULT 0,
                total_losses REAL NOT NULL DEFAULT 0,
                games_played INTEGER NOT NULL DEFAULT 0,
                duration_seconds REAL
            )
        """)

        # Events table (all event types in one table for simplicity)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS events (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                event_type TEXT NOT NULL,
                player_id TEXT NOT NULL,
                session_id TEXT NOT NULL,
                timestamp TEXT NOT NULL,
                game_name TEXT,
                bet_amount REAL,
                win_amount REAL,
                loss_amount REAL,
                balance_before REAL,
                balance_after REAL,
                house_edge REAL,
                multiplier REAL,
                games_played INTEGER,
                duration_seconds REAL,
                initial_balance REAL,
                final_balance REAL,
                total_bets REAL,
                total_wins REAL,
                total_losses REAL
            )
        """)

        # Players table (aggregate stats)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS players (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                player_id TEXT NOT NULL UNIQUE,
                first_seen TEXT NOT NULL,
                last_seen TEXT NOT NULL,
                total_sessions INTEGER NOT NULL DEFAULT 0,
                total_bets REAL NOT NULL DEFAULT 0,
                total_wins REAL NOT NULL DEFAULT 0,
                total_losses REAL NOT NULL DEFAULT 0,
                net_revenue REAL NOT NULL DEFAULT 0,
                lifetime_balance_change REAL NOT NULL DEFAULT 0,
                favorite_game TEXT,
                avg_session_duration REAL
            )
        """)

        # Indexes for common queries
        conn.execute("CREATE INDEX IF NOT EXISTS idx_events_game_ts ON events(game_name, timestamp)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_events_player_session ON events(player_id, session_id)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_events_type ON events(event_type)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_sessions_player ON sessions(player_id)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_sessions_started ON sessions(started_at)")


class EventRepo:
    """Repository for event CRUD operations."""

    def __init__(self, conn: sqlite3.Connection | None = None):
        self._conn = conn or get_connection()
        self._own_conn = conn is None

    def close(self):
        if self._own_conn and self._conn:
            self._conn.close()

    def insert(self, event: BusinessEvent) -> int:
        """Insert an event, return row ID."""
        data = event.to_dict()
        columns = ", ".join(data.keys())
        placeholders = ", ".join(["?"] * len(data))
        sql = f"INSERT INTO events ({columns}) VALUES ({placeholders})"
        cursor = self._conn.execute(sql, tuple(data.values()))
        return cursor.lastrowid or 0

    def bulk_insert(self, events: list[BusinessEvent]) -> int:
        """Insert multiple events efficiently."""
        if not events:
            return 0
        data = [e.to_dict() for e in events]
        columns = ", ".join(data[0].keys())
        placeholders = ", ".join(["?"] * len(data[0]))
        sql = f"INSERT INTO events ({columns}) VALUES ({placeholders})"
        cursor = self._conn.executemany(sql, [tuple(d.values()) for d in data])
        return cursor.rowcount

    def get_events_df(self, where: str = "", params: tuple = ()) -> pd.DataFrame:
        """Get events as pandas DataFrame."""
        sql = "SELECT * FROM events"
        if where:
            sql += f" WHERE {where}"
        sql += " ORDER BY timestamp"
        return pd.read_sql_query(sql, self._conn, params=params)

    def get_session_events(self, session_id: str) -> pd.DataFrame:
        return self.get_events_df("session_id = ?", (session_id,))

    def get_player_events(self, player_id: str) -> pd.DataFrame:
        return self.get_events_df("player_id = ?", (player_id,))

    def get_game_events(self, game_name: str) -> pd.DataFrame:
        return self.get_events_df("game_name = ?", (game_name,))


class SessionRepo:
    """Repository for session operations."""

    def __init__(self, conn: sqlite3.Connection | None = None):
        self._conn = conn or get_connection()
        self._own_conn = conn is None

    def close(self):
        if self._own_conn and self._conn:
            self._conn.close()

    def create_session(self, event: SessionStartEvent) -> int:
        sql = """
            INSERT INTO sessions (player_id, session_id, started_at, initial_balance)
            VALUES (?, ?, ?, ?)
        """
        cursor = self._conn.execute(sql, (
            event.player_id, event.session_id, event.timestamp, event.initial_balance
        ))
        return cursor.lastrowid or 0

    def end_session(self, event: SessionEndEvent) -> None:
        sql = """
            UPDATE sessions SET
                ended_at = ?, final_balance = ?, total_bets = ?, total_wins = ?,
                total_losses = ?, games_played = ?, duration_seconds = ?
            WHERE session_id = ?
        """
        self._conn.execute(sql, (
            event.timestamp, event.final_balance, event.total_bets, event.total_wins,
            event.total_losses, event.games_played, event.session_duration_seconds, event.session_id
        ))

    def get_sessions_df(self, where: str = "", params: tuple = ()) -> pd.DataFrame:
        sql = "SELECT * FROM sessions"
        if where:
            sql += f" WHERE {where}"
        sql += " ORDER BY started_at"
        return pd.read_sql_query(sql, self._conn, params=params)

    def get_player_sessions(self, player_id: str) -> pd.DataFrame:
        return self.get_sessions_df("player_id = ?", (player_id,))


class PlayerRepo:
    """Repository for player aggregate operations."""

    def __init__(self, conn: sqlite3.Connection | None = None):
        self._conn = conn or get_connection()
        self._own_conn = conn is None

    def close(self):
        if self._own_conn and self._conn:
            self._conn.close()

    def upsert_player(self, player_id: str, first_seen: str, last_seen: str) -> None:
        sql = """
            INSERT INTO players (player_id, first_seen, last_seen)
            VALUES (?, ?, ?)
            ON CONFLICT(player_id) DO UPDATE SET last_seen = excluded.last_seen
        """
        self._conn.execute(sql, (player_id, first_seen, last_seen))

    def update_aggregates(self, player_id: str) -> None:
        """Recalculate player aggregates from events/sessions."""
        sql = """
            UPDATE players SET
                total_sessions = (SELECT COUNT(*) FROM sessions WHERE player_id = ?),
                total_bets = (SELECT COALESCE(SUM(total_bets), 0) FROM sessions WHERE player_id = ?),
                total_wins = (SELECT COALESCE(SUM(total_wins), 0) FROM sessions WHERE player_id = ?),
                total_losses = (SELECT COALESCE(SUM(total_losses), 0) FROM sessions WHERE player_id = ?),
                net_revenue = (SELECT COALESCE(SUM(total_bets - total_wins), 0) FROM sessions WHERE player_id = ?),
                lifetime_balance_change = (SELECT COALESCE(SUM(final_balance - initial_balance), 0) FROM sessions WHERE player_id = ?),
                favorite_game = (
                    SELECT game_name FROM events
                    WHERE player_id = ? AND event_type = 'bet'
                    GROUP BY game_name ORDER BY COUNT(*) DESC LIMIT 1
                ),
                avg_session_duration = (
                    SELECT COALESCE(AVG(duration_seconds), 0) FROM sessions
                    WHERE player_id = ? AND duration_seconds IS NOT NULL
                ),
                last_seen = (
                    SELECT MAX(ended_at) FROM sessions WHERE player_id = ?
                )
            WHERE player_id = ?
        """
        params = (player_id,) * 9
        self._conn.execute(sql, params)

    def get_players_df(self) -> pd.DataFrame:
        return pd.read_sql_query("SELECT * FROM players", self._conn)

    def get_player(self, player_id: str) -> pd.Series | None:
        df = pd.read_sql_query("SELECT * FROM players WHERE player_id = ?", self._conn, params=(player_id,))
        return df.iloc[0] if not df.empty else None


def get_event_repo() -> EventRepo:
    return EventRepo()


def get_session_repo() -> SessionRepo:
    return SessionRepo()


def get_player_repo() -> PlayerRepo:
    return PlayerRepo()