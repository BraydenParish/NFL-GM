"""
Ingest Free Agents from CSV.
"""
import csv
import re
from pathlib import Path
from engine import db

def parse_money(money_str: str) -> int:
    """Convert money string (e.g. '$27,500,000') to integer."""
    if not money_str:
        return 0
    clean = re.sub(r'[^\d]', '', money_str)
    try:
        return int(clean)
    except ValueError:
        return 0

def ingest_free_agents(csv_path: str, season: int = 2025):
    """Parse free agents CSV and populate database."""
    count = 0
    
    # First get all current players to link IDs
    conn_path = db.DB_PATH
    
    with open(csv_path, 'r', encoding='utf-8-sig') as f:
        reader = csv.DictReader(f)
        for row in reader:
            name = row.get('Player')
            if not name:
                continue
                
            # Try to find player in our DB first
            # Ideally we match by name + position to get existing ID
            # For now, we'll search by name
            matches = db.search_players(name)
            player_id = None
            
            if matches:
                # Simple name matching for now. In real scenario, check team/pos history
                player_id = matches[0]['player_id']
            else:
                # Create a placeholder ID if they don't exist (e.g. FA only)
                # Format: FA-{name_slug}
                slug = re.sub(r'[^a-zA-Z]', '', name).upper()[:8]
                player_id = f"FA25-{slug}-{count}"
                
                # Also create the base player record if missing
                player_data = {
                    'player_id': player_id,
                    'name': name,
                    'pos': row.get('Position', 'UNK'),
                    'age': row.get('Age', 0),
                    'years_exp': int(row.get('YOE', 0)) if row.get('YOE') else 0,
                    'status': 'FA'
                }
                db.upsert_player(player_data)

            # Insert into free_agents table (the simple pool table)
            db.add_free_agent(player_id, season)
            
            # Insert extended data using raw SQL since helper might be missing for new table
            # Or assume we update db.py to include 'add_free_agent_details' later
            # For now, let's use direct connection for the new table
            with db.get_connection() as conn:
                conn.execute("""
                    INSERT OR REPLACE INTO free_agents_data 
                    (player_id, previous_team, previous_aav, market_value, fa_type, status)
                    VALUES (?, ?, ?, ?, ?, 'AVAILABLE')
                """, (
                    player_id,
                    row.get('Previous Team'),
                    parse_money(row.get('Previous AAV')),
                    parse_money(row.get('Market Value')),
                    row.get('Type')
                ))
            
            count += 1
            
    print(f"Imported {count} free agents for {season} season.")

if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("csv", help="Path to free agents CSV")
    parser.add_argument("--season", type=int, default=2025, help="Season year")
    args = parser.parse_args()
    
    ingest_free_agents(args.csv, args.season)
