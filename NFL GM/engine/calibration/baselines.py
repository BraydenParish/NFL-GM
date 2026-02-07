"""
Compute league-wide baseline statistics from nflverse historical data.
These baselines serve as priors for Empirical Bayes shrinkage.
"""
import nfl_data_py as nfl
import pandas as pd
import numpy as np
from typing import Dict, List, Optional, Callable
from datetime import datetime

from .. import db


# Position group mappings
POS_GROUPS = {
    'QB': ['QB'],
    'RB': ['RB', 'HB', 'FB'],
    'WR': ['WR'],
    'TE': ['TE'],
    'OL': ['T', 'OT', 'G', 'OG', 'C', 'LT', 'LG', 'RG', 'RT'],
    'DL': ['DE', 'DT', 'NT', 'EDGE', 'LE', 'RE'],
    'LB': ['LB', 'ILB', 'OLB', 'MLB'],
    'DB': ['CB', 'S', 'FS', 'SS'],
}


def get_pos_group(pos: str) -> str:
    """Map a position to its group."""
    if not pos:
        return 'UNK'
    pos = pos.upper()
    for group, positions in POS_GROUPS.items():
        if pos in positions:
            return group
    return 'UNK'


def _filter_data(df: pd.DataFrame, week_max: int = None) -> pd.DataFrame:
    """Filter DataFrame by week if specified."""
    if week_max is not None and 'week' in df.columns:
        df = df[df['week'] <= week_max].copy()
    return df


def _compute_percentiles(series: pd.Series) -> Dict:
    """Compute percentiles for a series."""
    if len(series) < 3:
        return {}
    return {
        'p10': float(np.percentile(series.dropna(), 10)),
        'p50': float(np.percentile(series.dropna(), 50)),
        'p90': float(np.percentile(series.dropna(), 90)),
    }


def compute_passing_baselines(
    seasons: List[int],
    season_type: str = 'REG',
    week_max: int = None
) -> Dict:
    """
    Compute league-wide passing baselines from nflverse.
    
    Args:
        seasons: List of seasons to include
        season_type: 'REG', 'POST', or 'ALL'
        week_max: Maximum week to include (for in-season calibration)
    
    Returns dict with:
        - comp_rate: completion rate
        - ypa: yards per attempt
        - int_rate: interception rate
        - sack_rate: sack rate
    """
    try:
        # Load passing stats for all seasons
        s_type = season_type if season_type != 'ALL' else None
        seasonal = nfl.import_seasonal_data(seasons, s_type=s_type or 'REG')
        seasonal = _filter_data(seasonal, week_max)
        
        # Filter to QBs with meaningful attempts
        qb_data = seasonal[seasonal['attempts'] >= 50].copy()
        
        if len(qb_data) == 0:
            return _default_passing_baselines()
        
        # Aggregate league totals
        total_attempts = qb_data['attempts'].sum()
        total_completions = qb_data['completions'].sum()
        total_pass_yards = qb_data['passing_yards'].sum()
        total_ints = qb_data['interceptions'].sum()
        total_sacks = qb_data['sacks'].sum() if 'sacks' in qb_data.columns else 0
        
        # Calculate rates
        comp_rate = total_completions / total_attempts if total_attempts > 0 else 0.65
        ypa = total_pass_yards / total_attempts if total_attempts > 0 else 7.0
        int_rate = total_ints / total_attempts if total_attempts > 0 else 0.025
        sack_rate = total_sacks / (total_attempts + total_sacks) if (total_attempts + total_sacks) > 0 else 0.06
        
        # Calculate standard deviations and percentiles for individual player rates
        player_comp_rates = qb_data['completions'] / qb_data['attempts']
        comp_stdev = player_comp_rates.std() if len(qb_data) > 1 else 0.06
        comp_pctiles = _compute_percentiles(player_comp_rates)
        
        player_ypa = qb_data['passing_yards'] / qb_data['attempts']
        ypa_stdev = player_ypa.std() if len(qb_data) > 1 else 1.2
        ypa_pctiles = _compute_percentiles(player_ypa)
        
        return {
            'comp_rate': {'mean': comp_rate, 'stdev': comp_stdev, 'n': int(total_attempts), **comp_pctiles},
            'ypa': {'mean': ypa, 'stdev': ypa_stdev, 'n': int(total_attempts), **ypa_pctiles},
            'int_rate': {'mean': int_rate, 'stdev': 0.01, 'n': int(total_attempts)},
            'sack_rate': {'mean': sack_rate, 'stdev': 0.02, 'n': int(total_attempts + total_sacks)},
        }
    except Exception as e:
        print(f"Warning: Could not load passing data: {e}")
        return _default_passing_baselines()


