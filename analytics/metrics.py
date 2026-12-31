"""Business metric calculations for PyStake analytics."""

from __future__ import annotations

import itertools
from statistics import NormalDist

import numpy as np
import pandas as pd

from analytics.storage import get_event_repo, get_player_repo, get_session_repo


def _get_events_df() -> pd.DataFrame:
    repo = get_event_repo()
    df = repo.get_events_df()
    repo.close()
    return df


def _get_sessions_df() -> pd.DataFrame:
    repo = get_session_repo()
    df = repo.get_sessions_df()
    repo.close()
    return df


def _get_players_df() -> pd.DataFrame:
    repo = get_player_repo()
    df = repo.get_players_df()
    repo.close()
    return df


# ============================================================================
# UNIT ECONOMICS
# ============================================================================

def calculate_house_edge_by_game() -> pd.DataFrame:
    """
    Calculate actual house edge per game from events.
    House Edge = 1 - (total_payouts / total_bets) = total_losses / total_bets
    """
    events = _get_events_df()
    if events.empty:
        return pd.DataFrame(columns=['game_name', 'total_bets', 'total_wins', 'total_losses', 'house_edge_pct', 'hold_pct'])

    bets = events[events['event_type'] == 'bet'].copy()
    wins = events[events['event_type'] == 'win'].copy()

    if bets.empty:
        return pd.DataFrame(columns=['game_name', 'total_bets', 'total_wins', 'total_losses', 'house_edge_pct', 'hold_pct'])

    bet_agg = bets.groupby('game_name').agg(
        total_bets=('bet_amount', 'sum'),
        bet_count=('bet_amount', 'count'),
        avg_bet=('bet_amount', 'mean'),
    ).reset_index()

    win_agg = wins.groupby('game_name').agg(
        total_wins=('win_amount', 'sum'),
        win_count=('win_amount', 'count'),
    ).reset_index() if not wins.empty else pd.DataFrame(columns=['game_name', 'total_wins', 'win_count'])

    merged = bet_agg.merge(win_agg, on='game_name', how='left')
    merged['total_wins'] = merged['total_wins'].fillna(0)
    merged['win_count'] = merged['win_count'].fillna(0).astype(int)
    merged['total_losses'] = merged['total_bets'] - merged['total_wins']
    # Realized edge can be negative in small samples; keep the raw estimate so
    # variance is visible. It converges to the configured target over many bets.
    merged['house_edge_pct'] = (merged['total_losses'] / merged['total_bets'] * 100).round(2)
    merged['hold_pct'] = merged['house_edge_pct']  # Same calculation
    merged['win_rate_pct'] = (merged['win_count'] / merged['bet_count'] * 100).round(2)

    return merged.sort_values('total_bets', ascending=False)


def calculate_hold_percentage() -> dict:
    """
    Overall hold percentage across all games.
    Hold % = (Total Bets - Total Wins) / Total Bets
    """
    events = _get_events_df()
    if events.empty:
        return {'hold_pct': 0.0, 'total_bets': 0.0, 'total_wins': 0.0, 'total_losses': 0.0}

    bets = events[events['event_type'] == 'bet']['bet_amount'].sum()
    wins = events[events['event_type'] == 'win']['win_amount'].sum()
    losses = bets - wins
    hold_pct = (losses / bets * 100) if bets > 0 else 0.0

    return {
        'hold_pct': round(hold_pct, 2),
        'total_bets': round(bets, 2),
        'total_wins': round(wins, 2),
        'total_losses': round(losses, 2),
    }


def calculate_revenue_by_game() -> pd.DataFrame:
    """Revenue (hold) per game with bet volume."""
    events = _get_events_df()
    if events.empty:
        return pd.DataFrame(columns=['game_name', 'revenue', 'bet_volume', 'margin_pct'])

    bets = events[events['event_type'] == 'bet'].groupby('game_name')['bet_amount'].sum()
    wins = events[events['event_type'] == 'win'].groupby('game_name')['win_amount'].sum()

    df = pd.DataFrame({'bet_volume': bets, 'payouts': wins}).fillna(0)
    df['revenue'] = df['bet_volume'] - df['payouts']
    df['margin_pct'] = (df['revenue'] / df['bet_volume'] * 100).round(2)
    df = df.reset_index().sort_values('revenue', ascending=False)
    return df


def calculate_bet_size_distribution() -> pd.DataFrame:
    """Distribution of bet sizes across all games."""
    events = _get_events_df()
    bets = events[events['event_type'] == 'bet']
    if bets.empty:
        return pd.DataFrame()

    bins = [0, 1, 5, 10, 25, 50, 100, 500, 1000, float('inf')]
    labels = ['$0-1', '$1-5', '$5-10', '$10-25', '$25-50', '$50-100', '$100-500', '$500-1K', '$1K+']
    bets = bets.copy()
    bets['bet_bucket'] = pd.cut(bets['bet_amount'], bins=bins, labels=labels, right=False)

    dist = bets.groupby('bet_bucket', observed=False).agg(
        count=('bet_amount', 'count'),
        total_volume=('bet_amount', 'sum'),
        avg_bet=('bet_amount', 'mean'),
    ).reset_index()
    dist['count'] = dist['count'].fillna(0).astype(int)
    dist['total_volume'] = dist['total_volume'].fillna(0.0)
    dist['avg_bet'] = dist['avg_bet'].fillna(0.0)
    dist['pct_of_bets'] = (dist['count'] / max(dist['count'].sum(), 1) * 100).round(1)
    dist['pct_of_volume'] = (dist['total_volume'] / max(dist['total_volume'].sum(), 1) * 100).round(1)
    dist['bet_bucket'] = dist['bet_bucket'].astype(str)
    return dist


# ============================================================================
# PLAYER ECONOMICS
# ============================================================================

def calculate_arpu() -> dict:
    """Average Revenue Per User (all players)."""
    players = _get_players_df()
    sessions = _get_sessions_df()
    if players.empty or sessions.empty:
        return {'arpu': 0.0, 'arppu': 0.0, 'total_players': 0, 'paying_players': 0}

    total_revenue = sessions['total_bets'].sum() - sessions['total_wins'].sum()
    total_players = len(players)
    paying_players = len(sessions[sessions['total_bets'] > 0]['player_id'].unique())

    arpu = total_revenue / total_players if total_players > 0 else 0
    arppu = total_revenue / paying_players if paying_players > 0 else 0

    return {
        'arpu': round(arpu, 2),
        'arppu': round(arppu, 2),
        'total_players': int(total_players),
        'paying_players': int(paying_players),
        'total_revenue': round(total_revenue, 2),
    }


