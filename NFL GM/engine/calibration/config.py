"""
Calibration configuration: metric definitions, prior strengths, and validation tolerances.
All tuning parameters that affect calibration are centralized here.
"""
from typing import Dict, Any
import hashlib
import json

# ─────────────────────────────────────────────────────────────────────────────
# Metric Definitions
# Documents what x (successes) and n (trials) mean for each rate metric.
# ─────────────────────────────────────────────────────────────────────────────

METRIC_DEFINITIONS = {
    # Rate metrics: x/n (Beta-Binomial shrinkage)
    'comp_rate': {
        'x': 'completions',
        'n': 'attempts',
        'description': 'Completion rate = completions / pass attempts',
    },
    'catch_rate': {
        'x': 'receptions',
        'n': 'targets',
        'description': 'Catch rate = receptions / targets',
    },
    'int_rate': {
        'x': 'interceptions',
        'n': 'attempts',
        'description': 'Interception rate = INTs / pass attempts',
    },
    'sack_rate': {
        'x': 'sacks',
        'n': 'dropbacks',  # attempts + sacks
        'description': 'Sack rate = sacks / (attempts + sacks)',
    },
    'fumble_rate': {
        'x': 'fumbles',
        'n': 'touches',  # carries + receptions
        'description': 'Fumble rate = fumbles / touches',
    },
    # Mean metrics: continuous (Normal-Normal shrinkage)
    'ypa': {
        'stat': 'passing_yards / attempts',
        'description': 'Yards per attempt',
    },
    'yac_mean': {
        'stat': 'receiving_yards_after_catch / receptions',
        'description': 'Mean yards after catch per reception',
    },
    'yards_per_carry': {
        'stat': 'rushing_yards / carries',
        'description': 'Yards per rush attempt',
    },
    'yards_per_reception': {
        'stat': 'receiving_yards / receptions',
        'description': 'Yards per reception',
    },
}

# ─────────────────────────────────────────────────────────────────────────────
# Shrinkage Prior Configuration
# m = prior strength for rates, kappa for means
# w = rating weight adjustment
# ─────────────────────────────────────────────────────────────────────────────

METRIC_CONFIG = {
    'comp_rate': {'m': 50, 'w': 0.04, 'bounds': (0.35, 0.85), 'type': 'rate'},
    'catch_rate': {'m': 30, 'w': 0.03, 'bounds': (0.40, 0.95), 'type': 'rate'},
    'int_rate': {'m': 200, 'w': -0.01, 'bounds': (0.005, 0.08), 'type': 'rate'},
    'sack_rate': {'m': 200, 'w': -0.02, 'bounds': (0.02, 0.15), 'type': 'rate'},
    'fumble_rate': {'m': 300, 'w': -0.003, 'bounds': (0.003, 0.03), 'type': 'rate'},
    'ypa': {'kappa': 100, 'w': 0.5, 'type': 'mean'},
    'yac_mean': {'kappa': 50, 'w': 0.3, 'type': 'mean'},
    'yards_per_carry': {'kappa': 80, 'w': 0.2, 'type': 'mean'},
    'yards_per_reception': {'kappa': 60, 'w': 0.3, 'type': 'mean'},
}

# ─────────────────────────────────────────────────────────────────────────────
# Validation Tolerances
# Used by validate_calibration.py to determine pass/fail
# ─────────────────────────────────────────────────────────────────────────────

VALIDATION_TOLERANCES = {
    # Mean checks
    'mean_tolerance': 0.05,           # ±5% for aggregate means
    
    # Distribution checks (P10/P50/P90)
    'percentile_tolerance': 0.10,     # ±10% for percentiles
    'std_tolerance': 0.20,            # ±20% for standard deviation
    
    # Tail rate checks
    'explosive_pass_threshold': 20,   # Gain >= 20 yards
    'explosive_run_threshold': 10,    # Gain >= 10 yards
    'explosive_pass_rate_target': 0.08,  # ~8% of completions
    'explosive_run_rate_target': 0.10,   # ~10% of runs
    'shutout_rate_max': 0.02,         # At most 2% of team-games
    'high_score_threshold': 40,       # 40+ point games
    'high_score_rate_target': 0.05,   # ~5% of team-games
    'turnover_heavy_threshold': 4,    # 4+ turnovers in a game
    'turnover_heavy_rate_max': 0.05,  # At most 5% of team-games
    
    # Fairness checks
    'identical_team_win_rate': 0.50,
    'identical_team_tolerance': 0.05, # 50% ± 5%
}

# ─────────────────────────────────────────────────────────────────────────────
# Config Hash Computation
# ─────────────────────────────────────────────────────────────────────────────

def get_config_hash() -> str:
    """
    Generate a hash of all calibration configuration.
    Changes to any tuning parameter will change this hash.
    """
    config_data = {
        'metric_config': METRIC_CONFIG,
        'version': '1.0',  # Bump when algorithm changes
    }
    config_str = json.dumps(config_data, sort_keys=True)
    return hashlib.md5(config_str.encode()).hexdigest()[:12]


def get_full_config() -> Dict[str, Any]:
    """Return all config for inspection."""
    return {
        'metric_definitions': METRIC_DEFINITIONS,
        'metric_config': METRIC_CONFIG,
        'validation_tolerances': VALIDATION_TOLERANCES,
        'config_hash': get_config_hash(),
    }
