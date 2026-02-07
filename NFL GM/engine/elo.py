"""
Elo rating system for game simulation.
Based on 538's NFL Elo methodology with margin-of-victory adjustments.
"""
import math
from typing import Tuple, Optional
import random

from . import db

# ─────────────────────────────────────────────────────────────────────────────
# Constants
# ─────────────────────────────────────────────────────────────────────────────

K_FACTOR = 20  # Elo update sensitivity
HOME_FIELD_ADV = 48  # Home field advantage in Elo points (roughly 2.5 points spread)
SPREAD_DIVISOR = 25  # Converts Elo diff to expected spread


# ─────────────────────────────────────────────────────────────────────────────
# Win Probability
# ─────────────────────────────────────────────────────────────────────────────

def win_probability(elo_home: float, elo_away: float, include_home_adv: bool = True) -> float:
    """
    Calculate home team win probability.
    
    Args:
        elo_home: Home team's effective Elo rating
        elo_away: Away team's effective Elo rating
        include_home_adv: Whether to add home field advantage
    
    Returns:
        Probability of home team winning (0 to 1)
    """
    delta = elo_home - elo_away
    if include_home_adv:
        delta += HOME_FIELD_ADV
    
    return 1.0 / (1.0 + 10 ** (-delta / 400))


def expected_spread(elo_home: float, elo_away: float, include_home_adv: bool = True) -> float:
    """
    Calculate expected point spread (positive = home favored).
    
    Args:
        elo_home: Home team's effective Elo rating
        elo_away: Away team's effective Elo rating
    
    Returns:
        Expected margin of victory for home team
    """
    delta = elo_home - elo_away
    if include_home_adv:
        delta += HOME_FIELD_ADV
    
    return delta / SPREAD_DIVISOR


# ─────────────────────────────────────────────────────────────────────────────
# Score Simulation
# ─────────────────────────────────────────────────────────────────────────────

def simulate_score(elo_home: float, elo_away: float) -> Tuple[int, int]:
    """
    Simulate a game score based on Elo ratings.
    
    Returns:
        Tuple of (home_pts, away_pts)
    """
    # Expected spread and total
    exp_spread = expected_spread(elo_home, elo_away)
    
    # Simulate margin with variance
    # NFL margins have std dev of about 13-14 points
    margin = random.gauss(exp_spread, 13.0)
    
    # Total points follows roughly normal distribution
    # Average NFL game total is around 44-47 points
    total = random.gauss(45.0, 12.0)
    total = max(20, min(90, total))  # Clamp to reasonable range
    
    # Derive individual scores from margin and total
    # margin = home - away
    # total = home + away
    # Therefore: home = (total + margin) / 2
    home_pts = (total + margin) / 2
    away_pts = (total - margin) / 2
    
    # Round and ensure non-negative (handle extreme cases)
    home_pts = max(0, round(home_pts))
    away_pts = max(0, round(away_pts))
    
    # Ensure no ties (rare in NFL since overtime)
    if home_pts == away_pts:
        # Add random point to one team
        if random.random() > 0.5:
            home_pts += random.choice([3, 7])
        else:
            away_pts += random.choice([3, 7])
    
    return int(home_pts), int(away_pts)


# ─────────────────────────────────────────────────────────────────────────────
# Elo Update
# ─────────────────────────────────────────────────────────────────────────────

def margin_of_victory_multiplier(point_diff: int, elo_winner: float, elo_loser: float) -> float:
    """
    Calculate margin of victory multiplier (538-style).
    Bigger upsets and bigger blowouts get more credit.
    
    Args:
        point_diff: Absolute point difference (winner - loser)
        elo_winner: Winner's Elo before game
        elo_loser: Loser's Elo before game
    
    Returns:
        Multiplier for Elo update (typically 1.0 to 2.5)
    """
    elo_diff = elo_winner - elo_loser
    
    # Log component for margin
    log_mult = math.log(abs(point_diff) + 1)
    
    # Autocorrelation adjustment: favorites get less credit for blowouts
    # 2.2 / (elo_diff * 0.001 + 2.2)
    autocorr = 2.2 / (elo_diff * 0.001 + 2.2)
    
    return log_mult * autocorr


