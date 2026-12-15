#!/usr/bin/env python3
"""Run independent Monte Carlo validation of the configured RTP / house edge."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from analytics.monte_carlo import run_validation


def main() -> int:
    parser = argparse.ArgumentParser(description="Run Monte Carlo RTP validation")
    parser.add_argument("--games", default="all", help="Comma-separated game names or 'all'")
    parser.add_argument("--hands", type=int, default=100000, help="Number of hands per game")
    parser.add_argument("--quick", action="store_true", help="Run quick validation (10k hands)")
    parser.add_argument("--seed", type=int, default=12345, help="Random seed")
    parser.add_argument("--json", action="store_true", help="Print the full JSON payload")
    args = parser.parse_args()

    hands = 10000 if args.quick else args.hands
    validation = run_validation(num_bets_per_game=hands, seed=args.seed)
    results = validation["results"]

    if args.games and args.games.lower() != "all":
        wanted = {g.strip().lower() for g in args.games.split(",") if g.strip()}
        results = [r for r in results if r["game_name"].lower() in wanted]

    if args.json:
        print(json.dumps(validation, indent=2))
        return 0

    summary = validation["summary"]
    print(
        f"Monte Carlo validation: {hands:,} even-money bets per game "
        f"(seed {args.seed}, target edge {summary['target_edge_pct']:.2f}%)"
    )
    print("-" * 78)
    print(f"{'Game':<14}{'Simulated':>11}{'95% CI':>21}{'Win rate':>10}  Result")
    for row in results:
        ci = f"{row['ci_low_pct']:.2f}%..{row['ci_high_pct']:.2f}%"
        status = "within CI" if row["within_ci"] else "outside CI"
        print(
            f"{row['game_name']:<14}{row['simulated_edge_pct']:>10.2f}%"
            f"{ci:>21}{row['win_rate_pct']:>9.2f}%  {status}"
        )
    print("-" * 78)
    print(
        f"Games within 95% CI: {summary['games_within_ci']}/{summary['games_validated']} · "
        f"mean simulated edge: {summary['mean_simulated_edge_pct']:.2f}%"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
