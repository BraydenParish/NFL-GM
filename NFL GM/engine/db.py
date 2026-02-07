"""
SQLite database schema and query helpers for NFL GM Simulator.
"""
import sqlite3
import json
from pathlib import Path
from typing import Optional, List, Dict, Any
from contextlib import contextmanager

DB_PATH = Path(__file__).parent.parent / "gm_sim.db"

# ─────────────────────────────────────────────────────────────────────────────
# Connection Management
# ─────────────────────────────────────────────────────────────────────────────

@contextmanager
def get_connection(db_path: Optional[str] = None):
    """Context manager for database connections."""
    path = db_path or str(DB_PATH)
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()

def init_db(db_path: Optional[str] = None):
    """Initialize database with schema."""
    with get_connection(db_path) as conn:
        conn.executescript(SCHEMA)

# ─────────────────────────────────────────────────────────────────────────────
# Schema
# ─────────────────────────────────────────────────────────────────────────────

SCHEMA = """
-- Save state for game progress
CREATE TABLE IF NOT EXISTS save_state (
    id INTEGER PRIMARY KEY,
    team_abbr TEXT NOT NULL,
    season INTEGER NOT NULL,
    week INTEGER NOT NULL,
    phase TEXT DEFAULT 'regular',  -- 'regular', 'offseason', 'draft'
    created_at TEXT DEFAULT CURRENT_TIMESTAMP
);

-- Players master table
CREATE TABLE IF NOT EXISTS players (
    player_id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    pos TEXT,
    height TEXT,
    weight INTEGER,
    college TEXT,
    birth_date TEXT,
    status TEXT,
    years_exp INTEGER DEFAULT 0
);

-- Roster assignments per team/season/week
CREATE TABLE IF NOT EXISTS rosters (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    team_abbr TEXT NOT NULL,
    season INTEGER NOT NULL,
    week INTEGER NOT NULL,
    player_id TEXT NOT NULL,
    status TEXT DEFAULT 'ACT',
    jersey_number INTEGER,
    UNIQUE(team_abbr, season, week, player_id)
);

-- Player ratings (synthetic OVR + traits)
CREATE TABLE IF NOT EXISTS player_ratings (
    player_id TEXT PRIMARY KEY,
    ovr INTEGER NOT NULL,
    traits_json TEXT DEFAULT '{}',
    FOREIGN KEY (player_id) REFERENCES players(player_id)
);

-- Team Elo ratings
CREATE TABLE IF NOT EXISTS team_ratings (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    team_abbr TEXT NOT NULL,
    season INTEGER NOT NULL,
    week INTEGER NOT NULL,
    elo_base REAL DEFAULT 1500.0,
    elo_roster REAL DEFAULT 0.0,
    wins INTEGER DEFAULT 0,
    losses INTEGER DEFAULT 0,
    ties INTEGER DEFAULT 0,
    points_for INTEGER DEFAULT 0,
    points_against INTEGER DEFAULT 0,
    UNIQUE(team_abbr, season, week)
);

-- Transaction log
CREATE TABLE IF NOT EXISTS transactions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ts TEXT DEFAULT CURRENT_TIMESTAMP,
    type TEXT NOT NULL,  -- 'sign', 'release', 'trade', 'draft'
    payload_json TEXT NOT NULL
);

-- Game results
CREATE TABLE IF NOT EXISTS games (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    season INTEGER NOT NULL,
    week INTEGER NOT NULL,
    home_team TEXT NOT NULL,
    away_team TEXT NOT NULL,
    home_pts INTEGER,
    away_pts INTEGER,
    box_json TEXT DEFAULT '{}',
    simulated INTEGER DEFAULT 0,
    UNIQUE(season, week, home_team, away_team)
);

-- Schedule (loaded from nflverse)
CREATE TABLE IF NOT EXISTS schedule (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    season INTEGER NOT NULL,
    week INTEGER NOT NULL,
    home_team TEXT NOT NULL,
    away_team TEXT NOT NULL,
    game_type TEXT DEFAULT 'REG',
    UNIQUE(season, week, home_team, away_team)
);

-- Draft prospects (generated for offseason)
CREATE TABLE IF NOT EXISTS draft_prospects (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    season INTEGER NOT NULL,
    name TEXT NOT NULL,
    pos TEXT NOT NULL,
    college TEXT,
    ovr INTEGER NOT NULL,
    traits_json TEXT DEFAULT '{}',
    summary TEXT,
    drafted_by TEXT,
    draft_round INTEGER,
    draft_pick INTEGER
);

-- Free agents pool
CREATE TABLE IF NOT EXISTS free_agents (
    player_id TEXT PRIMARY KEY,
    season INTEGER NOT NULL,
    FOREIGN KEY (player_id) REFERENCES players(player_id)
);

CREATE INDEX IF NOT EXISTS idx_rosters_team ON rosters(team_abbr, season, week);
CREATE INDEX IF NOT EXISTS idx_games_season_week ON games(season, week);
CREATE INDEX IF NOT EXISTS idx_schedule_season_week ON schedule(season, week);

-- Free Agent details (supplemental to players table)
CREATE TABLE IF NOT EXISTS free_agents_data (
    player_id TEXT PRIMARY KEY,
    previous_team TEXT,
    previous_aav INTEGER,
    market_value INTEGER,
    fa_type TEXT, -- UFA, RFA, ERFA
    status TEXT DEFAULT 'AVAILABLE',
    FOREIGN KEY (player_id) REFERENCES players(player_id)
);

-- Depth Charts
CREATE TABLE IF NOT EXISTS depth_charts (
    team_abbr TEXT,
    position TEXT,
    depth INTEGER,
    player_id TEXT,
    player_name TEXT,
    jersey_number INTEGER,
    PRIMARY KEY (team_abbr, position, depth)
);

-- Contracts
CREATE TABLE IF NOT EXISTS contracts (
    player_id TEXT PRIMARY KEY,
    salary INTEGER DEFAULT 0, -- Annual avg value
    years_left INTEGER DEFAULT 1,
    guaranteed INTEGER DEFAULT 0,
    FOREIGN KEY (player_id) REFERENCES players(player_id)
);

-- Calibration metadata with comprehensive versioning
CREATE TABLE IF NOT EXISTS calibration_meta (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    created_at TEXT NOT NULL,
    seasons_start INTEGER NOT NULL,
    seasons_end INTEGER NOT NULL,
    season_type TEXT DEFAULT 'REG',
    week_max INTEGER,
    config_hash TEXT NOT NULL,
    ratings_source TEXT,
    calibration_version TEXT DEFAULT '1.0'
);

-- Legacy table kept for backwards compatibility
CREATE TABLE IF NOT EXISTS calibration_version (
    id INTEGER PRIMARY KEY DEFAULT 1,
    season_start INTEGER,
    season_end INTEGER,
    config_hash TEXT,
    last_run TEXT
);

-- League-wide baseline rates and means by position
CREATE TABLE IF NOT EXISTS league_baselines (
    season_start INTEGER NOT NULL,
    season_end INTEGER NOT NULL,
    pos_group TEXT NOT NULL,
    bucket TEXT NOT NULL DEFAULT 'overall',
    metric TEXT NOT NULL,
    value_json TEXT NOT NULL,
    PRIMARY KEY (season_start, season_end, pos_group, bucket, metric)
);

-- Player posteriors from Empirical Bayes shrinkage
CREATE TABLE IF NOT EXISTS player_posteriors (
    player_id TEXT NOT NULL,
    season_start INTEGER NOT NULL,
    season_end INTEGER NOT NULL,
    metric TEXT NOT NULL,
    bucket TEXT NOT NULL DEFAULT 'overall',
    mean REAL NOT NULL,
    n INTEGER NOT NULL,
    last_updated TEXT NOT NULL,
    PRIMARY KEY (player_id, season_start, season_end, metric, bucket)
);

CREATE INDEX IF NOT EXISTS idx_posteriors_player ON player_posteriors(player_id);
CREATE INDEX IF NOT EXISTS idx_baselines_metric ON league_baselines(pos_group, metric);
"""

