"""Business event tracker — decorator for instrumenting game methods."""

from __future__ import annotations

import time
import uuid
from contextlib import contextmanager
from dataclasses import dataclass, field
from functools import wraps

from analytics.events import (
    BetEvent,
    LossEvent,
    SessionEndEvent,
    SessionStartEvent,
    WinEvent,
)
from analytics.storage import get_event_repo, get_player_repo, get_session_repo, init_db


@dataclass
class SessionTracker:
    """Tracks a single player session."""
    player_id: str
    session_id: str = field(default_factory=lambda: str(uuid.uuid4())[:12])
    start_time: float = field(default_factory=time.time)
    initial_balance: float = 0.0
    current_balance: float = 0.0
    total_bets: float = 0.0
    total_wins: float = 0.0
    total_losses: float = 0.0
    games_played: int = 0
    session_started: bool = False

    def record_session_start(self, balance: float):
        self.initial_balance = balance
        self.current_balance = balance
        self.session_started = True
        event = SessionStartEvent(
            player_id=self.player_id,
            session_id=self.session_id,
            initial_balance=balance,
        )
        get_event_repo().insert(event)
        get_session_repo().create_session(event)
        get_player_repo().upsert_player(self.player_id, event.timestamp, event.timestamp)

    def record_bet(self, game_name: str, bet_amount: float, house_edge: float = 0.0):
        if not self.session_started:
            return
        balance_before = self.current_balance
        self.current_balance -= bet_amount
        self.total_bets += bet_amount
        event = BetEvent(
            player_id=self.player_id,
            session_id=self.session_id,
            game_name=game_name,
            bet_amount=bet_amount,
            balance_before=balance_before,
            balance_after=self.current_balance,
            house_edge=house_edge,
        )
        get_event_repo().insert(event)

    def record_win(self, game_name: str, bet_amount: float, win_amount: float):
        if not self.session_started:
            return
        balance_before = self.current_balance
        self.current_balance += win_amount
        self.total_wins += win_amount
        multiplier = win_amount / bet_amount if bet_amount > 0 else 0
        event = WinEvent(
            player_id=self.player_id,
            session_id=self.session_id,
            game_name=game_name,
            bet_amount=bet_amount,
            win_amount=win_amount,
            balance_before=balance_before,
            balance_after=self.current_balance,
            multiplier=multiplier,
        )
        get_event_repo().insert(event)

    def record_loss(self, game_name: str, bet_amount: float, loss_amount: float):
        if not self.session_started:
            return
        balance_before = self.current_balance
        self.current_balance -= loss_amount
        self.total_losses += loss_amount
        event = LossEvent(
            player_id=self.player_id,
            session_id=self.session_id,
            game_name=game_name,
            bet_amount=bet_amount,
            loss_amount=loss_amount,
            balance_before=balance_before,
            balance_after=self.current_balance,
        )
        get_event_repo().insert(event)

    def record_game_played(self):
        self.games_played += 1

    def end_session(self):
        if not self.session_started:
            return
        duration = time.time() - self.start_time
        event = SessionEndEvent(
            player_id=self.player_id,
            session_id=self.session_id,
            final_balance=self.current_balance,
            total_bets=self.total_bets,
            total_wins=self.total_wins,
            total_losses=self.total_losses,
            games_played=self.games_played,
            session_duration_seconds=duration,
        )
        get_event_repo().insert(event)
        get_session_repo().end_session(event)
        get_player_repo().update_aggregates(self.player_id)
        self.session_started = False


# Global tracker registry (player_id -> SessionTracker)
_trackers: dict[str, SessionTracker] = {}
_current_player_id: str | None = None


def get_or_create_tracker(player_id: str | None = None) -> SessionTracker:
    """Get or create a session tracker for the current player."""
    global _current_player_id
    if player_id is None:
        player_id = _current_player_id or f"player_{str(uuid.uuid4())[:8]}"
    _current_player_id = player_id
    if player_id not in _trackers:
        _trackers[player_id] = SessionTracker(player_id=player_id)
    return _trackers[player_id]


def set_current_player(player_id: str) -> SessionTracker:
    """Set the current player and return their tracker."""
    global _current_player_id
    _current_player_id = player_id
    return get_or_create_tracker(player_id)


def end_current_session() -> None:
    """End the current player's session."""
    global _current_player_id
    if _current_player_id and _current_player_id in _trackers:
        _trackers[_current_player_id].end_session()
        del _trackers[_current_player_id]
    _current_player_id = None


