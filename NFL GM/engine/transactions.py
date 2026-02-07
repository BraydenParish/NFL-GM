"""
Roster transactions: sign, release, trade, and draft operations.
Each transaction updates rosters, logs to transactions table, and recomputes Elo.
"""
import json
from typing import Dict, List, Optional
from datetime import datetime

from . import db
from . import ratings


# ─────────────────────────────────────────────────────────────────────────────
# Salary Cap Logic
# ─────────────────────────────────────────────────────────────────────────────

CAP_LIMIT = 255_000_000

def get_salary_cap_usage(team_abbr: str, season: int, week: int, db_path: Optional[str] = None) -> int:
    """
    Calculate total salary cap usage for a team's active roster.
    
    Returns:
        Total salary in dollars
    """
    with db.get_connection(db_path) as conn:
        # Sum salaries of all players on the roster
        row = conn.execute("""
            SELECT SUM(c.salary) as total_cap
            FROM rosters r
            JOIN contracts c ON r.player_id = c.player_id
            WHERE r.team_abbr = ? AND r.season = ? AND r.week = ?
        """, (team_abbr, season, week)).fetchone()
        
        return row['total_cap'] if row and row['total_cap'] else 0

def check_cap_space(team_abbr: str, season: int, week: int, incoming_salary: int = 0, db_path: Optional[str] = None) -> bool:
    """Check if team has enough cap space for incoming salary."""
    current_usage = get_salary_cap_usage(team_abbr, season, week, db_path)
    if (current_usage + incoming_salary) > CAP_LIMIT:
        return False
    return True

# ─────────────────────────────────────────────────────────────────────────────
# Sign Free Agent
# ─────────────────────────────────────────────────────────────────────────────

def sign_player(
    team_abbr: str,
    player_id: str,
    season: int,
    week: int,
    db_path: Optional[str] = None
) -> Dict:
    """
    Sign a free agent to the team roster.
    Enforces roster limits and salary cap.
    
    Returns:
        Transaction record
    """
    # Verify player exists and is a free agent
    player = db.get_player(player_id, db_path)
    if not player:
        raise ValueError(f"Player {player_id} not found")
    
    # Check roster size (NFL max is 53 active)
    roster = db.get_roster(team_abbr, season, week, db_path)
    if len(roster) >= 53:
        raise ValueError(f"Roster full (53 players). Release someone first.")
    
    # Check salary cap
    # Get player contract salary or estimate if new contract needed
    # For now, if FA has no contract, we assume minimum or need to negotiate
    # Let's check if there's a contract or market value
    with db.get_connection(db_path) as conn:
        contract = conn.execute("SELECT * FROM contracts WHERE player_id = ?", (player_id,)).fetchone()
        
    salary = contract['salary'] if contract else 1_000_000 # Default min if missing
    
    if not check_cap_space(team_abbr, season, week, salary, db_path):
        current = get_salary_cap_usage(team_abbr, season, week, db_path)
        space = CAP_LIMIT - current
        raise ValueError(f"Not enough cap space. Needed: ${salary:,}, Available: ${space:,}")

    # Add to roster
    db.add_to_roster(team_abbr, season, week, player_id, 'ACT', db_path)
    
    # Remove from free agents
    db.remove_free_agent(player_id, db_path)
    
    # Log transaction
    payload = {
        'team': team_abbr,
        'player_id': player_id,
        'player_name': player.get('name', 'Unknown'),
        'position': player.get('pos'),
        'salary': salary,
        'season': season,
        'week': week
    }
    tx_id = db.log_transaction('sign', payload, db_path)
    
    # Recompute roster Elo
    ratings.update_team_elo_roster(team_abbr, season, week, db_path)
    
    return {
        'transaction_id': tx_id,
        'type': 'sign',
        'team': team_abbr,
        'player': player
    }


# ─────────────────────────────────────────────────────────────────────────────
# Release Player
# ─────────────────────────────────────────────────────────────────────────────

def release_player(
    team_abbr: str,
    player_id: str,
    season: int,
    week: int,
    db_path: Optional[str] = None
) -> Dict:
    """
    Release a player from the team roster.
    
    Returns:
        Transaction record
    """
    # Verify player is on roster
    roster = db.get_roster(team_abbr, season, week, db_path)
    player_on_roster = next((p for p in roster if p['player_id'] == player_id), None)
    
    if not player_on_roster:
        raise ValueError(f"Player {player_id} not on {team_abbr} roster")
    
    # Remove from roster
    db.remove_from_roster(team_abbr, season, week, player_id, db_path)
    
    # Add to free agents
    db.add_free_agent(player_id, season, db_path)
    
    # Log transaction
    payload = {
        'team': team_abbr,
        'player_id': player_id,
        'player_name': player_on_roster.get('name', 'Unknown'),
        'position': player_on_roster.get('pos'),
        'season': season,
        'week': week
    }
    tx_id = db.log_transaction('release', payload, db_path)
    
    # Recompute roster Elo
    ratings.update_team_elo_roster(team_abbr, season, week, db_path)
    
    return {
        'transaction_id': tx_id,
        'type': 'release',
        'team': team_abbr,
        'player': player_on_roster
    }


