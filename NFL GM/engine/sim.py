"""
Game and week simulation engine.
Handles simulating individual games and full weeks of NFL action.
"""
import random
import json
from typing import Dict, List, Optional, Tuple

from . import db
from . import elo
from . import ratings
from .sim_v2 import simulate_game as simulate_game_v2, SimConfig


# ─────────────────────────────────────────────────────────────────────────────
# Single Game Simulation
# ─────────────────────────────────────────────────────────────────────────────

def simulate_game(
    home_team: str,
    away_team: str,
    season: int,
    week: int,
    db_path: Optional[str] = None,
    seed: Optional[int] = None
) -> Dict:
    """
    Simulate a single game between two teams using the v2 play-by-play engine.
    
    This is a backward-compatible wrapper around the new simulation engine.
    """
    # Use new v2 engine
    result = simulate_game_v2(
        home_team=home_team,
        away_team=away_team,
        season=season,
        week=week,
        seed=seed,
        config=SimConfig(),
        db_path=db_path
    )
    
    home_pts = result.home_score
    away_pts = result.away_score
    home_win = result.home_win
    
    # Build box score for backward compatibility
    box = generate_box_score(home_team, away_team, home_pts, away_pts)
    box['stats'] = result.team_stats
    box['player_stats'] = result.player_stats
    
    # Update Elo ratings (legacy tracking)
    try:
        home_elo = elo.get_effective_elo(home_team, season, week, db_path)
        away_elo = elo.get_effective_elo(away_team, season, week, db_path)
        new_home_elo, new_away_elo = elo.update_elo_after_game(home_elo, away_elo, home_pts, away_pts)
        
        elo.update_team_elo_in_db(home_team, season, week, new_home_elo, 
                                   home_pts, away_pts, home_win, db_path)
        elo.update_team_elo_in_db(away_team, season, week, new_away_elo,
                                   away_pts, home_pts, not home_win, db_path)
    except Exception:
        pass  # Fallback if Elo fails
    
    # Store game result
    db.add_game_result(season, week, home_team, away_team, home_pts, away_pts, box, db_path)
    
    return {
        'home_team': home_team,
        'away_team': away_team,
        'home_pts': home_pts,
        'away_pts': away_pts,
        'home_win': home_win,
        'home_win_prob': 0.50,  # Placeholder - v2 doesn't pre-compute this
        'ogr_diff': 0.0,  # Placeholder
        'box': box,
        'player_stats': result.player_stats,
        'total_plays': result.total_plays
    }



def generate_box_score(home_team: str, away_team: str, home_pts: int, away_pts: int) -> Dict:
    """Generate a simplified box score with quarter scores."""
    def split_score(total: int) -> List[int]:
        """Split total points into 4 quarters."""
        quarters = [0, 0, 0, 0]
        remaining = total
        for i in range(3):
            # Random distribution weighted toward later quarters
            weight = 0.2 + 0.05 * i
            q_pts = int(remaining * random.uniform(weight - 0.1, weight + 0.15))
            q_pts = max(0, min(remaining, q_pts))
            # Round to valid NFL scores (0, 3, 6, 7, etc.)
            q_pts = round_to_nfl_score(q_pts)
            quarters[i] = q_pts
            remaining -= q_pts
        quarters[3] = max(0, remaining)
        return quarters
    
    home_quarters = split_score(home_pts)
    away_quarters = split_score(away_pts)
    
    # Adjust to match final scores
    home_diff = home_pts - sum(home_quarters)
    away_diff = away_pts - sum(away_quarters)
    home_quarters[3] += home_diff
    away_quarters[3] += away_diff
    
    return {
        'quarters': {
            home_team: home_quarters,
            away_team: away_quarters
        },
        'final': {
            home_team: home_pts,
            away_team: away_pts
        }
    }


def round_to_nfl_score(pts: int) -> int:
    """Round to a typical NFL quarter score."""
    # Common quarter scores: 0, 3, 6, 7, 10, 13, 14, 17, 21
    common = [0, 3, 6, 7, 10, 13, 14, 17, 21, 24]
    return min(common, key=lambda x: abs(x - pts))


# ─────────────────────────────────────────────────────────────────────────────
# Week Simulation
# ─────────────────────────────────────────────────────────────────────────────

def get_week_schedule(season: int, week: int, db_path: Optional[str] = None) -> List[Dict]:
    """Get the schedule for a specific week."""
    schedule = db.get_schedule_for_week(season, week, db_path)
    
    if not schedule:
        # Generate random matchups if no schedule exists
        schedule = generate_random_week_schedule(season, week, db_path)
    
    return schedule


def generate_random_week_schedule(season: int, week: int, db_path: Optional[str] = None) -> List[Dict]:
    """Generate random matchups when schedule not available."""
    teams = db.get_all_teams(db_path)
    
    if len(teams) < 2:
        return []
    
    # Shuffle and pair up
    random.shuffle(teams)
    matchups = []
    
    for i in range(0, len(teams) - 1, 2):
        home = teams[i]
        away = teams[i + 1]
        
        # Add to schedule table for consistency
        db.add_schedule_game(season, week, home, away, 'REG', db_path)
        
        matchups.append({
            'season': season,
            'week': week,
            'home_team': home,
            'away_team': away,
            'game_type': 'REG'
        })
    
    return matchups


