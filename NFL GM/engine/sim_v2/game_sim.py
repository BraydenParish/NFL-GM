"""
Main game simulation entry point.
Orchestrates drive simulation and produces final game results.
"""
import random
from typing import Dict, List, Optional, Any
from dataclasses import dataclass, field

from .. import db
from .config import SimConfig, DEFAULT_CONFIG
from .rating_adapter import RatingAdapter
from .play_sim import PlaySimulator
from .drive_sim import DriveSimulator
from .stat_accumulator import StatAccumulator

# Optional import for TalentService (may not exist if calibration not run)
try:
    from .talent import get_talent_service, TalentService
except ImportError:
    get_talent_service = None
    TalentService = None


@dataclass
class GameResult:
    """Complete result of a simulated game."""
    home_team: str
    away_team: str
    home_score: int
    away_score: int
    home_win: bool
    
    team_stats: Dict[str, Dict]
    player_stats: Dict[str, Dict]
    
    # Metadata
    total_plays: int = 0
    seed: Optional[int] = None
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary for JSON serialization."""
        return {
            'home_team': self.home_team,
            'away_team': self.away_team,
            'home_pts': self.home_score,
            'away_pts': self.away_score,
            'home_win': self.home_win,
            'team_stats': self.team_stats,
            'player_stats': self.player_stats,
            'total_plays': self.total_plays,
        }


def load_team_personnel(
    team_abbr: str, 
    season: int, 
    week: int,
    ratings: RatingAdapter,
    db_path: Optional[str] = None
) -> Dict[str, Any]:
    """
    Load team personnel from depth charts and rosters.
    
    Returns dict with position -> player_id mappings.
    """
    personnel = {}
    
    with db.get_connection(db_path) as conn:
        # Load depth chart
        depth_rows = conn.execute("""
            SELECT position, depth, player_id
            FROM depth_charts
            WHERE team_abbr = ?
            ORDER BY position, depth
        """, (team_abbr,)).fetchall()
        
        # Map positions to standard keys
        position_map = {
            ('QB', 1): 'QB',
            ('HB', 1): 'RB1', ('RB', 1): 'RB1',
            ('HB', 2): 'RB2', ('RB', 2): 'RB2',
            ('WR', 1): 'WR1', ('LWR', 1): 'WR1',
            ('WR', 2): 'WR2', ('RWR', 1): 'WR2', ('SWR', 1): 'WR2',
            ('WR', 3): 'WR3', ('SWR', 2): 'WR3',
            ('TE', 1): 'TE1',
            ('LT', 1): 'LT', ('RT', 1): 'RT',
            ('LG', 1): 'LG', ('RG', 1): 'RG',
            ('C', 1): 'C',
            ('CB', 1): 'CB1', ('LCB', 1): 'CB1',
            ('CB', 2): 'CB2', ('RCB', 1): 'CB2',
            ('CB', 3): 'CB3',
            ('SS', 1): 'SS', ('FS', 1): 'FS',
            ('MLB', 1): 'LB1', ('MIKE', 1): 'LB1', ('LOLB', 1): 'LB1',
            ('WLB', 1): 'LB2', ('WILL', 1): 'LB2', ('ROLB', 1): 'LB2',
            ('SLB', 1): 'LB3',
            ('LE', 1): 'DE1', ('RE', 1): 'DE2',
            ('DT', 1): 'DT1', ('NT', 1): 'DT1',
            ('DT', 2): 'DT2',
        }
        
        for row in depth_rows:
            key = (row['position'], row['depth'])
            if key in position_map:
                personnel[position_map[key]] = row['player_id']
        
        # Build OL and DL lists
        personnel['OL'] = [
            personnel.get('LT'), personnel.get('LG'), 
            personnel.get('C'), personnel.get('RG'), personnel.get('RT')
        ]
        personnel['OL'] = [p for p in personnel['OL'] if p]
        
        personnel['DL'] = [
            personnel.get('DE1'), personnel.get('DT1'),
            personnel.get('DT2'), personnel.get('DE2')
        ]
        personnel['DL'] = [p for p in personnel['DL'] if p]
        
        personnel['LB'] = [
            personnel.get('LB1'), personnel.get('LB2'), personnel.get('LB3')
        ]
        personnel['LB'] = [p for p in personnel['LB'] if p]
        
        # Fallback: if depth chart is empty, load from roster by position
        if not personnel.get('QB'):
            roster = conn.execute("""
                SELECT r.player_id, p.pos, pr.ovr
                FROM rosters r
                JOIN players p ON r.player_id = p.player_id
                LEFT JOIN player_ratings pr ON r.player_id = pr.player_id
                WHERE r.team_abbr = ? AND r.season = ? AND r.week = ?
                ORDER BY pr.ovr DESC
            """, (team_abbr, season, week)).fetchall()
            
            pos_counts = {}
            for row in roster:
                pos = row['pos'] or 'UNK'
                count = pos_counts.get(pos, 0) + 1
                pos_counts[pos] = count
                
                # Assign to personnel slots
                if pos == 'QB' and count == 1:
                    personnel['QB'] = row['player_id']
                elif pos in ('HB', 'RB') and count == 1:
                    personnel['RB1'] = row['player_id']
                elif pos in ('HB', 'RB') and count == 2:
                    personnel['RB2'] = row['player_id']
                elif pos == 'WR' and count == 1:
                    personnel['WR1'] = row['player_id']
                elif pos == 'WR' and count == 2:
                    personnel['WR2'] = row['player_id']
                elif pos == 'WR' and count == 3:
                    personnel['WR3'] = row['player_id']
                elif pos == 'TE' and count == 1:
                    personnel['TE1'] = row['player_id']
                elif pos == 'CB' and count == 1:
                    personnel['CB1'] = row['player_id']
                elif pos == 'CB' and count == 2:
                    personnel['CB2'] = row['player_id']
                elif pos in ('LB', 'MLB', 'OLB', 'MIKE', 'WILL') and count == 1:
                    personnel['LB1'] = row['player_id']
                elif pos in ('LB', 'MLB', 'OLB') and count == 2:
                    personnel['LB2'] = row['player_id']
                elif pos in ('DE', 'EDGE') and count == 1:
                    personnel['DE1'] = row['player_id']
                elif pos in ('DE', 'EDGE') and count == 2:
                    personnel['DE2'] = row['player_id']
                elif pos in ('DT', 'NT') and count == 1:
                    personnel['DT1'] = row['player_id']
    
    return personnel


def simulate_game(
    home_team: str,
    away_team: str,
    season: int = 2025,
    week: int = 1,
    seed: Optional[int] = None,
    config: Optional[SimConfig] = None,
    db_path: Optional[str] = None
) -> GameResult:
    """
    Simulate a complete game between two teams.
    
    Args:
        home_team: Home team abbreviation
        away_team: Away team abbreviation
        season: NFL season year
        week: Week number
        seed: Random seed for reproducibility
        config: Simulation configuration
        db_path: Database path
    
    Returns:
        GameResult with scores, team stats, and player stats
    """
    # Setup
    cfg = config or DEFAULT_CONFIG
    rng = random.Random(seed if seed is not None else cfg.seed)
    
    ratings = RatingAdapter(db_path)
    stats = StatAccumulator(home_team, away_team)
    
    # Try to load TalentService for calibrated estimates
    talent = None
    if get_talent_service is not None:
        try:
            talent = get_talent_service(db_path=db_path)
        except Exception:
            pass  # Fallback to OVR-based calculations
    
    play_sim = PlaySimulator(cfg, ratings, rng, talent=talent)
    drive_sim = DriveSimulator(cfg, play_sim, stats, rng)
    
    # Load personnel
    home_personnel = load_team_personnel(home_team, season, week, ratings, db_path)
    away_personnel = load_team_personnel(away_team, season, week, ratings, db_path)
    
    # Determine number of drives (~10-14 per team)
    target_plays = int(rng.gauss(cfg.plays_mean, cfg.plays_stdev))
    
    # Game state
    game_time = 60.0  # 60 minutes
    possession = 'home' if rng.random() < 0.5 else 'away'  # Coin toss
    total_plays = 0
    
    # Track safeties (opponent gets points)
    safety_points = {'home': 0, 'away': 0}
    
    while game_time > 0 and total_plays < target_plays * 2.5:
        # Determine field position after kickoff/punt
        if possession == 'home':
            off_team = home_team
            def_team = away_team
            off_personnel = home_personnel
            def_personnel = away_personnel
        else:
            off_team = away_team
            def_team = home_team
            off_personnel = away_personnel
            def_personnel = home_personnel
        
        # Starting field position (after kickoff ~25 yard line)
        start_pos = rng.randint(20, 35)
        
        # Simulate drive
        drive_result = drive_sim.simulate_drive(
            offense_team=off_team,
            defense_team=def_team,
            offense_personnel=off_personnel,
            defense_personnel=def_personnel,
            start_position=start_pos,
            time_remaining=game_time
        )
        
        game_time -= drive_result.time_elapsed
        total_plays += drive_result.plays
        
        # Handle safety (opponent gets 2 points)
        if drive_result.result == 'safety':
            opp = 'away' if possession == 'home' else 'home'
            safety_points[opp] += 2
        
        # Switch possession
        possession = 'away' if possession == 'home' else 'home'
        
        # End conditions
        if game_time <= 0:
            break
    
    # Get final scores
    scores = stats.get_score()
    home_score = scores[home_team] + safety_points['home']
    away_score = scores[away_team] + safety_points['away']
    
    # Handle tie (OT simulation simplified)
    if home_score == away_score:
        # Simple OT: one more drive each
        for _ in range(2):
            if possession == 'home':
                off_team, def_team = home_team, away_team
                off_personnel, def_personnel = home_personnel, away_personnel
            else:
                off_team, def_team = away_team, home_team
                off_personnel, def_personnel = away_personnel, home_personnel
            
            drive_result = drive_sim.simulate_drive(
                offense_team=off_team,
                defense_team=def_team,
                offense_personnel=off_personnel,
                defense_personnel=def_personnel,
                start_position=25,
                time_remaining=10.0
            )
            total_plays += drive_result.plays
            possession = 'away' if possession == 'home' else 'home'
        
        # Update scores after OT
        scores = stats.get_score()
        home_score = scores[home_team] + safety_points['home']
        away_score = scores[away_team] + safety_points['away']
        
        # Still tied? Random FG
        if home_score == away_score:
            if rng.random() < 0.5:
                home_score += 3
            else:
                away_score += 3
    
    return GameResult(
        home_team=home_team,
        away_team=away_team,
        home_score=home_score,
        away_score=away_score,
        home_win=home_score > away_score,
        team_stats=stats.get_team_stats(),
        player_stats=stats.get_player_stats(),
        total_plays=total_plays,
        seed=seed
    )
