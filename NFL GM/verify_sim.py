"""
Verify simulation engine upgrades.
"""
from engine import sim, db, ratings, transactions

def verify():
    # Ensure team ratings are initialized
    print("Initializing ratings...")
    ratings.initialize_all_team_ratings(2025, 1)
    
    print("\nSimulating KC vs CHI (2025 Week 1)...")
    # Using week 1
    res = sim.simulate_game('KC', 'CHI', 2025, 1)
    
    print("\n--- Game Result ---")
    print(f"{res['home_team']} vs {res['away_team']}")
    print(f"Score: {res['home_pts']} - {res['away_pts']}")
    print(f"Win Prob (Home): {res['home_win_prob']}")
    print(f"OGR Diff: {res['ogr_diff']}")
    print("\nStats:")
    stats = res['box'].get('stats', {})
    for team, s in stats.items():
        print(f"{team}: {s['total_yds']} yds ({s['pass_yds']} Pass, {s['rush_yds']} Rush)")

    # Verify Cap
    cap_kc = transactions.get_salary_cap_usage('KC', 2025, 1)
    print(f"\nKC Cap Usage: ${cap_kc:,}")

if __name__ == "__main__":
    verify()