# ─────────────────────────────────────────────────────────────────────────────
# Save State CRUD
# ─────────────────────────────────────────────────────────────────────────────

def create_save(team_abbr: str, season: int, week: int = 1, db_path: Optional[str] = None) -> int:
    """Create a new save state."""
    with get_connection(db_path) as conn:
        cur = conn.execute(
            "INSERT INTO save_state (team_abbr, season, week) VALUES (?, ?, ?)",
            (team_abbr, season, week)
        )
        return cur.lastrowid

def get_save(save_id: int, db_path: Optional[str] = None) -> Optional[Dict]:
    """Get save state by ID."""
    with get_connection(db_path) as conn:
        row = conn.execute("SELECT * FROM save_state WHERE id = ?", (save_id,)).fetchone()
        return dict(row) if row else None

def get_latest_save(db_path: Optional[str] = None) -> Optional[Dict]:
    """Get the most recent save state."""
    with get_connection(db_path) as conn:
        row = conn.execute("SELECT * FROM save_state ORDER BY id DESC LIMIT 1").fetchone()
        return dict(row) if row else None

def update_save(save_id: int, season: int = None, week: int = None, phase: str = None, db_path: Optional[str] = None):
    """Update save state."""
    with get_connection(db_path) as conn:
        updates = []
        params = []
        if season is not None:
            updates.append("season = ?")
            params.append(season)
        if week is not None:
            updates.append("week = ?")
            params.append(week)
        if phase is not None:
            updates.append("phase = ?")
            params.append(phase)
        if updates:
            params.append(save_id)
            conn.execute(f"UPDATE save_state SET {', '.join(updates)} WHERE id = ?", params)

