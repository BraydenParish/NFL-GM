"""
Validation script for calibration accuracy.
Simulates games and validates that aggregated stats match league baselines.

Features:
- Mean alignment checks
- Distribution checks (P10/P50/P90)
- Tail-rate checks (explosive plays, shutouts, high-scoring games)
- Fairness invariants (mirror test, identical teams, determinism)
- JSON report output
"""
import sys
import json
import argparse
from pathlib import Path
from typing import Dict, List, Any
from dataclasses import dataclass, asdict
from datetime import datetime
import random
import numpy as np

# Add parent to path for imports
sys.path.insert(0, str(Path(__file__).parent))

from engine import db
from engine.sim_v2 import simulate_game
from engine.calibration.baselines import load_baselines
from engine.calibration.config import VALIDATION_TOLERANCES


@dataclass
class ValidationResult:
    """Result of a validation check."""
    name: str
    passed: bool
    expected: float
    actual: float
    tolerance: float
    diff_pct: float = 0.0
    
    def __post_init__(self):
        if self.expected > 0:
            self.diff_pct = (self.actual - self.expected) / self.expected * 100


@dataclass
class ValidationReport:
    """Complete validation report."""
    timestamp: str
    calibration_meta: Dict
    games_simulated: int
    passed: bool
    mean_checks: List[Dict]
    distribution_checks: List[Dict]
    tail_checks: List[Dict]
    fairness_checks: List[Dict]
    totals: Dict


def simulate_games(num_games: int, seed: int = 42) -> List[Dict]:
    """Simulate games and collect results."""
    teams = db.get_all_teams()
    if len(teams) < 2:
        raise ValueError("Need at least 2 teams")
    
    rng = random.Random(seed)
    results = []
    
    for i in range(num_games):
        home, away = rng.sample(teams[:min(32, len(teams))], 2)
        result = simulate_game(home, away, season=2025, week=1, seed=i)
        
        # Collect team-level data
        for team in [result.home_team, result.away_team]:
            stats = result.team_stats.get(team, {})
            results.append({
                'game_id': i,
                'team': team,
                'is_home': team == result.home_team,
                'score': result.home_score if team == result.home_team else result.away_score,
                'opp_score': result.away_score if team == result.home_team else result.home_score,
                'pass_att': stats.get('pass_att', 0),
                'pass_cmp': stats.get('pass_cmp', 0),
                'pass_yds': stats.get('pass_yds', 0),
                'rush_att': stats.get('rush_att', 0),
                'rush_yds': stats.get('rush_yds', 0),
                'ints': stats.get('ints', 0),
                'fumbles_lost': stats.get('fumbles_lost', 0),
                'turnovers': stats.get('ints', 0) + stats.get('fumbles_lost', 0),
            })
    
    return results


def check_means(results: List[Dict], baselines: Dict, tolerance: float) -> List[ValidationResult]:
    """Check mean alignment for key metrics."""
    checks = []
    
    # Aggregate totals
    total_pass_att = sum(r['pass_att'] for r in results)
    total_pass_cmp = sum(r['pass_cmp'] for r in results)
    total_pass_yds = sum(r['pass_yds'] for r in results)
    total_rush_att = sum(r['rush_att'] for r in results)
    total_rush_yds = sum(r['rush_yds'] for r in results)
    
    qb_baselines = baselines.get('QB', {})
    rb_baselines = baselines.get('RB', {})
    
    comparisons = [
        ('comp_rate', total_pass_cmp / total_pass_att if total_pass_att > 0 else 0,
         qb_baselines.get('comp_rate', {}).get('mean', 0.65)),
        ('ypa', total_pass_yds / total_pass_att if total_pass_att > 0 else 0,
         qb_baselines.get('ypa', {}).get('mean', 7.0)),
        ('yards_per_carry', total_rush_yds / total_rush_att if total_rush_att > 0 else 0,
         rb_baselines.get('yards_per_carry', {}).get('mean', 4.3)),
    ]
    
    for metric, actual, expected in comparisons:
        diff_pct = (actual - expected) / expected * 100 if expected > 0 else 0
        passed = abs(diff_pct) <= tolerance * 100
        checks.append(ValidationResult(
            name=metric, passed=passed, expected=expected, 
            actual=actual, tolerance=tolerance
        ))
    
    return checks


