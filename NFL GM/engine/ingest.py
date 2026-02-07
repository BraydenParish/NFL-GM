"""
Data ingestion from nflverse via nfl_data_py.
Loads players, rosters, and schedules into SQLite.
"""
import nfl_data_py as nfl
import pandas as pd
from typing import Optional, List, Callable
from datetime import datetime

from . import db


# ─────────────────────────────────────────────────────────────────────────────
# Core Data Loading
# ─────────────────────────────────────────────────────────────────────────────

def load_players_to_db(db_path: Optional[str] = None) -> int:
    """Load all players from nflverse into the database."""
    print("Loading players from nflverse...")
    players_df = nfl.import_players()
    
    count = 0
    for _, row in players_df.iterrows():
        player = {
            'player_id': row.get('gsis_id') or row.get('player_id'),
            'name': row.get('display_name') or row.get('full_name', 'Unknown'),
            'pos': row.get('position'),
            'height': row.get('height'),
            'weight': row.get('weight'),
            'college': row.get('college'),
            'birth_date': str(row.get('birth_date', '')) if pd.notna(row.get('birth_date')) else None,
            'status': row.get('status'),
            'years_exp': row.get('years_exp', 0) if pd.notna(row.get('years_exp')) else 0
        }
        if player['player_id']:
            db.upsert_player(player, db_path)
            count += 1
    
    print(f"Loaded {count} players.")
    return count


def load_rosters_to_db(season: int, week: int = 1, db_path: Optional[str] = None) -> int:
    """Load weekly rosters for a season into the database."""
    print(f"Loading rosters for {season} week {week}...")
    
    try:
        rosters_df = nfl.import_weekly_rosters([season])
    except Exception as e:
        print(f"Error loading rosters: {e}")
        # Fallback to seasonal rosters
        try:
            rosters_df = nfl.import_rosters([season])
        except Exception as e2:
            print(f"Fallback roster load also failed: {e2}")
            return 0
    
    # Filter to the requested week if weekly data
    if 'week' in rosters_df.columns:
        week_rosters = rosters_df[rosters_df['week'] == week]
    else:
        week_rosters = rosters_df
    
    count = 0
    for _, row in week_rosters.iterrows():
        team = row.get('team') or row.get('team_abbr')
        player_id = row.get('gsis_id') or row.get('player_id')
        status = row.get('status', 'ACT')
        
        if team and player_id:
            db.add_to_roster(team, season, week, player_id, status, db_path)
            count += 1
    
    print(f"Loaded {count} roster entries for week {week}.")
    return count


def load_schedule_to_db(seasons: List[int], db_path: Optional[str] = None) -> int:
    """Load schedules for given seasons into the database."""
    print(f"Loading schedules for seasons {seasons}...")
    
    try:
        schedule_df = nfl.import_schedules(seasons)
    except Exception as e:
        print(f"Error loading schedules: {e}")
        return 0
    
    count = 0
    for _, row in schedule_df.iterrows():
        week = row.get('week')
        home = row.get('home_team')
        away = row.get('away_team')
        game_type = row.get('game_type', 'REG')
        season = row.get('season')
        
        if week and home and away and season:
            db.add_schedule_game(int(season), int(week), home, away, game_type, db_path)
            count += 1
    
    print(f"Loaded {count} scheduled games.")
    return count


def load_game_results_to_db(seasons: List[int], db_path: Optional[str] = None) -> int:
    """Load game results to compute historical Elo."""
    print(f"Loading game results for seasons {seasons}...")
    
    try:
        schedule_df = nfl.import_schedules(seasons)
    except Exception as e:
        print(f"Error loading schedules: {e}")
        return 0
    
    count = 0
    for _, row in schedule_df.iterrows():
        home_score = row.get('home_score')
        away_score = row.get('away_score')
        
        # Only add completed games
        if pd.notna(home_score) and pd.notna(away_score):
            season = int(row.get('season'))
            week = int(row.get('week'))
            home = row.get('home_team')
            away = row.get('away_team')
            
            db.add_game_result(
                season, week, home, away,
                int(home_score), int(away_score),
                {'source': 'nflverse'},
                db_path
            )
            count += 1
    
    print(f"Loaded {count} game results.")
    return count


# ─────────────────────────────────────────────────────────────────────────────
# Full Ingestion Pipeline
# ─────────────────────────────────────────────────────────────────────────────

