
from engine import db, ratings
import time

def regenerate():
    print("Starting manual regeneration...")
    
    with db.get_connection() as conn:
        players = conn.execute("SELECT player_id, pos, years_exp FROM players").fetchall()
        total = len(players)
        print(f"Found {total} players.")
        
        count = 0
        updates = []
        for i, p in enumerate(players):
            # Check roster status
            is_starter = ratings.check_if_rostered(p['player_id'])
            
            # Generate new rating
            ovr, traits = ratings.generate_player_rating(p['pos'], p['years_exp'], is_starter)
            
            # Prepare update
            import json
            traits_json = json.dumps(traits)
            updates.append((ovr, traits_json, p['player_id']))
            
            count += 1
            if count % 100 == 0:
                print(f"Processed {count}/{total}...")
                
        print("Executing bulk update...")
        conn.executemany("INSERT OR REPLACE INTO player_ratings (player_id, ovr, traits_json) VALUES (?, ?, ?)", 
                         [(u[2], u[0], u[1]) for u in updates])
        conn.commit()
        print("Update committed.")

if __name__ == "__main__":
    regenerate()
