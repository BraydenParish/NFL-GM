"""Import full Madden 26 ratings from CSV."""
from engine import madden_ratings

def main():
    csv_path = "ratings.csv"
    print(f"Importing ratings from {csv_path}...")
    
    def progress(msg, pct):
        print(f"[{pct*100:.0f}%] {msg}")
        
    stats = madden_ratings.ingest_csv_ratings(csv_path, on_progress=progress)
    
    print("\n=== IMPORT COMPLETE ===")
    print(f"Matched Players: {stats['matched']}")
    print(f"Unmatched Players: {stats['unmatched']}")
    
    if stats['unmatched'] > 0:
        print("\nSample unmatched:")
        for p in stats['unmatched_players'][:20]:
            print(f" - {p}")

if __name__ == "__main__":
    main()