def update_elo_after_game(
    elo_home: float, 
    elo_away: float, 
    home_pts: int, 
    away_pts: int
) -> Tuple[float, float]:
    """
    Update Elo ratings after a game.
    
    Args:
        elo_home: Home team's Elo before game
        elo_away: Away team's Elo before game
        home_pts: Home team's score
        away_pts: Away team's score
    
    Returns:
        Tuple of (new_home_elo, new_away_elo)
    """
    # Determine result (1 = home win, 0 = away win, 0.5 = tie)
    if home_pts > away_pts:
        result = 1.0
        winner_elo, loser_elo = elo_home + HOME_FIELD_ADV, elo_away
        point_diff = home_pts - away_pts
    elif away_pts > home_pts:
        result = 0.0
        winner_elo, loser_elo = elo_away, elo_home + HOME_FIELD_ADV
        point_diff = away_pts - home_pts
    else:
        # Tie case (rare)
        result = 0.5
        winner_elo, loser_elo = elo_home, elo_away
        point_diff = 0
    
    # Expected result for home team
    expected = win_probability(elo_home, elo_away, include_home_adv=True)
    
    # Margin of victory multiplier
    if point_diff > 0:
        mov_mult = margin_of_victory_multiplier(point_diff, winner_elo, loser_elo)
    else:
        mov_mult = 1.0
    
    # Calculate Elo change
    elo_change = K_FACTOR * mov_mult * (result - expected)
    
    new_home_elo = elo_home + elo_change
    new_away_elo = elo_away - elo_change
    
    return new_home_elo, new_away_elo


# ─────────────────────────────────────────────────────────────────────────────
# Team Effective Elo
# ─────────────────────────────────────────────────────────────────────────────

def get_effective_elo(team_abbr: str, season: int, week: int, db_path: Optional[str] = None) -> float:
    """
    Get team's effective Elo (base + roster adjustment).
    """
    rating = db.get_team_rating(team_abbr, season, week, db_path)
    if rating:
        return rating['elo_base'] + rating['elo_roster']
    return 1500.0  # Default


def update_team_elo_in_db(
    team_abbr: str, 
    season: int, 
    week: int, 
    new_elo_base: float,
    points_scored: int,
    points_allowed: int,
    won: bool,
    db_path: Optional[str] = None
):
    """
    Update a team's Elo in the database after a game.
    Also updates record and point totals.
    """
    current = db.get_team_rating(team_abbr, season, week, db_path)
    
    if current:
        new_wins = current['wins'] + (1 if won else 0)
        new_losses = current['losses'] + (0 if won else 1)
        new_pf = current['points_for'] + points_scored
        new_pa = current['points_against'] + points_allowed
        elo_roster = current['elo_roster']
    else:
        new_wins = 1 if won else 0
        new_losses = 0 if won else 1
        new_pf = points_scored
        new_pa = points_allowed
        elo_roster = 0.0
    
    db.set_team_rating(
        team_abbr, season, week,
        elo_base=new_elo_base,
        elo_roster=elo_roster,
        wins=new_wins,
        losses=new_losses,
        ties=current['ties'] if current else 0,
        points_for=new_pf,
        points_against=new_pa,
        db_path=db_path
    )


# ─────────────────────────────────────────────────────────────────────────────
# Historical Elo Computation
# ─────────────────────────────────────────────────────────────────────────────

def compute_historical_elo(seasons: list, db_path: Optional[str] = None) -> dict:
    """
    Compute Elo ratings from historical game results.
    Returns final Elo for each team.
    """
    print("Computing historical Elo ratings...")
    
    # Initialize all teams at 1500
    team_elos = {}
    
    with db.get_connection(db_path) as conn:
        games = conn.execute("""
            SELECT season, week, home_team, away_team, home_pts, away_pts
            FROM games
            WHERE season IN ({})
            AND home_pts IS NOT NULL
            ORDER BY season, week
        """.format(','.join('?' * len(seasons))), seasons).fetchall()
    
    for game in games:
        home = game['home_team']
        away = game['away_team']
        
        # Get or initialize Elos
        elo_home = team_elos.get(home, 1500.0)
        elo_away = team_elos.get(away, 1500.0)
        
        # Update after game
        new_home, new_away = update_elo_after_game(
            elo_home, elo_away,
            game['home_pts'], game['away_pts']
        )
        
        team_elos[home] = new_home
        team_elos[away] = new_away
    
    print(f"Computed Elo for {len(team_elos)} teams from {len(games)} games.")
    return team_elos


def apply_historical_elo(season: int, week: int, db_path: Optional[str] = None):
    """Apply historically computed Elo as base ratings for the current season."""
    # Compute from past 5 seasons
    history_seasons = list(range(season - 5, season))
    team_elos = compute_historical_elo(history_seasons, db_path)
    
    # Apply mean reversion to 1500 (typical offseason adjustment)
    for team, elo in team_elos.items():
        reverted_elo = elo * 0.75 + 1500 * 0.25  # 75% carry over
        
        current = db.get_team_rating(team, season, week, db_path)
        if current:
            db.set_team_rating(
                team, season, week,
                elo_base=reverted_elo,
                elo_roster=current['elo_roster'],
                wins=current['wins'],
                losses=current['losses'],
                ties=current['ties'],
                points_for=current['points_for'],
                points_against=current['points_against'],
                db_path=db_path
            )
        else:
            db.set_team_rating(team, season, week, elo_base=reverted_elo, db_path=db_path)