def track_business_events(game_cls):
    """
    Decorator to automatically track business events for a game class.
    
    Wraps methods that handle bets, wins, losses, and session boundaries.
    """
    # Track which methods to wrap
    original_init = game_cls.__init__

    @wraps(original_init)
    def wrapped_init(self, balance_callback, update_balance, *args, **kwargs):
        original_init(self, balance_callback, update_balance, *args, **kwargs)
        # Initialize tracker for this game instance
        self._business_tracker = get_or_create_tracker()
        if not self._business_tracker.session_started:
            self._business_tracker.record_session_start(balance_callback())

    game_cls.__init__ = wrapped_init

    # Wrap bet placement
    if hasattr(game_cls, 'place_bet'):
        original_place_bet = game_cls.place_bet

        @wraps(original_place_bet)
        def wrapped_place_bet(self, *args, **kwargs):
            result = original_place_bet(self, *args, **kwargs)
            # Try to extract bet amount from args/kwargs or game state
            bet_amount = getattr(self, 'current_bet', 0) or getattr(self, '_last_bet_amount', 0)
            house_edge = getattr(self, 'house_edge', 0.0) or getattr(self, '_house_edge', 0.0)
            if bet_amount > 0:
                self._business_tracker.record_bet(self.name, bet_amount, house_edge)
            return result

        game_cls.place_bet = wrapped_place_bet

    # Wrap payout/win handling
    for method_name in ['payout', 'handle_win', 'on_win', 'award_win']:
        if hasattr(game_cls, method_name):
            original = getattr(game_cls, method_name)

            @wraps(original)
            def wrapped_win(self, *args, _original=original, **kwargs):
                result = _original(self, *args, **kwargs)
                bet_amount = getattr(self, 'current_bet', 0) or getattr(self, '_last_bet_amount', 0)
                win_amount = getattr(self, '_last_win_amount', 0) or getattr(self, 'last_win', 0)
                if win_amount > 0:
                    self._business_tracker.record_win(self.name, bet_amount, win_amount)
                return result

            setattr(game_cls, method_name, wrapped_win)

    # Wrap loss handling
    for method_name in ['handle_loss', 'on_loss', 'record_loss']:
        if hasattr(game_cls, method_name):
            original = getattr(game_cls, method_name)

            @wraps(original)
            def wrapped_loss(self, *args, _original=original, **kwargs):
                result = _original(self, *args, **kwargs)
                bet_amount = getattr(self, 'current_bet', 0) or getattr(self, '_last_bet_amount', 0)
                loss_amount = bet_amount  # Full bet lost
                if loss_amount > 0:
                    self._business_tracker.record_loss(self.name, bet_amount, loss_amount)
                return result

            setattr(game_cls, method_name, wrapped_loss)

    # Wrap game completion
    for method_name in ['end_game', 'game_over', 'finish_round']:
        if hasattr(game_cls, method_name):
            original = getattr(game_cls, method_name)

            @wraps(original)
            def wrapped_end(self, *args, _original=original, **kwargs):
                result = _original(self, *args, **kwargs)
                self._business_tracker.record_game_played()
                return result

            setattr(game_cls, method_name, wrapped_end)

    return game_cls


@contextmanager
def session(player_id: str | None = None):
    """Context manager for a tracked session."""
    tracker = set_current_player(player_id or f"player_{str(uuid.uuid4())[:8]}")
    try:
        yield tracker
    finally:
        end_current_session()


# Manual tracking functions for games that don't use the decorator
def track_session_start(balance: float, player_id: str | None = None) -> SessionTracker:
    tracker = get_or_create_tracker(player_id)
    tracker.record_session_start(balance)
    return tracker


def track_bet(game_name: str, bet_amount: float, house_edge: float = 0.0, player_id: str | None = None):
    tracker = get_or_create_tracker(player_id)
    tracker.record_bet(game_name, bet_amount, house_edge)


def track_win(game_name: str, bet_amount: float, win_amount: float, player_id: str | None = None):
    tracker = get_or_create_tracker(player_id)
    tracker.record_win(game_name, bet_amount, win_amount)


def track_loss(game_name: str, bet_amount: float, loss_amount: float, player_id: str | None = None):
    tracker = get_or_create_tracker(player_id)
    tracker.record_loss(game_name, bet_amount, loss_amount)


def track_game_played(player_id: str | None = None):
    tracker = get_or_create_tracker(player_id)
    tracker.record_game_played()


def track_session_end(player_id: str | None = None):
    tracker = get_or_create_tracker(player_id)
    tracker.end_session()


# Initialize DB on import
init_db()

# Global state for current game context
_current_game_name: str | None = None
_current_bet_amount: float = 0.0


def set_game_context(game_name: str, bet_amount: float = 0.0):
    """Set the current game context for tracking."""
    global _current_game_name, _current_bet_amount
    _current_game_name = game_name
    _current_bet_amount = bet_amount


def clear_game_context():
    """Clear the current game context."""
    global _current_game_name, _current_bet_amount
    _current_game_name = None
    _current_bet_amount = 0.0


def track_balance_change(amount: float, player_id: str | None = None):
    """
    Track a balance change (bet or win).
    Negative = bet placed, Positive = win received.
    """
    global _current_bet_amount
    tracker = get_or_create_tracker(player_id)
    if not tracker.session_started:
        tracker.record_session_start(tracker.initial_balance or 0)

    if _current_game_name is None:
        return

    if amount < 0:
        # Bet placed
        bet_amount = abs(amount)
        tracker.record_bet(_current_game_name, bet_amount)
        _current_bet_amount = bet_amount
    elif amount > 0:
        # Win received
        win_amount = amount
        bet_amount = _current_bet_amount or win_amount  # Fallback
        tracker.record_win(_current_game_name, bet_amount, win_amount)
        _current_bet_amount = 0.0