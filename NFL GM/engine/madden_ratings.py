"""
Madden 26 ratings scraper and integration.
Scrapes player ratings from maddenratings.com and updates our database.
"""
import re
import json
import time
from typing import Dict, List, Optional, Tuple
from pathlib import Path

from . import db

# Team URL slugs for maddenratings.com
NFL_TEAMS = [
    "arizona-cardinals", "atlanta-falcons", "baltimore-ravens", "buffalo-bills",
    "carolina-panthers", "chicago-bears", "cincinnati-bengals", "cleveland-browns",
    "dallas-cowboys", "denver-broncos", "detroit-lions", "green-bay-packers",
    "houston-texans", "indianapolis-colts", "jacksonville-jaguars", "kansas-city-chiefs",
    "las-vegas-raiders", "los-angeles-chargers", "los-angeles-rams", "miami-dolphins",
    "minnesota-vikings", "new-england-patriots", "new-orleans-saints", "new-york-giants",
    "new-york-jets", "philadelphia-eagles", "pittsburgh-steelers", "san-francisco-49ers",
    "seattle-seahawks", "tampa-bay-buccaneers", "tennessee-titans", "washington-commanders"
]

# Map URL slugs to team abbreviations used in nflverse
TEAM_ABBR_MAP = {
    "arizona-cardinals": "ARI", "atlanta-falcons": "ATL", "baltimore-ravens": "BAL",
    "buffalo-bills": "BUF", "carolina-panthers": "CAR", "chicago-bears": "CHI",
    "cincinnati-bengals": "CIN", "cleveland-browns": "CLE", "dallas-cowboys": "DAL",
    "denver-broncos": "DEN", "detroit-lions": "DET", "green-bay-packers": "GB",
    "houston-texans": "HOU", "indianapolis-colts": "IND", "jacksonville-jaguars": "JAX",
    "kansas-city-chiefs": "KC", "las-vegas-raiders": "LV", "los-angeles-chargers": "LAC",
    "los-angeles-rams": "LA", "miami-dolphins": "MIA", "minnesota-vikings": "MIN",
    "new-england-patriots": "NE", "new-orleans-saints": "NO", "new-york-giants": "NYG",
    "new-york-jets": "NYJ", "philadelphia-eagles": "PHI", "pittsburgh-steelers": "PIT",
    "san-francisco-49ers": "SF", "seattle-seahawks": "SEA", "tampa-bay-buccaneers": "TB",
    "tennessee-titans": "TEN", "washington-commanders": "WAS",
    # Variations
    "ny-jets": "NYJ", "la-rams": "LA", "la-chargers": "LAC"
}

# Map Madden positions to standard positions
POSITION_MAP = {
    "QB": "QB", "HB": "RB", "FB": "FB", "WR": "WR", "TE": "TE",
    "LT": "OT", "LG": "OG", "C": "C", "RG": "OG", "RT": "OT",
    "LEDG": "DE", "REDG": "DE", "DT": "DT", "LE": "DE", "RE": "DE",
    "LOLB": "LB", "ROLB": "LB", "MLB": "LB", "MIKE": "LB", "WILL": "LB", "SAM": "LB",
    "CB": "CB", "FS": "S", "SS": "S", "K": "K", "P": "P"
}


def normalize_name(name: str) -> str:
    """Normalize player name for matching."""
    # Remove suffixes like Jr., III, etc.
    name = re.sub(r'\s+(Jr\.?|Sr\.?|II|III|IV|V)$', '', name, flags=re.IGNORECASE)
    # Remove punctuation
    name = re.sub(r"['\-\.]", '', name)
    # Lowercase
    return name.lower().strip()


def load_madden_ratings_from_file(filepath: str) -> List[Dict]:
    """Load scraped Madden ratings from a JSON file."""
    with open(filepath, 'r') as f:
        return json.load(f)


def save_madden_ratings_to_file(ratings: List[Dict], filepath: str):
    """Save scraped ratings to a JSON file."""
    with open(filepath, 'w') as f:
        json.dump(ratings, f, indent=2)