# ─────────────────────────────────────────────────────────────────────────────
# Players CRUD
# ─────────────────────────────────────────────────────────────────────────────

def upsert_player(player: Dict, db_path: Optional[str] = None):
    """Insert or update a player."""
    with get_connection(db_path) as conn:
        conn.execute("""
            INSERT INTO players (player_id, name, pos, height, weight, college, birth_date, status, years_exp)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(player_id) DO UPDATE SET
                name=excluded.name, pos=excluded.pos, height=excluded.height,
                weight=excluded.weight, college=excluded.college, status=excluded.status,
                years_exp=excluded.years_exp
        """, (
            player.get('player_id'), player.get('name'), player.get('pos'),
            player.get('height'), player.get('weight'), player.get('college'),
            player.get('birth_date'), player.get('status'), player.get('years_exp', 0)
        ))

def get_player(player_id: str, db_path: Optional[str] = None) -> Optional[Dict]:
    """Get player by ID."""
    with get_connection(db_path) as conn:
        row = conn.execute("SELECT * FROM players WHERE player_id = ?", (player_id,)).fetchone()
        return dict(row) if row else None

def search_players(name_query: str, db_path: Optional[str] = None) -> List[Dict]:
    """Search players by name."""
    with get_connection(db_path) as conn:
        rows = conn.execute(
            "SELECT * FROM players WHERE name LIKE ? LIMIT 50",
            (f"%{name_query}%",)
        ).fetchall()
        return [dict(r) for r in rows]

# ─────────────────────────────────────────────────────────────────────────────
# Rosters CRUD
# ─────────────────────────────────────────────────────────────────────────────

def add_to_roster(team_abbr: str, season: int, week: int, player_id: str, status: str = 'ACT', db_path: Optional[str] = None):
    """Add player to team roster."""
    with get_connection(db_path) as conn:
        conn.execute("""
            INSERT OR REPLACE INTO rosters (team_abbr, season, week, player_id, status)
            VALUES (?, ?, ?, ?, ?)
        """, (team_abbr, season, week, player_id, status))

def remove_from_roster(team_abbr: str, season: int, week: int, player_id: str, db_path: Optional[str] = None):
    """Remove player from team roster."""
    with get_connection(db_path) as conn:
        conn.execute("""
            DELETE FROM rosters WHERE team_abbr = ? AND season = ? AND week = ? AND player_id = ?
        """, (team_abbr, season, week, player_id))

