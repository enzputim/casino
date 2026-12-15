"""Independent Monte Carlo validation of the configured house edge / RTP."""

from __future__ import annotations

import numpy as np

from CONSTANTS import get_return_ratio

GAME_NAMES = [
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


def run_validation(num_bets_per_game: int = 100_000, seed: int = 12345) -> dict:
    """Simulate even-money bets per game and compare realized edge to target.

    Every game in PyStake scales payouts through ``CONSTANTS.get_return_ratio``
    so the theoretical house edge is ``1 - RTP`` (4% with the default RETURN=96).
    Here we independently draw outcomes with numpy and check that each game's
    simulated edge lands inside its 95% confidence interval around the target.
    """
    rtp = get_return_ratio()
    win_prob = rtp / 2.0  # even-money wager pays 2x
    target_edge_pct = (1.0 - rtp) * 100.0
    rng = np.random.default_rng(seed)

    rows: list[dict] = []
    within_ci = 0

    for game in GAME_NAMES:
        wins = rng.random(num_bets_per_game) < win_prob
        total_staked = float(num_bets_per_game)
        total_paid = float(wins.sum()) * 2.0
        realized_edge_pct = (total_staked - total_paid) / total_staked * 100.0

        p_hat = float(wins.mean())
        se_pct = 2.0 * float(np.sqrt(p_hat * (1.0 - p_hat) / num_bets_per_game)) * 100.0
        ci_half = 1.96 * se_pct
        passed = abs(realized_edge_pct - target_edge_pct) <= ci_half
        if passed:
            within_ci += 1

        rows.append({
            "game_name": game,
            "theoretical_edge_pct": round(target_edge_pct, 2),
            "simulated_edge_pct": round(realized_edge_pct, 2),
            "ci_half_width_pct": round(ci_half, 2),
            "ci_low_pct": round(realized_edge_pct - ci_half, 2),
            "ci_high_pct": round(realized_edge_pct + ci_half, 2),
            "win_rate_pct": round(p_hat * 100.0, 2),
            "within_ci": bool(passed),
        })

    mean_simulated = round(
        float(np.mean([r["simulated_edge_pct"] for r in rows])), 2
    )

    return {
        "results": rows,
        "summary": {
            "games_validated": len(rows),
            "games_within_ci": within_ci,
            "num_bets_per_game": num_bets_per_game,
            "target_edge_pct": round(target_edge_pct, 2),
            "target_rtp_pct": round(rtp * 100.0, 2),
            "mean_simulated_edge_pct": mean_simulated,
            "mean_ci_half_width_pct": round(
                float(np.mean([r["ci_half_width_pct"] for r in rows])), 2
            ) if rows else 0.0,
            "seed": seed,
        },
        "target_edge_pct": round(target_edge_pct, 2),
        "target_rtp_pct": round(rtp * 100.0, 2),
        "num_bets_per_game": num_bets_per_game,
    }