# ─────────────────────────────────────────────────────────────────────────────
# Trade
# ─────────────────────────────────────────────────────────────────────────────

def execute_trade(
    team1_abbr: str,
    team1_player_id: str,
    team2_abbr: str,
    team2_player_id: str,
    season: int,
    week: int,
    db_path: Optional[str] = None
) -> Dict:
    """
    Execute a 1-for-1 trade between two teams.
    Checks cap space for both teams.
    
    Returns:
        Transaction record
    """
    # Verify players are on respective rosters
    roster1 = db.get_roster(team1_abbr, season, week, db_path)
    roster2 = db.get_roster(team2_abbr, season, week, db_path)
    
    player1 = next((p for p in roster1 if p['player_id'] == team1_player_id), None)
    player2 = next((p for p in roster2 if p['player_id'] == team2_player_id), None)
    
    if not player1:
        raise ValueError(f"Player {team1_player_id} not on {team1_abbr} roster")
    if not player2:
        raise ValueError(f"Player {team2_player_id} not on {team2_abbr} roster")
    
    # Get salaries
    with db.get_connection(db_path) as conn:
        c1 = conn.execute("SELECT salary FROM contracts WHERE player_id = ?", (team1_player_id,)).fetchone()
        c2 = conn.execute("SELECT salary FROM contracts WHERE player_id = ?", (team2_player_id,)).fetchone()
        
    sal1 = c1['salary'] if c1 else 0
    sal2 = c2['salary'] if c2 else 0
    
    # Check Cap Space
    # Team 1 loses sal1, gains sal2. Net change = sal2 - sal1
    if sal2 > sal1:
        net_impact = sal2 - sal1
        if not check_cap_space(team1_abbr, season, week, net_impact, db_path):
             raise ValueError(f"{team1_abbr} does not have enough cap space for this trade.")
             
    # Team 2 loses sal2, gains sal1. Net change = sal1 - sal2
    if sal1 > sal2:
        net_impact = sal1 - sal2
        if not check_cap_space(team2_abbr, season, week, net_impact, db_path):
             raise ValueError(f"{team2_abbr} does not have enough cap space for this trade.")
    
    # Execute swap
    # Remove from original teams
    db.remove_from_roster(team1_abbr, season, week, team1_player_id, db_path)
    db.remove_from_roster(team2_abbr, season, week, team2_player_id, db_path)
    
    # Add to new teams
    db.add_to_roster(team2_abbr, season, week, team1_player_id, 'ACT', db_path)
    db.add_to_roster(team1_abbr, season, week, team2_player_id, 'ACT', db_path)
    
    # Log transaction
    payload = {
        'team1': team1_abbr,
        'team1_player_id': team1_player_id,
        'team1_player_name': player1.get('name'),
        'team1_player_pos': player1.get('pos'),
        'team2': team2_abbr,
        'team2_player_id': team2_player_id,
        'team2_player_name': player2.get('name'),
        'team2_player_pos': player2.get('pos'),
        'season': season,
        'week': week
    }
    tx_id = db.log_transaction('trade', payload, db_path)
    
    # Recompute roster Elo for both teams
    ratings.update_team_elo_roster(team1_abbr, season, week, db_path)
    ratings.update_team_elo_roster(team2_abbr, season, week, db_path)
    
    return {
        'transaction_id': tx_id,
        'type': 'trade',
        'team1': team1_abbr,
        'team1_sent': player1,
        'team1_received': player2,
        'team2': team2_abbr,
        'team2_sent': player2,
        'team2_received': player1
    }


def propose_trade_value(player1: Dict, player2: Dict) -> Dict:
    """
    Evaluate trade fairness based on player ratings.
    
    Returns:
        Dict with value comparison and recommendation
    """
    ovr1 = player1.get('ovr', 50)
    ovr2 = player2.get('ovr', 50)
    
    diff = ovr1 - ovr2
    
    if abs(diff) <= 5:
        fairness = "Fair trade"
        recommendation = "accept"
    elif diff > 5:
        fairness = f"You're giving up more value (+{diff} OVR)"
        recommendation = "reject" if diff > 10 else "consider"
    else:
        fairness = f"You're getting more value ({-diff} OVR advantage)"
        recommendation = "accept"
    
    return {
        'player1_ovr': ovr1,
        'player2_ovr': ovr2,
        'difference': diff,
        'fairness': fairness,
        'recommendation': recommendation
    }


# ─────────────────────────────────────────────────────────────────────────────
# Draft
# ─────────────────────────────────────────────────────────────────────────────