def get_roster(team_abbr: str, season: int, week: int, db_path: Optional[str] = None) -> List[Dict]:
    """Get team roster with player details and ratings."""
    with get_connection(db_path) as conn:
        rows = conn.execute("""
            SELECT r.*, p.name, p.pos, p.height, p.weight, p.college, p.years_exp,
                   COALESCE(pr.ovr, 50) as ovr, pr.traits_json
            FROM rosters r
            JOIN players p ON r.player_id = p.player_id
            LEFT JOIN player_ratings pr ON r.player_id = pr.player_id
            WHERE r.team_abbr = ? AND r.season = ? AND r.week = ?
            ORDER BY 
                CASE p.pos 
                    WHEN 'QB' THEN 1 WHEN 'RB' THEN 2 WHEN 'WR' THEN 3 WHEN 'TE' THEN 4
                    WHEN 'OT' THEN 5 WHEN 'OG' THEN 6 WHEN 'C' THEN 7
                    WHEN 'DE' THEN 8 WHEN 'DT' THEN 9 WHEN 'LB' THEN 10
                    WHEN 'CB' THEN 11 WHEN 'S' THEN 12 WHEN 'K' THEN 13 WHEN 'P' THEN 14
                    ELSE 15 
                END,
                COALESCE(pr.ovr, 50) DESC
        """, (team_abbr, season, week)).fetchall()
        return [dict(r) for r in rows]

def copy_roster_to_week(team_abbr: str, season: int, from_week: int, to_week: int, db_path: Optional[str] = None):
    """Copy roster from one week to another."""
    with get_connection(db_path) as conn:
        conn.execute("""
            INSERT OR IGNORE INTO rosters (team_abbr, season, week, player_id, status, jersey_number)
            SELECT team_abbr, season, ?, player_id, status, jersey_number
            FROM rosters WHERE team_abbr = ? AND season = ? AND week = ?
        """, (to_week, team_abbr, season, from_week))

def get_all_teams(db_path: Optional[str] = None) -> List[str]:
    """Get all team abbreviations."""
    with get_connection(db_path) as conn:
        rows = conn.execute("SELECT DISTINCT team_abbr FROM rosters ORDER BY team_abbr").fetchall()
        return [r['team_abbr'] for r in rows]

# ─────────────────────────────────────────────────────────────────────────────
# Player Ratings CRUD
# ─────────────────────────────────────────────────────────────────────────────

def set_player_rating(player_id: str, ovr: int, traits: Dict = None, db_path: Optional[str] = None):
    """Set player rating."""
    with get_connection(db_path) as conn:
        conn.execute("""
            INSERT INTO player_ratings (player_id, ovr, traits_json)
            VALUES (?, ?, ?)
            ON CONFLICT(player_id) DO UPDATE SET ovr=excluded.ovr, traits_json=excluded.traits_json
        """, (player_id, ovr, json.dumps(traits or {})))

def get_player_rating(player_id: str, db_path: Optional[str] = None) -> Optional[Dict]:
    """Get player rating."""
    with get_connection(db_path) as conn:
        row = conn.execute("SELECT * FROM player_ratings WHERE player_id = ?", (player_id,)).fetchone()
        if row:
            result = dict(row)
            result['traits'] = json.loads(result.get('traits_json', '{}'))
            return result
        return None

# ─────────────────────────────────────────────────────────────────────────────
# Team Ratings CRUD
# ─────────────────────────────────────────────────────────────────────────────

def set_team_rating(team_abbr: str, season: int, week: int, elo_base: float = 1500.0, 
                    elo_roster: float = 0.0, wins: int = 0, losses: int = 0, ties: int = 0,
                    points_for: int = 0, points_against: int = 0, db_path: Optional[str] = None):
    """Set team rating for a specific week."""
    with get_connection(db_path) as conn:
        conn.execute("""
            INSERT INTO team_ratings (team_abbr, season, week, elo_base, elo_roster, wins, losses, ties, points_for, points_against)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(team_abbr, season, week) DO UPDATE SET
                elo_base=excluded.elo_base, elo_roster=excluded.elo_roster,
                wins=excluded.wins, losses=excluded.losses, ties=excluded.ties,
                points_for=excluded.points_for, points_against=excluded.points_against
        """, (team_abbr, season, week, elo_base, elo_roster, wins, losses, ties, points_for, points_against))

