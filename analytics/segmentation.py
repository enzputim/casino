"""Player segmentation: RFM, Pareto, cohorts, churn risk, LTV."""

from __future__ import annotations

import numpy as np
import pandas as pd

from analytics.storage import get_event_repo, get_player_repo, get_session_repo
from CONSTANTS import get_return_ratio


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
# RFM SEGMENTATION
# ============================================================================

def rfm_segmentation() -> pd.DataFrame:
    """
    RFM (Recency, Frequency, Monetary) segmentation.
    Returns DataFrame with player_id, R, F, M scores, RFM segment label.
    """
    sessions = _get_sessions_df()
    players = _get_players_df()

    if sessions.empty or players.empty:
        return pd.DataFrame(columns=['player_id', 'recency', 'frequency', 'monetary', 'r_score', 'f_score', 'm_score', 'rfm_segment'])

    sessions = sessions.copy()
    sessions['ended_at'] = pd.to_datetime(sessions['ended_at'], errors='coerce')
    sessions['started_at'] = pd.to_datetime(sessions['started_at'], errors='coerce')

    # Recency: days since last session
    last_session = sessions.groupby('player_id')['ended_at'].max().reset_index()
    last_session.columns = ['player_id', 'last_session_date']
    max_date = sessions['ended_at'].max()
    last_session['recency_days'] = (max_date - last_session['last_session_date']).dt.days

    # Frequency: total sessions
    freq = sessions.groupby('player_id').size().reset_index(name='frequency')

    # Monetary: net revenue (house wins)
    monetary = sessions.groupby('player_id').apply(
        lambda x: (x['total_bets'] - x['total_wins']).sum()
    ).reset_index(name='monetary')

    # Merge
    rfm = last_session.merge(freq, on='player_id').merge(monetary, on='player_id')
    rfm = rfm.merge(players[['player_id']], on='player_id', how='right')  # Keep all players

    # Fill missing (players with no sessions)
    rfm['recency_days'] = rfm['recency_days'].fillna(999)
    rfm['frequency'] = rfm['frequency'].fillna(0).astype(int)
    rfm['monetary'] = rfm['monetary'].fillna(0)

    # Score each dimension 1-5 (quintiles) - handle small datasets gracefully
    def _safe_qcut(series, q, labels):
        """Safely apply qcut, falling back to cut with equal-width bins if qcut fails."""
        # First try qcut
        try:
            result = pd.qcut(series, q=q, labels=labels, duplicates='drop')
            return result.astype(int)
        except ValueError:
            pass
        
        # Fallback: use pd.cut with equal-width bins based on data range
        try:
            n_bins = min(q, series.nunique())
            if n_bins < 2:
                return pd.Series(1, index=series.index, dtype=int)
            
            # Use quantile-based bin edges, then cut
            quantiles = series.quantile([i/n_bins for i in range(n_bins+1)]).unique()
            if len(quantiles) < 2:
                return pd.Series(1, index=series.index, dtype=int)
            
            # Ensure we have the right number of labels
            n_actual_bins = len(quantiles) - 1
            bin_labels = labels[:n_actual_bins]
            
            result = pd.cut(series, bins=quantiles, labels=bin_labels, include_lowest=True, duplicates='drop')
            return result.astype(int)
        except (ValueError, TypeError):
            # Ultimate fallback: all same score
            return pd.Series(1, index=series.index, dtype=int)

    # Recency: lower is better (more recent)
    rfm['r_score'] = _safe_qcut(rfm['recency_days'], q=5, labels=[5, 4, 3, 2, 1])
    # Frequency: higher is better
    rfm['f_score'] = _safe_qcut(rfm['frequency'].clip(upper=rfm['frequency'].quantile(0.95)), q=5, labels=[1, 2, 3, 4, 5])
    # Monetary: higher is better
    rfm['m_score'] = _safe_qcut(rfm['monetary'].clip(upper=rfm['monetary'].quantile(0.95)), q=5, labels=[1, 2, 3, 4, 5])

    # Combined RFM score
    rfm['rfm_score'] = rfm['r_score'].astype(str) + rfm['f_score'].astype(str) + rfm['m_score'].astype(str)

    # Segment labels
    def assign_segment(row):
        r, f, m = row['r_score'], row['f_score'], row['m_score']
        if r >= 4 and f >= 4 and m >= 4:
            return 'Champions'
        elif r >= 3 and f >= 3 and m >= 3:
            return 'Loyal Customers'
        elif r >= 4 and f <= 2:
            return 'New Customers'
        elif r <= 2 and f >= 3 and m >= 3:
            return 'At Risk'
        elif r <= 2 and f <= 2 and m >= 3:
            return 'Cannot Lose Them'
        elif r <= 2 and f <= 2 and m <= 2:
            return 'Lost'
        elif r >= 3 and f <= 2 and m <= 2:
            return 'Promising'
        else:
            return 'Needs Attention'

    rfm['rfm_segment'] = rfm.apply(assign_segment, axis=1)

    return rfm[['player_id', 'recency_days', 'frequency', 'monetary', 'r_score', 'f_score', 'm_score', 'rfm_score', 'rfm_segment']]


