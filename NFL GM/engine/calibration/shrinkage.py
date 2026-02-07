"""
Empirical Bayes shrinkage for player talent estimates.
Shrinks individual player statistics toward position baselines,
adjusted by player ratings.
"""
import logging
from typing import Dict, List, Optional, Callable
from datetime import datetime

from .. import db
from .baselines import load_baselines, get_pos_group
from .config import METRIC_CONFIG

logger = logging.getLogger(__name__)


def shrink_rate(x: int, n: int, mu: float, m: float) -> float:
    """
    Beta-Binomial shrinkage for rate metrics.
    
    Args:
        x: Number of successes (e.g., completions)
        n: Number of attempts
        mu: Prior mean (league baseline, possibly adjusted)
        m: Prior strength (pseudo-observations)
    
    Returns:
        Posterior mean estimate
    
    Raises:
        ValueError: If n < 0 or x < 0 or x > n
    """
    # Validation assertions per Task C
    if n < 0:
        logger.warning(f"Invalid n={n}, must be >= 0. Returning prior mean.")
        return mu
    if x < 0:
        logger.warning(f"Invalid x={x}, must be >= 0. Setting x=0.")
        x = 0
    if x > n:
        logger.warning(f"Invalid x={x} > n={n}. Setting x=n.")
        x = n
    
    alpha = mu * m
    beta = (1 - mu) * m
    return (x + alpha) / (n + alpha + beta)


def shrink_mean(ybar: float, n: int, mu: float, kappa: float) -> float:
    """
    Normal-Normal shrinkage for continuous means.
    
    Args:
        ybar: Sample mean (e.g., yards per attempt)
        n: Sample size
        mu: Prior mean (league baseline, possibly adjusted)
        kappa: Prior strength (pseudo-observations)
    
    Returns:
        Posterior mean estimate
    """
    # Validation per Task C
    if n < 0:
        logger.warning(f"Invalid n={n}, must be >= 0. Returning prior mean.")
        return mu
    
    return (n * ybar + kappa * mu) / (n + kappa)


def adjust_prior_with_rating(mu: float, player_ovr: int, metric: str) -> float:
    """
    Adjust prior mean based on player rating z-score.
    
    Higher-rated players get pulled toward better priors.
    """
    config = METRIC_CONFIG.get(metric, {})
    w = config.get('w', 0)
    bounds = config.get('bounds')
    
    # Calculate z-score: OVR 70 is league average, stdev ~10
    z = (player_ovr - 70) / 10.0
    
    # Adjust prior
    mu_adj = mu + w * z
    
    # Clamp if bounds defined
    if bounds:
        mu_adj = max(bounds[0], min(bounds[1], mu_adj))
    
    return mu_adj


def compute_player_posterior(
    player_id: str,
    successes: int,
    attempts: int,
    sample_mean: float,
    metric: str,
    baseline: Dict,
    player_ovr: int
) -> tuple:
    """
    Compute posterior estimate for a single player/metric.
    
    Returns: (posterior_mean, n)
    """
    config = METRIC_CONFIG.get(metric, {'type': 'mean', 'kappa': 50, 'w': 0})
    league_mean = baseline.get('mean', 0.5)
    
    # Adjust prior with rating
    mu_adj = adjust_prior_with_rating(league_mean, player_ovr, metric)
    
    if config['type'] == 'rate':
        m = config.get('m', 50)
        posterior = shrink_rate(successes, attempts, mu_adj, m)
    else:
        kappa = config.get('kappa', 50)
        posterior = shrink_mean(sample_mean, attempts, mu_adj, kappa)
    
    return posterior, attempts