def get_team_rating(team_abbr: str, season: int, week: int, db_path: Optional[str] = None) -> Optional[Dict]:
    """Get team rating for specific week."""
    with get_connection(db_path) as conn:
        row = conn.execute("""
            SELECT * FROM team_ratings WHERE team_abbr = ? AND season = ? AND week = ?
        """, (team_abbr, season, week)).fetchone()
        return dict(row) if row else None

def get_standings(season: int, week: int, db_path: Optional[str] = None) -> List[Dict]:
    """Get standings sorted by wins, then point differential."""
    with get_connection(db_path) as conn:
        rows = conn.execute("""
            SELECT * FROM team_ratings 
            WHERE season = ? AND week = ?
            ORDER BY wins DESC, (points_for - points_against) DESC, points_for DESC
        """, (season, week)).fetchall()
        return [dict(r) for r in rows]

def get_latest_team_rating(team_abbr: str, season: int, db_path: Optional[str] = None) -> Optional[Dict]:
    """Get most recent team rating for the season."""
    with get_connection(db_path) as conn:
        row = conn.execute("""
            SELECT * FROM team_ratings WHERE team_abbr = ? AND season = ?
            ORDER BY week DESC LIMIT 1
        """, (team_abbr, season)).fetchone()
        return dict(row) if row else None

# ─────────────────────────────────────────────────────────────────────────────
# Transactions CRUD
# ─────────────────────────────────────────────────────────────────────────────

def log_transaction(tx_type: str, payload: Dict, db_path: Optional[str] = None) -> int:
    """Log a transaction."""
    with get_connection(db_path) as conn:
        cur = conn.execute(
            "INSERT INTO transactions (type, payload_json) VALUES (?, ?)",
            (tx_type, json.dumps(payload))
        )
        return cur.lastrowid

def get_transactions(limit: int = 50, db_path: Optional[str] = None) -> List[Dict]:
    """Get recent transactions."""
    with get_connection(db_path) as conn:
        rows = conn.execute(
            "SELECT * FROM transactions ORDER BY id DESC LIMIT ?", (limit,)
        ).fetchall()
        result = []
        for r in rows:
            d = dict(r)
            d['payload'] = json.loads(d.get('payload_json', '{}'))
            result.append(d)
        return result

# ─────────────────────────────────────────────────────────────────────────────
# Games CRUD
# ─────────────────────────────────────────────────────────────────────────────

def add_game_result(season: int, week: int, home_team: str, away_team: str, 
                    home_pts: int, away_pts: int, box: Dict = None, db_path: Optional[str] = None):
    """Add or update game result."""
    with get_connection(db_path) as conn:
        conn.execute("""
            INSERT INTO games (season, week, home_team, away_team, home_pts, away_pts, box_json, simulated)
            VALUES (?, ?, ?, ?, ?, ?, ?, 1)
            ON CONFLICT(season, week, home_team, away_team) DO UPDATE SET
                home_pts=excluded.home_pts, away_pts=excluded.away_pts, 
                box_json=excluded.box_json, simulated=1
        """, (season, week, home_team, away_team, home_pts, away_pts, json.dumps(box or {})))

def get_games_for_week(season: int, week: int, db_path: Optional[str] = None) -> List[Dict]:
    """Get all games for a week."""
    with get_connection(db_path) as conn:
        rows = conn.execute("""
            SELECT * FROM games WHERE season = ? AND week = ? ORDER BY id
        """, (season, week)).fetchall()
        return [dict(r) for r in rows]

def get_team_games(team_abbr: str, season: int, db_path: Optional[str] = None) -> List[Dict]:
    """Get all games for a team in a season."""
    with get_connection(db_path) as conn:
        rows = conn.execute("""
            SELECT * FROM games 
            WHERE season = ? AND (home_team = ? OR away_team = ?)
            ORDER BY week
        """, (season, team_abbr, team_abbr)).fetchall()
        return [dict(r) for r in rows]

# ─────────────────────────────────────────────────────────────────────────────
# Schedule CRUD
# ─────────────────────────────────────────────────────────────────────────────