def rfm_segment_summary() -> pd.DataFrame:
    """Summary stats per RFM segment."""
    rfm = rfm_segmentation()
    if rfm.empty:
        return pd.DataFrame()

    summary = rfm.groupby('rfm_segment').agg(
        player_count=('player_id', 'count'),
        avg_recency=('recency_days', 'mean'),
        avg_frequency=('frequency', 'mean'),
        avg_monetary=('monetary', 'mean'),
        total_revenue=('monetary', 'sum'),
    ).reset_index()
    summary['revenue_share_pct'] = (summary['total_revenue'] / summary['total_revenue'].sum() * 100).round(1)
    return summary.sort_values('total_revenue', ascending=False)


# ============================================================================
# WHALE / MINNOW SEGMENTATION (Simple Pareto-based)
# ============================================================================

def whale_minnow_segmentation() -> pd.DataFrame:
    """
    Value-tier segmentation by lifetime wager volume (total_bets).

    Using wager volume instead of profit avoids calling a lucky low-volume
    player a "Minnow" just because the house happened to lose money to them.

    Whale = top 5%, High Value = 5-20%, Regular = 20-80%, Minnow = bottom 20%.
    """
    players = _get_players_df()
    if players.empty:
        return pd.DataFrame(columns=['player_id', 'lifetime_revenue', 'segment', 'total_sessions'])

    players = players.copy()
    players['lifetime_revenue'] = players['net_revenue']
    players['lifetime_wager'] = players['total_bets'].fillna(0)

    p95 = players['lifetime_wager'].quantile(0.95)
    p80 = players['lifetime_wager'].quantile(0.80)
    p20 = players['lifetime_wager'].quantile(0.20)

    def segment(row):
        wager = row['lifetime_wager']
        if wager >= p95:
            return 'Whale'
        elif wager >= p80:
            return 'High Value'
        elif wager >= p20:
            return 'Regular'
        else:
            return 'Minnow'

    players['segment'] = players.apply(segment, axis=1)
    return players[['player_id', 'lifetime_revenue', 'segment', 'total_sessions']]


def whale_minnow_summary() -> pd.DataFrame:
    """Revenue and player count by whale/minnow segment."""
    seg = whale_minnow_segmentation()
    if seg.empty:
        return pd.DataFrame()

    summary = seg.groupby('segment', observed=False).agg(
        player_count=('player_id', 'count'),
        total_revenue=('lifetime_revenue', 'sum'),
        avg_revenue=('lifetime_revenue', 'mean'),
        avg_sessions=('total_sessions', 'mean'),
    ).reset_index()
    summary['player_pct'] = (summary['player_count'] / summary['player_count'].sum() * 100).round(1)
    summary['revenue_pct'] = (summary['total_revenue'] / summary['total_revenue'].sum() * 100).round(1)
    return summary


# ============================================================================
# COHORT ANALYSIS
# ============================================================================

