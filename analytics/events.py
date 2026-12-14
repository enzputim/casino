"""Business event definitions for PyStake analytics."""

from __future__ import annotations

import uuid
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from enum import Enum
from typing import Literal


class EventType(str, Enum):
    SESSION_START = "session_start"
    SESSION_END = "session_end"
    BET = "bet"
    WIN = "win"
    LOSS = "loss"


@dataclass(slots=True)
class SessionStartEvent:
    event_type: Literal[EventType.SESSION_START] = EventType.SESSION_START
    player_id: str = ""
    session_id: str = ""
    timestamp: str = ""
    initial_balance: float = 0.0

    def __post_init__(self):
        if not self.player_id:
            self.player_id = str(uuid.uuid4())[:8]
        if not self.session_id:
            self.session_id = str(uuid.uuid4())[:12]
        if not self.timestamp:
            self.timestamp = datetime.now(UTC).isoformat().replace('+00:00', 'Z')

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_row(cls, row: tuple) -> SessionStartEvent:
        return cls(
            player_id=row[1],
            session_id=row[2],
            timestamp=row[3],
            initial_balance=row[4],
        )


@dataclass(slots=True)
class SessionEndEvent:
    event_type: Literal[EventType.SESSION_END] = EventType.SESSION_END
    player_id: str = ""
    session_id: str = ""
    timestamp: str = ""
    final_balance: float = 0.0
    total_bets: float = 0.0
    total_wins: float = 0.0
    total_losses: float = 0.0
    games_played: int = 0
    session_duration_seconds: float = 0.0

    def __post_init__(self):
        if not self.timestamp:
            self.timestamp = datetime.now(UTC).isoformat().replace('+00:00', 'Z')

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_row(cls, row: tuple) -> SessionEndEvent:
        return cls(
            player_id=row[1],
            session_id=row[2],
            timestamp=row[3],
            final_balance=row[4],
            total_bets=row[5],
            total_wins=row[6],
            total_losses=row[7],
            games_played=row[8],
            session_duration_seconds=row[9],
        )


@dataclass(slots=True)
class BetEvent:
    event_type: Literal[EventType.BET] = EventType.BET
    player_id: str = ""
    session_id: str = ""
    timestamp: str = ""
    game_name: str = ""
    bet_amount: float = 0.0
    balance_before: float = 0.0
    balance_after: float = 0.0
    house_edge: float = 0.0  # Theoretical house edge for this bet

    def __post_init__(self):
        if not self.timestamp:
            self.timestamp = datetime.now(UTC).isoformat().replace('+00:00', 'Z')

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_row(cls, row: tuple) -> BetEvent:
        return cls(
            player_id=row[1],
            session_id=row[2],
            timestamp=row[3],
            game_name=row[4],
            bet_amount=row[5],
            balance_before=row[6],
            balance_after=row[7],
            house_edge=row[8],
        )


@dataclass(slots=True)
class WinEvent:
    event_type: Literal[EventType.WIN] = EventType.WIN
    player_id: str = ""
    session_id: str = ""
    timestamp: str = ""
    game_name: str = ""
    bet_amount: float = 0.0
    win_amount: float = 0.0
    balance_before: float = 0.0
    balance_after: float = 0.0
    multiplier: float = 0.0  # win_amount / bet_amount

    def __post_init__(self):
        if not self.timestamp:
            self.timestamp = datetime.now(UTC).isoformat().replace('+00:00', 'Z')

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_row(cls, row: tuple) -> WinEvent:
        return cls(
            player_id=row[1],
            session_id=row[2],
            timestamp=row[3],
            game_name=row[4],
            bet_amount=row[5],
            win_amount=row[6],
            balance_before=row[7],
            balance_after=row[8],
            multiplier=row[9],
        )


@dataclass(slots=True)
class LossEvent:
    event_type: Literal[EventType.LOSS] = EventType.LOSS
    player_id: str = ""
    session_id: str = ""
    timestamp: str = ""
    game_name: str = ""
    bet_amount: float = 0.0
    loss_amount: float = 0.0
    balance_before: float = 0.0
    balance_after: float = 0.0

    def __post_init__(self):
        if not self.timestamp:
            self.timestamp = datetime.now(UTC).isoformat().replace('+00:00', 'Z')

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_row(cls, row: tuple) -> LossEvent:
        return cls(
            player_id=row[1],
            session_id=row[2],
            timestamp=row[3],
            game_name=row[4],
            bet_amount=row[5],
            loss_amount=row[6],
            balance_before=row[7],
            balance_after=row[8],
        )


# Union type for all events
BusinessEvent = SessionStartEvent | SessionEndEvent | BetEvent | WinEvent | LossEvent


def create_event(event_type: EventType, **kwargs) -> BusinessEvent:
    """Factory function to create events."""
    if event_type == EventType.SESSION_START:
        return SessionStartEvent(**kwargs)
    elif event_type == EventType.SESSION_END:
        return SessionEndEvent(**kwargs)
    elif event_type == EventType.BET:
        return BetEvent(**kwargs)
    elif event_type == EventType.WIN:
        return WinEvent(**kwargs)
    elif event_type == EventType.LOSS:
        return LossEvent(**kwargs)
    raise ValueError(f"Unknown event type: {event_type}")