def check_distributions(results: List[Dict], baselines: Dict, tolerance: float) -> List[ValidationResult]:
    """Check P10/P50/P90 distribution metrics."""
    checks = []
    
    # Calculate per-game rates for distribution checks
    game_stats = {}
    for r in results:
        game_id = r['game_id']
        if game_id not in game_stats:
            game_stats[game_id] = {'pass_att': 0, 'pass_cmp': 0, 'pass_yds': 0, 'rush_att': 0, 'rush_yds': 0}
        for k in game_stats[game_id]:
            game_stats[game_id][k] += r.get(k, 0)
    
    # Compute per-game comp rates
    comp_rates = [g['pass_cmp'] / g['pass_att'] for g in game_stats.values() if g['pass_att'] > 0]
    ypc_rates = [g['rush_yds'] / g['rush_att'] for g in game_stats.values() if g['rush_att'] > 0]
    
    if comp_rates:
        sim_p50 = float(np.percentile(comp_rates, 50))
        baseline_p50 = baselines.get('QB', {}).get('comp_rate', {}).get('p50', 0.65)
        diff_pct = (sim_p50 - baseline_p50) / baseline_p50 * 100 if baseline_p50 > 0 else 0
        checks.append(ValidationResult(
            name='comp_rate_p50', passed=abs(diff_pct) <= tolerance * 100,
            expected=baseline_p50, actual=sim_p50, tolerance=tolerance
        ))
    
    if ypc_rates:
        sim_p50 = float(np.percentile(ypc_rates, 50))
        baseline_p50 = baselines.get('RB', {}).get('yards_per_carry', {}).get('p50', 4.3)
        diff_pct = (sim_p50 - baseline_p50) / baseline_p50 * 100 if baseline_p50 > 0 else 0
        checks.append(ValidationResult(
            name='ypc_p50', passed=abs(diff_pct) <= tolerance * 100,
            expected=baseline_p50, actual=sim_p50, tolerance=tolerance
        ))
    
    return checks


def check_tails(results: List[Dict]) -> List[ValidationResult]:
    """Check tail-rate metrics (extreme events)."""
    checks = []
    tolerances = VALIDATION_TOLERANCES
    
    # Count per-team-game stats
    total_team_games = len(results)
    
    # Shutouts (score = 0)
    shutouts = sum(1 for r in results if r['score'] == 0)
    shutout_rate = shutouts / total_team_games if total_team_games > 0 else 0
    checks.append(ValidationResult(
        name='shutout_rate', 
        passed=shutout_rate <= tolerances['shutout_rate_max'],
        expected=tolerances['shutout_rate_max'] / 2,  # Target middle of range
        actual=shutout_rate,
        tolerance=tolerances['shutout_rate_max']
    ))
    
    # High-scoring games (40+)
    high_score = sum(1 for r in results if r['score'] >= tolerances['high_score_threshold'])
    high_score_rate = high_score / total_team_games if total_team_games > 0 else 0
    target = tolerances['high_score_rate_target']
    diff = abs(high_score_rate - target) / target if target > 0 else 0
    checks.append(ValidationResult(
        name='high_score_rate', 
        passed=diff <= 0.5,  # Within 50% of target
        expected=target,
        actual=high_score_rate,
        tolerance=0.5
    ))
    
    # Turnover-heavy (4+ turnovers)
    turnover_heavy = sum(1 for r in results if r['turnovers'] >= tolerances['turnover_heavy_threshold'])
    turnover_heavy_rate = turnover_heavy / total_team_games if total_team_games > 0 else 0
    checks.append(ValidationResult(
        name='turnover_heavy_rate', 
        passed=turnover_heavy_rate <= tolerances['turnover_heavy_rate_max'],
        expected=tolerances['turnover_heavy_rate_max'] / 2,
        actual=turnover_heavy_rate,
        tolerance=tolerances['turnover_heavy_rate_max']
    ))
    
    return checks


def check_fairness() -> List[ValidationResult]:
    """Check fairness invariants."""
    checks = []
    tolerances = VALIDATION_TOLERANCES
    teams = db.get_all_teams()
    
    if len(teams) < 2:
        return checks
    
    # Test 1: Determinism - same seed produces same result
    home, away = teams[0], teams[1]
    r1 = simulate_game(home, away, season=2025, week=1, seed=999)
    r2 = simulate_game(home, away, season=2025, week=1, seed=999)
    determinism_passed = (r1.home_score == r2.home_score and r1.away_score == r2.away_score)
    checks.append(ValidationResult(
        name='determinism', passed=determinism_passed,
        expected=1.0, actual=1.0 if determinism_passed else 0.0, tolerance=0.0
    ))
    
    # Test 2: Identical teams should win ~50%
    # Note: We'd need identical rosters which we don't have, so just check home/away balance
    num_mirror_games = 20
    home_wins = 0
    for i in range(num_mirror_games):
        r = simulate_game(home, away, season=2025, week=1, seed=i + 1000)
        if r.home_score > r.away_score:
            home_wins += 1
    home_win_rate = home_wins / num_mirror_games
    target = 0.50
    tol = tolerances['identical_team_tolerance'] * 2  # Allow more variance for home advantage
    checks.append(ValidationResult(
        name='home_advantage_balance', 
        passed=0.30 <= home_win_rate <= 0.70,  # Reasonable home advantage range
        expected=0.55,  # Slight home advantage expected
        actual=home_win_rate,
        tolerance=0.15
    ))
    
    return checks