def _default_passing_baselines() -> Dict:
    """Fallback passing baselines based on historical NFL averages."""
    return {
        'comp_rate': {'mean': 0.648, 'stdev': 0.06, 'n': 50000, 'p10': 0.58, 'p50': 0.65, 'p90': 0.72},
        'ypa': {'mean': 7.1, 'stdev': 1.2, 'n': 50000, 'p10': 5.8, 'p50': 7.0, 'p90': 8.5},
        'int_rate': {'mean': 0.024, 'stdev': 0.01, 'n': 50000},
        'sack_rate': {'mean': 0.065, 'stdev': 0.02, 'n': 50000},
    }


def compute_receiving_baselines(
    seasons: List[int],
    season_type: str = 'REG',
    week_max: int = None
) -> Dict:
    """
    Compute league-wide receiving baselines.
    
    Returns dict with:
        - catch_rate: receptions / targets
        - yac_mean: yards after catch per reception
    """
    try:
        s_type = season_type if season_type != 'ALL' else None
        seasonal = nfl.import_seasonal_data(seasons, s_type=s_type or 'REG')
        seasonal = _filter_data(seasonal, week_max)
        
        # Filter to receivers with meaningful targets
        rec_data = seasonal[seasonal['targets'] >= 20].copy()
        
        if len(rec_data) == 0:
            return _default_receiving_baselines()
        
        total_targets = rec_data['targets'].sum()
        total_receptions = rec_data['receptions'].sum()
        total_rec_yards = rec_data['receiving_yards'].sum()
        total_yac = rec_data['receiving_yards_after_catch'].sum() if 'receiving_yards_after_catch' in rec_data.columns else total_rec_yards * 0.4
        
        catch_rate = total_receptions / total_targets if total_targets > 0 else 0.65
        yac_mean = total_yac / total_receptions if total_receptions > 0 else 4.5
        yards_per_reception = total_rec_yards / total_receptions if total_receptions > 0 else 11.0
        
        # Compute percentiles
        player_catch_rates = rec_data['receptions'] / rec_data['targets']
        catch_pctiles = _compute_percentiles(player_catch_rates)
        
        return {
            'catch_rate': {'mean': catch_rate, 'stdev': 0.10, 'n': int(total_targets), **catch_pctiles},
            'yac_mean': {'mean': yac_mean, 'stdev': 2.0, 'n': int(total_receptions)},
            'yards_per_reception': {'mean': yards_per_reception, 'stdev': 3.0, 'n': int(total_receptions)},
        }
    except Exception as e:
        print(f"Warning: Could not load receiving data: {e}")
        return _default_receiving_baselines()


def _default_receiving_baselines() -> Dict:
    """Fallback receiving baselines."""
    return {
        'catch_rate': {'mean': 0.65, 'stdev': 0.10, 'n': 30000, 'p10': 0.55, 'p50': 0.65, 'p90': 0.78},
        'yac_mean': {'mean': 4.5, 'stdev': 2.0, 'n': 20000},
        'yards_per_reception': {'mean': 11.5, 'stdev': 3.0, 'n': 20000},
    }


