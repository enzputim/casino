"""Static HTML report generator for the PyStake business dashboard.

Each page is a self-contained story:

* Executive Dashboard     - the headline economics and weekly momentum
* Unit Economics          - how wager volume turns into a 4% margin
* Player Value            - value tiers and wager-volume concentration
* Big Winners & Losers    - biggest real outcomes per tier + theoretical chance
* Risk & Volatility       - observed daily and session P&L risk
* Methodology             - simulation engine, pipeline, formulas and caveats

Reports are plain HTML + Chart.js with zero build step, written to ``docs/``.
"""

from __future__ import annotations

import json
import math
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import numpy as np
from jinja2 import Environment, FileSystemLoader, select_autoescape

from analytics.metrics import (
    calculate_bet_size_distribution,
    calculate_daily_ggr,
    calculate_empirical_ahead_curve,
    calculate_extreme_players,
    calculate_hold_percentage,
    calculate_house_edge_by_game,
    calculate_player_value_tiers,
    calculate_realized_edge_curve,
    calculate_risk_profile,
    calculate_weekly_revenue,
    get_dataset_summary,
    get_executive_kpis,
)
from CONSTANTS import get_return_ratio
from scripts.seed_data import ARCHETYPES, COHORT_WINDOW_DAYS, GAMES, WINDOW_DAYS

TEMPLATE_DIR = Path(__file__).parent / "templates"
OUTPUT_DIR = Path(__file__).parent.parent.parent / "docs"

SIMULATION_SEED = 42


# ---------------------------------------------------------------------------
# Formatting helpers (registered as Jinja filters)
# ---------------------------------------------------------------------------

def _format_currency(num: float | None, decimals: int = 2) -> str:
    if num is None:
        return '—'
    sign = '-' if num < 0 else ''
    value = abs(num)
    if value >= 1e9:
        return f"{sign}${value / 1e9:.{decimals}f}B"
    if value >= 1e6:
        return f"{sign}${value / 1e6:.{decimals}f}M"
    if value >= 1e3:
        return f"{sign}${value / 1e3:.{decimals}f}K"
    return f"{sign}${value:,.{decimals}f}"


def _format_number(num: float | None, decimals: int = 0) -> str:
    if num is None:
        return '—'
    if abs(num) >= 1e9:
        return f"{num / 1e9:.{decimals}f}B"
    if abs(num) >= 1e6:
        return f"{num / 1e6:.{decimals}f}M"
    if abs(num) >= 1e3:
        return f"{num / 1e3:.{decimals}f}K"
    return f"{num:,.{decimals}f}"


def _format_percent(num: float | None, decimals: int = 1) -> str:
    if num is None:
        return '—'
    return f"{num:.{decimals}f}%"


def _format_date(value: str | None) -> str:
    """Turn an ISO timestamp into 'Mon DD, YYYY'."""
    if not value:
        return '—'
    try:
        return datetime.fromisoformat(str(value)).strftime('%b %d, %Y')
    except ValueError:
        return str(value)[:10]


# ---------------------------------------------------------------------------
# Page data builders
# ---------------------------------------------------------------------------

