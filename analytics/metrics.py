"""Business metric calculations for PyStake analytics."""

from __future__ import annotations

import itertools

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
        'top_players': [],
        'kpis': {
            'top_5_wager_share': 0.0,
            'top_20_wager_share': 0.0,
            'players_for_half_pct': 0.0,
            'median_lifetime_wager': 0.0,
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

    p95 = players['lifetime_wager'].quantile(0.95)
    p80 = players['lifetime_wager'].quantile(0.80)
    p20 = players['lifetime_wager'].quantile(0.20)

    def tier(wager: float) -> str:
        if wager >= p95:
            return 'Whale'
        if wager >= p80:
            return 'High Value'
        if wager >= p20:
            return 'Regular'
        return 'Minnow'

    players['tier'] = players['lifetime_wager'].apply(tier)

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

    top = players.nlargest(10, 'lifetime_wager')
    top_players = [
        {
            'player_id': str(row['player_id']),
            'sessions': int(row['total_sessions'] or 0),
            'total_wager': round(float(row['lifetime_wager']), 2),
            'avg_wager_per_session': round(
                float(row['lifetime_wager']) / max(int(row['total_sessions'] or 0), 1), 2
            ),
            'expected_margin': round(float(row['expected_margin']), 2),
            'observed_margin': round(float(row['observed_margin']), 2),
        }
        for _, row in top.iterrows()
    ]

    return {
        'tiers': tiers,
        'tier_chart': tier_chart,
        'lorenz_chart': lorenz_chart,
        'top_players': top_players,
        'kpis': {
            'top_5_wager_share': top_5_share,
            'top_20_wager_share': top_20_share,
            'players_for_half_pct': players_for_half_pct,
            'median_lifetime_wager': round(float(players['lifetime_wager'].median()), 2),
            'total_players': n,
        },
        'target_margin_pct': round(margin_rate * 100, 2),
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