#!/usr/bin/env python3
"""Generate static business dashboard reports."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

# Add parent directory to path
sys.path.insert(0, str(Path(__file__).parent.parent))

from analytics.reports.generator import generate_all_reports


def main():
    parser = argparse.ArgumentParser(description="Generate PyStake business dashboard")
    parser.add_argument(
        "--output", "-o",
        type=Path,
        default=Path(__file__).parent.parent / "docs",
        help="Output directory (default: docs/)"
    )
    args = parser.parse_args()

    print(f"Generating reports to {args.output}...")
    generate_all_reports(args.output)
    print("Done!")


if __name__ == "__main__":
    main()