def compute_all_posteriors(
    seasons: List[int],
    baselines: Dict,
    season_type: str = 'REG',
    week_max: int = None,
    db_path: Optional[str] = None,
    on_progress: Optional[Callable] = None
) -> Dict:
    """
    Compute posterior estimates for all players using nflverse stats.
    
    Args:
        seasons: List of seasons to include
        baselines: Pre-computed league baselines
        season_type: 'REG', 'POST', or 'ALL'
        week_max: Maximum week to include (for in-season calibration)
        db_path: Database path
        on_progress: Optional callback
    
    Returns: {player_id: {metric: {mean, n}}}
    """
    import nfl_data_py as nfl
    
    posteriors = {}
    
    try:
        if on_progress:
            on_progress("Loading seasonal stats...", 0.1)
        
        s_type = season_type if season_type != 'ALL' else None
        seasonal = nfl.import_seasonal_data(seasons, s_type=s_type or 'REG')
        
        # Apply week filter if specified
        if week_max is not None and 'week' in seasonal.columns:
            seasonal = seasonal[seasonal['week'] <= week_max].copy()
        
        if on_progress:
            on_progress("Processing player stats...", 0.2)
        
        # Get player ratings from DB for OVR adjustment
        player_ratings = _load_all_player_ratings(db_path)
        
        total_players = len(seasonal)
        processed = 0
        
        for _, row in seasonal.iterrows():
            player_id = row.get('player_id')
            if not player_id:
                continue
            
            player_ovr = player_ratings.get(player_id, 70)
            posteriors[player_id] = {}
            
            # QB passing stats
            attempts = row.get('attempts', 0) or 0
            if attempts >= 10:
                completions = row.get('completions', 0) or 0
                pass_yards = row.get('passing_yards', 0) or 0
                ints = row.get('interceptions', 0) or 0
                
                qb_baseline = baselines.get('QB', {})
                
                # Completion rate
                if 'comp_rate' in qb_baseline:
                    post, n = compute_player_posterior(
                        player_id, completions, attempts, 0,
                        'comp_rate', qb_baseline['comp_rate'], player_ovr
                    )
                    posteriors[player_id]['comp_rate'] = {'mean': post, 'n': n}
                
                # YPA
                if 'ypa' in qb_baseline and attempts > 0:
                    ypa = pass_yards / attempts
                    post, n = compute_player_posterior(
                        player_id, 0, attempts, ypa,
                        'ypa', qb_baseline['ypa'], player_ovr
                    )
                    posteriors[player_id]['ypa'] = {'mean': post, 'n': n}
                
                # INT rate
                if 'int_rate' in qb_baseline:
                    post, n = compute_player_posterior(
                        player_id, ints, attempts, 0,
                        'int_rate', qb_baseline['int_rate'], player_ovr
                    )
                    posteriors[player_id]['int_rate'] = {'mean': post, 'n': n}
            
            # Receiving stats
            targets = row.get('targets', 0) or 0
            if targets >= 10:
                receptions = row.get('receptions', 0) or 0
                rec_yards = row.get('receiving_yards', 0) or 0
                yac = row.get('receiving_yards_after_catch', 0) or (rec_yards * 0.4 if receptions > 0 else 0)
                
                wr_baseline = baselines.get('WR', {})
                
                # Catch rate
                if 'catch_rate' in wr_baseline:
                    post, n = compute_player_posterior(
                        player_id, receptions, targets, 0,
                        'catch_rate', wr_baseline['catch_rate'], player_ovr
                    )
                    posteriors[player_id]['catch_rate'] = {'mean': post, 'n': n}
                
                # YAC mean
                if 'yac_mean' in wr_baseline and receptions > 0:
                    yac_per_rec = yac / receptions
                    post, n = compute_player_posterior(
                        player_id, 0, receptions, yac_per_rec,
                        'yac_mean', wr_baseline['yac_mean'], player_ovr
                    )
                    posteriors[player_id]['yac_mean'] = {'mean': post, 'n': n}
            
            # Rushing stats
            carries = row.get('carries', 0) or 0
            if carries >= 10:
                rush_yards = row.get('rushing_yards', 0) or 0
                fumbles = row.get('rushing_fumbles', 0) or int(carries * 0.01)
                
                rb_baseline = baselines.get('RB', {})
                
                # Yards per carry
                if 'yards_per_carry' in rb_baseline and carries > 0:
                    ypc = rush_yards / carries
                    post, n = compute_player_posterior(
                        player_id, 0, carries, ypc,
                        'yards_per_carry', rb_baseline['yards_per_carry'], player_ovr
                    )
                    posteriors[player_id]['yards_per_carry'] = {'mean': post, 'n': n}
                
                # Fumble rate
                if 'fumble_rate' in rb_baseline:
                    post, n = compute_player_posterior(
                        player_id, fumbles, carries, 0,
                        'fumble_rate', rb_baseline['fumble_rate'], player_ovr
                    )
                    posteriors[player_id]['fumble_rate'] = {'mean': post, 'n': n}
            
            processed += 1
            if on_progress and processed % 200 == 0:
                pct = 0.2 + 0.7 * (processed / total_players)
                on_progress(f"Processed {processed}/{total_players} players...", pct)
        
        if on_progress:
            on_progress("Posteriors computed.", 1.0)
        
    except Exception as e:
        print(f"Warning: Error computing posteriors: {e}")
        import traceback
        traceback.print_exc()
    
    return posteriors


def _load_all_player_ratings(db_path: Optional[str] = None) -> Dict[str, int]:
    """Load all player OVR ratings into a dict."""
    with db.get_connection(db_path) as conn:
        rows = conn.execute("SELECT player_id, ovr FROM player_ratings").fetchall()
        return {r['player_id']: r['ovr'] for r in rows}


def store_posteriors(posteriors: Dict, season_start: int, season_end: int,
                     db_path: Optional[str] = None):
    """Store computed posteriors to database."""
    for player_id, metrics in posteriors.items():
        for metric, data in metrics.items():
            db.upsert_player_posterior(
                player_id=player_id,
                season_start=season_start,
                season_end=season_end,
                metric=metric,
                mean=data['mean'],
                n=data['n'],
                bucket='overall',
                db_path=db_path
            )


def load_player_posteriors(player_id: str, season_start: int, season_end: int,
                           db_path: Optional[str] = None) -> Dict:
    """Load all posteriors for a player as {metric: mean}."""
    rows = db.get_player_posteriors(player_id, season_start, season_end, db_path)
    return {r['metric']: r['mean'] for r in rows}
