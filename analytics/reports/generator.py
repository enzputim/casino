"""Static HTML report generator for the PyStake business dashboard.

Each page is a self-contained story:

* Executive Dashboard     - the headline economics and weekly momentum
* Unit Economics          - how wager volume turns into a 4% margin
* Player Segments         - value tiers, RFM, Pareto and LTV
* Retention & Cohorts     - weekly cohorts, return rates and LTV buildup
* Monte Carlo Validation  - independent NumPy check of the configured RTP
* Methodology             - simulation engine, pipeline, formulas and caveats

Reports are plain HTML + Chart.js with zero build step, written to ``docs/``.
"""

from __future__ import annotations

import json
import math
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pandas as pd
from jinja2 import Environment, FileSystemLoader, select_autoescape

from analytics.metrics import (
    calculate_bet_size_distribution,
    calculate_day_retention,
    calculate_hold_percentage,
    calculate_house_edge_by_game,
    calculate_pareto_curve,
    calculate_revenue_by_game,
    calculate_session_frequency,
    calculate_weekly_revenue,
    get_dataset_summary,
    get_executive_kpis,
)
from analytics.monte_carlo import run_validation
from analytics.segmentation import calculate_ltv_by_segment as seg_ltv
from analytics.segmentation import (
    churn_funnel,
    cohort_ltv_by_week,
    cohort_retention_matrix,
    cohort_summary,
    rfm_segment_summary,
    rfm_segmentation,
    whale_minnow_segmentation,
    whale_minnow_summary,
)
from analytics.storage import get_session_repo
from CONSTANTS import get_return_ratio
from scripts.seed_data import ARCHETYPES, COHORT_WINDOW_DAYS, GAMES, WINDOW_DAYS

TEMPLATE_DIR = Path(__file__).parent / "templates"
OUTPUT_DIR = Path(__file__).parent.parent.parent / "docs"

SIMULATION_SEED = 42

CHART_COLORS = [
    'rgba(60, 180, 120, 0.9)',
    'rgba(59, 130, 246, 0.9)',
    'rgba(168, 85, 247, 0.9)',
    'rgba(245, 158, 11, 0.9)',
    'rgba(239, 68, 68, 0.9)',
    'rgba(20, 184, 166, 0.9)',
    'rgba(236, 72, 153, 0.9)',
    'rgba(132, 204, 22, 0.9)',
    'rgba(251, 146, 60, 0.9)',
    'rgba(96, 165, 250, 0.9)',
    'rgba(192, 132, 252, 0.9)',
]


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


def _cohort_label(value: str) -> str:
    """Turn a cohort period string into 'Week of Mon DD'."""
    start = str(value).split('/')[0].split(' ')[0]
    try:
        dt = datetime.strptime(start, '%Y-%m-%d')
        return f"Week of {dt.strftime('%b %d')}"
    except ValueError:
        return f"Week of {value}"


# ---------------------------------------------------------------------------
# Page data builders
# ---------------------------------------------------------------------------

