"""
Matchup model for probabilistic outcomes.
Uses sigmoid probability from rating differences with noise.
"""
import math
import random
from typing import Tuple
from .config import SimConfig


def sigmoid(x: float) -> float:
    """Standard sigmoid function, clamped to avoid overflow."""
    x = max(-20, min(20, x))  # Clamp to prevent overflow
    return 1.0 / (1.0 + math.exp(-x))


def matchup_prob(
    attacker_attr: float, 
    defender_attr: float, 
    k: float = 0.04, 
    sigma: float = 5.0,
    rng: random.Random = None
) -> float:
    """
    Calculate probability that attacker wins the matchup.
    
    Args:
        attacker_attr: Attacker's relevant rating (0-99)
        defender_attr: Defender's relevant rating (0-99)
        k: Sigmoid steepness (higher = more deterministic)
        sigma: Noise standard deviation (higher = more variance)
        rng: Random number generator (for reproducibility)
    
    Returns:
        Probability of attacker winning (0.0 to 1.0)
    """
    if rng is None:
        rng = random.Random()
    
    edge = attacker_attr - defender_attr
    noise = rng.gauss(0, sigma)
    edge += noise
    
    return sigmoid(k * edge)


def resolve_matchup(
    attacker_attr: float,
    defender_attr: float,
    k: float = 0.04,
    sigma: float = 5.0,
    rng: random.Random = None
) -> Tuple[bool, float]:
    """
    Resolve a matchup and return winner + probability.
    
    Returns:
        Tuple of (attacker_won, probability)
    """
    if rng is None:
        rng = random.Random()
    
    prob = matchup_prob(attacker_attr, defender_attr, k, sigma, rng)
    won = rng.random() < prob
    
    return won, prob


def pressure_probability(
    ol_ratings: list,
    dl_ratings: list,
    k: float = 0.04,
    sigma: float = 5.0,
    rng: random.Random = None
) -> float:
    """
    Calculate overall pressure probability from OL vs DL matchups.
    
    Uses: p_pressure = 1 - Π(1 - p_rusher_wins_i)
    
    Args:
        ol_ratings: List of OL ratings [LT, LG, C, RG, RT]
        dl_ratings: List of DL ratings [DE1, DT1, DT2, DE2] or similar
        k, sigma: Matchup parameters
        rng: Random generator
    
    Returns:
        Probability of pressure (0.0 to 1.0)
    """
    if rng is None:
        rng = random.Random()
    
    # Pad lists to equal length
    n = max(len(ol_ratings), len(dl_ratings))
    ol = list(ol_ratings) + [70] * (n - len(ol_ratings))
    dl = list(dl_ratings) + [70] * (n - len(dl_ratings))
    
    # Probability of NO pressure = product of OL wins
    p_no_pressure = 1.0
    for ol_r, dl_r in zip(ol, dl):
        # OL trying to block DL, so OL is "attacker" in blocking
        p_block = matchup_prob(ol_r, dl_r, k, sigma, rng)
        p_no_pressure *= p_block
    
    return 1.0 - p_no_pressure


def run_lane_probability(
    ol_run_block: float,
    dl_block_shed: float,
    lb_tackling: float = 70.0,
    k: float = 0.05,
    sigma: float = 5.0,
    rng: random.Random = None
) -> float:
    """
    Calculate probability of a successful run lane.
    
    Args:
        ol_run_block: Average OL run blocking rating
        dl_block_shed: Average DL block shedding rating
        lb_tackling: LB tackling rating for second level
        k, sigma: Matchup parameters
        rng: Random generator
    
    Returns:
        Probability of good run lane (0.0 to 1.0)
    """
    if rng is None:
        rng = random.Random()
    
    # First level: OL vs DL
    p_first = matchup_prob(ol_run_block, dl_block_shed, k, sigma, rng)
    
    # Second level: adjusted by LB tackling (lower is better for runner)
    lb_factor = (80 - lb_tackling) / 80  # Negative if LB is good
    
    # Combined probability
    combined = p_first * (1 + lb_factor * 0.2)
    return max(0.05, min(0.95, combined))