def generate_executive_dashboard() -> dict[str, Any]:
    """Data for the executive dashboard (index.html)."""
    kpis = get_executive_kpis()
    weekly = calculate_weekly_revenue()

    if not weekly.empty:
        weekly_chart = {
            'labels': weekly['week_label'].tolist(),
            'datasets': [
                {
                    'type': 'bar',
                    'label': 'House Revenue ($)',
                    'data': weekly['revenue'].tolist(),
                    'backgroundColor': [
                        'rgba(239, 68, 68, 0.8)' if v < 0 else 'rgba(60, 180, 120, 0.8)'
                        for v in weekly['revenue']
                    ],
                    'borderRadius': 6,
                    'yAxisID': 'y',
                    'order': 2,
                },
                {
                    'type': 'line',
                    'label': 'Wager Volume ($)',
                    'data': weekly['wagers'].tolist(),
                    'borderColor': 'rgba(59, 130, 246, 0.95)',
                    'backgroundColor': 'rgba(59, 130, 246, 0.12)',
                    'borderWidth': 2,
                    'pointRadius': 3,
                    'pointBackgroundColor': 'rgba(59, 130, 246, 1)',
                    'tension': 0.3,
                    'fill': False,
                    'yAxisID': 'y1',
                    'order': 1,
                },
            ],
        }
    else:
        weekly_chart = {'labels': [], 'datasets': []}

    # Headline dollar totals for the homepage (the deep pages carry the
    # percentages; the front page shows the money and the gap to expected).
    rtp = get_return_ratio()
    target_edge = round((1.0 - rtp) * 100.0, 2)
    total_wagered = round(float(kpis['unit_economics']['total_bets']), 2)
    revenue = round(float(kpis['unit_economics']['total_losses']), 2)
    expected_revenue = round(total_wagered * (1.0 - rtp), 2)
    headline = {
        'total_wagered': total_wagered,
        'revenue': revenue,
        'expected_revenue': expected_revenue,
        'revenue_gap': round(revenue - expected_revenue, 2),
        'realized_hold_pct': kpis['unit_economics']['hold_pct'],
        'target_edge_pct': target_edge,
        'arpu': kpis['arpu']['arpu'],
        'total_players': kpis['arpu']['total_players'],
    }

    return {
        'kpis': kpis,
        'weekly_trend_chart': weekly_chart,
        'headline': headline,
    }


def generate_unit_economics() -> dict[str, Any]:
    """Data for the unit economics page."""
    rtp = get_return_ratio()
    target_edge = round((1.0 - rtp) * 100.0, 2)
    target_rtp = round(rtp * 100.0, 2)

    hold = calculate_hold_percentage()
    house_edge = calculate_house_edge_by_game().copy()
    bet_dist = calculate_bet_size_distribution()

    rows: list[dict[str, Any]] = []
    if not house_edge.empty:
        for record in house_edge.to_dict('records'):
            n_bets = int(record.get('bet_count', 0) or 0)
            p_hat = float(record.get('win_rate_pct', 0) or 0) / 100.0
            if n_bets > 0:
                # Even-money model: edge = 1 - 2p, so SE(edge) = 2 * sqrt(p(1-p)/n)
                half = 1.96 * 2.0 * math.sqrt(max(p_hat * (1.0 - p_hat), 0.0) / n_bets) * 100.0
            else:
                half = 0.0
            edge = float(record.get('house_edge_pct', 0) or 0)
            record['target_edge_pct'] = target_edge
            record['edge_gap_pct'] = round(edge - target_edge, 2)
            record['ci_half_pct'] = round(half, 2)
            record['ci_low_pct'] = round(edge - half, 2)
            record['ci_high_pct'] = round(edge + half, 2)
            record['within_ci'] = abs(edge - target_edge) <= half
            rows.append(record)

    games_within_ci = sum(1 for r in rows if r['within_ci'])
    games_above_target = sum(1 for r in rows if float(r['house_edge_pct']) > target_edge)
    game_count = len(rows)

    # Order games by realized edge (highest first) so the revenue chart can
    # use the identical order and the edge/revenue correspondence is visible.
    rows_by_edge = sorted(rows, key=lambda r: float(r['house_edge_pct']), reverse=True)

    if rows:
        bar_colors = [
            'rgba(60, 180, 120, 0.85)' if r['within_ci'] else 'rgba(245, 158, 11, 0.85)'
            for r in rows_by_edge
        ]
        house_edge_chart = {
            'labels': [r['game_name'] for r in rows_by_edge],
            'datasets': [
                {
                    'type': 'bar',
                    'label': 'Realized House Edge %',
                    'data': [r['house_edge_pct'] for r in rows_by_edge],
                    'backgroundColor': bar_colors,
                    'borderRadius': 5,
                    'order': 2,
                },
                {
                    'type': 'line',
                    'label': f'Theoretical Target {target_edge:.1f}%',
                    'data': [target_edge] * len(rows_by_edge),
                    'borderColor': 'rgba(245, 158, 11, 0.95)',
                    'backgroundColor': 'rgba(245, 158, 11, 0.18)',
                    'borderWidth': 2,
                    'borderDash': [6, 4],
                    'pointRadius': 0,
                    'fill': False,
                    'tension': 0,
                    'order': 1,
                },
            ],
        }
    else:
        house_edge_chart = {'labels': [], 'datasets': []}

    if not bet_dist.empty:
        bet_dist_chart = {
            'labels': [str(v) for v in bet_dist['bet_bucket'].tolist()],
            'datasets': [
                {
                    'label': '% of Bets',
                    'data': bet_dist['pct_of_bets'].tolist(),
                    'backgroundColor': 'rgba(100, 116, 139, 0.8)',
                    'borderRadius': 4,
                },
                {
                    'label': '% of Wager Volume',
                    'data': bet_dist['pct_of_volume'].tolist(),
                    'backgroundColor': 'rgba(60, 180, 120, 0.85)',
                    'borderRadius': 4,
                },
            ],
        }
    else:
        bet_dist_chart = {'labels': [], 'datasets': []}

    total_bets = float(hold.get('total_bets', 0.0) or 0.0)
    total_revenue = float(hold.get('total_losses', 0.0) or 0.0)
    per100 = {
        'paid_back': round(100.0 - float(hold.get('hold_pct', 0.0) or 0.0), 2),
        'kept': round(float(hold.get('hold_pct', 0.0) or 0.0), 2),
        'expected_kept': target_edge,
        'volume_plus_1pct': round(total_revenue * 0.01, 0),
        'hold_plus_01pp': round(total_bets * 0.001, 0),
    }

    return {
        'hold': hold,
        'per100': per100,
        'house_edge_chart': house_edge_chart,
        'bet_dist_chart': bet_dist_chart,
        'games_within_ci': games_within_ci,
        'games_above_target': games_above_target,
        'game_count': game_count,
        'target_edge_pct': target_edge,
        'target_rtp_pct': target_rtp,
    }


