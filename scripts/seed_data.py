#!/usr/bin/env python3
"""Seed database with realistic synthetic session data for demo."""

from __future__ import annotations

import random
import uuid
from datetime import UTC, datetime, timedelta

from analytics.events import EventType
from analytics.storage import get_connection, init_db

GAMES = [
    ("Dice", 1.0),           # Low edge
    ("Blackjack", 0.5),      # Lowest edge (skill)
    ("Roulette", 2.7),       # Medium edge
    ("CoinFlip", 1.0),       # Low edge
    ("Plinko", 3.5),         # Higher edge
    ("Mines", 4.0),          # High edge
    ("Keno", 25.0),          # Very high edge
    ("Limbo", 1.0),          # Low edge
    ("HiLo", 1.5),           # Low-medium
    ("DragonTower", 3.0),    # Medium-high
    ("Pump", 2.0),           # Medium
]


def seed_database(num_players: int = 50, sessions_per_player: int = 5, bets_per_session: int = 20):
    """Generate realistic synthetic data."""
    init_db()
    conn = get_connection()

    print(f"Seeding {num_players} players, ~{sessions_per_player} sessions each...")

    base_time = datetime.now(UTC) - timedelta(days=60)

    for p_idx in range(num_players):
        player_id = f"player_{str(uuid.uuid4())[:8]}"
        player_type = random.choices(
            ["whale", "high_value", "regular", "minnow"],
            weights=[0.05, 0.15, 0.50, 0.30]
        )[0]

        # Player-type parameters
        if player_type == "whale":
            base_bet = random.uniform(50, 200)
            session_count = random.randint(10, 30)
            deposit_range = (500, 2000)
        elif player_type == "high_value":
            base_bet = random.uniform(20, 80)
            session_count = random.randint(8, 20)
            deposit_range = (200, 800)
        elif player_type == "regular":
            base_bet = random.uniform(5, 25)
            session_count = random.randint(3, 12)
            deposit_range = (50, 300)
        else:  # minnow
            base_bet = random.uniform(0.5, 5)
            session_count = random.randint(1, 5)
            deposit_range = (10, 80)

        for s_idx in range(session_count):
            session_id = str(uuid.uuid4())[:12]
            session_start = base_time + timedelta(
                days=random.randint(0, 60),
                hours=random.randint(0, 23),
                minutes=random.randint(0, 59)
            )
            initial_balance = random.uniform(*deposit_range)
            current_balance = initial_balance
            total_bets = 0.0
            total_wins = 0.0
            total_losses = 0.0
            games_played = 0

            # Session start event - format timestamp as ISO with Z suffix
            ts_start = session_start.strftime("%Y-%m-%dT%H:%M:%S.%f") + "Z"
            conn.execute("""
                INSERT INTO events (event_type, player_id, session_id, timestamp, initial_balance)
                VALUES (?, ?, ?, ?, ?)
            """, (EventType.SESSION_START, player_id, session_id, ts_start, initial_balance))

            conn.execute("""
                INSERT INTO sessions (player_id, session_id, started_at, initial_balance)
                VALUES (?, ?, ?, ?)
            """, (player_id, session_id, ts_start, initial_balance))

            # Simulate bets in session
            num_bets = random.randint(max(5, bets_per_session - 10), bets_per_session + 10)
            session_duration = 0

            for b_idx in range(num_bets):
                bet_time = session_start + timedelta(seconds=session_duration)
                session_duration += random.randint(15, 120)

                game_name, house_edge_pct = random.choices(GAMES, weights=[1]*len(GAMES))[0]
                house_edge = house_edge_pct / 100

                # Bet size varies by player type
                bet_amount = base_bet * random.uniform(0.5, 2.0)
                bet_amount = round(bet_amount, 2)

                if current_balance < bet_amount:
                    break

                balance_before = current_balance
                current_balance -= bet_amount
                total_bets += bet_amount

                # Bet event
                ts_bet = bet_time.strftime("%Y-%m-%dT%H:%M:%S.%f") + "Z"
                conn.execute("""
                    INSERT INTO events (event_type, player_id, session_id, timestamp, game_name, bet_amount, balance_before, balance_after, house_edge)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """, (EventType.BET, player_id, session_id, ts_bet, game_name, bet_amount, balance_before, current_balance, house_edge))

                # Determine win/loss based on house edge
                # For a fair game with house_edge: win_prob * avg_multiplier = 1 - house_edge
                # We'll use a 2x payout on win, so win_prob = (1 - house_edge) / 2
                # For 1% house edge: win_prob = 0.99 / 2 = 0.495 (49.5%)
                win_prob = (1 - house_edge) / 2.0
                if random.random() < win_prob:
                    # Win - 2x payout (standard even money bet)
                    multiplier = 2.0
                    win_amount = round(bet_amount * multiplier, 2)
                    current_balance += win_amount
                    total_wins += win_amount

                    ts_win = bet_time.strftime("%Y-%m-%dT%H:%M:%S.%f") + "Z"
                    conn.execute("""
                        INSERT INTO events (event_type, player_id, session_id, timestamp, game_name, bet_amount, win_amount, balance_before, balance_after, multiplier)
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """, (EventType.WIN, player_id, session_id, ts_win, game_name, bet_amount, win_amount, balance_before - bet_amount, current_balance, multiplier))
                else:
                    # Loss - lose the bet amount
                    loss_amount = bet_amount
                    total_losses += loss_amount

                    ts_loss = bet_time.strftime("%Y-%m-%dT%H:%M:%S.%f") + "Z"
                    conn.execute("""
                        INSERT INTO events (event_type, player_id, session_id, timestamp, game_name, bet_amount, loss_amount, balance_before, balance_after)
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """, (EventType.LOSS, player_id, session_id, ts_loss, game_name, bet_amount, loss_amount, balance_before - bet_amount, current_balance))

                games_played += 1

            # Session end
            session_end = session_start + timedelta(seconds=session_duration)
            ts_end = session_end.strftime("%Y-%m-%dT%H:%M:%S.%f") + "Z"
            conn.execute("""
                INSERT INTO events (event_type, player_id, session_id, timestamp, final_balance, total_bets, total_wins, total_losses, games_played, duration_seconds)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (EventType.SESSION_END, player_id, session_id, ts_end, current_balance, total_bets, total_wins, total_losses, games_played, session_duration))

            conn.execute("""
                UPDATE sessions SET ended_at = ?, final_balance = ?, total_bets = ?, total_wins = ?, total_losses = ?, games_played = ?, duration_seconds = ?
                WHERE session_id = ?
            """, (ts_end, current_balance, total_bets, total_wins, total_losses, games_played, session_duration, session_id))

        # Update player aggregates
        conn.execute("""
            INSERT INTO players (player_id, first_seen, last_seen)
            VALUES (?, ?, ?)
            ON CONFLICT(player_id) DO UPDATE SET last_seen = excluded.last_seen
        """, (player_id, session_start.isoformat() + "Z", session_end.isoformat() + "Z"))

        # Recalculate aggregates
        conn.execute("""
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
        """, (player_id,) * 10)

        if (p_idx + 1) % 10 == 0:
            print(f"  Created {p_idx + 1}/{num_players} players...")

    conn.commit()
    conn.close()
    print("Seeding complete!")


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--players", type=int, default=50)
    parser.add_argument("--sessions", type=int, default=5)
    parser.add_argument("--bets", type=int, default=20)
    args = parser.parse_args()

    seed_database(args.players, args.sessions, args.bets)