def cohort_retention_matrix() -> pd.DataFrame:
    """
    Cohort retention matrix by signup week.
    Returns wide format: cohort_week, Week 0, Week 1, Week 2, ...
    """
    sessions = _get_sessions_df()
    if sessions.empty:
        return pd.DataFrame()

    sessions = sessions.copy()
    sessions['started_at'] = pd.to_datetime(sessions['started_at'], errors='coerce')

    # Cohort = first session week per player
    first_sessions = sessions.sort_values('started_at').groupby('player_id').first().reset_index()
    first_sessions['cohort_week'] = first_sessions['started_at'].dt.to_period('W')
    cohort_map = first_sessions.set_index('player_id')['cohort_week']

    # All sessions with cohort
    sessions['cohort_week'] = sessions['player_id'].map(cohort_map)
    sessions['session_week'] = sessions['started_at'].dt.to_period('W')
    sessions['week_number'] = (sessions['session_week'] - sessions['cohort_week']).apply(lambda x: x.n)

    # Cohort sizes
    cohort_sizes = sessions.groupby('cohort_week')['player_id'].nunique().reset_index()
    cohort_sizes.columns = ['cohort_week', 'cohort_size']

    # Retention per cohort per week
    retention = sessions.groupby(['cohort_week', 'week_number'])['player_id'].nunique().reset_index()
    retention = retention.merge(cohort_sizes, on='cohort_week')
    retention['retention_pct'] = (retention['player_id'] / retention['cohort_size'] * 100).round(1)

    # Pivot
    matrix = retention.pivot(index='cohort_week', columns='week_number', values='retention_pct')
    matrix.columns = [f'Week {int(c)}' for c in matrix.columns]
    matrix = matrix.fillna(0).reset_index()
    matrix['cohort_week'] = matrix['cohort_week'].astype(str)
    return matrix


def cohort_revenue_matrix() -> pd.DataFrame:
    """Cohort revenue per week (LTV buildup)."""
    sessions = _get_sessions_df()
    if sessions.empty:
        return pd.DataFrame()

    sessions = sessions.copy()
    sessions['started_at'] = pd.to_datetime(sessions['started_at'], errors='coerce')
    sessions['session_revenue'] = sessions['total_bets'] - sessions['total_wins']

    first_sessions = sessions.sort_values('started_at').groupby('player_id').first().reset_index()
    first_sessions['cohort_week'] = first_sessions['started_at'].dt.to_period('W')
    cohort_map = first_sessions.set_index('player_id')['cohort_week']

    sessions['cohort_week'] = sessions['player_id'].map(cohort_map)
    sessions['session_week'] = sessions['started_at'].dt.to_period('W')
    sessions['week_number'] = (sessions['session_week'] - sessions['cohort_week']).apply(lambda x: x.n)

    revenue = sessions.groupby(['cohort_week', 'week_number'])['session_revenue'].sum().reset_index()
    revenue = revenue.pivot(index='cohort_week', columns='week_number', values='session_revenue')
    revenue.columns = [f'Week {int(c)}' for c in revenue.columns]
    revenue = revenue.fillna(0).reset_index()
    revenue['cohort_week'] = revenue['cohort_week'].astype(str)

    # Cumulative LTV
    week_cols = [c for c in revenue.columns if c.startswith('Week')]
    for col in week_cols:
        revenue[f'{col}_cum'] = revenue[week_cols[:week_cols.index(col)+1]].sum(axis=1)

    return revenue