def add_schedule_game(season: int, week: int, home_team: str, away_team: str, 
                      game_type: str = 'REG', db_path: Optional[str] = None):
    """Add a scheduled game."""
    with get_connection(db_path) as conn:
        conn.execute("""
            INSERT OR IGNORE INTO schedule (season, week, home_team, away_team, game_type)
            VALUES (?, ?, ?, ?, ?)
        """, (season, week, home_team, away_team, game_type))

def get_schedule_for_week(season: int, week: int, db_path: Optional[str] = None) -> List[Dict]:
    """Get scheduled games for a week."""
    with get_connection(db_path) as conn:
        rows = conn.execute("""
            SELECT * FROM schedule WHERE season = ? AND week = ? ORDER BY id
        """, (season, week)).fetchall()
        return [dict(r) for r in rows]

def get_team_schedule(team_abbr: str, season: int, db_path: Optional[str] = None) -> List[Dict]:
    """Get team's schedule for the season."""
    with get_connection(db_path) as conn:
        rows = conn.execute("""
            SELECT s.*, g.home_pts, g.away_pts, g.simulated
            FROM schedule s
            LEFT JOIN games g ON s.season = g.season AND s.week = g.week 
                AND s.home_team = g.home_team AND s.away_team = g.away_team
            WHERE s.season = ? AND (s.home_team = ? OR s.away_team = ?)
            ORDER BY s.week
        """, (season, team_abbr, team_abbr)).fetchall()
        return [dict(r) for r in rows]

# ─────────────────────────────────────────────────────────────────────────────
# Free Agents CRUD
# ─────────────────────────────────────────────────────────────────────────────

def add_free_agent(player_id: str, season: int, db_path: Optional[str] = None):
    """Add player to free agent pool."""
    with get_connection(db_path) as conn:
        conn.execute("""
            INSERT OR REPLACE INTO free_agents (player_id, season) VALUES (?, ?)
        """, (player_id, season))

def remove_free_agent(player_id: str, db_path: Optional[str] = None):
    """Remove player from free agent pool."""
    with get_connection(db_path) as conn:
        conn.execute("DELETE FROM free_agents WHERE player_id = ?", (player_id,))

def get_free_agents(season: int, position: str = None, limit: int = 100, db_path: Optional[str] = None) -> List[Dict]:
    """Get available free agents with ratings."""
    with get_connection(db_path) as conn:
        query = """
            SELECT fa.*, p.name, p.pos, p.height, p.weight, p.college, p.years_exp,
                   COALESCE(pr.ovr, 50) as ovr, pr.traits_json
            FROM free_agents fa
            JOIN players p ON fa.player_id = p.player_id
            LEFT JOIN player_ratings pr ON fa.player_id = pr.player_id
            WHERE fa.season = ?
        """
        params = [season]
        if position:
            query += " AND p.pos = ?"
            params.append(position)
        query += " ORDER BY COALESCE(pr.ovr, 50) DESC LIMIT ?"
        params.append(limit)
        rows = conn.execute(query, params).fetchall()
        return [dict(r) for r in rows]

# ─────────────────────────────────────────────────────────────────────────────
# Draft Prospects CRUD
# ─────────────────────────────────────────────────────────────────────────────

def add_draft_prospect(season: int, name: str, pos: str, college: str, ovr: int,
                       traits: Dict = None, summary: str = None, db_path: Optional[str] = None) -> int:
    """Add a draft prospect."""
    with get_connection(db_path) as conn:
        cur = conn.execute("""
            INSERT INTO draft_prospects (season, name, pos, college, ovr, traits_json, summary)
            VALUES (?, ?, ?, ?, ?, ?, ?)
        """, (season, name, pos, college, ovr, json.dumps(traits or {}), summary))
        return cur.lastrowid

def get_available_prospects(season: int, db_path: Optional[str] = None) -> List[Dict]:
    """Get undrafted prospects."""
    with get_connection(db_path) as conn:
        rows = conn.execute("""
            SELECT * FROM draft_prospects 
            WHERE season = ? AND drafted_by IS NULL
            ORDER BY ovr DESC
        """, (season,)).fetchall()
        result = []
        for r in rows:
            d = dict(r)
            d['traits'] = json.loads(d.get('traits_json', '{}'))
            result.append(d)
        return result