def generate_player_value() -> dict[str, Any]:
    """Data for the player value page (concentration, not behaviour)."""
    data = calculate_player_value_tiers()
    tiers = data.get('tiers', [])
    data['ahead_chart'] = {
        'labels': [str(r['tier']) for r in tiers],
        'datasets': [{
            'label': '% of players who finished ahead of the house',
            'data': [r['players_ahead_pct'] for r in tiers],
            'backgroundColor': [
                'rgba(245, 158, 11, 0.85)' if str(r['tier']) == 'Whale'
                else 'rgba(59, 130, 246, 0.85)' for r in tiers
            ],
            'borderRadius': 5,
        }],
    }
    return data


def generate_risk() -> dict[str, Any]:
    """Data for the risk & volatility page (observed P&L outcomes)."""
    profile = calculate_risk_profile()
    daily = calculate_daily_ggr()

    longest_streak = 0
    streak = 0
    for value in daily['ggr'] if not daily.empty else []:
        streak = streak + 1 if float(value) < 0 else 0
        longest_streak = max(longest_streak, streak)

    if not daily.empty:
        daily_chart = {
            'labels': daily['day'].tolist(),
            'datasets': [{
                'label': 'Daily house profit/loss ($)',
                'data': [round(float(v), 2) for v in daily['ggr']],
                'backgroundColor': [
                    'rgba(239, 68, 68, 0.8)' if float(v) < 0
                    else 'rgba(60, 180, 120, 0.8)' for v in daily['ggr']
                ],
                'borderRadius': 3,
            }],
        }
    else:
        daily_chart = {'labels': [], 'datasets': []}

    # Theoretical curve: chance a player finishes ahead of the house after
    # n equal-stake even-money bets. Player profit per bet is +1 with
    # p = RTP/2 = 0.48 and -1 otherwise (mean -4%, sd ~1), so by the normal
    # approximation P(ahead) = 1 - Phi(0.04 * sqrt(n) / sqrt(0.9984)).
    from statistics import NormalDist

    _normal = NormalDist()
    _p = get_return_ratio() / 2.0
    _edge = 1.0 - get_return_ratio()
    _var = 4.0 * _p * (1.0 - _p)

    def _p_ahead(n_bets: float) -> float:
        return 1.0 - _normal.cdf(_edge * (n_bets ** 0.5) / (_var**0.5))

    # Both series stop at 1,000 bets: beyond that only a handful of the real
    # 600 players have any history to count.
    _curve_ns = sorted(
        {round(float(v)) for v in np.geomspace(25, 1_000, 24)}
        | {100, 500, 1_000}
    )
    _empirical_points = calculate_empirical_ahead_curve(_curve_ns)
    _empirical_by_n = {int(pt['x']): pt for pt in _empirical_points}
    _empirical_curve = [
        {
            'x': pt['x'],
            'y': pt['y'],
            'windows': pt['windows'],
            'players': pt['players'],
        }
        for pt in _empirical_points
    ]
    _theory_curve = [
        {'x': n, 'y': round(_p_ahead(n) * 100, 2)} for n in _curve_ns
    ]

    ahead_curve_chart = {
        'datasets': [{
            'label': 'Equal-stake model (theory)',
            'data': _theory_curve,
            'borderColor': 'rgba(59, 130, 246, 0.95)',
            'backgroundColor': 'rgba(59, 130, 246, 0.15)',
            'borderWidth': 2,
            'pointRadius': 0,
            'pointHoverRadius': 4,
            'pointHitRadius': 12,
            'tension': 0.25,
            'showLine': True,
            'fill': False,
        }, {
            'label': 'Real players (actual)',
            'data': _empirical_curve,
            'borderColor': 'rgba(245, 158, 11, 0.95)',
            'backgroundColor': 'rgba(245, 158, 11, 0.9)',
            'borderWidth': 2,
            'borderDash': [6, 4],
            'pointRadius': 0,
            'pointHoverRadius': 4,
            'pointHitRadius': 12,
            'tension': 0.2,
            'showLine': True,
            'fill': False,
        }],
    }
    ahead_curve_stats: dict[str, Any] = {}
    for _n in (100, 500, 1_000):
        _real = _empirical_by_n.get(_n, {})
        ahead_curve_stats[f'at_{_n}_real'] = (
            f"{float(_real.get('y', 0.0)):.0f}%" if _real else 'n/a'
        )
        ahead_curve_stats[f'at_{_n}_theory'] = f"{_p_ahead(_n) * 100:.0f}%"
        ahead_curve_stats[f'players_at_{_n}'] = int(_real.get('players', 0))
        ahead_curve_stats[f'runs_at_{_n}'] = int(_real.get('windows', 0))

    # Realized edge curve: cumulative realized house edge after the first n
    # settled bets, chronologically. The dashed target line uses the same x
    # points so index-mode hover pairs the two series cleanly.
    _target_edge_pct = round((1.0 - get_return_ratio()) * 100.0, 2)
    _edge_points = calculate_realized_edge_curve()
    if _edge_points:
        edge_curve_chart = {
            'datasets': [
                {
                    'label': f'{_target_edge_pct:.1f}% target',
                    'data': [
                        {'x': pt['x'], 'y': _target_edge_pct} for pt in _edge_points
                    ],
                    'borderColor': 'rgba(245, 158, 11, 0.95)',
                    'backgroundColor': 'rgba(245, 158, 11, 0.12)',
                    'borderWidth': 1.5,
                    'borderDash': [6, 4],
                    'pointRadius': 0,
                    'pointHoverRadius': 0,
                    'pointHitRadius': 0,
                    'fill': False,
                    'tension': 0,
                },
                {
                    'label': 'Realized house edge',
                    'data': _edge_points,
                    'borderColor': 'rgba(60, 180, 120, 0.95)',
                    'backgroundColor': 'rgba(60, 180, 120, 0.12)',
                    'borderWidth': 2,
                    'pointRadius': 0,
                    'pointHoverRadius': 4,
                    'pointHitRadius': 12,
                    'fill': False,
                    'tension': 0.2,
                },
            ],
        }
    else:
        edge_curve_chart = {'datasets': []}

    edge_curve_stats: dict[str, Any] = {
        'at_100': 'n/a',
        'at_1000': 'n/a',
        'at_10000': 'n/a',
        'at_100000': 'n/a',
        'final_edge': '—',
        'total_bets': 0,
        'players_at_100': 0,
    }
    if _edge_points:
        _edge_by_n = {int(pt['x']): pt for pt in _edge_points}
        for _n in (100, 1_000, 10_000, 100_000):
            _pt = _edge_by_n.get(_n)
            if _pt:
                _val = float(_pt['y'])
                _shown = 0.0 if abs(_val) < 0.05 else _val
                edge_curve_stats[f'at_{_n}'] = f"{_shown:+.1f}%"
            else:
                edge_curve_stats[f'at_{_n}'] = 'n/a'
        _last_point = _edge_points[-1]
        edge_curve_stats['final_edge'] = f"{float(_last_point['y']):.2f}%"
        edge_curve_stats['total_bets'] = int(_last_point['x'])
        edge_curve_stats['players_at_100'] = int(
            _edge_by_n.get(100, {}).get('players', 0)
        )

    profile['daily_chart'] = daily_chart
    profile['longest_losing_streak'] = longest_streak
    profile['ahead_curve_chart'] = ahead_curve_chart
    profile['ahead_curve_stats'] = ahead_curve_stats
    profile['edge_curve_chart'] = edge_curve_chart
    profile['edge_curve_stats'] = edge_curve_stats
    profile['total_revenue'] = round(float(daily['ggr'].sum()), 2) if not daily.empty else 0.0
    return profile


