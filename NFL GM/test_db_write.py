
from engine import db, ratings

def test_write():
    print("Manually updating Zappe...")
    with db.get_connection() as conn:
        # Find Zappe ID
        row = conn.execute("SELECT player_id FROM players WHERE name LIKE '%Zappe%'").fetchone()
        if row:
            pid = row['player_id']
            print(f"Found Zappe ID: {pid}")
            # Manual update
            db.set_player_rating(pid, 60, {'speed': 70}, None)
            print("Update called.")
            
    print("Checking result...")
    with db.get_connection() as conn:
        row = conn.execute("SELECT ovr FROM player_ratings WHERE player_id = ?", (pid,)).fetchone()
        print(f"New OVR: {row['ovr']}")

if __name__ == "__main__":
    test_write()