def generate_executive_dashboard() -> dict[str, Any]:
    """Data for the executive dashboard (index.html)."""
    kpis = get_executive_kpis()
    weekly = calculate_weekly_revenue()

    if not weekly.empty:
        best_idx = weekly['revenue'].idxmax()
        last_rev = float(weekly.iloc[-1]['revenue'])
        momentum = {
            'best_week_label': str(weekly.loc[best_idx, 'week_label']),
            'best_week_revenue': round(float(weekly.loc[best_idx, 'revenue']), 2),
            'latest_week_label': str(weekly.iloc[-1]['week_label']),
            'latest_week_revenue': round(last_rev, 2),
            'avg_weekly_revenue': round(float(weekly['revenue'].mean()), 2),
            'weeks_tracked': len(weekly),
        }
        weekly_chart = {
            'labels': weekly['week_label'].tolist(),
            'datasets': [
                {
                    'type': 'bar',
                    'label': 'House Revenue ($)',
                    'data': weekly['revenue'].tolist(),
                    'backgroundColor': 'rgba(60, 180, 120, 0.8)',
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
        momentum = {
            'best_week_label': '—',
            'best_week_revenue': 0.0,
            'latest_week_label': '—',
            'latest_week_revenue': 0.0,
            'avg_weekly_revenue': 0.0,
            'weeks_tracked': 0,
        }
        weekly_chart = {'labels': [], 'datasets': []}

    return {
        'kpis': kpis,
        'weekly_trend_chart': weekly_chart,
        'momentum': momentum,
    }


def generate_unit_economics() -> dict[str, Any]:
    """Data for the unit economics page."""
    rtp = get_return_ratio()
    target_edge = round((1.0 - rtp) * 100.0, 2)
    target_rtp = round(rtp * 100.0, 2)

    hold = calculate_hold_percentage()
    house_edge = calculate_house_edge_by_game().copy()
    revenue = calculate_revenue_by_game()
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
    game_count = len(rows)
    overall_avg_bet = 0.0
    if house_edge is not None and not house_edge.empty:
        total_count = int(house_edge['bet_count'].sum())
        if total_count:
            overall_avg_bet = round(float(house_edge['total_bets'].sum()) / total_count, 2)

    if rows:
        bar_colors = [
            'rgba(60, 180, 120, 0.85)' if r['within_ci'] else 'rgba(245, 158, 11, 0.85)'
            for r in rows
        ]
        house_edge_chart = {
            'labels': [r['game_name'] for r in rows],
            'datasets': [
                {
                    'type': 'bar',
                    'label': 'Realized House Edge %',
                    'data': [r['house_edge_pct'] for r in rows],
                    'backgroundColor': bar_colors,
                    'borderRadius': 5,
                    'order': 2,
                },
                {
                    'type': 'line',
                    'label': f'Theoretical Target {target_edge:.1f}%',
                    'data': [target_edge] * len(rows),
                    'borderColor': 'rgba(245, 158, 11, 0.95)',
                    'backgroundColor': 'rgba(245, 158, 11, 0.0)',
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

    if not revenue.empty:
        revenue_mix_chart = {
            'labels': revenue['game_name'].tolist(),
            'datasets': [{
                'label': 'House Revenue ($)',
                'data': revenue['revenue'].tolist(),
                'backgroundColor': 'rgba(60, 180, 120, 0.8)',
                'borderRadius': 5,
            }],
        }
    else:
        revenue_mix_chart = {'labels': [], 'datasets': []}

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

    return {
        'hold': hold,
        'house_edge_table': rows,
        'house_edge_chart': house_edge_chart,
        'revenue_mix_chart': revenue_mix_chart,
        'bet_dist_chart': bet_dist_chart,
        'overall_avg_bet': overall_avg_bet,
        'games_within_ci': games_within_ci,
        'game_count': game_count,
        'target_edge_pct': target_edge,
        'target_rtp_pct': target_rtp,
    }


def _order_segments(df: pd.DataFrame, column: str = 'segment') -> pd.DataFrame:
    order = ['Whale', 'High Value', 'Regular', 'Minnow']
    if df.empty or column not in df.columns:
        return df
    return (
        df.set_index(column)
        .reindex(order)
        .dropna(how='all')
        .reset_index()
    )


def generate_player_segments() -> dict[str, Any]:
    """Data for the player segments page."""
    rfm_segmentation()
    rfm_summary = rfm_segment_summary()
    whale_minnow_segmentation()
    whale_summary = _order_segments(whale_minnow_summary())
    ltv = _order_segments(seg_ltv())
    pareto = calculate_pareto_curve()
    churn = churn_funnel()

    whale_rows = whale_summary.to_dict('records') if not whale_summary.empty else []
    ltv_rows = ltv.to_dict('records') if not ltv.empty else []
    rfm_rows = rfm_summary.to_dict('records') if not rfm_summary.empty else []

    whale_chart = {
        'labels': [r['segment'] for r in whale_rows],
        'datasets': [
            {
                'label': '% of Players',
                'data': [r['player_pct'] for r in whale_rows],
                'backgroundColor': 'rgba(100, 116, 139, 0.75)',
                'borderRadius': 5,
            },
            {
                'label': '% of House Revenue',
                'data': [r['revenue_pct'] for r in whale_rows],
                'backgroundColor': 'rgba(60, 180, 120, 0.85)',
                'borderRadius': 5,
            },
        ],
    }

    ltv_chart = {
        'labels': [r['segment'] for r in ltv_rows],
        'datasets': [{
            'label': 'Estimated LTV per Player ($)',
            'data': [r['avg_ltv'] for r in ltv_rows],
            'backgroundColor': ['rgba(245, 158, 11, 0.85)', 'rgba(60, 180, 120, 0.85)', 'rgba(59, 130, 246, 0.85)', 'rgba(100, 116, 139, 0.75)'][:len(ltv_rows)],
            'borderRadius': 5,
        }],
    }

    rfm_chart = {
        'labels': [r['rfm_segment'] for r in rfm_rows],
        'datasets': [{
            'label': 'House Revenue ($)',
            'data': [r['total_revenue'] for r in rfm_rows],
            'backgroundColor': 'rgba(139, 92, 246, 0.8)',
            'borderRadius': 5,
        }],
    }

    pareto_chart = {
        'labels': [0.0] + list(pareto.get('player_pct', [])),
        'datasets': [{
            'label': 'Cumulative % of Positive House Revenue',
            'data': [0.0] + list(pareto.get('cumulative_revenue_pct', [])),
            'borderColor': 'rgba(245, 158, 11, 0.95)',
            'backgroundColor': 'rgba(245, 158, 11, 0.12)',
            'borderWidth': 2,
            'pointRadius': 0,
            'fill': True,
            'tension': 0.25,
        }],
    }

    churn_chart = {
        'labels': ['Minimal', 'Low', 'Medium', 'High', 'Critical'],
        'datasets': [{
            'label': 'Players',
            'data': [churn.get('minimal', 0), churn.get('low', 0), churn.get('medium', 0), churn.get('high', 0), churn.get('critical', 0)],
            'backgroundColor': [
                'rgba(34, 197, 94, 0.8)',
                'rgba(74, 222, 128, 0.8)',
                'rgba(234, 179, 8, 0.8)',
                'rgba(249, 115, 22, 0.8)',
                'rgba(239, 68, 68, 0.8)',
            ],
            'borderRadius': 4,
        }],
    }

    whale_row: dict[str, Any] = next((r for r in whale_rows if r.get('segment') == 'Whale'), {})
    whale_ltv_row: dict[str, Any] = next((r for r in ltv_rows if r.get('segment') == 'Whale'), {})
    at_risk_count = int(churn.get('high', 0)) + int(churn.get('critical', 0))

    return {
        'rfm_summary_table': rfm_rows,
        'rfm_segment_chart': rfm_chart,
        'whale_summary_table': whale_rows,
        'whale_chart': whale_chart,
        'pareto_curve_chart': pareto_chart,
        'pareto': pareto,
        'ltv_table': ltv_rows,
        'ltv_chart': ltv_chart,
        'churn_funnel': churn,
        'churn_chart': churn_chart,
        'whale_kpis': {
            'count': whale_row.get('player_count', 0),
            'player_pct': whale_row.get('player_pct', 0),
            'revenue_pct': whale_row.get('revenue_pct', 0),
            'avg_ltv': whale_ltv_row.get('avg_ltv', 0),
            'at_risk_count': at_risk_count,
            'critical_count': int(churn.get('critical', 0)),
        },
    }


def _latest_session_period() -> pd.Period | None:
    """Latest session week across the dataset, used to mask future cohort cells."""
    repo = get_session_repo()
    sessions = repo.get_sessions_df()
    repo.close()
    if sessions.empty or 'started_at' not in sessions.columns:
        return None
    stamps = pd.to_datetime(sessions['started_at'], errors='coerce').dropna()
    if stamps.empty:
        return None
    if getattr(stamps.dt, 'tz', None) is not None:
        stamps = stamps.dt.tz_localize(None)
    return stamps.max().to_period('W')


def _cohort_period(cohort_week: str) -> pd.Period | None:
    start = str(cohort_week).split('/')[0].split(' ')[0]
    try:
        return pd.Period(pd.Timestamp(start), freq='W')
    except (ValueError, TypeError):
        return None


def generate_retention() -> dict[str, Any]:
    """Data for the retention & cohorts page."""
    cohort_matrix = cohort_retention_matrix()
    summary_df = cohort_summary()
    day_retention = calculate_day_retention()
    session_freq = calculate_session_frequency()
    ltv_df = cohort_ltv_by_week()

    summary_rows = summary_df.to_dict('records') if not summary_df.empty else []
    summary_map = {str(r['cohort_week']): r for r in summary_rows}
    latest_period = _latest_session_period()

    def observed_limit(cohort_week: str) -> int:
        period = _cohort_period(cohort_week)
        if period is None or latest_period is None:
            return 0
        return max(0, int((latest_period - period).n))

    # --- Cohort retention heatmap (mark future weeks as unobserved) --------
    week_cols = [c for c in cohort_matrix.columns if c.startswith('Week')] if not cohort_matrix.empty else []
    week_cols = sorted(week_cols, key=lambda c: int(c.split()[1]))
    heatmap_rows: list[dict[str, Any]] = []
    if not cohort_matrix.empty:
        for _, row in cohort_matrix.iterrows():
            cw = str(row['cohort_week'])
            limit = observed_limit(cw)
            cells: list[dict[str, Any]] = []
            for col in week_cols:
                week_num = int(col.split()[1])
                if week_num <= limit:
                    val = row.get(col, 0)
                    val_num = 0.0 if pd.isna(val) else float(val)
                    cells.append({'week': col, 'value': round(val_num, 1), 'observed': True})
                else:
                    cells.append({'week': col, 'value': None, 'observed': False})
            heatmap_rows.append({
                'cohort_label': summary_map.get(cw, {}).get('cohort_label', _cohort_label(cw)),
                'players': int(summary_map.get(cw, {}).get('players', 0) or 0),
                'cells': cells,
            })

    cohort_heatmap = {'weeks': week_cols, 'rows': heatmap_rows}

    # --- Cohort LTV chart and Week N_cum table ----------------------------
    ltv_week_cols = [c for c in ltv_df.columns if c.startswith('Week')] if not ltv_df.empty else []
    ltv_week_cols = sorted(ltv_week_cols, key=lambda c: int(c.split()[1]))
    ltv_datasets: list[dict[str, Any]] = []
    ltv_table_rows: list[dict[str, Any]] = []
    if not ltv_df.empty:
        for idx, (_, row) in enumerate(ltv_df.iterrows()):
            cw = str(row['cohort_week'])
            limit = observed_limit(cw)
            color = CHART_COLORS[idx % len(CHART_COLORS)]
            chart_data: list[float | None] = []
            table_cells: list[dict[str, Any]] = []
            for col in ltv_week_cols:
                week_num = int(col.split()[1])
                raw = row.get(col, 0)
                val = 0.0 if pd.isna(raw) else float(raw)
                if week_num <= limit:
                    chart_data.append(round(val, 2))
                    table_cells.append({'header': f'{col}_cum', 'value': round(val, 2)})
                else:
                    chart_data.append(None)
                    table_cells.append({'header': f'{col}_cum', 'value': None})
            label = summary_map.get(cw, {}).get('cohort_label', str(row.get('cohort_label', _cohort_label(cw))))
            ltv_datasets.append({
                'label': label,
                'data': chart_data,
                'borderColor': color,
                'backgroundColor': color,
                'fill': False,
                'tension': 0.3,
                'pointRadius': 2,
                'borderWidth': 2,
                'spanGaps': False,
            })
            ltv_table_rows.append({
                'cohort_label': label,
                'players': int(summary_map.get(cw, {}).get('players', 0) or 0),
                'weeks': table_cells,
            })

    cohort_ltv_chart = {'labels': ltv_week_cols, 'datasets': ltv_datasets}
    ltv_week_headers = [f'{col}_cum' for col in ltv_week_cols]

    # --- Session frequency distribution ------------------------------------
    if not session_freq.empty:
        session_freq_chart = {
            'labels': [str(v) for v in session_freq['frequency_bucket'].tolist()],
            'datasets': [{
                'label': '% of Players',
                'data': session_freq['pct'].tolist(),
                'counts': session_freq['player_count'].tolist(),
                'backgroundColor': 'rgba(59, 130, 246, 0.8)',
                'borderRadius': 5,
            }],
        }
    else:
        session_freq_chart = {'labels': [], 'datasets': []}

    return {
        'cohort_heatmap': cohort_heatmap,
        'cohort_ltv_chart': cohort_ltv_chart,
        'cohort_ltv_table': ltv_table_rows,
        'ltv_week_headers': ltv_week_headers,
        'cohorts_tracked': len(summary_rows),
        'day_retention': day_retention,
        'session_freq_chart': session_freq_chart,
    }


def generate_monte_carlo() -> dict[str, Any]:
    """Data for Monte Carlo validation page (computed independently with numpy)."""
    validation = run_validation(num_bets_per_game=100_000, seed=12345)
    results = validation['results']

    if results:
        bar_colors = [
            'rgba(60, 180, 120, 0.85)' if r['within_ci'] else 'rgba(245, 158, 11, 0.85)'
            for r in results
        ]
        validation_chart = {
            'labels': [r['game_name'] for r in results],
            'datasets': [
                {
                    'type': 'bar',
                    'label': 'Simulated Edge %',
                    'data': [r['simulated_edge_pct'] for r in results],
                    'backgroundColor': bar_colors,
                    'borderRadius': 5,
                    'ciLow': [r['ci_low_pct'] for r in results],
                    'ciHigh': [r['ci_high_pct'] for r in results],
                    'withinCi': [r['within_ci'] for r in results],
                    'order': 2,
                },
                {
                    'type': 'line',
                    'label': 'Theoretical Target %',
                    'data': [r['theoretical_edge_pct'] for r in results],
                    'borderColor': 'rgba(245, 158, 11, 0.95)',
                    'backgroundColor': 'rgba(245, 158, 11, 0.0)',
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
        validation_chart = {'labels': [], 'datasets': []}

    return {
        'validation_results': results,
        'validation_summary': validation['summary'],
        'validation_chart': validation_chart,
        'num_bets_per_game': validation['num_bets_per_game'],
        'target_edge_pct': validation['target_edge_pct'],
        'target_rtp_pct': validation['target_rtp_pct'],
    }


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
    return {
        'archetypes': archetypes,
        'simulation_params': {
            'games': GAMES,
            'window_days': WINDOW_DAYS,
            'cohort_window_days': COHORT_WINDOW_DAYS,
            'seed': SIMULATION_SEED,
        },
    }


PAGE_GENERATORS = {
    'index': generate_executive_dashboard,
    'unit-economics': generate_unit_economics,
    'player-segments': generate_player_segments,
    'retention': generate_retention,
    'monte-carlo': generate_monte_carlo,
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