def ingest_all(current_season: int, history_years: int = 5, db_path: Optional[str] = None, on_progress: Optional[Callable[[str, float], None]] = None) -> dict:
    """
    Run full data ingestion pipeline.
    
    Args:
        current_season: The season to use as current (e.g., 2024)
        history_years: How many past seasons to load for Elo history
        db_path: Path to SQLite database
    
    Returns:
        dict with counts of loaded data
    """
    print(f"Starting full ingestion for season {current_season}...")
    
    # Initialize database
    if on_progress: on_progress(f"Initializing database for season {current_season}...", 0.05)
    db.init_db(db_path)
    
    # Load players
    if on_progress: on_progress("Loading player database (this may take 1-2 minutes)...", 0.10)
    player_count = load_players_to_db(db_path)
    
    # Load current season rosters (week 1)
    if on_progress: on_progress(f"Loaded {player_count} players. Loading rosters...", 0.50)
    roster_count = load_rosters_to_db(current_season, week=1, db_path=db_path)
    
    # Load schedules for current season
    if on_progress: on_progress(f"Loaded {roster_count} roster entries. Loading schedules...", 0.60)
    schedule_count = load_schedule_to_db([current_season], db_path)
    
    # Load historical game results for Elo
    if on_progress: on_progress(f"Loaded {schedule_count} games. Loading history (Elo calculation)...", 0.70)
    history_seasons = list(range(current_season - history_years, current_season + 1))
    game_count = load_game_results_to_db(history_seasons, db_path)
    
    # Identify free agents (players not on any roster for current season/week 1)
    if on_progress: on_progress(f"Loaded {game_count} historical games. Identifying free agents...", 0.80)
    fa_count = populate_free_agents(current_season, 1, db_path)
    
    # Run calibration to compute baselines and posteriors
    calibration_result = None
    if on_progress: on_progress(f"Marked {fa_count} free agents. Running calibration...", 0.85)
    try:
        from .calibration import run_calibration
        calibration_result = run_calibration(
            seasons=list(range(current_season - history_years, current_season + 1)),
            db_path=db_path,
            on_progress=lambda msg, pct: on_progress(f"Calibrating: {msg}", 0.85 + pct * 0.14) if on_progress else None,
            force=True  # Always run on new ingest
        )
    except Exception as e:
        print(f"Warning: Calibration failed: {e}")
        calibration_result = {'error': str(e)}
    
    if on_progress: on_progress("Ingestion and calibration complete!", 1.0)
    print(f"Ingestion complete!")
    
    return {
        'players': player_count,
        'rosters': roster_count,
        'schedules': schedule_count,
        'games': game_count,
        'free_agents': fa_count,
        'calibration': calibration_result
    }


def populate_free_agents(season: int, week: int, db_path: Optional[str] = None) -> int:
    """
    Mark players not on any roster as free agents.
    Only considers active NFL players.
    """
    print("Populating free agents pool...")
    
    with db.get_connection(db_path) as conn:
        # Get all player IDs currently on a roster
        rostered = conn.execute("""
            SELECT DISTINCT player_id FROM rosters 
            WHERE season = ? AND week = ?
        """, (season, week)).fetchall()
        rostered_ids = {r['player_id'] for r in rostered}
        
        # Get active players not on rosters
        all_players = conn.execute("""
            SELECT player_id, pos FROM players 
            WHERE status IN ('ACT', 'Active', 'RES', 'Reserve')
            AND pos IN ('QB', 'RB', 'WR', 'TE', 'OT', 'OG', 'C', 'T', 'G',
                       'DE', 'DT', 'LB', 'CB', 'S', 'K', 'P', 'LS', 'FB')
        """).fetchall()
        
        count = 0
        for player in all_players:
            if player['player_id'] not in rostered_ids:
                db.add_free_agent(player['player_id'], season, db_path)
                count += 1
    
    print(f"Marked {count} players as free agents.")
    return count


def get_all_team_abbrs(db_path: Optional[str] = None) -> List[str]:
    """Get all NFL team abbreviations from loaded rosters."""
    return db.get_all_teams(db_path)


# ─────────────────────────────────────────────────────────────────────────────
# Utility Functions
# ─────────────────────────────────────────────────────────────────────────────

def get_current_nfl_season() -> int:
    """Determine the current NFL season based on date."""
    now = datetime.now()
    # NFL season starts in September
    if now.month >= 9:
        return now.year
    else:
        return now.year - 1


def check_data_available(db_path: Optional[str] = None) -> bool:
    """Check if data has been ingested."""
    with db.get_connection(db_path) as conn:
        p_count = conn.execute("SELECT COUNT(*) as cnt FROM players").fetchone()['cnt']
        r_count = conn.execute("SELECT COUNT(*) as cnt FROM rosters").fetchone()['cnt']
        return p_count > 0 and r_count > 0


if __name__ == "__main__":
    # Test ingestion
    current = get_current_nfl_season()
    print(f"Current NFL season: {current}")
    result = ingest_all(current)
    print(f"Ingestion results: {result}")