def compute_rushing_baselines(
    seasons: List[int],
    season_type: str = 'REG',
    week_max: int = None
) -> Dict:
    """
    Compute league-wide rushing baselines.
    
    Returns dict with:
        - yards_per_carry: yards per rush attempt
        - fumble_rate: fumbles per touch
    """
    try:
        s_type = season_type if season_type != 'ALL' else None
        seasonal = nfl.import_seasonal_data(seasons, s_type=s_type or 'REG')
        seasonal = _filter_data(seasonal, week_max)
        
        # Filter to rushers with meaningful carries
        rush_data = seasonal[seasonal['carries'] >= 30].copy()
        
        if len(rush_data) == 0:
            return _default_rushing_baselines()
        
        total_carries = rush_data['carries'].sum()
        total_rush_yards = rush_data['rushing_yards'].sum()
        total_fumbles = rush_data['rushing_fumbles'].sum() if 'rushing_fumbles' in rush_data.columns else 0
        
        # If fumbles column doesn't exist, estimate
        if total_fumbles == 0:
            total_fumbles = int(total_carries * 0.01)
        
        ypc = total_rush_yards / total_carries if total_carries > 0 else 4.3
        fumble_rate = total_fumbles / total_carries if total_carries > 0 else 0.01
        
        # Compute percentiles
        player_ypc = rush_data['rushing_yards'] / rush_data['carries']
        ypc_pctiles = _compute_percentiles(player_ypc)
        
        return {
            'yards_per_carry': {'mean': ypc, 'stdev': 0.8, 'n': int(total_carries), **ypc_pctiles},
            'fumble_rate': {'mean': fumble_rate, 'stdev': 0.005, 'n': int(total_carries)},
        }
    except Exception as e:
        print(f"Warning: Could not load rushing data: {e}")
        return _default_rushing_baselines()


def _default_rushing_baselines() -> Dict:
    """Fallback rushing baselines."""
    return {
        'yards_per_carry': {'mean': 4.3, 'stdev': 0.8, 'n': 40000, 'p10': 3.2, 'p50': 4.3, 'p90': 5.5},
        'fumble_rate': {'mean': 0.010, 'stdev': 0.005, 'n': 40000},
    }


def compute_all_baselines(
    seasons: List[int],
    season_type: str = 'REG',
    week_max: int = None,
    on_progress: Optional[Callable] = None
) -> Dict:
    """
    Compute all league baselines for the given seasons.
    
    Args:
        seasons: List of seasons to include
        season_type: 'REG', 'POST', or 'ALL'
        week_max: Maximum week to include (for in-season calibration)
        on_progress: Optional callback
    
    Returns nested dict: {pos_group: {metric: {mean, stdev, n, p10, p50, p90}}}
    """
    baselines = {}
    
    if on_progress:
        on_progress("Computing passing baselines...", 0.1)
    
    # QB passing stats
    passing = compute_passing_baselines(seasons, season_type, week_max)
    baselines['QB'] = passing
    
    if on_progress:
        on_progress("Computing receiving baselines...", 0.4)
    
    # Receiving stats (apply to WR, TE, RB)
    receiving = compute_receiving_baselines(seasons, season_type, week_max)
    for pos_group in ['WR', 'TE', 'RB']:
        baselines[pos_group] = receiving.copy()
    
    if on_progress:
        on_progress("Computing rushing baselines...", 0.7)
    
    # Rushing stats (apply to RB, QB)
    rushing = compute_rushing_baselines(seasons, season_type, week_max)
    # Merge rushing into RB (which already has receiving)
    baselines['RB'].update(rushing)
    
    # Add yards_per_carry to QB for scrambles
    baselines['QB']['yards_per_carry'] = rushing['yards_per_carry']
    
    if on_progress:
        on_progress("Baselines computed.", 1.0)
    
    return baselines


def store_baselines(baselines: Dict, season_start: int, season_end: int, 
                    db_path: Optional[str] = None):
    """
    Store computed baselines to the database.
    """
    for pos_group, metrics in baselines.items():
        for metric, value in metrics.items():
            db.upsert_league_baseline(
                season_start=season_start,
                season_end=season_end,
                pos_group=pos_group,
                metric=metric,
                value=value,
                bucket='overall',
                db_path=db_path
            )


def load_baselines(season_start: int, season_end: int, 
                   db_path: Optional[str] = None) -> Dict:
    """
    Load baselines from database into nested dict.
    
    Returns: {pos_group: {metric: {mean, stdev, n}}}
    """
    rows = db.get_all_league_baselines(season_start, season_end, db_path)
    
    baselines = {}
    for row in rows:
        pos = row['pos_group']
        metric = row['metric']
        if pos not in baselines:
            baselines[pos] = {}
        baselines[pos][metric] = row['value']
    
    return baselines
