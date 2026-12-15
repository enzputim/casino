#!/usr/bin/env python3
"""Seed the analytics database with a realistic simulated player population.

The seed script answers the question: "where does the dashboard data come from?"

PyStake's real game loop (pygame) emits the same events via
``@track_business_events``. For a self-contained demo dashboard we simulate a
population of players with simple, documented behavior rules and emit the exact
same event schema into SQLite:

* four player archetypes with different bet sizes and return frequencies
* each player signs up in one of 8 weekly cohorts and plays sessions over the
  following weeks according to a churn/return process
* each bet is an even-money wager whose win probability is derived from the
  configured RTP in ``CONSTANTS.py`` (win_prob = RTP / 2)

With enough bets the realized house edge converges to the configured target
(``RETURN = 96`` -> 4% house edge). The data is deterministic for a given seed.
"""

from __future__ import annotations

import argparse
import json
import random
from collections import Counter
from datetime import UTC, datetime, timedelta
from typing import Any

from analytics.events import EventType
from analytics.storage import get_connection, init_db
from CONSTANTS import get_return_ratio

# All 11 games in the pygame app. Each uses the same configured RTP via
# CONSTANTS.get_return_ratio()/payout_scale(), so the theoretical edge is equal.
GAMES = [
    "Blackjack",
    "CoinFlip",
    "Dice",
    "DragonTower",
    "HiLo",
    "Keno",
    "Limbo",
    "Mines",
    "Plinko",
    "Pump",
    "Roulette",
]

# Simulation archetypes. Weights mirror the dashboard's value tiers
# (Whale ~5%, High Value ~15%, Regular ~60%, Minnow ~20%).
ARCHETYPES: dict[str, dict[str, Any]] = {
    "whale": {
        "weight": 0.05,
        "bet_range": (50.0, 200.0),
        "sessions_mult": 2.2,
        "mean_gap_days": 3.0,
    },
    "high_value": {
        "weight": 0.15,
        "bet_range": (20.0, 80.0),
        "sessions_mult": 1.5,
        "mean_gap_days": 5.0,
    },
    "regular": {
        "weight": 0.60,
        "bet_range": (5.0, 25.0),
        "sessions_mult": 0.9,
        "mean_gap_days": 9.0,
    },
    "minnow": {
        "weight": 0.20,
        "bet_range": (0.5, 5.0),
        "sessions_mult": 0.35,
        "mean_gap_days": 18.0,
    },
}

WINDOW_DAYS = 84          # total demo window (12 weeks)
COHORT_WINDOW_DAYS = 56   # signups spread over first 8 weeks -> 8 weekly cohorts


def _ts(dt: datetime) -> str:
    return dt.strftime("%Y-%m-%dT%H:%M:%S.%f") + "Z"


def _assign_archetypes(num_players: int, rng: random.Random) -> list[str]:
    """Return an exact, shuffled archetype list so cohort counts stay stable."""
    counts: dict[str, int] = {}
    remaining = num_players
    names = list(ARCHETYPES.keys())
    for i, name in enumerate(names):
        weight = ARCHETYPES[name]["weight"]
        if i == len(names) - 1:
            counts[name] = remaining
        else:
            count = round(num_players * weight)
            counts[name] = count
            remaining -= count
    pool: list[str] = []
    for name in names:
        pool.extend([name] * max(0, counts[name]))
    rng.shuffle(pool)
    return pool