def draft_prospect(prospect_id: int, team_abbr: str, round_num: int, pick_num: int, db_path: Optional[str] = None):
    """Mark prospect as drafted."""
    with get_connection(db_path) as conn:
        conn.execute("""
            UPDATE draft_prospects SET drafted_by = ?, draft_round = ?, draft_pick = ?
            WHERE id = ?
        """, (team_abbr, round_num, pick_num, prospect_id))

def get_draft_results(season: int, db_path: Optional[str] = None) -> List[Dict]:
    """Get draft results."""
    with get_connection(db_path) as conn:
        rows = conn.execute("""
            SELECT * FROM draft_prospects 
            WHERE season = ? AND drafted_by IS NOT NULL
            ORDER BY draft_round, draft_pick
        """, (season,)).fetchall()
        return [dict(r) for r in rows]

# ─────────────────────────────────────────────────────────────────────────────
# Calibration CRUD
# ─────────────────────────────────────────────────────────────────────────────

def get_calibration_version(db_path: Optional[str] = None) -> Optional[Dict]:
    """Get current calibration version info."""
    with get_connection(db_path) as conn:
        row = conn.execute("SELECT * FROM calibration_version WHERE id = 1").fetchone()
        return dict(row) if row else None

def set_calibration_version(season_start: int, season_end: int, config_hash: str, db_path: Optional[str] = None):
    """Set calibration version (upsert)."""
    from datetime import datetime
    with get_connection(db_path) as conn:
        conn.execute("""
            INSERT INTO calibration_version (id, season_start, season_end, config_hash, last_run)
            VALUES (1, ?, ?, ?, ?)
            ON CONFLICT(id) DO UPDATE SET
                season_start=excluded.season_start, season_end=excluded.season_end,
                config_hash=excluded.config_hash, last_run=excluded.last_run
        """, (season_start, season_end, config_hash, datetime.now().isoformat()))

def upsert_league_baseline(season_start: int, season_end: int, pos_group: str, 
                           metric: str, value: Dict, bucket: str = 'overall', 
                           db_path: Optional[str] = None):
    """Insert or update a league baseline."""
    with get_connection(db_path) as conn:
        conn.execute("""
            INSERT INTO league_baselines (season_start, season_end, pos_group, bucket, metric, value_json)
            VALUES (?, ?, ?, ?, ?, ?)
            ON CONFLICT(season_start, season_end, pos_group, bucket, metric) DO UPDATE SET
                value_json=excluded.value_json
        """, (season_start, season_end, pos_group, bucket, metric, json.dumps(value)))

def get_league_baseline(season_start: int, season_end: int, pos_group: str, 
                        metric: str, bucket: str = 'overall', 
                        db_path: Optional[str] = None) -> Optional[Dict]:
    """Get a specific league baseline."""
    with get_connection(db_path) as conn:
        row = conn.execute("""
            SELECT * FROM league_baselines 
            WHERE season_start = ? AND season_end = ? AND pos_group = ? AND bucket = ? AND metric = ?
        """, (season_start, season_end, pos_group, bucket, metric)).fetchone()
        if row:
            result = dict(row)
            result['value'] = json.loads(result.get('value_json', '{}'))
            return result
        return None

def get_all_league_baselines(season_start: int, season_end: int, 
                             db_path: Optional[str] = None) -> List[Dict]:
    """Get all league baselines for a season range."""
    with get_connection(db_path) as conn:
        rows = conn.execute("""
            SELECT * FROM league_baselines WHERE season_start = ? AND season_end = ?
        """, (season_start, season_end)).fetchall()
        result = []
        for r in rows:
            d = dict(r)
            d['value'] = json.loads(d.get('value_json', '{}'))
            result.append(d)
        return result

