
from engine import db

def check_zappe():
    print("Checking Bailey Zappe rating...")
    with db.get_connection() as conn:
        # Check Zappe
        rows = conn.execute("SELECT p.name, pr.ovr, pr.traits_json FROM players p JOIN player_ratings pr ON p.player_id = pr.player_id WHERE p.name LIKE '%Zappe%'").fetchall()
        for row in rows:
            print(f"Player: {row['name']}, OVR: {row['ovr']}")
            print(f"Traits: {row['traits_json']}")

if __name__ == "__main__":
    check_zappe()
