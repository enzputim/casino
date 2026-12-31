"""Tests for business analytics metrics."""

from __future__ import annotations

import pytest

from analytics.metrics import (
    calculate_arpu,
    calculate_day_retention,
    calculate_empirical_ahead_curve,
    calculate_extreme_players,
    calculate_game_popularity,
    calculate_hold_percentage,
    calculate_house_edge_by_game,
    calculate_pareto_revenue_share,
    calculate_player_value_tiers,
    calculate_realized_edge_curve,
    calculate_session_metrics,
    get_executive_kpis,
)
from analytics.segmentation import (
    calculate_ltv_by_segment,
    churn_funnel,
    churn_risk_scoring,
    rfm_segment_summary,
    rfm_segmentation,
    whale_minnow_segmentation,
    whale_minnow_summary,
)


class TestBusinessMetrics:
    """Test business metric calculations with synthetic data."""

    def test_house_edge_by_game_structure(self):
        """Test house edge returns correct columns."""
        df = calculate_house_edge_by_game()
        expected_cols = ['game_name', 'total_bets', 'total_wins', 'total_losses', 'house_edge_pct', 'hold_pct', 'win_rate_pct']
        for col in expected_cols:
            assert col in df.columns

    def test_hold_percentage_structure(self):
        """Test hold percentage returns expected keys."""
        result = calculate_hold_percentage()
        assert 'hold_pct' in result
        assert 'total_bets' in result
        assert 'total_wins' in result
        assert 'total_losses' in result

    def test_arpu_structure(self):
        """Test ARPU returns expected keys."""
        result = calculate_arpu()
        assert 'arpu' in result
        assert 'arppu' in result
        assert 'total_players' in result
        assert 'paying_players' in result
        assert 'total_revenue' in result

    def test_pareto_structure(self):
        """Test Pareto analysis returns expected keys."""
        result = calculate_pareto_revenue_share()
        assert 'top_20_pct_revenue_share' in result
        assert 'top_20_pct_players' in result
        assert 'total_players' in result
        assert 'profitable_players' in result
        assert 'top_20_revenue' in result
        assert 'total_positive_revenue' in result

    def test_day_retention_structure(self):
        """Test day retention returns expected keys."""
        result = calculate_day_retention()
        assert 'day_1' in result
        assert 'day_7' in result
        assert 'day_30' in result
        assert 'total_players' in result

    def test_session_metrics_structure(self):
        """Test session metrics returns expected keys."""
        result = calculate_session_metrics()
        assert 'avg_session_duration' in result
        assert 'avg_bets_per_session' in result
        assert 'avg_session_revenue' in result
        assert 'avg_games_per_session' in result
        assert 'total_sessions' in result

    def test_game_popularity_structure(self):
        """Test game popularity returns correct columns."""
        df = calculate_game_popularity()
        expected_cols = ['game_name', 'bet_count', 'unique_players', 'total_volume', 'pct_of_bets']
        for col in expected_cols:
            assert col in df.columns

    def test_executive_kpis_structure(self):
        """Test executive KPIs aggregates all metrics."""
        kpis = get_executive_kpis()
        assert 'unit_economics' in kpis
        assert 'arpu' in kpis
        assert 'pareto' in kpis
        assert 'retention' in kpis
        assert 'session_metrics' in kpis
        assert 'top_games' in kpis