def calculate_ltv_by_segment() -> pd.DataFrame:
    """Player LTV by RFM segment."""
    players = _get_players_df()
    if players.empty:
        return pd.DataFrame(columns=['segment', 'player_count', 'avg_ltv', 'avg_sessions', 'avg_revenue'])

    # Simple LTV = ARPU * (1 / churn_rate) approximation
    # For now, use revenue per player as proxy
    players = players.copy()
    players['ltv'] = players['net_revenue']  # Simplified

    # Segments based on net_revenue quartiles
    players['segment'] = pd.qcut(
        players['net_revenue'],
        q=4,
        labels=['Minnow', 'Regular', 'High Value', 'Whale'],
        duplicates='drop'
    )

    seg = players.groupby('segment', observed=False).agg(
        player_count=('player_id', 'count'),
        avg_ltv=('ltv', 'mean'),
        avg_sessions=('total_sessions', 'mean'),
        avg_revenue=('net_revenue', 'mean'),
        total_revenue=('net_revenue', 'sum'),
    ).reset_index()
    seg['revenue_share_pct'] = (seg['total_revenue'] / seg['total_revenue'].sum() * 100).round(1)
    return seg


def calculate_pareto_curve() -> dict:
    """Cumulative revenue concentration among profitable players.

    Returns chart-ready lists (percent of profitable players sorted from highest
    revenue to lowest, cumulative % of positive revenue) plus summary numbers.
    """
    players = _get_players_df()
    if players.empty:
        return {
            'player_pct': [],
            'cumulative_revenue_pct': [],
            'top_20_pct_revenue_share': 0.0,
            'total_players': 0,
            'profitable_players': 0,
        }

    profitable = players[players['net_revenue'] > 0].sort_values(
        'net_revenue', ascending=False
    )
    if profitable.empty:
        return {
            'player_pct': [],
            'cumulative_revenue_pct': [],
            'top_20_pct_revenue_share': 0.0,
            'total_players': len(players),
            'profitable_players': 0,
        }

    revenues = profitable['net_revenue'].reset_index(drop=True)
    total = float(revenues.sum())
    n = len(revenues)
    cumulative = (revenues.cumsum() / total * 100).round(2)
    player_pct = [round((i + 1) / n * 100, 1) for i in range(n)]
    top_20_count = max(1, int(n * 0.2))
    top_20_share = round(float(revenues.head(top_20_count).sum()) / total * 100, 1) if total > 0 else 0.0

    return {
        'player_pct': player_pct,
        'cumulative_revenue_pct': cumulative.tolist(),
        'top_20_pct_revenue_share': top_20_share,
        'total_players': len(players),
        'profitable_players': n,
    }


def calculate_pareto_revenue_share() -> dict:
    """Pareto analysis: what % of POSITIVE revenue comes from top 20% of players?
    
    Only considers players with positive net_revenue for the Pareto analysis,
    as negative revenue players (winners) distort the 80/20 principle.
    """
    players = _get_players_df()
    if players.empty:
        return {'top_20_pct_revenue_share': 0.0, 'top_20_pct_players': 0, 'total_players': 0}

    # Only consider players who contributed positive revenue (house profit)
    profitable_players = players[players['net_revenue'] > 0].copy()
    
    if profitable_players.empty:
        return {'top_20_pct_revenue_share': 0.0, 'top_20_pct_players': 0, 'total_players': len(players)}

    profitable_players = profitable_players.sort_values('net_revenue', ascending=False)
    top_20_count = max(1, int(len(profitable_players) * 0.2))
    top_20_revenue = profitable_players.head(top_20_count)['net_revenue'].sum()
    total_positive_revenue = profitable_players['net_revenue'].sum()

    return {
        'top_20_pct_revenue_share': round(top_20_revenue / total_positive_revenue * 100, 1) if total_positive_revenue > 0 else 0,
        'top_20_pct_players': top_20_count,
        'total_players': len(players),
        'profitable_players': len(profitable_players),
        'top_20_revenue': round(top_20_revenue, 2),
        'total_positive_revenue': round(total_positive_revenue, 2),
    }


# ============================================================================
# RETENTION & COHORTS
# ============================================================================

