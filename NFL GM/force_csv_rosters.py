
import csv
import sqlite3
import hashlib
from engine import db, ratings

# Map CSV Team Names to DB Abbreviations
TEAM_MAP = {
    "Arizona Cardinals": "ARI", "Atlanta Falcons": "ATL", "Baltimore Ravens": "BAL",
    "Buffalo Bills": "BUF", "Carolina Panthers": "CAR", "Chicago Bears": "CHI",
    "Cincinnati Bengals": "CIN", "Cleveland Browns": "CLE", "Dallas Cowboys": "DAL",
    "Denver Broncos": "DEN", "Detroit Lions": "DET", "Green Bay Packers": "GB",
    "Houston Texans": "HOU", "Indianapolis Colts": "IND", "Jacksonville Jaguars": "JAX",
    "Kansas City Chiefs": "KC", "Las Vegas Raiders": "LV", "Los Angeles Chargers": "LAC",
    "Los Angeles Rams": "LA", "Miami Dolphins": "MIA", "Minnesota Vikings": "MIN",
    "New England Patriots": "NE", "New Orleans Saints": "NO", "New York Giants": "NYG",
    "New York Jets": "NYJ", "Philadelphia Eagles": "PHI", "Pittsburgh Steelers": "PIT",
    "San Francisco 49ers": "SF", "Seattle Seahawks": "SEA", "Tampa Bay Buccaneers": "TB",
    "Tennessee Titans": "TEN", "Washington Commanders": "WAS",
    # Variations commonly found in Madden CSVs
    "NY Jets": "NYJ", "NY Giants": "NYG", "LA Rams": "LA", "LA Chargers": "LAC"
}

def normalize_name(name):
    return name.lower().replace('.', '').replace("'", '').replace('-', '').strip()

def main():
    print("=== STRICT ROSTER ENFORCEMENT STARTING ===")
    
    csv_path = "ratings.csv"
    season = 2025
    
    with db.get_connection() as conn:
        # 1. Wipe existing rosters and ratings
        print("Wiping 'rosters' and 'player_ratings' tables...")
        conn.execute("DELETE FROM rosters")
        conn.execute("DELETE FROM player_ratings")
        
        # 2. Read CSV
        print(f"Reading {csv_path}...")
        with open(csv_path, 'r', encoding='utf-8-sig') as f:
            reader = csv.DictReader(f)
            rows = list(reader)
            
        print(f"Found {len(rows)} players in CSV.")
        
        # 3. Process each player
        matched_count = 0
        created_count = 0
        
        for row in rows:
            name = row['Name']
            team_name = row['Team']
            pos = row['Position']
            try:
                ovr = int(row['OVR'])
            except ValueError:
                # Skip invalid rows
                print(f"Skipping row with invalid OVR: {name}")
                continue
            
            # Safe parsing for traits
            try:
                traits = {
                    'speed': int(row.get('SPD', 0)),
                    'strength': int(row.get('STR', 0)),
                    'agility': int(row.get('AGI', 0)),
                    'cod': int(row.get('COD', 0)),
                    'injury': int(row.get('INJ', 0)),
                    'awareness': int(row.get('AWR', 0))
                }
            except:
                traits = {}

            team_abbr = TEAM_MAP.get(team_name)
            if not team_abbr:
                print(f"Warning: Unknown team '{team_name}' for {name}")
                continue
                
            # Find player ID
            norm_name = normalize_name(name)
            
            # Try approximate match in players table
            # We want to link to existing nflverse IDs if possible for metadata (height, img, etc)
            curr = conn.execute("""
                SELECT player_id, pos FROM players 
                WHERE LOWER(REPLACE(REPLACE(REPLACE(name, '.', ''), "'", ''), '-', '')) = ?
            """, (norm_name,)).fetchone()
            
            if curr:
                player_id = curr['player_id']
                matched_count += 1
                # Update position if needed
                if curr['pos'] != pos:
                    conn.execute("UPDATE players SET pos = ? WHERE player_id = ?", (pos, player_id))
            else:
                # Create new player
                # Generate a stable ID hash
                hash_obj = hashlib.md5(f"{name}{pos}".encode())
                player_id = f"CSV-{hash_obj.hexdigest()[:10]}"
                
                conn.execute("""
                    INSERT INTO players (player_id, name, pos, years_exp)
                    VALUES (?, ?, ?, ?)
                """, (player_id, name, pos, 0))
                created_count += 1
            
            # Insert into Roster
            conn.execute("""
                INSERT INTO rosters (team_abbr, season, week, player_id)
                VALUES (?, ?, ?, ?)
            """, (team_abbr, season, 1, player_id))
            
            # Insert Rating (Handle duplicates with REPLACE)
            import json
            conn.execute("""
                INSERT OR REPLACE INTO player_ratings (player_id, ovr, traits_json)
                VALUES (?, ?, ?)
            """, (player_id, ovr, json.dumps(traits)))
            
        print(f"Processing complete.")
        print(f"Matched existing DB players: {matched_count}")
        print(f"Created new CSV players: {created_count}")
        print("Committing changes...")
        conn.commit()
        
    # 4. Refresh Team OVRs
    print("Recalculating Team OVRs...")
    ratings.initialize_all_team_ratings(season, 1)
    
    print("=== STRICT ROSTER ENFORCEMENT COMPLETE ===")

if __name__ == "__main__":
    main()