def draft_player(
    team_abbr: str,
    prospect_id: int,
    round_num: int,
    pick_num: int,
    season: int,
    db_path: Optional[str] = None
) -> Dict:
    """
    Draft a prospect to the team.
    
    Returns:
        Transaction record with player details
    """
    # Get prospect
    with db.get_connection(db_path) as conn:
        row = conn.execute(
            "SELECT * FROM draft_prospects WHERE id = ?",
            (prospect_id,)
        ).fetchone()
    
    if not row:
        raise ValueError(f"Prospect {prospect_id} not found")
    
    prospect = dict(row)
    
    if prospect.get('drafted_by'):
        raise ValueError(f"Prospect already drafted by {prospect['drafted_by']}")
    
    # Mark prospect as drafted
    db.draft_prospect(prospect_id, team_abbr, round_num, pick_num, db_path)
    
    # Create player record
    player_id = f"draft_{season}_{prospect_id}"
    player = {
        'player_id': player_id,
        'name': prospect['name'],
        'pos': prospect['pos'],
        'college': prospect['college'],
        'status': 'ACT',
        'years_exp': 0
    }
    db.upsert_player(player, db_path)
    
    # Set player rating
    traits = json.loads(prospect.get('traits_json', '{}'))
    db.set_player_rating(player_id, prospect['ovr'], traits, db_path)
    
    # Add to roster (use week 1 of draft season)
    db.add_to_roster(team_abbr, season, 1, player_id, 'ACT', db_path)
    
    # Log transaction
    payload = {
        'team': team_abbr,
        'prospect_id': prospect_id,
        'player_id': player_id,
        'player_name': prospect['name'],
        'position': prospect['pos'],
        'college': prospect['college'],
        'ovr': prospect['ovr'],
        'round': round_num,
        'pick': pick_num,
        'season': season
    }
    tx_id = db.log_transaction('draft', payload, db_path)
    
    # Recompute roster Elo
    ratings.update_team_elo_roster(team_abbr, season, 1, db_path)
    
    return {
        'transaction_id': tx_id,
        'type': 'draft',
        'team': team_abbr,
        'round': round_num,
        'pick': pick_num,
        'player': {**player, 'ovr': prospect['ovr'], 'summary': prospect.get('summary')}
    }


def auto_draft_pick(
    team_abbr: str,
    round_num: int,
    pick_num: int,
    season: int,
    db_path: Optional[str] = None
) -> Dict:
    """
    CPU team auto-drafts best available player.
    """
    # Get available prospects
    prospects = db.get_available_prospects(season, db_path)
    
    if not prospects:
        raise ValueError("No prospects available")
    
    # Simple BPA: take highest OVR
    best = prospects[0]
    
    return draft_player(team_abbr, best['id'], round_num, pick_num, season, db_path)


# ─────────────────────────────────────────────────────────────────────────────
# Draft Order
# ─────────────────────────────────────────────────────────────────────────────

def get_draft_order(season: int, db_path: Optional[str] = None) -> List[str]:
    """
    Get draft order based on standings (worst team picks first).
    """
    standings = db.get_standings(season, 18, db_path)  # Week 18 final standings
    
    if not standings:
        # Fall back to latest week
        standings = db.get_standings(season, 1, db_path)
    
    if not standings:
        # Just return all teams in arbitrary order
        return db.get_all_teams(db_path)
    
    # Sort by wins ascending, then points_for ascending (tiebreaker)
    sorted_teams = sorted(
        standings,
        key=lambda t: (t['wins'], t['points_for'])
    )
    
    return [t['team_abbr'] for t in sorted_teams]


def run_draft(
    user_team: str,
    season: int,
    rounds: int = 7,
    picks_per_round: int = 32,
    db_path: Optional[str] = None,
    user_pick_callback=None
) -> List[Dict]:
    """
    Run the entire draft.
    
    Args:
        user_team: User's team abbreviation
        season: Draft season (picks go to this season's roster)
        rounds: Number of draft rounds (default 7)
        picks_per_round: Picks per round (default 32)
        user_pick_callback: Function to call when it's user's pick
            Should return prospect_id to draft
    
    Returns:
        List of all draft results
    """
    draft_order = get_draft_order(season - 1, db_path)  # Based on previous season
    
    results = []
    overall_pick = 0
    
    for round_num in range(1, rounds + 1):
        for team in draft_order[:picks_per_round]:
            overall_pick += 1
            
            if team == user_team and user_pick_callback:
                # User's pick - call callback to get selection
                prospect_id = user_pick_callback(round_num, overall_pick)
                if prospect_id:
                    result = draft_player(team, prospect_id, round_num, overall_pick, season, db_path)
                else:
                    # Auto-pick if no selection
                    result = auto_draft_pick(team, round_num, overall_pick, season, db_path)
            else:
                # CPU pick
                result = auto_draft_pick(team, round_num, overall_pick, season, db_path)
            
            results.append(result)
    
    return results


# ─────────────────────────────────────────────────────────────────────────────
# Transaction History
# ─────────────────────────────────────────────────────────────────────────────

def get_team_transactions(team_abbr: str, limit: int = 20, db_path: Optional[str] = None) -> List[Dict]:
    """Get recent transactions involving a team."""
    all_tx = db.get_transactions(limit * 2, db_path)
    
    team_tx = []
    for tx in all_tx:
        payload = tx.get('payload', {})
        if payload.get('team') == team_abbr or \
           payload.get('team1') == team_abbr or \
           payload.get('team2') == team_abbr:
            team_tx.append(tx)
            if len(team_tx) >= limit:
                break
    
    return team_tx
