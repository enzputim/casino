#!/usr/bin/env python3
"""Run Monte Carlo simulation for game validation (placeholder)."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))


def main():
    parser = argparse.ArgumentParser(description="Run Monte Carlo validation")
    parser.add_argument("--games", default="all", help="Comma-separated game names or 'all'")
    parser.add_argument("--hands", type=int, default=100000, help="Number of hands per game")
    parser.add_argument("--quick", action="store_true", help="Run quick validation (10k hands)")
    args = parser.parse_args()

    if args.quick:
        args.hands = 10000

    print(f"Monte Carlo validation: {args.hands} hands per game")
    print("NOT YET IMPLEMENTED - See analytics/monte_carlo.py (future work)")
    print("\nPlanned implementation:")
    print("  - Headless game runners for all 11 games")
    print("  - Strategies: Flat, Martingale, Kelly, Whale, Minnow")
    print("  - Statistical validation: ±0.1% tolerance, 95% CI")
    print("  - Output: validation_report.json")

    return 0


if __name__ == "__main__":
    sys.exit(main())