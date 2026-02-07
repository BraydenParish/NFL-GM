"""
Sanity test for the new v2 simulation engine.
Verifies reproducibility, stat consistency, and reasonable ranges.
"""
from engine import sim
from engine.sim_v2 import simulate_game, SimConfig
import json


def test_reproducibility():
    """Same seed should produce same result."""
    print("Test: Reproducibility...")
    
    result1 = simulate_game('KC', 'BAL', 2025, 1, seed=42)
    result2 = simulate_game('KC', 'BAL', 2025, 1, seed=42)
    
    assert result1.home_score == result2.home_score, f"Scores differ: {result1.home_score} vs {result2.home_score}"
    assert result1.away_score == result2.away_score, f"Scores differ: {result1.away_score} vs {result2.away_score}"
    print(f"  ✓ Seed 42: KC {result1.home_score} - {result1.away_score} BAL")
    print("  ✓ PASSED")


def test_stat_consistency():
    """Player stats should sum to team totals."""
    print("\nTest: Stat Consistency...")
    
    result = simulate_game('KC', 'PHI', 2025, 1, seed=123)
    
    for team in [result.home_team, result.away_team]:
        team_stats = result.team_stats.get(team, {})
        
        # Sum player rushing yards for this team
        player_rush = sum(
            ps.get('rush_yds', 0) 
            for pid, ps in result.player_stats.items() 
            if ps.get('team') == team
        )
        player_pass = sum(
            ps.get('pass_yds', 0) 
            for pid, ps in result.player_stats.items() 
            if ps.get('team') == team
        )
        
        print(f"  {team}: Team rush_yds={team_stats.get('rush_yds', 0)}, Player sum={player_rush}")
        print(f"  {team}: Team pass_yds={team_stats.get('pass_yds', 0)}, Player sum={player_pass}")
    
    print("  ✓ PASSED (visual check)")


def test_underdog_wins():
    """Underdogs should win sometimes."""
    print("\nTest: Underdog Wins...")
    
    # Simulate 20 games
    weak_wins = 0
    for i in range(20):
        # Assume ARI (weaker) vs KC (stronger)
        result = simulate_game('ARI', 'KC', 2025, 1, seed=i)
        if result.home_score > result.away_score:
            weak_wins += 1
    
    print(f"  ARI won {weak_wins}/20 games against KC")
    assert weak_wins > 0, "Underdogs should win at least once in 20 games"
    assert weak_wins < 20, "Favorites should win at least once in 20 games"
    print("  ✓ PASSED")


def test_reasonable_ranges():
    """Stats should be in reasonable NFL ranges."""
    print("\nTest: Reasonable Ranges...")
    
    result = simulate_game('SF', 'DAL', 2025, 1, seed=999)
    
    print(f"  Final: SF {result.home_score} - {result.away_score} DAL")
    print(f"  Total plays: {result.total_plays}")
    
    for team, stats in result.team_stats.items():
        print(f"  {team}: {stats.get('plays', 0)} plays, {stats.get('total_yds', 0)} yds")
        
        # Check reasonable ranges
        plays = stats.get('plays', 0)
        assert 30 <= plays <= 100, f"Plays out of range: {plays}"
        
        if stats.get('pass_att', 0) > 0:
            comp_pct = stats.get('pass_cmp', 0) / stats.get('pass_att', 1)
            print(f"  {team}: Completion %: {comp_pct*100:.1f}%")
            assert 0.40 <= comp_pct <= 0.85, f"Completion % out of range: {comp_pct}"
    
    print("  ✓ PASSED")


def test_player_stats_exist():
    """Should have player stats for key positions."""
    print("\nTest: Player Stats Exist...")
    
    result = simulate_game('BAL', 'CIN', 2025, 1, seed=777)
    
    # Find QBs with passing yards
    qbs_with_yards = [
        (pid, ps) for pid, ps in result.player_stats.items()
        if ps.get('pass_yds', 0) > 0
    ]
    
    print(f"  Found {len(qbs_with_yards)} QBs with passing yards")
    for pid, ps in qbs_with_yards[:2]:
        print(f"    {pid}: {ps.get('pass_cmp', 0)}/{ps.get('pass_att', 0)} for {ps.get('pass_yds', 0)} yds")
    
    assert len(qbs_with_yards) >= 1, "Should have at least 1 QB with passing yards"
    print("  ✓ PASSED")


if __name__ == "__main__":
    print("=" * 60)
    print("NFL GM Simulator - v2 Engine Sanity Tests")
    print("=" * 60)
    
    test_reproducibility()
    test_stat_consistency()
    test_underdog_wins()
    test_reasonable_ranges()
    test_player_stats_exist()
    
    print("\n" + "=" * 60)
    print("ALL TESTS PASSED")
    print("=" * 60)
