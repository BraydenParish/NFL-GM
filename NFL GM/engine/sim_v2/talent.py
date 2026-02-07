"""
Talent service for providing posterior talent estimates to the simulation engine.
Loads baselines and posteriors from SQLite and provides convenient getters.
"""
from typing import Dict, Optional
from functools import lru_cache

from .. import db


class TalentService:
    """
    Service layer that provides talent estimates for simulation.
    
    Caches loaded data for performance. Falls back to league baselines
    when player-specific posteriors are unavailable.
    """
    
    def __init__(
        self, 
        season_start: int, 
        season_end: int, 
        db_path: Optional[str] = None
    ):
        self.season_start = season_start
        self.season_end = season_end
        self.db_path = db_path
        
        # Cache for baselines and posteriors
        self._baselines: Dict[str, Dict[str, Dict]] = {}
        self._player_cache: Dict[str, Dict[str, float]] = {}
        self._player_ovr_cache: Dict[str, int] = {}
        
        # Load baselines on init
        self._load_baselines()
    
    def _load_baselines(self):
        """Load all league baselines into memory."""
        rows = db.get_all_league_baselines(
            self.season_start, self.season_end, self.db_path
        )
        
        for row in rows:
            pos = row['pos_group']
            metric = row['metric']
            if pos not in self._baselines:
                self._baselines[pos] = {}
            self._baselines[pos][metric] = row['value']
        
        # Set defaults if no baselines loaded
        if not self._baselines:
            self._set_default_baselines()
    
    def _set_default_baselines(self):
        """Set default baselines when DB is empty."""
        self._baselines = {
            'QB': {
                'comp_rate': {'mean': 0.648, 'stdev': 0.06},
                'ypa': {'mean': 7.1, 'stdev': 1.2},
                'int_rate': {'mean': 0.024, 'stdev': 0.01},
                'sack_rate': {'mean': 0.065, 'stdev': 0.02},
            },
            'WR': {
                'catch_rate': {'mean': 0.65, 'stdev': 0.10},
                'yac_mean': {'mean': 4.5, 'stdev': 2.0},
                'yards_per_reception': {'mean': 11.5, 'stdev': 3.0},
            },
            'TE': {
                'catch_rate': {'mean': 0.68, 'stdev': 0.10},
                'yac_mean': {'mean': 4.2, 'stdev': 2.0},
            },
            'RB': {
                'catch_rate': {'mean': 0.72, 'stdev': 0.08},
                'yac_mean': {'mean': 5.5, 'stdev': 2.5},
                'yards_per_carry': {'mean': 4.3, 'stdev': 0.8},
                'fumble_rate': {'mean': 0.010, 'stdev': 0.005},
            },
        }
    
    def _load_player(self, player_id: str) -> Dict[str, float]:
        """Load and cache player posteriors."""
        if player_id in self._player_cache:
            return self._player_cache[player_id]
        
        rows = db.get_player_posteriors(
            player_id, self.season_start, self.season_end, self.db_path
        )
        
        posteriors = {r['metric']: r['mean'] for r in rows}
        self._player_cache[player_id] = posteriors
        return posteriors
    
    def _get_player_ovr(self, player_id: str) -> int:
        """Get player OVR with caching."""
        if player_id in self._player_ovr_cache:
            return self._player_ovr_cache[player_id]
        
        rating = db.get_player_rating(player_id, self.db_path)
        ovr = rating.get('ovr', 70) if rating else 70
        self._player_ovr_cache[player_id] = ovr
        return ovr
    
    def get_rate(
        self, 
        player_id: str, 
        metric: str, 
        pos_group: str = 'QB',
        bucket: str = 'overall'
    ) -> float:
        """
        Get posterior rate estimate for a player.
        
        Falls back to league baseline (adjusted by OVR) if no posterior exists.
        """
        posteriors = self._load_player(player_id)
        
        if metric in posteriors:
            return posteriors[metric]
        
        # Fallback to adjusted baseline
        baseline = self.get_baseline(pos_group, metric, bucket)
        if baseline:
            return self._adjust_baseline_by_ovr(
                baseline.get('mean', 0.5), player_id, metric
            )
        
        # Ultimate fallback
        return 0.5
    
    def get_mean(
        self, 
        player_id: str, 
        metric: str, 
        pos_group: str = 'QB',
        bucket: str = 'overall'
    ) -> float:
        """
        Get posterior mean estimate for a player (for continuous metrics).
        
        Falls back to league baseline (adjusted by OVR) if no posterior exists.
        """
        posteriors = self._load_player(player_id)
        
        if metric in posteriors:
            return posteriors[metric]
        
        # Fallback to adjusted baseline
        baseline = self.get_baseline(pos_group, metric, bucket)
        if baseline:
            return self._adjust_baseline_by_ovr(
                baseline.get('mean', 5.0), player_id, metric
            )
        
        # Ultimate fallback
        return 5.0
    
    def get_baseline(
        self, 
        pos_group: str, 
        metric: str, 
        bucket: str = 'overall'
    ) -> Optional[Dict]:
        """Get league baseline for a position group."""
        return self._baselines.get(pos_group, {}).get(metric)
    
    def _adjust_baseline_by_ovr(
        self, 
        baseline_mean: float, 
        player_id: str, 
        metric: str
    ) -> float:
        """Adjust baseline by player OVR z-score."""
        from ..calibration.shrinkage import METRIC_CONFIG
        
        ovr = self._get_player_ovr(player_id)
        config = METRIC_CONFIG.get(metric, {})
        w = config.get('w', 0)
        bounds = config.get('bounds')
        
        z = (ovr - 70) / 10.0
        adjusted = baseline_mean + w * z
        
        if bounds:
            adjusted = max(bounds[0], min(bounds[1], adjusted))
        
        return adjusted
    
    def clear_cache(self):
        """Clear all cached data."""
        self._player_cache.clear()
        self._player_ovr_cache.clear()


# Module-level singleton for convenience
_talent_service: Optional[TalentService] = None


def get_talent_service(
    season_start: int = None,
    season_end: int = None,
    db_path: Optional[str] = None,
    force_reload: bool = False
) -> TalentService:
    """
    Get or create the global TalentService instance.
    
    If seasons not specified, uses the calibration version from DB.
    """
    global _talent_service
    
    if _talent_service is None or force_reload:
        # Try to get seasons from calibration version
        if season_start is None or season_end is None:
            version = db.get_calibration_version(db_path)
            if version:
                season_start = version.get('season_start', 2020)
                season_end = version.get('season_end', 2025)
            else:
                from datetime import datetime
                season_end = datetime.now().year
                season_start = season_end - 5
        
        _talent_service = TalentService(season_start, season_end, db_path)
    
    return _talent_service


def reset_talent_service():
    """Reset the global talent service (useful after recalibration)."""
    global _talent_service
    _talent_service = None