def calculate_cohort_retention_matrix() -> pd.DataFrame:
    """
    Cohort retention matrix: Day 1, Day 7, Day 30 retention by signup week.
    Returns DataFrame with cohorts as rows, retention periods as columns.
    """
    sessions = _get_sessions_df()
    if sessions.empty:
        return pd.DataFrame()

    sessions = sessions.copy()
    sessions['started_at'] = pd.to_datetime(sessions['started_at'])
    sessions['cohort_week'] = sessions.groupby('player_id')['started_at'].transform('min').dt.to_period('W')
    sessions['week_number'] = ((sessions['started_at'] - sessions['cohort_week'].dt.to_timestamp()).dt.days // 7).astype(int)

    cohort_sizes = sessions.groupby('cohort_week')['player_id'].nunique().reset_index()
    cohort_sizes.columns = ['cohort_week', 'cohort_size']

    retention = sessions.groupby(['cohort_week', 'week_number'])['player_id'].nunique().reset_index()
    retention = retention.merge(cohort_sizes, on='cohort_week')
    retention['retention_pct'] = (retention['player_id'] / retention['cohort_size'] * 100).round(1)

    # Pivot to matrix
    matrix = retention.pivot(index='cohort_week', columns='week_number', values='retention_pct')
    matrix.columns = [f'Week {int(c)}' for c in matrix.columns]
    matrix = matrix.fillna(0).reset_index()
    matrix['cohort_week'] = matrix['cohort_week'].astype(str)
    return matrix


def calculate_day_retention() -> dict:
    """Day 1, 7, 30 retention across all players."""
    sessions = _get_sessions_df()
    if sessions.empty:
        return {'day_1': 0.0, 'day_7': 0.0, 'day_30': 0.0}

    sessions = sessions.copy()
    sessions['started_at'] = pd.to_datetime(sessions['started_at'])

    # First session per player
    first_sessions = sessions.sort_values('started_at').groupby('player_id').first().reset_index()
    first_sessions = first_sessions.rename(columns={'started_at': 'first_session'})

    # All sessions
    all_sessions = sessions[['player_id', 'started_at']].copy()

    # Merge to find return sessions
    merged = all_sessions.merge(first_sessions[['player_id', 'first_session']], on='player_id')
    merged['days_diff'] = (merged['started_at'] - merged['first_session']).dt.days

    unique_players = merged['player_id'].nunique()
    # Cumulative return rate: % of players with at least one session within N days
    # of their first session (day 1 <= day 7 <= day 30).
    day_1 = merged[(merged['days_diff'] >= 1) & (merged['days_diff'] <= 1)]['player_id'].nunique() / unique_players * 100
    day_7 = merged[(merged['days_diff'] >= 1) & (merged['days_diff'] <= 7)]['player_id'].nunique() / unique_players * 100
    day_30 = merged[(merged['days_diff'] >= 1) & (merged['days_diff'] <= 30)]['player_id'].nunique() / unique_players * 100

    return {
        'day_1': round(day_1, 1),
        'day_7': round(day_7, 1),
        'day_30': round(day_30, 1),
        'total_players': unique_players,
    }


def calculate_session_frequency() -> pd.DataFrame:
    """Distribution of total sessions per player (lifetime engagement)."""
    sessions = _get_sessions_df()
    if sessions.empty:
        return pd.DataFrame(columns=['frequency_bucket', 'player_count', 'pct'])

    counts = sessions.groupby('player_id').size().reset_index(name='sessions_per_player')

    bins = [0, 4, 8, 16, 32, float('inf')]
    labels = ['1-3', '4-7', '8-15', '16-31', '32+']
    counts['frequency_bucket'] = pd.cut(
        counts['sessions_per_player'], bins=bins, labels=labels, right=False
    )

    dist = counts.groupby('frequency_bucket', observed=False).size().reset_index(name='player_count')
    dist['pct'] = (dist['player_count'] / dist['player_count'].sum() * 100).round(1)
    return dist


def calculate_weekly_revenue() -> pd.DataFrame:
    """Weekly house revenue, wager volume and active sessions over time."""
    sessions = _get_sessions_df()
    if sessions.empty:
        return pd.DataFrame(columns=['week', 'week_label', 'revenue', 'wagers', 'sessions'])

    sessions = sessions.copy()
    sessions['started_at'] = pd.to_datetime(sessions['started_at'], errors='coerce')
    sessions['session_revenue'] = sessions['total_bets'] - sessions['total_wins']
    sessions['week'] = sessions['started_at'].dt.to_period('W')

    weekly = sessions.groupby('week').agg(
        revenue=('session_revenue', 'sum'),
        wagers=('total_bets', 'sum'),
        sessions=('session_id', 'count'),
    ).reset_index().sort_values('week')
    weekly['week_label'] = weekly['week'].apply(lambda p: p.start_time.strftime('%b %d'))
    weekly['week'] = weekly['week'].astype(str)
    weekly['revenue'] = weekly['revenue'].round(2)
    weekly['wagers'] = weekly['wagers'].round(2)
    return weekly


# ============================================================================
# PLAYER VALUE CONCENTRATION
# ============================================================================

TIER_ORDER = ['Whale', 'High Value', 'Regular', 'Minnow']


def _value_tier(wager: float, p95: float, p80: float, p20: float) -> str:
    """Assign a value tier from lifetime wager quantiles (shared by all pages)."""
    if wager >= p95:
        return 'Whale'
    if wager >= p80:
        return 'High Value'
    if wager >= p20:
        return 'Regular'
    return 'Minnow'


def _tier_cutoffs(wagers: pd.Series) -> tuple[float, float, float]:
    return (
        float(wagers.quantile(0.95)),
        float(wagers.quantile(0.80)),
        float(wagers.quantile(0.20)),
    )


def calculate_player_value_tiers() -> dict:
    """Value tiers and wager-volume concentration.

    Players are ranked by lifetime wager volume, the most stable observed
    measure of the size of the relationship. Expected house margin is wager
    volume multiplied by the configured target margin, so it is an
    expectation, not observed cash.
    """
    from CONSTANTS import get_return_ratio

    players = _get_players_df()
    empty = {
        'tiers': [],
        'tier_chart': {'labels': [], 'datasets': []},
        'lorenz_chart': {'labels': [], 'datasets': []},

        'kpis': {
            'top_5_wager_share': 0.0,
            'top_20_wager_share': 0.0,
            'players_for_half_pct': 0.0,
            'players_finished_ahead_pct': 0.0,
            'players_ahead_count': 0,
            'total_players': 0,
        },
        'target_margin_pct': round((1.0 - get_return_ratio()) * 100, 2),
    }
    if players.empty:
        return empty

    players = players.copy()
    players['lifetime_wager'] = players['total_bets'].fillna(0).astype(float)
    players['observed_margin'] = players['net_revenue'].fillna(0).astype(float)
    margin_rate = 1.0 - get_return_ratio()
    players['expected_margin'] = players['lifetime_wager'] * margin_rate

    p95, p80, p20 = _tier_cutoffs(players['lifetime_wager'])
    players['tier'] = players['lifetime_wager'].apply(
        lambda w: _value_tier(float(w), p95, p80, p20)
    )

    summary = players.groupby('tier', observed=False).agg(
        player_count=('player_id', 'count'),
        total_wager=('lifetime_wager', 'sum'),
        avg_wager=('lifetime_wager', 'mean'),
        median_wager=('lifetime_wager', 'median'),
        expected_margin=('expected_margin', 'sum'),
        observed_margin=('observed_margin', 'sum'),
        avg_sessions=('total_sessions', 'mean'),
    ).reset_index()

    order = ['Whale', 'High Value', 'Regular', 'Minnow']
    summary['tier'] = pd.Categorical(summary['tier'], categories=order, ordered=True)
    summary = summary.sort_values('tier').reset_index(drop=True)

    total_wager = float(summary['total_wager'].sum())
    total_expected = float(summary['expected_margin'].sum())
    summary['player_pct'] = (summary['player_count'] / max(summary['player_count'].sum(), 1) * 100).round(1)
    summary['wager_share_pct'] = (summary['total_wager'] / total_wager * 100).round(1) if total_wager else 0.0
    summary['margin_share_pct'] = (
        summary['expected_margin'] / total_expected * 100
    ).round(1) if total_expected else 0.0
    # Scale-free comparisons: realized hold % (vs the configured target) and
    # average wager as a multiple of the average player's wager.
    summary['realized_hold_pct'] = (
        summary['observed_margin'] / summary['total_wager'].replace(0, np.nan) * 100
    ).round(2).fillna(0.0)
    overall_avg_wager = total_wager / max(int(summary['player_count'].sum()), 1)
    summary['avg_vs_average_player'] = (
        summary['avg_wager'] / overall_avg_wager
    ).round(2) if overall_avg_wager else 0.0
    # Share of each tier's players who finished ahead of the house
    # (observed margin < 0 from the house's point of view).
    ahead_by_tier = (
        players.groupby('tier', observed=False)['observed_margin']
        .apply(lambda s: float((s < 0).mean() * 100))
        .round(1)
    )
    summary['players_ahead_pct'] = summary['tier'].astype(str).map(ahead_by_tier.to_dict()).fillna(0.0)
    summary['avg_wager'] = summary['avg_wager'].round(2)
    summary['median_wager'] = summary['median_wager'].round(2)
    summary['total_wager'] = summary['total_wager'].round(2)
    summary['expected_margin'] = summary['expected_margin'].round(2)
    summary['observed_margin'] = summary['observed_margin'].round(2)
    summary['avg_sessions'] = summary['avg_sessions'].round(1)

    tiers = summary.to_dict('records')
    tier_chart = {
        'labels': [str(r['tier']) for r in tiers],
        'datasets': [
            {
                'label': '% of Players',
                'data': [r['player_pct'] for r in tiers],
                'backgroundColor': 'rgba(100, 116, 139, 0.75)',
                'borderRadius': 5,
            },
            {
                'label': '% of Wager Volume',
                'data': [r['wager_share_pct'] for r in tiers],
                'backgroundColor': 'rgba(59, 130, 246, 0.85)',
                'borderRadius': 5,
            },
        ],
    }

    # Lorenz curve: cumulative share of wager volume, largest players first.
    ranked = players['lifetime_wager'].sort_values(ascending=False).reset_index(drop=True)
    n = len(ranked)
    if n and total_wager > 0:
        cumulative = (ranked.cumsum() / total_wager * 100).round(2)
        player_pct = [round((i + 1) / n * 100, 1) for i in range(n)]
        top_5_count = max(1, int(np.ceil(n * 0.05)))
        top_20_count = max(1, int(np.ceil(n * 0.20)))
        top_5_share = round(float(ranked.head(top_5_count).sum()) / total_wager * 100, 1)
        top_20_share = round(float(ranked.head(top_20_count).sum()) / total_wager * 100, 1)
        reached = cumulative[cumulative >= 50.0]
        players_for_half = int(reached.index[0]) + 1 if not reached.empty else n
        players_for_half_pct = round(players_for_half / n * 100, 1)
        lorenz_chart = {
            'labels': player_pct,
            'datasets': [
                {
                    'label': 'Actual concentration',
                    'data': cumulative.tolist(),
                    'borderColor': 'rgba(59, 130, 246, 0.95)',
                    'backgroundColor': 'rgba(59, 130, 246, 0.12)',
                    'borderWidth': 2,
                    'pointRadius': 0,
                    'fill': True,
                    'tension': 0.15,
                },
                {
                    'label': 'Perfect equality',
                    'data': player_pct,
                    'borderColor': 'rgba(148, 163, 184, 0.55)',
                    'backgroundColor': 'rgba(148, 163, 184, 0.18)',
                    'borderDash': [5, 5],
                    'borderWidth': 1.5,
                    'pointRadius': 0,
                    'fill': False,
                    'tension': 0,
                },
            ],
        }
    else:
        top_5_share = 0.0
        top_20_share = 0.0
        players_for_half_pct = 0.0
        lorenz_chart = {'labels': [], 'datasets': []}

    return {
        'tiers': tiers,
        'tier_chart': tier_chart,
        'lorenz_chart': lorenz_chart,
        'kpis': {
            'top_5_wager_share': top_5_share,
            'top_20_wager_share': top_20_share,
            'players_for_half_pct': players_for_half_pct,
            'players_finished_ahead_pct': round(
                float((players['observed_margin'] < 0).mean() * 100), 1
            ) if n else 0.0,
            'players_ahead_count': int((players['observed_margin'] < 0).sum()),
            'total_players': n,
        },
        'target_margin_pct': round(margin_rate * 100, 2),
    }


# ============================================================================
# BIGGEST WINNERS & LOSERS (real players + theoretical chance)
# ============================================================================

def _empty_extreme_row() -> dict:
    return {
        'player_id': '—',
        'tier': '—',
        'outcome': '—',
        'sessions': 0,
        'bets': 0,
        'days_active': 0,
        'wager': 0.0,
        'player_profit': 0.0,
        'expected_profit': 0.0,
        'distance_from_expected': 0.0,
        'typical_swing': 0.0,
        'net_pct_of_wager': 0.0,
        'win_rate_pct': 0.0,
        'z': 0.0,
        'p_one_sided': 1.0,
        'chance_one_in_x': 1,
        'chance_someone_pct': 0.0,
    }


def calculate_empirical_ahead_curve(n_values: list[int]) -> list[dict]:
    """Actual share of real n-bet stretches that finished ahead of the house.

    For every player, their settled win/loss events are put in timestamp order
    and turned into a per-round profit (``win_amount - bet_amount`` on a win,
    ``-loss_amount`` on a loss). For each ``n`` every consecutive n-round
    window inside each player's real history is counted, and the chart value
    is the percentage of those real windows whose cumulative profit is
    positive. Nothing here uses the theoretical win probability or normal
    approximation; it is the observed outcome of the bets in the event log.
    """
    events = _get_events_df()
    if events.empty:
        return []
    outcomes = events[events['event_type'].isin(['win', 'loss'])].copy()
    if outcomes.empty or 'player_id' not in outcomes.columns:
        return []

    for col in ('bet_amount', 'win_amount', 'loss_amount'):
        if col not in outcomes.columns:
            outcomes[col] = 0.0
        outcomes[col] = pd.to_numeric(outcomes[col], errors='coerce').fillna(0.0)

    outcomes['profit'] = np.where(
        outcomes['event_type'] == 'win',
        outcomes['win_amount'].astype(float) - outcomes['bet_amount'].astype(float),
        -outcomes['loss_amount'].astype(float),
    )
    sort_cols = ['player_id'] + [
        col for col in ('timestamp', 'id') if col in outcomes.columns
    ]
    outcomes = outcomes.sort_values(sort_cols, kind='mergesort')

    cum_by_player = [
        np.concatenate([[0.0], np.cumsum(group['profit'].to_numpy(dtype=float))])
        for _, group in outcomes.groupby('player_id', sort=False)
    ]
    if not cum_by_player:
        return []

    points: list[dict] = []
    for n in n_values:
        n_int = int(n)
        ahead = 0
        total = 0
        players = 0
        for cum in cum_by_player:
            rounds = len(cum) - 1
            if rounds < n_int:
                continue
            players += 1
            window = cum[n_int:] - cum[:-n_int]
            ahead += int(np.count_nonzero(window > 0))
            total += int(window.size)
        if total == 0:
            continue
        points.append({
            'x': n_int,
            'y': round(ahead / total * 100.0, 2),
            'windows': total,
            'players': players,
        })
    return points


def calculate_realized_edge_curve(n_values: list[int] | None = None) -> list[dict]:
    """Cumulative realized house edge after the first n settled bets.

    Wins and losses are ordered by timestamp (then id). Each settled bet
    contributes its stake to wager volume and its stake minus payout to house
    profit. The edge at n is cumulative profit divided by cumulative wagers,
    so the curve shows how the realized edge settles toward the configured
    target as the sample grows.
    """
    events = _get_events_df()
    if events.empty:
        return []
    outcomes = events[events['event_type'].isin(['win', 'loss'])].copy()
    if outcomes.empty:
        return []

    for col in ('bet_amount', 'win_amount'):
        if col not in outcomes.columns:
            outcomes[col] = 0.0
        outcomes[col] = pd.to_numeric(outcomes[col], errors='coerce').fillna(0.0)

    sort_cols = [col for col in ('timestamp', 'id') if col in outcomes.columns]
    if sort_cols:
        outcomes = outcomes.sort_values(sort_cols, kind='mergesort')

    stake = outcomes['bet_amount'].to_numpy(dtype=float)
    payout = np.where(
        outcomes['event_type'].to_numpy() == 'win',
        outcomes['win_amount'].to_numpy(dtype=float),
        0.0,
    )
    total_bets = len(outcomes)
    if total_bets == 0:
        return []

    cum_stake = np.cumsum(stake)
    cum_profit = np.cumsum(stake - payout)
    if 'player_id' in outcomes.columns:
        cum_players = np.cumsum(
            (~outcomes['player_id'].astype(str).duplicated()).to_numpy()
        )
    else:
        cum_players = None

    if n_values is None:
        sample_ns = {round(float(v)) for v in np.geomspace(min(50, total_bets), total_bets, 32)}
        sample_ns |= {
            n for n in (100, 1_000, 10_000, 100_000, total_bets) if n <= total_bets
        }
        n_values = sorted(sample_ns)

    points: list[dict] = []
    for n in sorted({int(n) for n in n_values if 0 < int(n) <= total_bets}):
        wagers = float(cum_stake[n - 1])
        if wagers <= 0:
            continue
        profit = float(cum_profit[n - 1])
        points.append({
            'x': n,
            'y': round(profit / wagers * 100.0, 2),
            'wagers': round(wagers, 2),
            'profit': round(profit, 2),
            'players': int(cum_players[n - 1]) if cum_players is not None else 0,
        })
    return points


def calculate_extreme_players() -> dict:
    """Biggest real winners/losers per tier, plus how likely each result was.

    Everything comes from the existing event log — no players are invented
    and no outcomes are re-simulated. ``player_profit`` is from the player's
    point of view (total paid out minus total wagered, i.e. the negation of
    the house's ``net_revenue`` in the players table).

    For each player, conditioning on their actual stake sizes:
    expected profit = -(1 - RTP) x total wagered, and the typical swing
    (standard deviation) = sqrt(4 * p * (1 - p) * sum of stake^2) with
    p = RTP / 2 for the even-money model used to seed the data. The score
    z = (actual - expected) / typical swing says how many typical swings
    away from expectation they finished; ``chance_one_in_x`` converts the
    one-sided normal probability into "1 in X players like this would
    finish at least this far ahead/behind by luck alone".
    """
    from CONSTANTS import get_return_ratio

    empty = {
        'featured': [],
        'most_unusual_winner': _empty_extreme_row(),
        'most_unusual_loser': _empty_extreme_row(),
        'most_average': _empty_extreme_row(),
        'biggest_loser_dollar': _empty_extreme_row(),
        'kpis': {
            'total_players': 0,
            'players_ahead': 0,
            'pct_finished_ahead': 0.0,
            'max_abs_z': 0.0,
            'expected_max_abs_z': 0.0,
            'pct_abs_gt_2': 0.0,
            'count_abs_gt_3': 0,
            'pct_between_minus10_0': 0.0,
        },
        'histogram': {
            'labels': [],
            'counts': [],
            'expected_counts': [],
            'expected_curve': [],
        },
        'win_prob_pct': round(get_return_ratio() / 2.0 * 100, 1),
        'target_edge_pct': round((1.0 - get_return_ratio()) * 100, 2),
    }

    players = _get_players_df()
    events = _get_events_df()
    if players.empty or events.empty:
        return empty

    bets = events[events['event_type'] == 'bet'].copy()
    if bets.empty:
        return empty
    bets['timestamp'] = pd.to_datetime(bets['timestamp'], errors='coerce')
    bets['stake_sq'] = bets['bet_amount'].fillna(0).astype(float) ** 2

    stake_agg = bets.groupby('player_id').agg(
        bet_count=('bet_amount', 'count'),
        sum_stake_sq=('stake_sq', 'sum'),
        first_bet=('timestamp', 'min'),
        last_bet=('timestamp', 'max'),
    ).reset_index()
    win_counts = (
        events[events['event_type'] == 'win'].groupby('player_id').size()
        .rename('win_count').reset_index()
    )

    df = players.merge(stake_agg, on='player_id', how='left').merge(
        win_counts, on='player_id', how='left'
    )
    df['bet_count'] = df['bet_count'].fillna(0).astype(int)
    df['win_count'] = df['win_count'].fillna(0).astype(int)
    df['sum_stake_sq'] = df['sum_stake_sq'].fillna(0).astype(float)
    df = df[df['bet_count'] > 0].copy()
    if df.empty:
        return empty

    rtp = get_return_ratio()
    win_prob = rtp / 2.0
    margin_rate = 1.0 - rtp
    variance_factor = 4.0 * win_prob * (1.0 - win_prob)

    df['wager'] = df['total_bets'].fillna(0).astype(float)
    df['player_profit'] = df['total_wins'].fillna(0).astype(float) - df['wager']
    df['expected_profit'] = -margin_rate * df['wager']
    df['typical_swing'] = np.sqrt(variance_factor * df['sum_stake_sq'])
    df['z'] = np.where(
        df['typical_swing'] > 0,
        (df['player_profit'] - df['expected_profit']) / df['typical_swing'].replace(0, np.nan),
        0.0,
    )
    normal = NormalDist()
    df['p_one_sided'] = [
        (1.0 - normal.cdf(float(z))) if z >= 0 else normal.cdf(float(z))
        for z in df['z']
    ]
    df['chance_one_in_x'] = [
        round(1.0 / p) if p > 0 else 9999 for p in df['p_one_sided']
    ]
    df['net_pct_of_wager'] = np.where(
        df['wager'] > 0, df['player_profit'] / df['wager'].replace(0, np.nan) * 100, 0.0
    )
    df['win_rate_pct'] = np.where(
        df['bet_count'] > 0, df['win_count'] / df['bet_count'].replace(0, np.nan) * 100, 0.0
    )
    df['days_active'] = (df['last_bet'] - df['first_bet']).dt.days.fillna(0).astype(int)

    p95, p80, p20 = _tier_cutoffs(df['wager'])
    df['tier'] = df['wager'].apply(lambda w: _value_tier(float(w), p95, p80, p20))

    n_players = len(df)

    def to_row(record: pd.Series, outcome: str) -> dict:
        p_value = float(record['p_one_sided'])
        return {
            'player_id': str(record['player_id']),
            'tier': str(record['tier']),
            'outcome': outcome,
            'sessions': int(record['total_sessions'] or 0),
            'bets': int(record['bet_count']),
            'days_active': int(record['days_active']),
            'wager': round(float(record['wager']), 2),
            'player_profit': round(float(record['player_profit']), 2),
            'expected_profit': round(float(record['expected_profit']), 2),
            'distance_from_expected': round(
                abs(float(record['player_profit']) - float(record['expected_profit'])), 2
            ),
            'typical_swing': round(float(record['typical_swing']), 2),
            'net_pct_of_wager': round(float(record['net_pct_of_wager']), 1),
            'win_rate_pct': round(float(record['win_rate_pct']), 1),
            'z': round(float(record['z']), 2),
            'p_one_sided': round(p_value, 4),
            'chance_one_in_x': int(record['chance_one_in_x']),
            'chance_someone_pct': round((1.0 - (1.0 - p_value) ** n_players) * 100) if n_players else 0.0,
        }

    featured: list[dict] = []
    for tier_name in TIER_ORDER:
        sub = df[df['tier'] == tier_name]
        if sub.empty:
            continue
        featured.append(to_row(sub.loc[sub['player_profit'].idxmax()], 'Winner'))
        featured.append(to_row(sub.loc[sub['player_profit'].idxmin()], 'Loser'))

    most_unusual_winner = to_row(df.loc[df['z'].idxmax()], 'Winner')
    most_unusual_loser = to_row(df.loc[df['z'].idxmin()], 'Loser')
    # Closest to expectation overall: smallest |score| across all players.
    most_average = to_row(df.loc[df['z'].abs().idxmin()], 'Most average')
    biggest_loser_dollar = to_row(df.loc[df['player_profit'].idxmin()], 'Loser')

    # Population histogram of net results as a plain percentage of total
    # wagered (expected value is -margin_rate for every player). Expected
    # counts sum each player's own normal probability of landing in the bin
    # (mean -margin, spread from their stake sizes), so the comparison line
    # accounts for different bet sizes across players.
    edges = np.arange(-45, 30, 5)
    clipped = df['net_pct_of_wager'].clip(-45, 25).to_numpy()
    counts, _ = np.histogram(clipped, bins=edges)
    labels: list[str] = []
    expected_counts: list[float] = []
    sd_pct = np.where(
        df['wager'] > 0,
        df['typical_swing'] / df['wager'].replace(0, np.nan) * 100,
        0.0,
    )
    for left, right in itertools.pairwise(edges):
        labels.append(f'{left:+.0f}% to {right:+.0f}%')
        expected = 0.0
        for sd in sd_pct:
            if sd > 0:
                expected += normal.cdf((float(right) + margin_rate * 100) / float(sd)) - normal.cdf(
                    (float(left) + margin_rate * 100) / float(sd)
                )
        expected_counts.append(round(float(expected), 1))

    # Continuous expected distribution for the overlay line: the same mixture
    # of player normals evaluated every 0.25 percentage points, scaled by the
    # 5-point bin width so it reads on the same "Number of players" axis as
    # the histogram bars. Plotting bin totals at bin centers flattened the
    # peak; the density peaks at the -4% expected result instead.
    curve_x = np.arange(-45.0, 25.0 + 0.125, 0.25)
    valid_sd = sd_pct[sd_pct > 0]
    expected_curve: list[dict[str, float]] = []
    if valid_sd.size:
        centered = (curve_x[:, None] + margin_rate * 100.0) / valid_sd[None, :]
        density = np.exp(-0.5 * centered**2) / (
            valid_sd[None, :] * np.sqrt(2.0 * np.pi)
        )
        curve_y = density.sum(axis=1) * 5.0
        expected_curve = [
            {'x': round(float(x), 2), 'y': round(float(y), 1)}
            for x, y in zip(curve_x, curve_y)
        ]

    return {
        'featured': featured,
        'most_unusual_winner': most_unusual_winner,
        'most_unusual_loser': most_unusual_loser,
        'most_average': most_average,
        'biggest_loser_dollar': biggest_loser_dollar,
        'kpis': {
            'total_players': int(n_players),
            'players_ahead': int((df['player_profit'] > 0).sum()),
            'pct_finished_ahead': round(float((df['player_profit'] > 0).mean() * 100), 1),
            'max_abs_z': round(float(df['z'].abs().max()), 2),
            'expected_max_abs_z': round(float(normal.inv_cdf(1.0 - 1.0 / (n_players + 1))), 2) if n_players else 0.0,
            'pct_abs_gt_2': round(float((df['z'].abs() > 2).mean() * 100), 1),
            'count_abs_gt_3': int((df['z'].abs() > 3).sum()),
            'pct_between_minus10_0': round(
                float(((df['net_pct_of_wager'] >= -10) & (df['net_pct_of_wager'] < 0)).mean() * 100), 1
            ),
        },
        'histogram': {
            'labels': labels,
            'counts': counts.tolist(),
            'expected_counts': expected_counts,
            'expected_curve': expected_curve,
        },
        'win_prob_pct': round(win_prob * 100, 1),
        'target_edge_pct': round(margin_rate * 100, 2),
    }


# ============================================================================
# RISK & VOLATILITY
# ============================================================================

def calculate_daily_ggr() -> pd.DataFrame:
    """Daily wagers, payouts and house P&L from the event log."""
    events = _get_events_df()
    columns = ['day', 'wagers', 'payouts', 'ggr', 'hold_pct']
    if events.empty:
        return pd.DataFrame(columns=columns)

    bets = events[events['event_type'] == 'bet'].copy()
    if bets.empty:
        return pd.DataFrame(columns=columns)

    bets['day'] = pd.to_datetime(bets['timestamp'], errors='coerce').dt.date
    bets = bets.dropna(subset=['day'])
    if bets.empty:
        return pd.DataFrame(columns=columns)

    daily = bets.groupby('day').agg(
        wagers=('bet_amount', 'sum'),
        bets=('bet_amount', 'count'),
    ).reset_index()

    wins = events[events['event_type'] == 'win'].copy()
    if not wins.empty:
        wins['day'] = pd.to_datetime(wins['timestamp'], errors='coerce').dt.date
        wins = wins.dropna(subset=['day'])
        win_daily = wins.groupby('day').agg(
            payouts=('win_amount', 'sum'),
            wins=('win_amount', 'count'),
        ).reset_index()
        daily = daily.merge(win_daily, on='day', how='left')
    else:
        daily['payouts'] = 0.0
        daily['wins'] = 0

    daily[['payouts', 'wins']] = daily[['payouts', 'wins']].fillna(0.0)
    daily['ggr'] = (daily['wagers'] - daily['payouts']).round(2)
    daily['hold_pct'] = (
        daily['ggr'] / daily['wagers'].replace(0, np.nan) * 100
    ).round(2)
    daily['day'] = daily['day'].astype(str)
    return daily.sort_values('day').reset_index(drop=True)


def calculate_risk_profile() -> dict:
    """Observed daily and session-level P&L risk from simulated outcomes."""
    daily = calculate_daily_ggr()
    events = _get_events_df()
    sessions = _get_sessions_df()

    empty = {
        'summary': {
            'days': 0,
            'mean_daily_ggr': 0.0,
            'median_daily_ggr': 0.0,
            'std_daily_ggr': 0.0,
            'var_95': 0.0,
            'p95_daily_ggr': 0.0,
            'worst_day': 0.0,
            'worst_day_label': '—',
            'best_day': 0.0,
            'best_day_label': '—',
            'losing_days': 0,
            'losing_day_pct': 0.0,
            'worst_hold_pct': 0.0,
            'best_hold_pct': 0.0,
        },
        'histogram': {'labels': [], 'datasets': []},
        'session_risk': {
            'total_sessions': 0,
            'losing_sessions': 0,
            'losing_session_pct': 0.0,
            'p5_session_pnl': 0.0,
            'worst_session_pnl': 0.0,
            'std_session_pnl': 0.0,
        },
        'top_payouts': [],
    }
    if daily.empty:
        return empty

    ggr = daily['ggr'].astype(float)
    worst_idx = ggr.idxmin()
    best_idx = ggr.idxmax()
    losing_days = int((ggr < 0).sum())
    hold = daily['hold_pct'].dropna()

    summary = {
        'days': len(daily),
        'mean_daily_ggr': round(float(ggr.mean()), 2),
        'median_daily_ggr': round(float(ggr.median()), 2),
        'std_daily_ggr': round(float(ggr.std(ddof=1)), 2) if len(ggr) > 1 else 0.0,
        'var_95': round(float(ggr.quantile(0.05)), 2),
        'p95_daily_ggr': round(float(ggr.quantile(0.95)), 2),
        'worst_day': round(float(ggr.loc[worst_idx]), 2),
        'worst_day_label': str(daily.loc[worst_idx, 'day']),
        'best_day': round(float(ggr.loc[best_idx]), 2),
        'best_day_label': str(daily.loc[best_idx, 'day']),
        'losing_days': losing_days,
        'losing_day_pct': round(losing_days / len(daily) * 100, 1),
        'worst_hold_pct': round(float(hold.min()), 2) if not hold.empty else 0.0,
        'best_hold_pct': round(float(hold.max()), 2) if not hold.empty else 0.0,
    }

    # Histogram of daily house P&L, using a symmetric bin range around zero.
    values = ggr.to_numpy()
    if len(values) > 1 and float(values.max()) > float(values.min()):
        edges = np.histogram_bin_edges(values, bins=min(12, max(5, len(values) // 2)))
        counts, edges = np.histogram(values, bins=edges)
        labels = []
        for left, right in itertools.pairwise(edges):
            labels.append(f"${left / 1000:.1f}K to ${right / 1000:.1f}K")
        colors = [
            'rgba(239, 68, 68, 0.75)' if right <= 0
            else 'rgba(245, 158, 11, 0.75)' if left < 0
            else 'rgba(60, 180, 120, 0.8)'
            for left, right in itertools.pairwise(edges)
        ]
        histogram = {
            'labels': labels,
            'datasets': [{
                'label': 'Days',
                'data': counts.tolist(),
                'backgroundColor': colors,
                'borderRadius': 4,
            }],
        }
    else:
        histogram = {'labels': [], 'datasets': []}

    session_risk: dict[str, float | int] = {
        'total_sessions': 0,
        'losing_sessions': 0,
        'losing_session_pct': 0.0,
        'p5_session_pnl': 0.0,
        'worst_session_pnl': 0.0,
        'std_session_pnl': 0.0,
    }
    if not sessions.empty:
        pnl = (sessions['total_bets'].fillna(0) - sessions['total_wins'].fillna(0)).astype(float)
        losing = int((pnl < 0).sum())
        session_risk = {
            'total_sessions': len(sessions),
            'losing_sessions': losing,
            'losing_session_pct': round(losing / len(sessions) * 100, 1),
            'p5_session_pnl': round(float(pnl.quantile(0.05)), 2),
            'worst_session_pnl': round(float(pnl.min()), 2),
            'std_session_pnl': round(float(pnl.std(ddof=1)), 2) if len(pnl) > 1 else 0.0,
        }

    top_payouts = []
    wins = events[events['event_type'] == 'win'].copy()
    if not wins.empty:
        wins['bet_amount'] = wins['bet_amount'].fillna(0).astype(float)
        wins['win_amount'] = wins['win_amount'].fillna(0).astype(float)
        for _, row in wins.sort_values('win_amount', ascending=False).drop_duplicates('player_id').head(5).iterrows():
            bet = float(row['bet_amount'])
            payout = float(row['win_amount'])
            top_payouts.append({
                'player_id': str(row['player_id']),
                'game_name': str(row['game_name'] or '—'),
                'bet_amount': round(bet, 2),
                'win_amount': round(payout, 2),
                'house_loss': round(payout - bet, 2),
                'multiplier': round(payout / bet, 2) if bet > 0 else 0.0,
                'date': str(row['timestamp'])[:10],
            })

    return {
        'summary': summary,
        'histogram': histogram,
        'session_risk': session_risk,
        'top_payouts': top_payouts,
    }


# ============================================================================
# SESSION METRICS
# ============================================================================

def calculate_session_metrics() -> dict:
    """Aggregate session-level metrics."""
    sessions = _get_sessions_df()
    if sessions.empty:
        return {
            'avg_session_duration': 0,
            'avg_bets_per_session': 0,
            'avg_wager_per_session': 0,
            'avg_session_revenue': 0,
            'avg_games_per_session': 0,
            'total_sessions': 0,
            'median_session_duration': 0,
        }

    events = _get_events_df()
    if not events.empty:
        bet_events = events[events['event_type'] == 'bet']
        bets_per_session = float(bet_events.groupby('session_id').size().mean()) if not bet_events.empty else 0.0
    else:
        bets_per_session = 0.0

    sessions = sessions.copy()
    sessions['session_revenue'] = sessions['total_bets'] - sessions['total_wins']

    return {
        'avg_session_duration': round(sessions['duration_seconds'].mean() / 60, 1),  # minutes
        'avg_bets_per_session': round(bets_per_session, 1),  # count of bets
        'avg_wager_per_session': round(sessions['total_bets'].mean(), 2),  # $ wagered
        'avg_session_revenue': round(sessions['session_revenue'].mean(), 2),
        'avg_games_per_session': round(sessions['games_played'].mean(), 1),
        'total_sessions': len(sessions),
        'median_session_duration': round(sessions['duration_seconds'].median() / 60, 1),
    }


def calculate_game_popularity() -> pd.DataFrame:
    """Which games are played most (by bet count and unique players)."""
    events = _get_events_df()
    bets = events[events['event_type'] == 'bet']
    if bets.empty:
        return pd.DataFrame(columns=['game_name', 'bet_count', 'unique_players', 'total_volume'])

    pop = bets.groupby('game_name').agg(
        bet_count=('bet_amount', 'count'),
        unique_players=('player_id', 'nunique'),
        total_volume=('bet_amount', 'sum'),
    ).reset_index().sort_values('bet_count', ascending=False)

    pop['pct_of_bets'] = (pop['bet_count'] / pop['bet_count'].sum() * 100).round(1)
    return pop


# ============================================================================
# EXECUTIVE KPIs (for dashboard)
# ============================================================================

def get_executive_kpis() -> dict:
    """All key KPIs for executive dashboard."""
    return {
        'unit_economics': calculate_hold_percentage(),
        'arpu': calculate_arpu(),
        'pareto': calculate_pareto_revenue_share(),
        'retention': calculate_day_retention(),
        'session_metrics': calculate_session_metrics(),
        'top_games': calculate_game_popularity().head(5).to_dict('records'),
    }


def get_dataset_summary() -> dict:
    """Overview of the underlying event dataset, shown on every page."""
    events = _get_events_df()
    sessions = _get_sessions_df()
    players = _get_players_df()
    if events.empty:
        return {
            'players': 0,
            'sessions': 0,
            'bets': 0,
            'games': 0,
            'total_wagered': 0.0,
            'avg_bet': 0.0,
            'avg_sessions_per_player': 0.0,
            'avg_bets_per_player': 0.0,
            'first_activity': None,
            'last_activity': None,
        }
    bets = events[events['event_type'] == 'bet']
    num_bets = len(bets)
    total_wagered = round(float(bets['bet_amount'].sum()), 2) if num_bets else 0.0
    first_activity = None
    last_activity = None
    if not sessions.empty:
        first_vals = sessions['started_at'].dropna()
        last_vals = sessions['ended_at'].dropna()
        if not first_vals.empty:
            first_activity = str(first_vals.min())
        if not last_vals.empty:
            last_activity = str(last_vals.max())
    return {
        'players': len(players),
        'sessions': len(sessions),
        'bets': num_bets,
        'games': int(bets['game_name'].nunique()) if not bets.empty else 0,
        'total_wagered': total_wagered,
        'avg_bet': round(total_wagered / num_bets, 2) if num_bets else 0.0,
        'avg_sessions_per_player': round(len(sessions) / len(players), 1) if len(players) else 0.0,
        'avg_bets_per_player': round(num_bets / len(players), 1) if len(players) else 0.0,
        'first_activity': first_activity,
        'last_activity': last_activity,
    }