def upsert_player_posterior(player_id: str, season_start: int, season_end: int,
                            metric: str, mean: float, n: int, 
                            bucket: str = 'overall', db_path: Optional[str] = None):
    """Insert or update a player posterior estimate."""
    from datetime import datetime
    with get_connection(db_path) as conn:
        conn.execute("""
            INSERT INTO player_posteriors (player_id, season_start, season_end, metric, bucket, mean, n, last_updated)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(player_id, season_start, season_end, metric, bucket) DO UPDATE SET
                mean=excluded.mean, n=excluded.n, last_updated=excluded.last_updated
        """, (player_id, season_start, season_end, metric, bucket, mean, n, datetime.now().isoformat()))

def get_player_posterior(player_id: str, season_start: int, season_end: int,
                         metric: str, bucket: str = 'overall',
                         db_path: Optional[str] = None) -> Optional[Dict]:
    """Get a player's posterior estimate for a metric."""
    with get_connection(db_path) as conn:
        row = conn.execute("""
            SELECT * FROM player_posteriors
            WHERE player_id = ? AND season_start = ? AND season_end = ? AND metric = ? AND bucket = ?
        """, (player_id, season_start, season_end, metric, bucket)).fetchone()
        return dict(row) if row else None

def get_player_posteriors(player_id: str, season_start: int, season_end: int,
                          db_path: Optional[str] = None) -> List[Dict]:
    """Get all posteriors for a player."""
    with get_connection(db_path) as conn:
        rows = conn.execute("""
            SELECT * FROM player_posteriors
            WHERE player_id = ? AND season_start = ? AND season_end = ?
        """, (player_id, season_start, season_end)).fetchall()
        return [dict(r) for r in rows]


# ─────────────────────────────────────────────────────────────────────────────
# Calibration Meta CRUD
# ─────────────────────────────────────────────────────────────────────────────

def insert_calibration_meta(
    seasons_start: int,
    seasons_end: int,
    config_hash: str,
    season_type: str = 'REG',
    week_max: int = None,
    ratings_source: str = None,
    calibration_version: str = '1.0',
    db_path: Optional[str] = None
) -> int:
    """Insert a new calibration meta record."""
    from datetime import datetime
    with get_connection(db_path) as conn:
        cur = conn.execute("""
            INSERT INTO calibration_meta 
            (created_at, seasons_start, seasons_end, season_type, week_max, config_hash, ratings_source, calibration_version)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """, (datetime.now().isoformat(), seasons_start, seasons_end, season_type, 
              week_max, config_hash, ratings_source, calibration_version))
        return cur.lastrowid


def get_latest_calibration_meta(db_path: Optional[str] = None) -> Optional[Dict]:
    """Get the most recent calibration meta record."""
    with get_connection(db_path) as conn:
        try:
            row = conn.execute("""
                SELECT * FROM calibration_meta ORDER BY id DESC LIMIT 1
            """).fetchone()
            return dict(row) if row else None
        except Exception:
            # Table may not exist in older databases
            return None


def check_calibration_stale(
    seasons_start: int,
    seasons_end: int,
    config_hash: str,
    season_type: str = 'REG',
    week_max: int = None,
    db_path: Optional[str] = None
) -> Dict:
    """
    Check if current calibration is stale.
    
    Returns dict with:
        - is_stale: bool
        - reason: str or None
        - current: latest calibration meta or None
    """
    latest = get_latest_calibration_meta(db_path)
    
    if not latest:
        return {'is_stale': True, 'reason': 'no_calibration', 'current': None}
    
    if latest.get('seasons_start') != seasons_start:
        return {'is_stale': True, 'reason': 'season_start_mismatch', 'current': latest}
    
    if latest.get('seasons_end') != seasons_end:
        return {'is_stale': True, 'reason': 'season_end_mismatch', 'current': latest}
    
    if latest.get('season_type') != season_type:
        return {'is_stale': True, 'reason': 'season_type_mismatch', 'current': latest}
    
    if latest.get('week_max') != week_max:
        return {'is_stale': True, 'reason': 'week_max_mismatch', 'current': latest}
    
    if latest.get('config_hash') != config_hash:
        return {'is_stale': True, 'reason': 'config_changed', 'current': latest}
    
    return {'is_stale': False, 'reason': None, 'current': latest}
