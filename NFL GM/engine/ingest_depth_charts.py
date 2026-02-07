"""
Ingest Depth Charts from CSV.
"""
import csv
import re
from engine import db, madden_ratings

def normalize_name(name: str) -> str:
    """Normalize name for matching (e.g. 'Harrison Jr. Marvin' -> 'Marvin Harrison Jr')."""
    if ',' in name:
        parts = name.split(',')
        if len(parts) >= 2:
            return f"{parts[1].strip()} {parts[0].strip()}"
            
    # Heuristic for "Last First Suffix" format seen in CSV like "Harrison Jr. Marvin"
    # This is tricky without more data, but let's try to handle standard "Last, First" if present
    # The sample showed "Harrison Jr. Marvin 24/1"
    
    # Remove the encoded contract info at the end (e.g. " 24/1" or " U/FA")
    name = re.sub(r'\s+\d+/\d+', '', name)
    name = re.sub(r'\s+[A-Z][a-z]?/\w+', '', name) 
    
    # Check if it looks like "Last Suffix First" or "Last First"
    # Ideally we use the fuzzy matcher
    return name.strip()

def ingest_depth_charts(csv_path: str):
    """Parse depth charts CSV and populate database."""
    count = 0
    
    with open(csv_path, 'r', encoding='utf-8-sig') as f:
        reader = csv.DictReader(f)
        for row in reader:
            team_abbr = row.get('team')
            if not team_abbr or team_abbr == 'Team': # Header row repeat check
                continue
                
            # Map ARZ -> ARI, WSH -> WAS if needed
            if team_abbr == 'ARZ': team_abbr = 'ARI'
            if team_abbr == 'WSH': team_abbr = 'WAS'
            
            position = row.get('position')
            depth = int(row.get('depth'))
            
            raw_name = row.get('player_name')
            jersey = row.get('jersey')
            
            if not raw_name:
                continue
                
            # Clean name
            # "Harrison Jr. Marvin 24/1" -> "Marvin Harrison Jr" is hard
            # Let's try simple matching first. 
            # Actually, the CSV sample has "ARZ,LWR,1,18,Harrison Jr. Marvin 24/1,80"
            # It seems to be "Last [Suffix] First [Contract Info]"
            
            # Let's rely on matching logic.
            # Strategy: Search DB for players on this team.
            
            # Extract jersey if possible?
            
            # Let's try to fuzzy match against current roster for that team
            player_id = None
            
            # Try to match by jersey number if valid and unique on team?
            # Or just name matching.
            
            # Simple cleanup for now: remove numbers/contract info
            clean_name_part = re.sub(r'\s+[\d\w]+/[\w\d]+.*$', '', raw_name).strip()
            
            # "Harrison Jr. Marvin" -> "Marvin Harrison Jr" logic?
            # Split by space
            parts = clean_name_part.split()
            if len(parts) >= 2:
                # Naive reverse: "Marvin Harrison Jr."
                # But "Wilson Michael" -> "Michael Wilson"
                # "Jones Zay" -> "Zay Jones"
                # "St. Brown Amon-Ra" -> "Amon-Ra St. Brown"?
                pass
                
            # Use specific matcher
            player_id = madden_ratings.match_player_by_name(clean_name_part, position, team_abbr)
            
            # Also try swapping first/last names if no match
            if not player_id and len(parts) >= 2:
                swapped = f"{parts[-1]} {' '.join(parts[:-1])}"
                player_id = madden_ratings.match_player_by_name(swapped, position, team_abbr)

            if player_id:
                with db.get_connection() as conn:
                    conn.execute("""
                        INSERT INTO depth_charts (team_abbr, position, depth, player_id, player_name, jersey_number)
                        VALUES (?, ?, ?, ?, ?, ?)
                        ON CONFLICT(team_abbr, position, depth) DO UPDATE SET
                            player_id=excluded.player_id, 
                            player_name=excluded.player_name,
                            jersey_number=excluded.jersey_number
                    """, (team_abbr, position, depth, player_id, clean_name_part, jersey))
                count += 1
            else:
                # print(f"Unmatched: {clean_name_part} ({team_abbr})")
                pass
            
    print(f"Imported {count} depth chart entries.")

if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("csv", help="Path to depth_charts.csv")
    args = parser.parse_args()
    
    ingest_depth_charts(args.csv)