def cohort_summary() -> pd.DataFrame:
    """Per-cohort summary: players, Week 0 revenue, revenue to date, revenue/player."""
    sessions = _get_sessions_df()
    if sessions.empty:
        return pd.DataFrame(columns=[
            'cohort_week', 'cohort_label', 'players', 'week_0_revenue',
            'revenue_to_date', 'revenue_per_player',
        ])

    sessions = sessions.copy()
    sessions['started_at'] = pd.to_datetime(sessions['started_at'], errors='coerce')
    sessions['session_revenue'] = sessions['total_bets'] - sessions['total_wins']

    first = sessions.sort_values('started_at').groupby('player_id')['started_at'].min().reset_index()
    first['cohort_week'] = first['started_at'].dt.to_period('W')
    cohort_map = first.set_index('player_id')['cohort_week']
    sessions['cohort_week'] = sessions['player_id'].map(cohort_map)
    sessions['session_week'] = sessions['started_at'].dt.to_period('W')
    sessions['week_number'] = (sessions['session_week'] - sessions['cohort_week']).apply(lambda x: x.n)

    sizes = sessions.groupby('cohort_week')['player_id'].nunique()
    total_rev = sessions.groupby('cohort_week')['session_revenue'].sum()
    week0_rev = (
        sessions[sessions['week_number'] == 0]
        .groupby('cohort_week')['session_revenue']
        .sum()
    )

    summary = pd.DataFrame({
        'players': sizes,
        'week_0_revenue': week0_rev.reindex(sizes.index).fillna(0),
        'revenue_to_date': total_rev.reindex(sizes.index).fillna(0),
    }).sort_index().reset_index()

    summary['revenue_per_player'] = (summary['revenue_to_date'] / summary['players']).round(2)
    summary['week_0_revenue'] = summary['week_0_revenue'].round(2)
    summary['revenue_to_date'] = summary['revenue_to_date'].round(2)
    summary['cohort_label'] = summary['cohort_week'].apply(
        lambda p: f"Week of {p.start_time.strftime('%b %d')}"
    )
    summary['cohort_week'] = summary['cohort_week'].astype(str)
    return summary[[
        'cohort_week', 'cohort_label', 'players', 'week_0_revenue',
        'revenue_to_date', 'revenue_per_player',
    ]]


def cohort_ltv_by_week() -> pd.DataFrame:
    """Cumulative house revenue per player by cohort and weeks since signup."""
    sessions = _get_sessions_df()
    if sessions.empty:
        return pd.DataFrame()

    sessions = sessions.copy()
    sessions['started_at'] = pd.to_datetime(sessions['started_at'], errors='coerce')
    sessions['session_revenue'] = sessions['total_bets'] - sessions['total_wins']

    first = sessions.sort_values('started_at').groupby('player_id')['started_at'].min().reset_index()
    first['cohort_week'] = first['started_at'].dt.to_period('W')
    cohort_map = first.set_index('player_id')['cohort_week']
    sessions['cohort_week'] = sessions['player_id'].map(cohort_map)
    sessions['session_week'] = sessions['started_at'].dt.to_period('W')
    sessions['week_number'] = (sessions['session_week'] - sessions['cohort_week']).apply(lambda x: x.n)

    cohort_sizes = sessions.groupby('cohort_week')['player_id'].nunique()
    pivot = sessions.pivot_table(
        index='cohort_week',
        columns='week_number',
        values='session_revenue',
        aggfunc='sum',
        fill_value=0,
    ).sort_index()
    pivot = pivot.reindex(sorted(pivot.columns), axis=1)
    cumulative = pivot.cumsum(axis=1).div(cohort_sizes, axis=0).round(2)
    cumulative.columns = [f'Week {int(c)}' for c in cumulative.columns]
    cumulative = cumulative.reset_index()
    cumulative['cohort_label'] = cumulative['cohort_week'].apply(
        lambda p: f"Week of {p.start_time.strftime('%b %d')}"
    )
    cumulative['cohort_week'] = cumulative['cohort_week'].astype(str)
    return cumulative


# ============================================================================
# CHURN RISK SCORING
# ============================================================================

