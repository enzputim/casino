"""Business metric calculations for PyStake analytics."""

from __future__ import annotations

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
    # House edge can't be negative (clamp at 0)
    merged['house_edge_pct'] = (merged['total_losses'] / merged['total_bets'] * 100).clip(lower=0).round(2)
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
    dist['pct_of_bets'] = (dist['count'] / dist['count'].sum() * 100).round(1)
    dist['pct_of_volume'] = (dist['total_volume'] / dist['total_volume'].sum() * 100).round(1)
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
    day_1 = merged[merged['days_diff'] == 1]['player_id'].nunique() / unique_players * 100
    day_7 = merged[(merged['days_diff'] >= 1) & (merged['days_diff'] <= 7)]['player_id'].nunique() / unique_players * 100
    day_30 = merged[(merged['days_diff'] >= 1) & (merged['days_diff'] <= 30)]['player_id'].nunique() / unique_players * 100

    return {
        'day_1': round(day_1, 1),
        'day_7': round(day_7, 1),
        'day_30': round(day_30, 1),
        'total_players': int(unique_players),
    }


def calculate_session_frequency() -> pd.DataFrame:
    """Sessions per player per week distribution."""
    sessions = _get_sessions_df()
    if sessions.empty:
        return pd.DataFrame()

    sessions = sessions.copy()
    sessions['started_at'] = pd.to_datetime(sessions['started_at'])
    sessions['week'] = sessions['started_at'].dt.to_period('W')

    weekly = sessions.groupby(['player_id', 'week']).size().reset_index(name='sessions_this_week')
    freq = weekly.groupby('player_id')['sessions_this_week'].mean().reset_index()
    freq.columns = ['player_id', 'avg_sessions_per_week']

    bins = [0, 1, 2, 3, 5, 10, float('inf')]
    labels = ['0-1', '1-2', '2-3', '3-5', '5-10', '10+']
    freq['frequency_bucket'] = pd.cut(freq['avg_sessions_per_week'], bins=bins, labels=labels, right=False)

    dist = freq.groupby('frequency_bucket', observed=False).size().reset_index(name='player_count')
    dist['pct'] = (dist['player_count'] / dist['player_count'].sum() * 100).round(1)
    return dist


# ============================================================================
# RISK & VOLATILITY
# ============================================================================

def calculate_volatility_by_game() -> pd.DataFrame:
    """Session P&L volatility by game (coefficient of variation)."""
    events = _get_events_df()
    sessions = _get_sessions_df()
    if events.empty or sessions.empty:
        return pd.DataFrame(columns=['game_name', 'session_pnl_std', 'session_pnl_mean', 'volatility_cv'])

    # Get game played per session (simplified: assume one game per session for now)
    bet_events = events[events['event_type'] == 'bet']
    if bet_events.empty:
        return pd.DataFrame()

    # For each session, calculate P&L per game
    session_game_pnl = bet_events.merge(
        sessions[['session_id', 'total_bets', 'total_wins']],
        on='session_id', how='inner',
        suffixes=('', '_session')
    )
    # Use session-level totals (with _session suffix)
    win_col = 'total_wins_session' if 'total_wins_session' in session_game_pnl.columns else 'total_wins'
    bet_col = 'total_bets_session' if 'total_bets_session' in session_game_pnl.columns else 'total_bets'
    session_game_pnl['pnl'] = session_game_pnl[win_col] - session_game_pnl[bet_col] - session_game_pnl['total_bets']

    vol = session_game_pnl.groupby('game_name')['pnl'].agg(['mean', 'std', 'count']).reset_index()
    vol['volatility_cv'] = (vol['std'] / vol['mean'].abs()).replace([np.inf, -np.inf], np.nan).fillna(0)
    vol = vol.round(2)
    return vol


def calculate_risk_return_scatter() -> pd.DataFrame:
    """Risk-return data for scatter plot: volatility vs return by game."""
    edge = calculate_house_edge_by_game()
    vol = calculate_volatility_by_game()

    if edge.empty or vol.empty:
        return pd.DataFrame()

    merged = edge[['game_name', 'house_edge_pct', 'total_bets']].merge(
        vol[['game_name', 'volatility_cv']], on='game_name', how='left'
    )
    merged['volatility_cv'] = merged['volatility_cv'].fillna(0)
    return merged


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
            'avg_session_revenue': 0,
            'avg_games_per_session': 0,
            'total_sessions': 0,
        }

    sessions = sessions.copy()
    sessions['session_revenue'] = sessions['total_bets'] - sessions['total_wins']

    return {
        'avg_session_duration': round(sessions['duration_seconds'].mean() / 60, 1),  # minutes
        'avg_bets_per_session': round(sessions['total_bets'].mean(), 2),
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