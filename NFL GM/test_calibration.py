"""
Unit tests for calibration system.
Tests validation, leakage prevention, and staleness detection.
"""
import sys
import os
from pathlib import Path
import tempfile
import json

# Add parent to path
sys.path.insert(0, str(Path(__file__).parent))

import pytest


class TestCalibrationConfig:
    """Test config module."""
    
    def test_config_hash_exists(self):
        """Verify config hash can be computed."""
        from engine.calibration.config import get_config_hash
        h = get_config_hash()
        assert h is not None
        assert len(h) == 12  # MD5 truncated to 12 chars
    
    def test_config_hash_deterministic(self):
        """Config hash is deterministic."""
        from engine.calibration.config import get_config_hash
        h1 = get_config_hash()
        h2 = get_config_hash()
        assert h1 == h2
    
    def test_metric_definitions_complete(self):
        """All metric definitions have required fields."""
        from engine.calibration.config import METRIC_DEFINITIONS
        for metric, defn in METRIC_DEFINITIONS.items():
            assert 'description' in defn, f"Missing description for {metric}"
    
    def test_validation_tolerances_exist(self):
        """Validation tolerances are defined."""
        from engine.calibration.config import VALIDATION_TOLERANCES
        assert 'mean_tolerance' in VALIDATION_TOLERANCES
        assert 'percentile_tolerance' in VALIDATION_TOLERANCES


class TestLeakageFilters:
    """Test that data filtering works correctly."""
    
    def test_filter_data_by_week(self):
        """Verify week filtering works."""
        import pandas as pd
        from engine.calibration.baselines import _filter_data
        
        df = pd.DataFrame({
            'week': [1, 2, 3, 4, 5],
            'value': [10, 20, 30, 40, 50]
        })
        
        filtered = _filter_data(df, week_max=3)
        assert len(filtered) == 3
        assert filtered['week'].max() == 3
    
    def test_filter_data_no_week_column(self):
        """Filter gracefully handles missing week column."""
        import pandas as pd
        from engine.calibration.baselines import _filter_data
        
        df = pd.DataFrame({'value': [10, 20, 30]})
        filtered = _filter_data(df, week_max=2)
        assert len(filtered) == 3  # No change when no week column
    
    def test_run_calibration_respects_season_max(self):
        """Verify run_calibration filters by season_max."""
        from engine.calibration.run_calibration import run_calibration
        
        # Just verify the function signature accepts the params
        # Full test would require mocking nflverse
        import inspect
        sig = inspect.signature(run_calibration)
        assert 'season_max' in sig.parameters
        assert 'week_max' in sig.parameters
        assert 'season_type' in sig.parameters


class TestCalibrationMeta:
    """Test calibration meta versioning."""
    
    def test_check_stale_no_calibration(self):
        """Check stale returns True when no calibration exists."""
        from engine import db
        
        # Use in-memory DB
        with tempfile.NamedTemporaryFile(suffix='.db', delete=False) as f:
            db_path = f.name
        
        try:
            db.init_db(db_path)
            result = db.check_calibration_stale(
                seasons_start=2020, seasons_end=2024,
                config_hash='test123', db_path=db_path
            )
            assert result['is_stale'] == True
            assert result['reason'] == 'no_calibration'
        finally:
            os.unlink(db_path)
    
    def test_insert_and_get_meta(self):
        """Test insert and get calibration meta."""
        from engine import db
        
        with tempfile.NamedTemporaryFile(suffix='.db', delete=False) as f:
            db_path = f.name
        
        try:
            db.init_db(db_path)
            
            # Insert meta
            meta_id = db.insert_calibration_meta(
                seasons_start=2020, seasons_end=2024,
                config_hash='abc123', db_path=db_path
            )
            assert meta_id is not None
            
            # Get latest
            latest = db.get_latest_calibration_meta(db_path)
            assert latest is not None
            assert latest['seasons_start'] == 2020
            assert latest['seasons_end'] == 2024
            assert latest['config_hash'] == 'abc123'
        finally:
            os.unlink(db_path)
    
    def test_config_hash_change_triggers_stale(self):
        """Config hash changes are detected as stale."""
        from engine import db
        
        with tempfile.NamedTemporaryFile(suffix='.db', delete=False) as f:
            db_path = f.name
        
        try:
            db.init_db(db_path)
            
            # Insert with one hash
            db.insert_calibration_meta(
                seasons_start=2020, seasons_end=2024,
                config_hash='abc123', db_path=db_path
            )
            
            # Check with different hash
            result = db.check_calibration_stale(
                seasons_start=2020, seasons_end=2024,
                config_hash='xyz789', db_path=db_path
            )
            assert result['is_stale'] == True
            assert result['reason'] == 'config_changed'
        finally:
            os.unlink(db_path)


class TestShrinkageValidation:
    """Test shrinkage function validation."""
    
    def test_shrink_rate_valid_inputs(self):
        """Shrink rate works with valid inputs."""
        from engine.calibration.shrinkage import shrink_rate
        
        result = shrink_rate(x=65, n=100, mu=0.65, m=50)
        assert 0 < result < 1
        assert 0.60 < result < 0.70  # Should be close to raw rate
    
    def test_shrink_rate_negative_n_returns_prior(self):
        """Negative n returns prior mean."""
        from engine.calibration.shrinkage import shrink_rate
        
        result = shrink_rate(x=10, n=-1, mu=0.65, m=50)
        assert result == 0.65  # Returns prior
    
    def test_shrink_mean_valid_inputs(self):
        """Shrink mean works with valid inputs."""
        from engine.calibration.shrinkage import shrink_mean
        
        result = shrink_mean(ybar=7.5, n=100, mu=7.0, kappa=50)
        assert 7.0 < result < 7.5  # Between prior and sample


class TestValidationScript:
    """Test validation script components."""
    
    def test_validation_result_diff_calculation(self):
        """ValidationResult computes diff correctly."""
        from validate_calibration import ValidationResult
        
        result = ValidationResult(
            name='test', passed=True,
            expected=0.65, actual=0.68, tolerance=0.05
        )
        assert abs(result.diff_pct - 4.615) < 0.1  # ~4.6% diff
    
    def test_check_means_structure(self):
        """Check means returns ValidationResults."""
        from validate_calibration import check_means, ValidationResult
        
        # Mock results and baselines
        results = [
            {'pass_att': 30, 'pass_cmp': 20, 'pass_yds': 200, 'rush_att': 20, 'rush_yds': 80}
        ]
        baselines = {
            'QB': {'comp_rate': {'mean': 0.65}, 'ypa': {'mean': 7.0}},
            'RB': {'yards_per_carry': {'mean': 4.0}}
        }
        
        checks = check_means(results, baselines, tolerance=0.1)
        assert len(checks) > 0
        assert all(isinstance(c, ValidationResult) for c in checks)


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
