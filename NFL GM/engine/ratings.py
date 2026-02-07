"""
Synthetic player and roster ratings generation.
Since nflverse doesn't provide Madden OVR, we generate stable synthetic ratings.
"""
import random
import json
from typing import Dict, List, Optional

from . import db


# ─────────────────────────────────────────────────────────────────────────────
# Position Configuration
# ─────────────────────────────────────────────────────────────────────────────

# Base OVR ranges by position (min, max) for SYNTHETIC players
# These should be REPLACEMENT LEVEL or BACKUP quality, as stars come from CSV
POSITION_OVR_RANGES = {
    'QB': (52, 68),
    'RB': (55, 72),
    'WR': (54, 72),
    'TE': (52, 70),
    'OT': (54, 72), 'T': (54, 72),
    'OG': (54, 70), 'G': (54, 70),
    'C': (54, 70),
    'DE': (54, 72),
    'DT': (54, 72),
    'LB': (52, 72),
    'CB': (54, 72),
    'S': (54, 72),
    'K': (50, 75),
    'P': (50, 75),
    'LS': (40, 60),
    'FB': (50, 70),
}

# Position weights for roster Elo calculation
POSITION_WEIGHTS = {
    'QB': 10.0,
    'OT': 6.0, 'T': 6.0,
    'DE': 6.0,
    'WR': 5.5,
    'CB': 5.5,
    'RB': 4.5,
    'TE': 4.0,
    'LB': 4.5,
    'DT': 4.0,
    'S': 4.0,
    'OG': 3.5, 'G': 3.5,
    'C': 3.0,
    'K': 2.0,
    'P': 1.0,
    'LS': 0.5,
    'FB': 1.5,
}

# Default replacements level OVR by position (roughly 35th percentile)
REPLACEMENT_LEVEL = {
    'QB': 62,
    'RB': 58,
    'WR': 58,
    'TE': 56,
    'OT': 60, 'T': 60,
    'OG': 58, 'G': 58,
    'C': 58,
    'DE': 60,
    'DT': 58,
    'LB': 58,
    'CB': 58,
    'S': 56,
    'K': 55,
    'P': 55,
    'LS': 50,
    'FB': 52,
}


# ─────────────────────────────────────────────────────────────────────────────
# Player Rating Generation
# ─────────────────────────────────────────────────────────────────────────────

def generate_player_rating(position: str, years_exp: int = 0, is_starter: bool = False) -> tuple:
    """
    Generate synthetic OVR and traits for a player.
    
    Returns: (ovr, traits_dict)
    """
    # Get position range or default (backup level)
    min_ovr, max_ovr = POSITION_OVR_RANGES.get(position, (50, 70))
    
    # Skew toward lower end
    base_ovr = random.triangular(min_ovr, max_ovr, min_ovr + 5)
    
    # Small experience bonus
    if years_exp > 2:
        base_ovr += random.uniform(0, 3)
    
    # Clamp to max 75 (anything higher should be in real ratings CSV)
    ovr = int(min(75, base_ovr))
    
    # Generate traits
    traits = generate_traits(position, ovr)
    
    return ovr, traits


def generate_traits(position: str, ovr: int) -> Dict:
    """Generate position-specific traits."""
    traits = {
        'speed': random.randint(60, 99),
        'usage_share': round(random.uniform(0.02, 0.25), 3),
    }
    
    # Scale speed somewhat with OVR for skill positions
    if position in ('WR', 'RB', 'CB', 'S'):
        speed_floor = max(70, ovr - 15)
        traits['speed'] = random.randint(speed_floor, 99)
    
    # QB-specific traits
    if position == 'QB':
        traits['qb_scramble_tendency'] = round(random.uniform(0.0, 0.4), 2)
        traits['arm_strength'] = random.randint(60, 99)
        traits['usage_share'] = 1.0  # QB always has the ball
    
    # RB/WR usage
    if position in ('RB', 'WR'):
        traits['usage_share'] = round(random.uniform(0.08, 0.28), 3)
    
    return traits