def churn_risk_scoring() -> pd.DataFrame:
    """
    Score each player's churn risk (0-100).
    Factors: recency, frequency decline, session duration decline, revenue decline.
    """
    sessions = _get_sessions_df()
    players = _get_players_df()

    if sessions.empty or players.empty:
        return pd.DataFrame(columns=['player_id', 'churn_risk_score', 'risk_level'])

    sessions = sessions.copy()
    sessions['ended_at'] = pd.to_datetime(sessions['ended_at'], errors='coerce')
    sessions['started_at'] = pd.to_datetime(sessions['started_at'], errors='coerce')
    sessions['duration_min'] = sessions['duration_seconds'] / 60

    # Per player metrics
    player_sessions = sessions.groupby('player_id').agg(
        total_sessions=('session_id', 'count'),
        avg_duration=('duration_min', 'mean'),
        last_session_date=('ended_at', 'max'),
        first_session_date=('started_at', 'min'),
        total_revenue=('session_id', lambda x: (sessions.loc[x.index, 'total_bets'] - sessions.loc[x.index, 'total_wins']).sum()),
        recent_sessions_30d=('ended_at', lambda x: (x > (x.max() - pd.Timedelta(days=30))).sum()),
    ).reset_index()

    max_date = sessions['ended_at'].max()
    player_sessions['days_since_last'] = (max_date - player_sessions['last_session_date']).dt.days
    player_sessions['tenure_days'] = (player_sessions['last_session_date'] - player_sessions['first_session_date']).dt.days

    # Risk factors (0-1 each, weighted)
    # Recency risk
    player_sessions['recency_risk'] = np.clip(player_sessions['days_since_last'] / 60, 0, 1)  # 60 days = max risk
    # Frequency risk (low sessions for tenure)
    player_sessions['expected_sessions'] = np.maximum(player_sessions['tenure_days'] / 7, 1)  # 1 per week
    player_sessions['frequency_risk'] = np.clip(1 - player_sessions['total_sessions'] / player_sessions['expected_sessions'], 0, 1)
    # Revenue risk (declining)
    player_sessions['revenue_risk'] = np.clip(1 - player_sessions['total_revenue'] / (player_sessions['total_sessions'] * 10 + 1), 0, 1)
    # Engagement risk (short sessions)
    player_sessions['engagement_risk'] = np.clip(1 - player_sessions['avg_duration'] / 30, 0, 1)  # 30 min = good

    # Weighted score
    weights = {'recency': 0.4, 'frequency': 0.2, 'revenue': 0.2, 'engagement': 0.2}
    player_sessions['churn_risk_score'] = (
        player_sessions['recency_risk'] * weights['recency'] +
        player_sessions['frequency_risk'] * weights['frequency'] +
        player_sessions['revenue_risk'] * weights['revenue'] +
        player_sessions['engagement_risk'] * weights['engagement']
    ) * 100

    def risk_level(score):
        if score >= 70: return 'Critical'
        elif score >= 50: return 'High'
        elif score >= 30: return 'Medium'
        elif score >= 15: return 'Low'
        else: return 'Minimal'

    player_sessions['risk_level'] = player_sessions['churn_risk_score'].apply(risk_level)

    return player_sessions[['player_id', 'churn_risk_score', 'risk_level', 'days_since_last', 'total_sessions', 'total_revenue']]


def churn_funnel() -> dict:
    """Churn funnel: active -> at risk -> churned."""
    risk = churn_risk_scoring()
    if risk.empty:
        return {'active': 0, 'at_risk': 0, 'churned': 0, 'critical': 0}

    counts = risk['risk_level'].value_counts().to_dict()
    return {
        'minimal': int(counts.get('Minimal', 0)),
        'low': int(counts.get('Low', 0)),
        'medium': int(counts.get('Medium', 0)),
        'high': int(counts.get('High', 0)),
        'critical': int(counts.get('Critical', 0)),
        'total_players': len(risk),
    }


# ============================================================================
# PLAYER LTV
# ============================================================================