def match_player_by_name(name: str, position: str, team_abbr: str, db_path: Optional[str] = None) -> Optional[str]:
    """
    Find a player_id in our database matching the given name.
    Tries multiple matching strategies.
    """
    normalized = normalize_name(name)
    std_pos = POSITION_MAP.get(position, position)
    
    with db.get_connection(db_path) as conn:
        # Strategy 1: Exact name match on current roster
        rows = conn.execute("""
            SELECT p.player_id, p.name, p.pos FROM players p
            JOIN rosters r ON p.player_id = r.player_id
            WHERE r.team_abbr = ? AND LOWER(REPLACE(REPLACE(REPLACE(p.name, "'", ""), "-", ""), ".", "")) LIKE ?
            LIMIT 5
        """, (team_abbr, f"%{normalized}%")).fetchall()
        
        if rows:
            # If multiple matches, prefer position match
            for row in rows:
                if row['pos'] == std_pos:
                    return row['player_id']
            return rows[0]['player_id']
        
        # Strategy 2: Search all players by name
        rows = conn.execute("""
            SELECT player_id, name, pos FROM players
            WHERE LOWER(REPLACE(REPLACE(REPLACE(name, "'", ""), "-", ""), ".", "")) LIKE ?
            LIMIT 5
        """, (f"%{normalized}%",)).fetchall()
        
        if rows:
            for row in rows:
                if row['pos'] == std_pos:
                    return row['player_id']
            return rows[0]['player_id']
    
    return None


def update_player_rating_from_madden(
    player_id: str, 
    ovr: int, 
    madden_pos: str,
    extra_traits: Dict = None,
    db_path: Optional[str] = None
):
    """Update a player's rating with Madden data."""
    # Get existing traits or create new
    existing = db.get_player_rating(player_id, db_path)
    if existing:
        traits = existing.get('traits', {})
    else:
        traits = {}
    
    # Add Madden source marker
    traits['madden_pos'] = madden_pos
    traits['source'] = 'madden26'
    
    # Add extra traits if provided (SPD, AGI, etc)
    if extra_traits:
        traits.update(extra_traits)
    
    db.set_player_rating(player_id, ovr, traits, db_path)


def ingest_csv_ratings(csv_path: str, db_path: Optional[str] = None, on_progress: callable = None) -> Dict:
    """Ingest full ratings from CSV."""
    import csv
    
    stats = {'matched': 0, 'unmatched': 0, 'unmatched_players': []}
    
    with open(csv_path, 'r', encoding='utf-8-sig') as f:
        reader = csv.DictReader(f)
        rows = list(reader)
        total = len(rows)
        
        for i, row in enumerate(rows):
            name = row['Name']
            position = row['Position']
            team_name = row['Team']
            try:
                ovr = int(row['OVR'])
            except ValueError:
                continue
                
            # Normalize team name to abbr
            # "Arizona Cardinals" -> "arizona-cardinals" -> "ARI"
            slug = team_name.lower().replace(' ', '-')
            team_abbr = TEAM_ABBR_MAP.get(slug)
            
            # Handle edge cases if slug mismatch (e.g. "Washington Football Team" vs "Commanders")
            if not team_abbr:
                # Try simple lookup if specific mapping fails
                # This handles "ny-jets" vs "new-york-jets" if needed, but standard logic should work
                pass

            player_id = match_player_by_name(name, position, team_abbr, db_path)
            
            if player_id:
                # Extract extra traits
                extra = {
                    'speed': int(row.get('SPD', 0)),
                    'strength': int(row.get('STR', 0)),
                    'agility': int(row.get('AGI', 0)),
                    'cod': int(row.get('COD', 0)),
                    'injury': int(row.get('INJ', 0)),
                    'awareness': int(row.get('AWR', 0))
                }
                update_player_rating_from_madden(player_id, ovr, position, extra, db_path)
                stats['matched'] += 1
            else:
                stats['unmatched'] += 1
                stats['unmatched_players'].append(f"{name} ({team_abbr})")
            
            if on_progress and i % 50 == 0:
                on_progress(f"Processing {i}/{total}...", i/total)
                
    return stats