def generate_all_player_ratings(db_path: Optional[str] = None, seed: int = None) -> int:
    """
    Generate ratings for all players in the database.
    Uses stable seed for reproducibility.
    """
    if seed is not None:
        random.seed(seed)
    
    print("Generating player ratings...")
    
    with db.get_connection(db_path) as conn:
        players = conn.execute("""
            SELECT player_id, pos, years_exp FROM players
            WHERE pos IS NOT NULL
        """).fetchall()
    
    count = 0
    for player in players:
        position = player['pos']
        years_exp = player['years_exp'] or 0
        
        # Check if this player is on any roster (likely better than average)
        is_starter = check_if_rostered(player['player_id'], db_path)
        
        ovr, traits = generate_player_rating(position, years_exp, is_starter)
        db.set_player_rating(player['player_id'], ovr, traits, db_path)
        count += 1
    
    print(f"Generated ratings for {count} players.")
    return count


def check_if_rostered(player_id: str, db_path: Optional[str] = None) -> bool:
    """Check if player is on any current roster."""
    with db.get_connection(db_path) as conn:
        row = conn.execute(
            "SELECT 1 FROM rosters WHERE player_id = ? LIMIT 1",
            (player_id,)
        ).fetchone()
        return row is not None


# ─────────────────────────────────────────────────────────────────────────────
# Roster Elo Calculation
# ─────────────────────────────────────────────────────────────────────────────

def compute_elo_roster(roster: List[Dict]) -> float:
    """
    Compute roster-based Elo adjustment from player ratings.
    
    This represents the team's roster quality relative to league average.
    Returns a value roughly in range [-50, +50] for MVP.
    """
    if not roster:
        return 0.0
    
    # Group players by position
    by_position = {}
    for player in roster:
        pos = player.get('pos', 'UNK')
        if pos not in by_position:
            by_position[pos] = []
        by_position[pos].append(player.get('ovr', 50))
    
    total_value = 0.0
    
    for pos, ovrs in by_position.items():
        # Sort by OVR descending (best players first)
        ovrs_sorted = sorted(ovrs, reverse=True)
        
        weight = POSITION_WEIGHTS.get(pos, 1.0)
        replacement = REPLACEMENT_LEVEL.get(pos, 55)
        
        # Count starters based on position
        starter_count = get_starter_count(pos)
        
        # Value above replacement for starters
        for i, ovr in enumerate(ovrs_sorted[:starter_count]):
            value_above = (ovr - replacement) * weight * (1.0 - 0.1 * i)  # Diminishing for depth
            total_value += value_above
    
    # Scale to Elo points (conservative: divide by factor to keep reasonable range)
    elo_adjustment = total_value / 15.0
    
    # Clamp to reasonable range
    return max(-60.0, min(60.0, elo_adjustment))


def get_starter_count(position: str) -> int:
    """Get typical starter count for a position."""
    counts = {
        'QB': 1,
        'RB': 1,
        'WR': 3,
        'TE': 1,
        'OT': 2, 'T': 2,
        'OG': 2, 'G': 2,
        'C': 1,
        'DE': 2,
        'DT': 2,
        'LB': 3,
        'CB': 2,
        'S': 2,
        'K': 1,
        'P': 1,
        'LS': 1,
        'FB': 1,
    }
    return counts.get(position, 1)