def seed_database(
    num_players: int = 600,
    sessions_per_player: int = 12,
    bets_per_session: int = 60,
    seed: int = 42,
    reset: bool = True,
) -> dict[str, Any]:
    """Generate realistic synthetic data and write it into SQLite.

    Returns a small summary dict (also useful for tests/CI logs).
    """
    init_db()
    rng = random.Random(seed)

    rtp = get_return_ratio()          # e.g. 0.96
    target_edge = 1.0 - rtp           # e.g. 0.04
    win_prob = rtp / 2.0              # even-money bet pays 2x -> expected RTP = 2p

    conn = get_connection()
    if reset:
        conn.execute("DELETE FROM events")
        conn.execute("DELETE FROM sessions")
        conn.execute("DELETE FROM players")

    now = datetime.now(UTC).replace(microsecond=0)
    start_base = now - timedelta(days=WINDOW_DAYS)

    archetypes = _assign_archetypes(num_players, rng)
    total_sessions = 0
    total_bets = 0

    print(
        f"Seeding {num_players} players ({seed=}, RTP={rtp:.2f}, "
        f"target edge={target_edge * 100:.1f}%, ~{bets_per_session} bets/session)..."
    )

    insert_sql = {
        "start": (
            "INSERT INTO events (event_type, player_id, session_id, timestamp, initial_balance) "
            "VALUES (?, ?, ?, ?, ?)"
        ),
        "bet": (
            "INSERT INTO events (event_type, player_id, session_id, timestamp, game_name, "
            "bet_amount, balance_before, balance_after, house_edge) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)"
        ),
        "win": (
            "INSERT INTO events (event_type, player_id, session_id, timestamp, game_name, "
            "bet_amount, win_amount, balance_before, balance_after, multiplier) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)"
        ),
        "loss": (
            "INSERT INTO events (event_type, player_id, session_id, timestamp, game_name, "
            "bet_amount, loss_amount, balance_before, balance_after) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)"
        ),
        "end": (
            "INSERT INTO events (event_type, player_id, session_id, timestamp, final_balance, "
            "total_bets, total_wins, total_losses, games_played, duration_seconds) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)"
        ),
    }

    # Player aggregate accumulators (avoids expensive per-player UPDATE queries)
    player_agg: dict[str, dict[str, Any]] = {}

    for p_idx, player_type in enumerate(archetypes):
        cfg = ARCHETYPES[player_type]
        player_id = f"player_{p_idx:04d}"
        base_bet = rng.uniform(*cfg["bet_range"])

        # Signup day in first 8 weeks -> 72-hour-ish cohorts across the window
        signup_day = rng.randint(1, COHORT_WINDOW_DAYS - 1)
        session_time = start_base + timedelta(
            days=signup_day,
            hours=rng.randint(8, 22),
            minutes=rng.randint(0, 59),
            seconds=rng.randint(0, 59),
        )

        target_sessions = max(
            1,
            round(
                sessions_per_player
                * cfg["sessions_mult"]
                * rng.uniform(0.7, 1.3)
            ),
        )
        # Hard cap keeps the simulation bounded for long runs
        target_sessions = min(target_sessions, 40)

        p_total_sessions = 0
        p_total_bets = 0.0
        p_total_wins = 0.0
        p_total_losses = 0.0
        p_balance_change = 0.0
        p_duration_sum = 0.0
        p_first_seen: datetime | None = None
        p_last_seen: datetime | None = None
        favorite_counter: Counter[str] = Counter()

        # Equal traffic per game (round-robin with random offset) keeps the
        # realized house edge comparison clean: every game sees the same mix of
        # player types and wager sizes.
        game_offset = rng.randrange(len(GAMES))
        p_bet_index = 0

        created = 0
        while created < target_sessions:
            if session_time >= now - timedelta(minutes=5):
                break

            session_id = f"s{p_idx:04d}_{created:02d}_{rng.getrandbits(16):04x}"
            num_bets = max(5, int(rng.gauss(bets_per_session, bets_per_session * 0.15)))
            num_bets = min(num_bets, bets_per_session * 2)
            initial_balance = round(
                max(10.0, base_bet * num_bets * rng.uniform(1.6, 3.0)), 2
            )
            current_balance = initial_balance

            sess_total_bets = 0.0
            sess_total_wins = 0.0
            sess_total_losses = 0.0
            sess_games = 0
            sess_duration = 0

            ts_start = _ts(session_time)
            start_rows = [(
                EventType.SESSION_START, player_id, session_id, ts_start, initial_balance
            )]

            bet_rows: list[tuple] = []
            win_rows: list[tuple] = []
            loss_rows: list[tuple] = []

            bet_time = session_time
            for _ in range(num_bets):
                if current_balance < 0.01:
                    break
                bet_time = bet_time + timedelta(seconds=rng.randint(15, 120))
                sess_duration = int((bet_time - session_time).total_seconds())

                game_name = GAMES[(game_offset + p_bet_index) % len(GAMES)]
                p_bet_index += 1
                bet_amount = round(base_bet * rng.uniform(0.5, 2.0), 2)
                bet_amount = min(bet_amount, round(current_balance, 2))
                if bet_amount <= 0:
                    break

                balance_before = current_balance
                current_balance = round(current_balance - bet_amount, 2)
                sess_total_bets += bet_amount
                sess_games += 1
                favorite_counter[game_name] += 1
                ts_bet = _ts(bet_time)

                bet_rows.append((
                    EventType.BET, player_id, session_id, ts_bet, game_name,
                    bet_amount, balance_before, current_balance, target_edge,
                ))

                if rng.random() < win_prob:
                    win_amount = round(bet_amount * 2.0, 2)
                    current_balance = round(current_balance + win_amount, 2)
                    sess_total_wins += win_amount
                    win_rows.append((
                        EventType.WIN, player_id, session_id, ts_bet, game_name,
                        bet_amount, win_amount, balance_before - bet_amount,
                        current_balance, 2.0,
                    ))
                else:
                    loss_amount = bet_amount
                    sess_total_losses += loss_amount
                    loss_rows.append((
                        EventType.LOSS, player_id, session_id, ts_bet, game_name,
                        bet_amount, loss_amount, balance_before - bet_amount,
                        current_balance,
                    ))

            if sess_games == 0:
                break

            session_end_time = session_time + timedelta(seconds=max(sess_duration, 60))
            ts_end = _ts(session_end_time)
            end_rows = [(
                EventType.SESSION_END, player_id, session_id, ts_end, current_balance,
                sess_total_bets, sess_total_wins, sess_total_losses,
                sess_games, sess_duration,
            )]

            conn.executemany(insert_sql["start"], start_rows)
            conn.executemany(insert_sql["bet"], bet_rows)
            conn.executemany(insert_sql["win"], win_rows)
            conn.executemany(insert_sql["loss"], loss_rows)
            conn.executemany(insert_sql["end"], end_rows)

            conn.execute(
                """
                INSERT INTO sessions (
                    player_id, session_id, started_at, ended_at, initial_balance,
                    final_balance, total_bets, total_wins, total_losses,
                    games_played, duration_seconds
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    player_id, session_id, ts_start, ts_end, initial_balance,
                    current_balance, sess_total_bets, sess_total_wins,
                    sess_total_losses, sess_games, sess_duration,
                ),
            )

            p_total_sessions += 1
            p_total_bets += sess_total_bets
            p_total_wins += sess_total_wins
            p_total_losses += sess_total_losses
            p_balance_change += current_balance - initial_balance
            p_duration_sum += sess_duration
            p_first_seen = session_time if p_first_seen is None else min(p_first_seen, session_time)
            p_last_seen = session_end_time if p_last_seen is None else max(p_last_seen, session_end_time)
            total_sessions += 1
            total_bets += sess_games
            created += 1

            # Next session: exponential inter-arrival gap -> churn / return curve
            gap_days = rng.expovariate(1.0 / cfg["mean_gap_days"])
            gap_days = max(0.25, gap_days)
            session_time = session_end_time + timedelta(days=gap_days)

        player_agg[player_id] = {
            "first_seen": _ts(p_first_seen) if p_first_seen else _ts(now),
            "last_seen": _ts(p_last_seen) if p_last_seen else _ts(now),
            "total_sessions": p_total_sessions,
            "total_bets": round(p_total_bets, 2),
            "total_wins": round(p_total_wins, 2),
            "total_losses": round(p_total_losses, 2),
            "net_revenue": round(p_total_bets - p_total_wins, 2),
            "lifetime_balance_change": round(p_balance_change, 2),
            "favorite_game": favorite_counter.most_common(1)[0][0] if favorite_counter else None,
            "avg_session_duration": round(
                p_duration_sum / p_total_sessions, 2
            ) if p_total_sessions else 0.0,
        }

        if (p_idx + 1) % max(1, num_players // 10) == 0:
            print(f"  Created {p_idx + 1}/{num_players} players...")

    # Insert player aggregate rows
    conn.executemany(
        """
        INSERT INTO players (
            player_id, first_seen, last_seen, total_sessions, total_bets,
            total_wins, total_losses, net_revenue, lifetime_balance_change,
            favorite_game, avg_session_duration
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        [
            (
                pid, a["first_seen"], a["last_seen"], a["total_sessions"],
                a["total_bets"], a["total_wins"], a["total_losses"],
                a["net_revenue"], a["lifetime_balance_change"],
                a["favorite_game"], a["avg_session_duration"],
            )
            for pid, a in player_agg.items()
        ],
    )

    conn.commit()
    conn.close()

    summary = {
        "players": num_players,
        "sessions": total_sessions,
        "bets": total_bets,
        "seed": seed,
        "rtp": rtp,
        "target_edge_pct": round(target_edge * 100, 2),
        "window_days": WINDOW_DAYS,
        "cohorts": COHORT_WINDOW_DAYS // 7,
    }
    print(
        f"Seeding complete! {total_sessions:,} sessions, {total_bets:,} bets "
        f"(target edge {target_edge * 100:.1f}%)."
    )
    return summary


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Seed PyStake analytics database")
    parser.add_argument("--players", type=int, default=600)
    parser.add_argument("--sessions", type=int, default=12)
    parser.add_argument("--bets", type=int, default=60)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--no-reset", action="store_true")
    args = parser.parse_args()
    summary = seed_database(
        args.players, args.sessions, args.bets,
        seed=args.seed, reset=not args.no_reset,
    )
    print(json.dumps(summary, indent=2))
