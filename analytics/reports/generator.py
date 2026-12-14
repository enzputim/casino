"""Static HTML report generator for PyStake business dashboard."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from jinja2 import Environment, FileSystemLoader, select_autoescape

from analytics.metrics import (
    calculate_bet_size_distribution,
    calculate_day_retention,
    calculate_game_popularity,
    calculate_hold_percentage,
    calculate_house_edge_by_game,
    calculate_pareto_revenue_share,
    calculate_revenue_by_game,
    calculate_risk_return_scatter,
    calculate_session_frequency,
    calculate_session_metrics,
    calculate_volatility_by_game,
    get_executive_kpis,
)
from analytics.segmentation import calculate_ltv_by_segment as seg_ltv
from analytics.segmentation import (
    churn_funnel,
    cohort_retention_matrix,
    cohort_revenue_matrix,
    rfm_segment_summary,
    rfm_segmentation,
    whale_minnow_segmentation,
    whale_minnow_summary,
)

TEMPLATE_DIR = Path(__file__).parent / "templates"
OUTPUT_DIR = Path(__file__).parent.parent.parent / "docs"


def _format_currency(num: float, decimals: int = 2) -> str:
    if num is None:
        return '—'
    if num >= 1e9:
        return f"${num / 1e9:.{decimals}f}B"
    if num >= 1e6:
        return f"${num / 1e6:.{decimals}f}M"
    if num >= 1e3:
        return f"${num / 1e3:.{decimals}f}K"
    return f"${num:,.{decimals}f}"


def _format_number(num: float, decimals: int = 0) -> str:
    if num is None:
        return '—'
    if num >= 1e9:
        return f"{num / 1e9:.{decimals}f}B"
    if num >= 1e6:
        return f"{num / 1e6:.{decimals}f}M"
    if num >= 1e3:
        return f"{num / 1e3:.{decimals}f}K"
    return f"{num:,.{decimals}f}"


def _format_percent(num: float, decimals: int = 1) -> str:
    if num is None:
        return '—'
    return f"{num:.{decimals}f}%"


def _df_to_json(df: pd.DataFrame) -> str:
    """Convert DataFrame to JSON string for embedding in HTML."""
    return df.to_json(orient='records', date_format='iso')


def _df_to_chartjs(df: pd.DataFrame, x_col: str, y_col: str, label: str = "") -> dict:
    """Convert DataFrame to Chart.js dataset format."""
    return {
        'labels': df[x_col].tolist() if x_col in df.columns else [],
        'datasets': [{
            'label': label or y_col,
            'data': df[y_col].tolist() if y_col in df.columns else [],
            'borderColor': 'rgb(60, 180, 120)',
            'backgroundColor': 'rgba(60, 180, 120, 0.1)',
            'fill': True,
            'tension': 0.3,
        }]
    }


def generate_executive_dashboard() -> dict[str, Any]:
    """Data for executive dashboard (index.html)."""
    kpis = get_executive_kpis()
    house_edge = calculate_house_edge_by_game()
    revenue = calculate_revenue_by_game()
    game_pop = calculate_game_popularity()
    pareto = calculate_pareto_revenue_share()
    retention = calculate_day_retention()
    session_metrics = calculate_session_metrics()

    return {
        'kpis': kpis,
        'house_edge_chart': _df_to_chartjs(house_edge.head(10), 'game_name', 'house_edge_pct', 'House Edge %'),
        'revenue_chart': _df_to_chartjs(revenue.head(10), 'game_name', 'revenue', 'Revenue ($)'),
        'popularity_chart': _df_to_chartjs(game_pop.head(10), 'game_name', 'bet_count', 'Bet Count'),
        'pareto': pareto,
        'retention': retention,
        'session_metrics': session_metrics,
    }


def generate_unit_economics() -> dict[str, Any]:
    """Data for unit economics page."""
    house_edge = calculate_house_edge_by_game()
    hold = calculate_hold_percentage()
    revenue = calculate_revenue_by_game()
    bet_dist = calculate_bet_size_distribution()
    vol = calculate_volatility_by_game()
    risk_return = calculate_risk_return_scatter()

    return {
        'hold': hold,
        'house_edge_table': house_edge.to_json(orient='records'),
        'house_edge_chart': _df_to_chartjs(house_edge, 'game_name', 'house_edge_pct', 'House Edge %'),
        'revenue_chart': _df_to_chartjs(revenue, 'game_name', 'revenue', 'Revenue ($)'),
        'bet_dist_chart': _df_to_chartjs(bet_dist, 'bet_bucket', 'pct_of_volume', '% of Volume'),
        'volatility_table': vol.to_json(orient='records'),
        'risk_return_chart': {
            'datasets': [{
                'label': 'Games',
                'data': risk_return.apply(lambda r: {'x': r['volatility_cv'], 'y': r['house_edge_pct'], 'r': r['total_bets'] / 1000}, axis=1).tolist(),
                'backgroundColor': 'rgba(60, 180, 120, 0.6)',
            }]
        } if not risk_return.empty else {'datasets': []},
    }


def generate_player_segments() -> dict[str, Any]:
    """Data for player segments page."""
    rfm_segmentation()
    rfm_summary = rfm_segment_summary()
    whale_minnow_segmentation()
    whale_summary = whale_minnow_summary()
    ltv = seg_ltv()
    churn = churn_funnel()

    return {
        'rfm_summary_table': rfm_summary.to_json(orient='records'),
        'rfm_segment_chart': _df_to_chartjs(rfm_summary, 'rfm_segment', 'total_revenue', 'Revenue by Segment'),
        'whale_summary_table': whale_summary.to_json(orient='records'),
        'whale_pareto_chart': _df_to_chartjs(whale_summary, 'segment', 'revenue_pct', 'Revenue %'),
        'ltv_table': ltv.to_json(orient='records'),
        'ltv_chart': _df_to_chartjs(ltv, 'segment', 'avg_ltv', 'Avg LTV ($)'),
        'churn_funnel': churn,
    }


def generate_retention() -> dict[str, Any]:
    """Data for retention page."""
    cohort_matrix = cohort_retention_matrix()
    cohort_revenue = cohort_revenue_matrix()
    day_retention = calculate_day_retention()
    session_freq = calculate_session_frequency()

    # Prepare cohort matrix for heatmap
    cohort_heatmap = {}
    if not cohort_matrix.empty:
        week_cols = [c for c in cohort_matrix.columns if c.startswith('Week')]
        cohort_heatmap = {
            'cohorts': cohort_matrix['cohort_week'].tolist(),
            'weeks': week_cols,
            'data': cohort_matrix[week_cols].values.tolist(),
        }

    return {
        'cohort_heatmap': cohort_heatmap,
        'cohort_revenue': cohort_revenue.to_json(orient='records') if not cohort_revenue.empty else '[]',
        'day_retention': day_retention,
        'session_freq_chart': _df_to_chartjs(session_freq, 'frequency_bucket', 'pct', '% of Players'),
    }


def generate_monte_carlo() -> dict[str, Any]:
    """Data for Monte Carlo validation page (placeholder for future)."""
    # This will be populated when Monte Carlo is implemented
    return {
        'validation_results': '[]',
        'note': 'Monte Carlo validation not yet implemented. See business plan for future work.',
    }


def generate_methodology() -> dict[str, Any]:
    """Data for methodology page."""
    return {
        'metrics_definitions': {
            'house_edge': '1 - (Total Payouts / Total Bets) = Total Losses / Total Bets',
            'hold_percentage': 'Same as house edge; the percentage of wagered money the house keeps',
            'arpu': 'Average Revenue Per User = Total Revenue / Total Players',
            'arppu': 'Average Revenue Per Paying User = Total Revenue / Players Who Bet',
            'ltv': 'Lifetime Value = Avg Weekly Revenue / Weekly Churn Rate * 52 (annualized)',
            'rfm': 'Recency (days since last session), Frequency (sessions), Monetary (net revenue)',
            'pareto': 'Top 20% of players by revenue share',
            'cohort_retention': '% of cohort returning in Week N after signup',
            'churn_risk': 'Weighted score: 40% recency, 20% frequency, 20% revenue, 20% engagement',
        },
        'assumptions': [
            'Simulated balance only — no real money',
            'Player ID persists across sessions (UUID stored locally)',
            'House edge theoretical = 1% (RETURN = 99% in CONSTANTS.py)',
            'Churn rates by segment are estimated (Whale 5%, High Value 10%, Regular 15%, Minnow 20%)',
            'Sessions defined by MainMenu deposit → game play → return to menu',
        ],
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
    """Generate all HTML reports."""
    output_dir = output_dir or OUTPUT_DIR
    output_dir.mkdir(parents=True, exist_ok=True)

    env = Environment(
        loader=FileSystemLoader(TEMPLATE_DIR),
        autoescape=select_autoescape(['html', 'xml']),
    )
    
    # Register custom filters
    env.filters['formatCurrency'] = _format_currency
    env.filters['formatNumber'] = _format_number
    env.filters['formatPercent'] = _format_percent

    # Copy static assets (none needed - using CDN)
    # Render each page
    for page_name, generator in PAGE_GENERATORS.items():
        template = env.get_template(f'{page_name}.html')
        data = generator()
        data['generated_at'] = datetime.now(UTC).isoformat().replace('+00:00', 'Z')
        html = template.render(data=data, page=page_name, **data)
        output_path = output_dir / f'{page_name}.html'
        output_path.write_text(html, encoding='utf-8')
        print(f"Generated: {output_path}")

    # Generate data JSON for potential API use
    all_data = {name: gen() for name, gen in PAGE_GENERATORS.items()}
    (output_dir / 'data.json').write_text(json.dumps(all_data, default=str, indent=2), encoding='utf-8')
    print(f"Generated: {output_dir / 'data.json'}")

    print(f"\nAll reports generated in {output_dir}")
    print("Deploy to GitHub Pages by pushing docs/ folder")


if __name__ == '__main__':
    import pandas as pd
    generate_all_reports()