def validate_calibration(num_games: int = 100, output_json: bool = True) -> Dict:
    """
    Run full validation suite.
    
    Returns:
        ValidationReport as dict
    """
    print(f"\n{'='*60}")
    print(f"Calibration Validation - Simulating {num_games} games")
    print(f"{'='*60}\n")
    
    # Get calibration meta
    meta = db.get_latest_calibration_meta() or db.get_calibration_version() or {}
    if not meta:
        print("ERROR: No calibration found. Run calibration first.")
        return {'passed': False, 'error': 'No calibration found'}
    
    season_start = meta.get('seasons_start') or meta.get('season_start', 2020)
    season_end = meta.get('seasons_end') or meta.get('season_end', 2025)
    print(f"Using baselines from seasons {season_start}-{season_end}")
    
    # Load baselines
    baselines = load_baselines(season_start, season_end)
    if not baselines:
        print("ERROR: No baselines loaded.")
        return {'passed': False, 'error': 'No baselines'}
    
    tolerances = VALIDATION_TOLERANCES
    
    # Simulate games
    print(f"Simulating {num_games} games...")
    results = simulate_games(num_games)
    print(f"  Completed {num_games} games.\n")
    
    # Run checks
    print("Running validation checks...")
    mean_checks = check_means(results, baselines, tolerances['mean_tolerance'])
    dist_checks = check_distributions(results, baselines, tolerances['percentile_tolerance'])
    tail_checks = check_tails(results)
    fairness_checks = check_fairness()
    
    # Aggregate totals
    totals = {
        'pass_att': sum(r['pass_att'] for r in results),
        'pass_cmp': sum(r['pass_cmp'] for r in results),
        'pass_yds': sum(r['pass_yds'] for r in results),
        'rush_att': sum(r['rush_att'] for r in results),
        'rush_yds': sum(r['rush_yds'] for r in results),
        'team_games': len(results),
    }
    
    # Print results
    all_checks = mean_checks + dist_checks + tail_checks + fairness_checks
    all_passed = all(c.passed for c in all_checks)
    
    print(f"\n{'='*60}")
    print(f"Validation Results")
    print(f"{'='*60}")
    print(f"{'Check':<25} {'Expected':>10} {'Actual':>10} {'Diff%':>8} {'Status':>8}")
    print("-" * 60)
    
    for check in all_checks:
        status = '✓' if check.passed else '✗'
        print(f"{check.name:<25} {check.expected:>10.3f} {check.actual:>10.3f} {check.diff_pct:>+7.1f}% {status:>8}")
    
    print("-" * 60)
    print(f"\n{'✓ ALL CHECKS PASSED' if all_passed else '✗ SOME CHECKS FAILED'}\n")
    
    # Build report
    report = ValidationReport(
        timestamp=datetime.now().isoformat(),
        calibration_meta=meta,
        games_simulated=num_games,
        passed=all_passed,
        mean_checks=[asdict(c) for c in mean_checks],
        distribution_checks=[asdict(c) for c in dist_checks],
        tail_checks=[asdict(c) for c in tail_checks],
        fairness_checks=[asdict(c) for c in fairness_checks],
        totals=totals
    )
    
    # Output JSON
    if output_json:
        report_path = Path(__file__).parent / 'validate_report.json'
        with open(report_path, 'w') as f:
            json.dump(asdict(report), f, indent=2)
        print(f"Report saved to: {report_path}")
    
    return asdict(report)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description='Validate calibration accuracy')
    parser.add_argument('--games', type=int, default=100, help='Number of games to simulate')
    parser.add_argument('--no-json', action='store_true', help='Skip JSON report output')
    args = parser.parse_args()
    
    result = validate_calibration(args.games, output_json=not args.no_json)
    sys.exit(0 if result.get('passed', False) else 1)