def generate_winners_losers() -> dict[str, Any]:
    """Data for the big winners & losers page (real players + theoretical chance)."""
    extremes = calculate_extreme_players()
    featured = [r for r in extremes['featured'] if r['tier'] != 'Overall']

    if featured:
        result_chart = {
            'labels': [
                f"{r['player_id']} ({r['tier']} {r['outcome'].lower()})" for r in featured
            ],
            'datasets': [{
                'label': 'Net result as % of total wagered',
                'data': [r['net_pct_of_wager'] for r in featured],
                'backgroundColor': [
                    'rgba(60, 180, 120, 0.85)' if r['outcome'] == 'Winner'
                    else 'rgba(239, 68, 68, 0.8)' for r in featured
                ],
                'borderRadius': 5,
            }],
        }
    else:
        result_chart = {'labels': [], 'datasets': []}

    histogram = extremes['histogram']
    if histogram['labels']:
        histogram_chart = {
            'labels': histogram['labels'],
            'expected_counts': histogram['expected_counts'],
            'datasets': [
                {
                    'type': 'bar',
                    'label': 'Players (actual)',
                    'data': histogram['counts'],
                    'backgroundColor': 'rgba(59, 130, 246, 0.8)',
                    'borderRadius': 4,
                    'order': 2,
                },
                {
                    'type': 'line',
                    'label': 'Expected from chance alone',
                    'data': histogram.get('expected_curve', []),
                    'xAxisID': 'x2',
                    'borderColor': 'rgba(245, 158, 11, 0.95)',
                    'backgroundColor': 'rgba(245, 158, 11, 0.18)',
                    'borderWidth': 2,
                    'pointRadius': 0,
                    'pointHoverRadius': 4,
                    'pointHitRadius': 12,
                    'fill': False,
                    'tension': 0.35,
                    'cubicInterpolationMode': 'monotone',
                    'order': 1,
                },
            ],
        }
    else:
        histogram_chart = {'labels': [], 'datasets': []}

    extremes['result_chart'] = result_chart
    extremes['histogram_chart'] = histogram_chart
    return extremes