def calculate_team_ratings(team_abbr: str, season: int, week: int, db_path: Optional[str] = None) -> Dict:
    """
    Calculate detailed team ratings (Offense, Defense, Special Teams).
    Formula from simulationrules.txt
    """
    roster = db.get_roster(team_abbr, season, week, db_path)
    if not roster:
        return {'off': 70, 'def': 70, 'st': 70, 'ovr': 70}
        
    # Organize by position, sorted by OVR
    by_pos = {}
    for p in roster:
        pos = p.get('pos', 'UNK')
        if pos not in by_pos: by_pos[pos] = []
        by_pos[pos].append(p)
    
    for pos in by_pos:
        by_pos[pos].sort(key=lambda x: x.get('ovr', 0), reverse=True)
        
    def get_ovr(pos, rank=0):
        players = by_pos.get(pos, [])
        if len(players) > rank:
            return players[rank].get('ovr', 0)
        return REPLACEMENT_LEVEL.get(pos, 50)
        
    def get_avg_ovr(positions):
        total = 0
        count = 0
        for pos in positions:
            players = by_pos.get(pos, [])
            # Take top starters
            starters = get_starter_count(pos)
            for i in range(min(len(players), starters)):
                total += players[i].get('ovr', 0)
                count += 1
            # Fill empty slots with replacement level
            if len(players) < starters:
                needed = starters - len(players)
                total += needed * REPLACEMENT_LEVEL.get(pos, 50)
                count += needed
        return total / max(1, count)

    # 1. Offense Rating (OR)
    # (QB_OVR × 0.35) + (OL_Avg_OVR × 0.20) + (WR1_OVR × 0.15) + (WR2_OVR × 0.10) + (RB1_OVR × 0.10) + (TE1_OVR × 0.10)
    qb_ovr = get_ovr('QB')
    ol_avg = get_avg_ovr(['OT', 'OG', 'C', 'T', 'G'])
    wr1 = get_ovr('WR', 0)
    wr2 = get_ovr('WR', 1)
    rb1 = get_ovr('RB', 0)
    te1 = get_ovr('TE', 0)
    
    off_rating = (qb_ovr * 0.35) + (ol_avg * 0.20) + (wr1 * 0.15) + (wr2 * 0.10) + (rb1 * 0.10) + (te1 * 0.10)
    
    # 2. Defense Rating (DR)
    # (DL_Avg_OVR × 0.25) + (LB_Avg_OVR × 0.20) + (CB1_OVR × 0.15) + (CB2_OVR × 0.15) + (S1_OVR × 0.15) + (S2_OVR × 0.10)
    dl_avg = get_avg_ovr(['DE', 'DT'])
    lb_avg = get_avg_ovr(['LB'])
    cb1 = get_ovr('CB', 0)
    cb2 = get_ovr('CB', 1)
    s1 = get_ovr('S', 0)
    s2 = get_ovr('S', 1)
    
    def_rating = (dl_avg * 0.25) + (lb_avg * 0.20) + (cb1 * 0.15) + (cb2 * 0.15) + (s1 * 0.15) + (s2 * 0.10)
    
    # 3. Special Teams Rating (STR)
    # (K_OVR × 0.4) + (P_OVR × 0.3) + (KR/PR_SPD × 0.3)
    k_ovr = get_ovr('K')
    p_ovr = get_ovr('P')
    
    # Estimate returner speed (fastest WR/RB/CB)
    candidates = []
    for pos in ['WR', 'RB', 'CB']:
        players = by_pos.get(pos, [])
        for p in players:
            traits = p.get('traits', {})
            # Traits might be string json if raw, but get_roster parses it? 
            # Check db.get_roster impl: it joins player_ratings...
            # Actually db.get_roster returns traits_json string, need to parse if not handled
            if isinstance(traits, str):
                try:
                    traits = json.loads(traits)
                except:
                    traits = {}
            if isinstance(traits, dict):
                candidates.append(traits.get('speed', 70))
    
    returner_speed = max(candidates) if candidates else 80
    
    st_rating = (k_ovr * 0.4) + (p_ovr * 0.3) + (returner_speed * 0.3)
    
    # Overall Game Rating
    # OGR = (Offense × 0.45) + (Defense × 0.45) + (Special Teams × 0.10)
    ogr = (off_rating * 0.45) + (def_rating * 0.45) + (st_rating * 0.10)
    
    return {
        'off': round(off_rating, 1),
        'def': round(def_rating, 1),
        'st': round(st_rating, 1),
        'ovr': round(ogr, 1)
    }


def update_team_elo_roster(team_abbr: str, season: int, week: int, db_path: Optional[str] = None):
    """Recompute and update elo_roster for a team."""
    roster = db.get_roster(team_abbr, season, week, db_path)
    elo_roster = compute_elo_roster(roster)
    
    # Get current team rating
    current = db.get_team_rating(team_abbr, season, week, db_path)
    if current:
        db.set_team_rating(
            team_abbr, season, week,
            elo_base=current['elo_base'],
            elo_roster=elo_roster,
            wins=current['wins'],
            losses=current['losses'],
            ties=current['ties'],
            points_for=current['points_for'],
            points_against=current['points_against'],
            db_path=db_path
        )
    else:
        db.set_team_rating(team_abbr, season, week, elo_roster=elo_roster, db_path=db_path)


def initialize_all_team_ratings(season: int, week: int = 1, db_path: Optional[str] = None) -> int:
    """Initialize team ratings for all teams."""
    print("Initializing team ratings...")
    
    teams = db.get_all_teams(db_path)
    
    for team in teams:
        roster = db.get_roster(team, season, week, db_path)
        elo_roster = compute_elo_roster(roster)
        
        # Start with base Elo of 1500
        db.set_team_rating(team, season, week, elo_base=1500.0, elo_roster=elo_roster, db_path=db_path)
    
    print(f"Initialized ratings for {len(teams)} teams.")
    return len(teams)