def apply_madden_ratings(
    ratings_data: List[Dict], 
    db_path: Optional[str] = None,
    on_progress: callable = None
) -> Dict:
    """
    Apply scraped Madden ratings to our database.
    
    Args:
        ratings_data: List of dicts with 'name', 'position', 'ovr', 'team_abbr'
        db_path: Database path
        on_progress: Optional callback(msg, pct)
    
    Returns:
        Stats dict with matched, unmatched counts
    """
    matched = 0
    unmatched = 0
    unmatched_players = []
    
    total = len(ratings_data)
    
    for i, player in enumerate(ratings_data):
        name = player['name']
        position = player['position']
        ovr = player['ovr']
        team_abbr = player.get('team_abbr', '')
        
        # Find matching player in our DB
        player_id = match_player_by_name(name, position, team_abbr, db_path)
        
        if player_id:
            update_player_rating_from_madden(player_id, ovr, position, db_path)
            matched += 1
        else:
            unmatched += 1
            unmatched_players.append(f"{name} ({position}) - {team_abbr}")
        
        if on_progress and i % 50 == 0:
            pct = (i + 1) / total
            on_progress(f"Processing {i+1}/{total} players...", pct)
    
    if on_progress:
        on_progress(f"Complete! Matched {matched}, unmatched {unmatched}", 1.0)
    
    return {
        'matched': matched,
        'unmatched': unmatched,
        'unmatched_players': unmatched_players[:50]  # Limit for display
    }


def get_madden_ratings_cache_path() -> Path:
    """Get path to cached Madden ratings file."""
    return Path(__file__).parent.parent / "madden_ratings_cache.json"


def check_madden_cache_exists() -> bool:
    """Check if we have cached Madden ratings."""
    return get_madden_ratings_cache_path().exists()


def load_cached_madden_ratings() -> List[Dict]:
    """Load Madden ratings from cache."""
    path = get_madden_ratings_cache_path()
    if path.exists():
        return load_madden_ratings_from_file(str(path))
    return []


# JavaScript to extract player data from maddenratings.com team page
SCRAPE_JS = """
(() => {
    const players = [];
    const rows = document.querySelectorAll('tr, .player-row, [data-player]');
    
    // Try table rows
    rows.forEach(row => {
        const cells = row.querySelectorAll('td');
        if (cells.length >= 2) {
            const nameEl = row.querySelector('a[href*="maddenratings.com/"]');
            const name = nameEl ? nameEl.innerText.trim() : cells[0]?.innerText?.trim();
            
            // Find OVR (usually a number 40-99)
            let ovr = null;
            let pos = null;
            
            cells.forEach(cell => {
                const text = cell.innerText.trim();
                const num = parseInt(text);
                if (num >= 40 && num <= 99 && !ovr) {
                    ovr = num;
                }
                // Position detection
                const posMatch = text.match(/^(QB|HB|FB|WR|TE|LT|LG|C|RG|RT|LEDG|REDG|DT|LE|RE|LOLB|ROLB|MLB|MIKE|WILL|SAM|CB|FS|SS|K|P)$/i);
                if (posMatch && !pos) {
                    pos = posMatch[1].toUpperCase();
                }
            });
            
            if (name && ovr) {
                players.push({ name, position: pos || 'UNK', ovr });
            }
        }
    });
    
    // Also try link-based extraction
    document.querySelectorAll('a').forEach(a => {
        const href = a.href;
        if (href && href.includes('maddenratings.com/') && !href.includes('/teams/') && !href.includes('/lists/')) {
            const name = a.innerText.trim();
            if (name && name.length > 2 && !name.includes('View') && !name.includes('Top')) {
                // Check sibling elements for position and OVR
                const parent = a.closest('tr, div, li');
                if (parent && !players.find(p => p.name === name)) {
                    const text = parent.innerText;
                    const ovrMatch = text.match(/\\b(\\d{2})\\b/g);
                    const posMatch = text.match(/\\b(QB|HB|FB|WR|TE|LT|LG|C|RG|RT|LEDG|REDG|DT|LE|RE|LOLB|ROLB|MLB|MIKE|WILL|SAM|CB|FS|SS|K|P)\\b/i);
                    
                    if (ovrMatch) {
                        const ovrs = ovrMatch.map(Number).filter(n => n >= 40 && n <= 99);
                        if (ovrs.length > 0) {
                            players.push({
                                name,
                                position: posMatch ? posMatch[1].toUpperCase() : 'UNK',
                                ovr: ovrs[0]
                            });
                        }
                    }
                }
            }
        }
    });
    
    return players;
})();
"""
