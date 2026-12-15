"""Tests for business analytics metrics."""

from __future__ import annotations

import pytest

from analytics.metrics import (
    calculate_arpu,
    calculate_day_retention,
    calculate_game_popularity,
    calculate_hold_percentage,
    calculate_house_edge_by_game,
    calculate_pareto_revenue_share,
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

        rfm_segmentation()
        whale_minnow_segmentation()
        churn_risk_scoring()
        calculate_ltv_by_segment()


if __name__ == "__main__":
    pytest.main([__file__, "-v"])