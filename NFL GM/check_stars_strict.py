
from engine import db

def check_stars():
    print("Verifying Roster Data...")
    
    with db.get_connection() as conn:
        # Check Myles Garrett
        garrett = conn.execute("""
            SELECT p.name, r.team_abbr, pr.ovr 
            FROM rosters r
            JOIN players p ON r.player_id = p.player_id
            JOIN player_ratings pr ON r.player_id = pr.player_id
            WHERE p.name LIKE 'Myles Garrett'
        """).fetchone()
        
        # Check Kyler Murray
        kyler = conn.execute("""
            SELECT p.name, r.team_abbr, pr.ovr 
            FROM rosters r
            JOIN players p ON r.player_id = p.player_id
            JOIN player_ratings pr ON r.player_id = pr.player_id
            WHERE p.name LIKE 'Kyler Murray'
        """).fetchone()

        # Check for Zappe (should be gone or on specific team if in CSV)
        zappe = conn.execute("""
            SELECT p.name, r.team_abbr, pr.ovr 
            FROM rosters r
            JOIN players p ON r.player_id = p.player_id
            JOIN player_ratings pr ON r.player_id = pr.player_id
            WHERE p.name LIKE 'Bailey Zappe'
        """).fetchone()
        
        print(f"Myles Garrett: {garrett['team_abbr'] if garrett else 'MISSING'} ({garrett['ovr'] if garrett else 'N/A'})")
        print(f"Kyler Murray:  {kyler['team_abbr'] if kyler else 'MISSING'} ({kyler['ovr'] if kyler else 'N/A'})")
        print(f"Bailey Zappe:  {zappe['team_abbr'] if zappe else 'NOT ON ROSTER'} ({zappe['ovr'] if zappe else 'N/A'})")

        # Roster Counts
        counts = conn.execute("SELECT team_abbr, COUNT(*) as c FROM rosters GROUP BY team_abbr").fetchall()
        print("\nRoster Counts:")
        for c in counts[:5]:
            print(f"{c['team_abbr']}: {c['c']}")

if __name__ == "__main__":
    check_stars()
