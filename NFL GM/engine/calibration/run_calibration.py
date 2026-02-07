"""
Entry point for running the calibration pipeline.
Computes league baselines and player posteriors from nflverse data.
"""
from typing import List, Optional, Callable

from .. import db
from .config import get_config_hash, METRIC_CONFIG
from .baselines import compute_all_baselines, store_baselines, load_baselines
from .shrinkage import compute_all_posteriors, store_posteriors


def should_recalibrate(
    season_start: int, 
    season_end: int, 
    season_type: str = 'REG',
    week_max: int = None,
    db_path: Optional[str] = None
) -> dict:
    """
    Check if calibration is needed based on stored meta.
    
    Returns dict with:
        - needed: bool
        - reason: str or None
        - current: latest calibration meta or None
    """
    return db.check_calibration_stale(
        seasons_start=season_start,
        seasons_end=season_end,
        config_hash=get_config_hash(),
        season_type=season_type,
        week_max=week_max,
        db_path=db_path
    )


def run_calibration(
    seasons: List[int] = None,
    season_max: int = None,
    week_max: int = None,
    season_type: str = 'REG',
    db_path: Optional[str] = None,
    on_progress: Optional[Callable[[str, float], None]] = None,
    force: bool = False
) -> dict:
    """
    Run the full calibration pipeline.
    
    1. Compute league baselines from nflverse
    2. Compute player posteriors using Empirical Bayes
    3. Store results to database
    4. Insert calibration meta record
    
    Args:
        seasons: List of seasons to use (default: last 6 seasons up to season_max)
        season_max: Maximum season to include (prevents future leakage)
        week_max: For in-season calibration, max week to include
        season_type: 'REG', 'POST', or 'ALL'
        db_path: Database path
        on_progress: Optional callback(msg, pct)
        force: If True, skip staleness check and recalibrate
    
    Returns:
        Dict with stats: {baselines_count, posteriors_count, skipped, meta}
    """
    from datetime import datetime
    
    # Determine season range
    if season_max is None:
        season_max = datetime.now().year
    
    if seasons is None:
        # Default to last 6 seasons up to season_max
        seasons = list(range(season_max - 5, season_max + 1))
    else:
        # Filter to respect season_max
        seasons = [s for s in seasons if s <= season_max]
    
    if not seasons:
        return {'error': 'No valid seasons', 'skipped': True}
    
    season_start = min(seasons)
    season_end = max(seasons)
    
    # Check if recalibration is needed
    if not force:
        stale_check = should_recalibrate(
            season_start, season_end, season_type, week_max, db_path
        )
        if not stale_check['is_stale']:
            if on_progress:
                on_progress("Calibration up-to-date, skipping.", 1.0)
            return {
                'baselines_count': 0, 
                'posteriors_count': 0, 
                'skipped': True,
                'meta': stale_check['current']
            }
    
    if on_progress:
        on_progress("Starting calibration...", 0.0)
    
    # Ensure DB schema is up to date
    db.init_db(db_path)
    
    # Step 1: Compute baselines
    if on_progress:
        on_progress("Computing league baselines...", 0.1)
    
    baselines = compute_all_baselines(
        seasons, 
        season_type=season_type,
        week_max=week_max,
        on_progress=lambda msg, pct: 
            on_progress(msg, 0.1 + pct * 0.2) if on_progress else None
    )
    
    # Step 2: Store baselines
    if on_progress:
        on_progress("Storing baselines...", 0.35)
    
    store_baselines(baselines, season_start, season_end, db_path)
    
    # Count baselines stored
    baselines_count = sum(len(metrics) for metrics in baselines.values())
    
    # Step 3: Compute posteriors
    if on_progress:
        on_progress("Computing player posteriors...", 0.4)
    
    posteriors = compute_all_posteriors(
        seasons, baselines, 
        season_type=season_type,
        week_max=week_max,
        db_path=db_path,
        on_progress=lambda msg, pct: 
            on_progress(msg, 0.4 + pct * 0.5) if on_progress else None
    )
    
    # Step 4: Store posteriors
    if on_progress:
        on_progress("Storing posteriors...", 0.92)
    
    store_posteriors(posteriors, season_start, season_end, db_path)
    
    # Count posteriors stored
    posteriors_count = sum(len(metrics) for metrics in posteriors.values())
    
    # Step 5: Insert calibration meta
    if on_progress:
        on_progress("Recording calibration metadata...", 0.96)
    
    config_hash = get_config_hash()
    meta_id = db.insert_calibration_meta(
        seasons_start=season_start,
        seasons_end=season_end,
        config_hash=config_hash,
        season_type=season_type,
        week_max=week_max,
        ratings_source='player_ratings',
        calibration_version='1.0',
        db_path=db_path
    )
    
    # Also update legacy table for backwards compat
    db.set_calibration_version(season_start, season_end, config_hash, db_path)
    
    if on_progress:
        on_progress("Calibration complete!", 1.0)
    
    return {
        'baselines_count': baselines_count,
        'posteriors_count': posteriors_count,
        'skipped': False,
        'season_start': season_start,
        'season_end': season_end,
        'season_type': season_type,
        'week_max': week_max,
        'meta_id': meta_id
    }


if __name__ == "__main__":
    # Test run
    def progress(msg, pct):
        print(f"[{pct*100:5.1f}%] {msg}")
    
    result = run_calibration(on_progress=progress, force=True)
    print(f"\nCalibration result: {result}")
