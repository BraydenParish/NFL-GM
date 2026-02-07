"""
Contract management and synthetic generation.
"""
import random
from typing import Dict, List, Optional
from engine import db

def estimate_salary(ovr: int, position: str) -> int:
    """Estimate salary based on OVR and position."""
    # Base tiers
    if ovr >= 95: base = 30_000_000
    elif ovr >= 90: base = 20_000_000
    elif ovr >= 85: base = 12_000_000
    elif ovr >= 80: base = 7_000_000
    elif ovr >= 75: base = 4_000_000
    elif ovr >= 70: base = 2_000_000
    else: base = 850_000
    
    # Position multipliers (QB premium)
    mult = 1.0
    if position == 'QB': mult = 1.4
    if position in ['DE', 'OT', 'WR']: mult = 1.2
    if position in ['RB', 'S', 'TE']: mult = 0.8
    if position in ['K', 'P', 'LS']: mult = 0.5
    
    salary = int(base * mult * random.uniform(0.9, 1.1))
    return round(salary, -4) # Round to nearest 10k

def generate_synthetic_contracts(db_path: Optional[str] = None):
    """Generate contracts for all players without one."""
    print("Generating synthetic contracts...")
    with db.get_connection(db_path) as conn:
        # Get all players
        players = conn.execute("""
            SELECT p.player_id, p.pos, COALESCE(pr.ovr, 70) as ovr
            FROM players p
            LEFT JOIN player_ratings pr ON p.player_id = pr.player_id
            WHERE p.player_id NOT IN (SELECT player_id FROM contracts)
        """).fetchall()
        
        count = 0
        for p in players:
            salary = estimate_salary(p['ovr'], p['pos'])
            years = random.choices([1, 2, 3, 4], weights=[40, 30, 20, 10])[0]
            guaranteed = int(salary * years * random.uniform(0.3, 0.7))
            
            conn.execute("""
                INSERT INTO contracts (player_id, salary, years_left, guaranteed)
                VALUES (?, ?, ?, ?)
            """, (p['player_id'], salary, years, guaranteed))
            count += 1
            
    print(f"Generated {count} contracts.")

if __name__ == "__main__":
    generate_synthetic_contracts()