def calculate_ltv_by_segment() -> pd.DataFrame:
    """
    Estimate lifetime value (LTV) per value tier.

    We use the standard unit-economics identity:

        LTV = (Avg weekly house revenue per player) / (Weekly churn rate)

    Expected weekly house revenue is modelled as observed average weekly wager
    volume multiplied by the configured target house margin (1 - RTP). Using
    the configured margin keeps the estimate stable and avoids showing a
    negative LTV just because a small sample happened to run above expectation.

    This is a deliberately simple model; a production system would fit churn
    with survival analysis or BG/NBD.
    """
    sessions = _get_sessions_df()
    players = _get_players_df()

    if sessions.empty or players.empty:
        return pd.DataFrame(columns=[
            'segment', 'player_count', 'avg_ltv', 'avg_weekly_revenue', 'weekly_churn_rate'
        ])

    house_margin = 1.0 - get_return_ratio()

    sessions = sessions.copy()
    sessions['started_at'] = pd.to_datetime(sessions['started_at'], errors='coerce')
    sessions['week'] = sessions['started_at'].dt.to_period('W')

    # Average weekly wager volume per player
    weekly = sessions.groupby(['player_id', 'week'])['total_bets'].sum().reset_index()
    player_weekly = weekly.groupby('player_id').agg(
        avg_weekly_wager=('total_bets', 'mean'),
        weeks_active=('week', 'nunique'),
    ).reset_index()

    seg = whale_minnow_segmentation()
    merged = seg.merge(player_weekly, on='player_id', how='left')
    merged['avg_weekly_wager'] = merged['avg_weekly_wager'].fillna(0)
    merged['weeks_active'] = merged['weeks_active'].fillna(1)

    # Expected weekly house revenue = weekly wager volume * target margin
    merged['avg_weekly_revenue'] = merged['avg_weekly_wager'] * house_margin

    # Segment-level weekly churn assumptions (documented in Methodology)
    churn_rates = {'Minnow': 0.20, 'Regular': 0.15, 'High Value': 0.10, 'Whale': 0.05}
    merged['weekly_churn_rate'] = merged['segment'].map(churn_rates).fillna(0.15)

    # Expected lifetime (weeks) = 1 / churn rate; LTV = weekly revenue * that
    merged['ltv'] = merged['avg_weekly_revenue'] / merged['weekly_churn_rate'].replace(0, 0.15)

    ltv_summary = merged.groupby('segment', observed=False).agg(
        player_count=('player_id', 'count'),
        avg_ltv=('ltv', 'mean'),
        avg_weekly_revenue=('avg_weekly_revenue', 'mean'),
        avg_weekly_churn=('weekly_churn_rate', 'mean'),
        total_ltv=('ltv', 'sum'),
    ).reset_index()
    ltv_summary['avg_ltv'] = ltv_summary['avg_ltv'].round(2)
    ltv_summary['avg_weekly_revenue'] = ltv_summary['avg_weekly_revenue'].round(2)
    ltv_summary['total_ltv'] = ltv_summary['total_ltv'].round(2)
    ltv_summary['ltv_share_pct'] = (ltv_summary['total_ltv'] / ltv_summary['total_ltv'].sum() * 100).round(1)
    return ltv_summary


# ============================================================================
# COMPREHENSIVE PLAYER PROFILE
# ============================================================================

def get_player_profile(player_id: str) -> dict | None:
    """Get complete profile for a single player."""
    players = _get_players_df()
    sessions = _get_sessions_df()
    events = _get_events_df()

    if players.empty:
        return None

    player = players[players['player_id'] == player_id]
    if player.empty:
        return None

    player = player.iloc[0].to_dict()

    # Sessions
    player_sessions = sessions[sessions['player_id'] == player_id].copy()
    player_sessions['session_revenue'] = player_sessions['total_bets'] - player_sessions['total_wins']

    # Events
    player_events = events[events['player_id'] == player_id]

    # Favorite game
    if not player_events.empty:
        bet_events = player_events[player_events['event_type'] == 'bet']
        if not bet_events.empty:
            fav = bet_events.groupby('game_name').size().idxmax()
            player['favorite_game'] = fav

    # RFM segment
    rfm = rfm_segmentation()
    player_rfm = rfm[rfm['player_id'] == player_id]
    if not player_rfm.empty:
        player['rfm_segment'] = player_rfm.iloc[0]['rfm_segment']

    # Whale/minnow segment
    whale = whale_minnow_segmentation()
    player_whale = whale[whale['player_id'] == player_id]
    if not player_whale.empty:
        player['whale_segment'] = player_whale.iloc[0]['segment']

    # Churn risk
    risk = churn_risk_scoring()
    player_risk = risk[risk['player_id'] == player_id]
    if not player_risk.empty:
        player['churn_risk_score'] = player_risk.iloc[0]['churn_risk_score']
        player['risk_level'] = player_risk.iloc[0]['risk_level']

    return player