# ─────────────────────────────────────────────────────────────────────────────
# Draft Prospect Generation
# ─────────────────────────────────────────────────────────────────────────────

# First names and last names pools for generating fictional prospects
FIRST_NAMES = [
    "Marcus", "Jaylen", "Caleb", "Will", "Drake", "Marvin", "Jalen", "Trey", 
    "Bryce", "C.J.", "D.J.", "J.J.", "Tyree", "DeVon", "Malik", "Isaiah",
    "Cameron", "Breece", "Bijan", "Rome", "Ladd", "Tank", "Sauce", "Aidan",
    "Michael", "Chris", "Anthony", "Devon", "Jordan", "Tyler", "Brandon",
    "Zach", "Josh", "David", "James", "Robert", "Daniel", "Andrew", "Justin",
    "Ryan", "Aaron", "Patrick", "Travis", "Devin", "Micah", "Amon-Ra", "Ja'Marr"
]

LAST_NAMES = [
    "Williams", "Johnson", "Smith", "Jones", "Brown", "Davis", "Wilson", 
    "Anderson", "Thomas", "Jackson", "White", "Harris", "Robinson", "Clark",
    "Lewis", "Walker", "Hall", "Allen", "Young", "King", "Wright", "Hill",
    "Scott", "Green", "Adams", "Baker", "Nelson", "Carter", "Mitchell",
    "Turner", "Phillips", "Campbell", "Parker", "Evans", "Edwards", "Collins",
    "Stewart", "Morris", "Murphy", "Cook", "Rogers", "Reed", "Bell", "Howard"
]

COLLEGES = [
    "Alabama", "Georgia", "Ohio State", "Michigan", "LSU", "Clemson", "Texas",
    "USC", "Oregon", "Florida", "Penn State", "Oklahoma", "Notre Dame", "Texas A&M",
    "Tennessee", "Miami", "Florida State", "Auburn", "Wisconsin", "Iowa",
    "Ole Miss", "UCLA", "Washington", "Colorado", "Kentucky", "South Carolina"
]


def generate_draft_class(season: int, num_prospects: int = 260, db_path: Optional[str] = None) -> int:
    """Generate a fictional draft class for the upcoming draft."""
    print(f"Generating {num_prospects} draft prospects for {season}...")
    
    # Position distribution roughly matching NFL draft
    position_distribution = {
        'QB': 12, 'RB': 18, 'WR': 35, 'TE': 14,
        'OT': 22, 'OG': 16, 'C': 10,
        'DE': 28, 'DT': 18, 'LB': 32,
        'CB': 28, 'S': 20,
        'K': 4, 'P': 3
    }
    
    count = 0
    for pos, target_count in position_distribution.items():
        for i in range(target_count):
            name = f"{random.choice(FIRST_NAMES)} {random.choice(LAST_NAMES)}"
            college = random.choice(COLLEGES)
            
            # OVR distribution - higher picks should have higher OVR
            # Use ranking within position to weight
            rank_factor = 1.0 - (i / target_count)  # 1.0 for top, 0.0 for bottom
            min_ovr, max_ovr = POSITION_OVR_RANGES.get(pos, (50, 80))
            
            # Top prospects get higher floor
            adjusted_min = int(min_ovr + (max_ovr - min_ovr) * 0.3 * rank_factor)
            ovr = random.randint(adjusted_min, max_ovr)
            
            # Generate traits
            traits = generate_traits(pos, ovr)
            
            # Create summary
            summary = generate_prospect_summary(pos, ovr, traits)
            
            db.add_draft_prospect(season, name, pos, college, ovr, traits, summary, db_path)
            count += 1
    
    print(f"Generated {count} draft prospects.")
    return count


def generate_prospect_summary(position: str, ovr: int, traits: Dict) -> str:
    """Generate a brief scouting summary for a prospect."""
    if ovr >= 85:
        tier = "Elite prospect with Pro Bowl potential."
    elif ovr >= 75:
        tier = "First-round talent, day-one starter."
    elif ovr >= 68:
        tier = "Solid starter potential."
    elif ovr >= 60:
        tier = "Developmental prospect, roster depth."
    else:
        tier = "Camp body, practice squad candidate."
    
    speed = traits.get('speed', 75)
    if speed >= 90:
        speed_comment = "Exceptional speed."
    elif speed >= 80:
        speed_comment = "Good athleticism."
    else:
        speed_comment = "Limited athletic upside."
    
    return f"{tier} {speed_comment}"