def generate_methodology() -> dict[str, Any]:
    """Data for the methodology page (mostly static narrative + simulation config)."""
    archetypes = []
    for name, cfg in ARCHETYPES.items():
        bet_range = cfg['bet_range']
        archetypes.append({
            'name': name.replace('_', ' ').title(),
            'weight_pct': round(float(cfg['weight']) * 100),
            'bet_low': float(bet_range[0]),
            'bet_high': float(bet_range[1]),
            'sessions_mult': float(cfg['sessions_mult']),
            'mean_gap_days': float(cfg['mean_gap_days']),
        })
    risk = generate_risk()
    return {
        'archetypes': archetypes,
        'simulation_params': {
            'games': GAMES,
            'window_days': WINDOW_DAYS,
            'cohort_window_days': COHORT_WINDOW_DAYS,
            'seed': SIMULATION_SEED,
        },
        'ahead_curve_stats': risk['ahead_curve_stats'],
        'edge_curve_stats': risk['edge_curve_stats'],
    }


PAGE_GENERATORS = {
    'index': generate_executive_dashboard,
    'unit-economics': generate_unit_economics,
    'player-value': generate_player_value,
    'winners-losers': generate_winners_losers,
    'risk': generate_risk,
    'methodology': generate_methodology,
}


def generate_all_reports(output_dir: Path | None = None) -> None:
    """Generate all HTML reports and data.json."""
    output_dir = output_dir or OUTPUT_DIR
    output_dir.mkdir(parents=True, exist_ok=True)

    env = Environment(
        loader=FileSystemLoader(TEMPLATE_DIR),
        autoescape=select_autoescape(['html', 'xml']),
    )

    env.filters['formatCurrency'] = _format_currency
    env.filters['formatNumber'] = _format_number
    env.filters['formatPercent'] = _format_percent
    env.filters['formatDate'] = _format_date

    now = datetime.now(UTC)
    generated_at = now.isoformat().replace('+00:00', 'Z')
    generated_display = now.strftime('%b %d, %Y · %H:%M UTC')

    rtp = get_return_ratio()
    target_edge = round((1.0 - rtp) * 100.0, 2)
    target_rtp = round(rtp * 100.0, 2)
    dataset = get_dataset_summary()
    dataset.update({
        'target_edge_pct': target_edge,
        'target_rtp_pct': target_rtp,
        'simulation_seed': SIMULATION_SEED,
        'window_days': WINDOW_DAYS,
        'cohort_window_days': COHORT_WINDOW_DAYS,
        'cohorts': COHORT_WINDOW_DAYS // 7,
    })

    all_data: dict[str, Any] = {}
    for page_name, generator in PAGE_GENERATORS.items():
        template = env.get_template(f'{page_name}.html')
        data = generator()
        data['generated_at'] = generated_at
        data['generated_display'] = generated_display
        data['dataset'] = dataset
        data['target_edge_pct'] = target_edge
        data['target_rtp_pct'] = target_rtp
        html = template.render(data=data, page=page_name, **data)
        output_path = output_dir / f'{page_name}.html'
        output_path.write_text(html, encoding='utf-8')
        print(f"Generated: {output_path}")
        all_data[page_name] = data

    (output_dir / 'data.json').write_text(
        json.dumps(all_data, default=str, indent=2), encoding='utf-8'
    )
    print(f"Generated: {output_dir / 'data.json'}")

    print(f"\nAll reports generated in {output_dir}")
    print("Deploy to GitHub Pages by pushing docs/ folder")


if __name__ == '__main__':
    generate_all_reports()
