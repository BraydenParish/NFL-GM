"""Apply Madden ratings from cache file to database."""
import json
from engine import madden_ratings, db

def main():
    # Load cache
    cache_path = madden_ratings.get_madden_ratings_cache_path()
    print(f"Loading from: {cache_path}")
    
    if not cache_path.exists():
        print("No cache file found!")
        return
    
    with open(cache_path, 'r') as f:
        ratings = json.load(f)
    
    print(f"Loaded {len(ratings)} players from cache")
    
    # Apply ratings
    def progress(msg, pct):
        print(f"[{pct*100:.0f}%] {msg}")
    
    result = madden_ratings.apply_madden_ratings(ratings, on_progress=progress)
    
    print(f"\n=== RESULTS ===")
    print(f"Matched: {result['matched']}")
    print(f"Unmatched: {result['unmatched']}")
    
    if result['unmatched_players']:
        print(f"\nSample unmatched players:")
        for p in result['unmatched_players'][:10]:
            print(f"  - {p}")

if __name__ == "__main__":
    main()