class TestExtremePlayers:
    """Biggest real winners/losers per tier + theoretical chance."""

    def test_extreme_players_structure(self):
        result = calculate_extreme_players()
        for key in ['featured', 'most_unusual_winner', 'most_unusual_loser',
                    'biggest_loser_dollar', 'kpis', 'histogram']:
            assert key in result
        for key in ['total_players', 'players_ahead', 'pct_finished_ahead',
                    'max_abs_z', 'expected_max_abs_z']:
            assert key in result['kpis']

    def test_featured_has_winner_and_loser_per_tier(self):
        result = calculate_extreme_players()
        featured = result['featured']
        if not featured:
            return
        for row in featured:
            assert row['chance_one_in_x'] >= 1
            assert 0 < row['p_one_sided'] <= 0.5
            assert row['expected_profit'] < 0  # every player is expected to lose
        # Strict per-tier expectations only hold for the full 600-player demo
        # database (CI runs the suite against a 20-player smoke database,
        # where a tier's best player can still be net-negative overall).
        if result['kpis']['total_players'] != 600:
            return
        # Winner/loser per tier in the table; overall extremes are separate.
        assert len(featured) == 8
        by_tier = {(r['tier'], r['outcome']) for r in featured}
        for tier in ['Whale', 'High Value', 'Regular', 'Minnow']:
            assert (tier, 'Winner') in by_tier
            assert (tier, 'Loser') in by_tier
        for row in featured:
            if row['outcome'] == 'Winner':
                assert row['z'] > 0
            else:
                assert row['z'] < 0
        assert result['most_unusual_winner']['player_id'] == 'player_0350'
        assert result['most_unusual_loser']['player_id'] == 'player_0480'
        assert result['most_average']['player_id'] == 'player_0081'
        assert abs(result['most_average']['z']) < 0.01
        assert result['most_average']['distance_from_expected'] < 5

    def test_whale_spot_values(self):
        """Seed-42 spot checks (600-player demo database only; CI's smoke
        database has different players): the only whale ahead of the house,
        and the biggest dollar loser being statistically ordinary."""
        result = calculate_extreme_players()
        if result['kpis']['total_players'] != 600:
            return
        featured = {(r['tier'], r['outcome']): r for r in result['featured']}
        whale_winner = featured[('Whale', 'Winner')]
        assert whale_winner['player_id'] == 'player_0316'
        assert whale_winner['player_profit'] == pytest.approx(4872.20, abs=0.01)
        assert whale_winner['chance_one_in_x'] == pytest.approx(45, abs=3)

        whale_loser = featured[('Whale', 'Loser')]
        assert whale_loser['player_id'] == 'player_0272'
        assert whale_loser['z'] == pytest.approx(-0.94, abs=0.05)
        assert whale_loser['chance_one_in_x'] == pytest.approx(6, abs=1)

    def test_population_extremes_are_within_expected_range(self):
        result = calculate_extreme_players()
        if result['kpis']['total_players'] == 0:
            return
        assert sum(result['histogram']['counts']) == result['kpis']['total_players']
        if result['kpis']['total_players'] != 600:
            return
        # Most extreme of 600 fair players should be ~3 typical swings out.
        assert result['kpis']['max_abs_z'] < 3.5
        assert result['kpis']['count_abs_gt_3'] == 0
        # Expected-from-chance line covers the same bins and totals ~all players.
        hist = result['histogram']
        assert len(hist['expected_counts']) == len(hist['labels'])
        assert abs(sum(hist['expected_counts']) - result['kpis']['total_players']) < 2
        curve = hist['expected_curve']
        assert len(curve) > 20
        peak = max(curve, key=lambda pt: pt['y'])
        assert -6 <= peak['x'] <= -2
        assert 180 <= peak['y'] <= 260

    def test_empirical_ahead_curve_structure(self):
        points = calculate_empirical_ahead_curve([25, 100, 500, 1000])
        if not points:
            return
        xs = [pt['x'] for pt in points]
        assert xs == sorted(xs)
        ys = [pt['y'] for pt in points]
        assert all(0 <= y <= 100 for y in ys)
        for pt in points:
            assert pt['windows'] > 0
            assert pt['players'] > 0
        # More bets can only help the house: curve is non-increasing.
        assert all(ys[i] >= ys[i + 1] for i in range(len(ys) - 1))

    def test_realized_edge_curve_structure(self):
        points = calculate_realized_edge_curve([100, 1000, 5000])
        if not points:
            return
        xs = [pt['x'] for pt in points]
        assert xs == sorted(xs)
        for pt in points:
            assert pt['x'] > 0
            assert pt['wagers'] > 0
            assert 'y' in pt and 'profit' in pt
            assert pt['players'] > 0
        full = calculate_realized_edge_curve()
        hold = calculate_hold_percentage()
        if full and hold['total_bets'] > 0:
            assert full[-1]['y'] == pytest.approx(hold['hold_pct'], abs=0.05)

    def test_player_value_tiers_scale_free_fields(self):
        result = calculate_player_value_tiers()
        assert 'median_lifetime_wager' not in result['kpis']
        assert 'players_finished_ahead_pct' in result['kpis']
        if result['tiers']:
            for row in result['tiers']:
                assert 'realized_hold_pct' in row
                assert 'avg_vs_average_player' in row
                assert 'players_ahead_pct' in row