def simulate_week(
    season: int, 
    week: int,
    user_team: str = None,
    db_path: Optional[str] = None
) -> List[Dict]:
    """
    Simulate all games for a week.
    
    Args:
        season: NFL season
        week: Week number (1-18)
        user_team: User's team (to return their game result first)
        db_path: Database path
    
    Returns:
        List of game results
    """
    print(f"Simulating week {week} of {season} season...")
    
    # Get schedule
    schedule = get_week_schedule(season, week, db_path)
    
    results = []
    user_result = None
    
    for game in schedule:
        # Check if game already simulated
        existing = db.get_games_for_week(season, week, db_path)
        already_played = any(
            g['home_team'] == game['home_team'] and g['away_team'] == game['away_team'] 
            and g['simulated']
            for g in existing
        )
        
        if already_played:
            continue
        
        result = simulate_game(
            game['home_team'],
            game['away_team'],
            season,
            week,
            db_path
        )
        
        # Check if this is the user's game
        if user_team and (game['home_team'] == user_team or game['away_team'] == user_team):
            user_result = result
        else:
            results.append(result)
    
    # Put user's result first if present
    if user_result:
        results.insert(0, user_result)
    
    print(f"Simulated {len(results)} games for week {week}.")
    return results


def simulate_user_game_only(
    user_team: str,
    season: int,
    week: int,
    db_path: Optional[str] = None
) -> Optional[Dict]:
    """
    Simulate only the user's team's game for the week.
    """
    schedule = get_week_schedule(season, week, db_path)
    
    for game in schedule:
        if game['home_team'] == user_team or game['away_team'] == user_team:
            return simulate_game(
                game['home_team'],
                game['away_team'],
                season,
                week,
                db_path
            )
    
    return None


def get_user_opponent(user_team: str, season: int, week: int, db_path: Optional[str] = None) -> Optional[Tuple[str, bool]]:
    """
    Get the user's opponent for the week.
    
    Returns:
        Tuple of (opponent_abbr, is_home_game) or None if no game
    """
    schedule = get_week_schedule(season, week, db_path)
    
    for game in schedule:
        if game['home_team'] == user_team:
            return (game['away_team'], True)
        elif game['away_team'] == user_team:
            return (game['home_team'], False)
    
    return None


# ─────────────────────────────────────────────────────────────────────────────
# Season Progression
# ─────────────────────────────────────────────────────────────────────────────

def advance_to_next_week(save_id: int, db_path: Optional[str] = None) -> Dict:
    """
    Advance the game state to the next week or offseason.
    
    Returns:
        Updated save state
    """
    save = db.get_save(save_id, db_path)
    if not save:
        raise ValueError(f"Save {save_id} not found")
    
    current_week = save['week']
    current_season = save['season']
    
    if current_week >= 18:
        # Move to offseason
        db.update_save(save_id, phase='offseason', db_path=db_path)
        return db.get_save(save_id, db_path)
    else:
        # Next week
        new_week = current_week + 1
        
        # Copy rosters forward
        teams = db.get_all_teams(db_path)
        for team in teams:
            db.copy_roster_to_week(team, current_season, current_week, new_week, db_path)
            
            # Also copy team ratings forward, preserving Elo
            current_rating = db.get_team_rating(team, current_season, current_week, db_path)
            if current_rating:
                db.set_team_rating(
                    team, current_season, new_week,
                    elo_base=current_rating['elo_base'],
                    elo_roster=current_rating['elo_roster'],
                    wins=current_rating['wins'],
                    losses=current_rating['losses'],
                    ties=current_rating['ties'],
                    points_for=current_rating['points_for'],
                    points_against=current_rating['points_against'],
                    db_path=db_path
                )
        
        db.update_save(save_id, week=new_week, db_path=db_path)
        return db.get_save(save_id, db_path)


def advance_to_next_season(save_id: int, db_path: Optional[str] = None) -> Dict:
    """
    Start a new season after the draft.
    """
    save = db.get_save(save_id, db_path)
    if not save:
        raise ValueError(f"Save {save_id} not found")
    
    new_season = save['season'] + 1
    
    # Copy latest week rosters to new season week 1
    teams = db.get_all_teams(db_path)
    latest_week = save['week']
    
    for team in teams:
        roster = db.get_roster(team, save['season'], latest_week, db_path)
        for player in roster:
            db.add_to_roster(team, new_season, 1, player['player_id'], player['status'], db_path)
        
        # Initialize new season team ratings with mean-reverted Elo
        old_rating = db.get_team_rating(team, save['season'], latest_week, db_path)
        if old_rating:
            # Mean revert Elo toward 1500
            new_elo = old_rating['elo_base'] * 0.75 + 1500 * 0.25
            
            # Recalculate roster value
            new_roster = db.get_roster(team, new_season, 1, db_path)
            elo_roster = ratings.compute_elo_roster(new_roster)
            
            db.set_team_rating(
                team, new_season, 1,
                elo_base=new_elo,
                elo_roster=elo_roster,
                db_path=db_path
            )
    
    db.update_save(save_id, season=new_season, week=1, phase='regular', db_path=db_path)
    return db.get_save(save_id, db_path)