class TestSegmentation:
    """Test player segmentation functions."""

    def test_rfm_segmentation_structure(self):
        """Test RFM segmentation returns correct columns."""
        df = rfm_segmentation()
        expected_cols = ['player_id', 'recency_days', 'frequency', 'monetary', 'r_score', 'f_score', 'm_score', 'rfm_score', 'rfm_segment']
        for col in expected_cols:
            assert col in df.columns

    def test_rfm_segment_summary_structure(self):
        """Test RFM summary returns correct columns."""
        df = rfm_segment_summary()
        expected_cols = ['rfm_segment', 'player_count', 'avg_recency', 'avg_frequency', 'avg_monetary', 'total_revenue', 'revenue_share_pct']
        for col in expected_cols:
            assert col in df.columns

    def test_whale_minnow_structure(self):
        """Test whale/minnow segmentation returns correct columns."""
        df = whale_minnow_segmentation()
        expected_cols = ['player_id', 'lifetime_revenue', 'segment', 'total_sessions']
        for col in expected_cols:
            assert col in df.columns

    def test_whale_minnow_summary_structure(self):
        """Test whale/minnow summary returns correct columns."""
        df = whale_minnow_summary()
        expected_cols = ['segment', 'player_count', 'total_revenue', 'avg_revenue', 'avg_sessions', 'player_pct', 'revenue_pct']
        for col in expected_cols:
            assert col in df.columns

    def test_churn_risk_structure(self):
        """Test churn risk scoring returns correct columns."""
        df = churn_risk_scoring()
        expected_cols = ['player_id', 'churn_risk_score', 'risk_level', 'days_since_last', 'total_sessions', 'total_revenue']
        for col in expected_cols:
            assert col in df.columns

    def test_churn_funnel_structure(self):
        """Test churn funnel returns expected keys."""
        result = churn_funnel()
        assert 'minimal' in result
        assert 'low' in result
        assert 'medium' in result
        assert 'high' in result
        assert 'critical' in result
        assert 'total_players' in result

    def test_ltv_by_segment_structure(self):
        """Test LTV by segment returns correct columns."""
        df = calculate_ltv_by_segment()
        expected_cols = ['segment', 'player_count', 'avg_ltv', 'avg_weekly_revenue', 'avg_weekly_churn', 'total_ltv', 'ltv_share_pct']
        for col in expected_cols:
            assert col in df.columns


class TestDataQuality:
    """Test data quality invariants."""

    def test_house_edge_values_are_finite(self):
        """Realized house edge can wobble (even negative) in small samples, but must be numeric."""
        df = calculate_house_edge_by_game()
        if not df.empty:
            assert df['house_edge_pct'].notna().all()
            assert df['house_edge_pct'].map(lambda v: abs(float(v)) < 100).all()

    def test_retention_bounds(self):
        """Retention percentages should be 0-100."""
        result = calculate_day_retention()
        for key in ['day_1', 'day_7', 'day_30']:
            assert 0 <= result[key] <= 100

    def test_pareto_bounds(self):
        """Pareto share should be 0-100."""
        result = calculate_pareto_revenue_share()
        assert 0 <= result['top_20_pct_revenue_share'] <= 100

    def test_churn_risk_bounds(self):
        """Churn risk scores should be 0-100."""
        df = churn_risk_scoring()
        if not df.empty:
            assert (df['churn_risk_score'] >= 0).all()
            assert (df['churn_risk_score'] <= 100).all()

    def test_rfm_scores_range(self):
        """RFM scores should be 1-5."""
        df = rfm_segmentation()
        if not df.empty:
            for col in ['r_score', 'f_score', 'm_score']:
                assert (df[col] >= 1).all()
                assert (df[col] <= 5).all()


class TestEdgeCases:
    """Test behavior with empty/minimal data."""

    def test_empty_data_returns_empty_structures(self):
        """All functions should return valid empty structures, not crash."""
        # These should not raise exceptions even with empty DB
        calculate_house_edge_by_game()
        calculate_hold_percentage()
        calculate_arpu()
        calculate_pareto_revenue_share()
        calculate_day_retention()
        calculate_session_metrics()
        calculate_game_popularity()
        get_executive_kpis()
        calculate_extreme_players()
        calculate_player_value_tiers()

        rfm_segmentation()
        whale_minnow_segmentation()
        churn_risk_scoring()
        calculate_ltv_by_segment()


if __name__ == "__main__":
    pytest.main([__file__, "-v"])