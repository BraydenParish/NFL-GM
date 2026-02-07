"""
Simulation configuration with all tunables.
"""
from dataclasses import dataclass, field
from typing import Optional


@dataclass
class SimConfig:
    """All tunable parameters for the simulation engine."""
    
    # Matchup model
    k: float = 0.04                    # Sigmoid steepness for matchups
    sigma: float = 5.0                 # Noise std dev for matchup edge
    
    # Pass play parameters
    k_pass: float = 0.06               # Sigmoid steepness for completion
    sep_bonus: float = 0.15            # Separation bonus to completion %
    pressure_penalty: float = 0.20     # Pressure penalty to completion %
    int_base_rate: float = 0.025       # Base interception rate on incompletions
    
    # Run play parameters
    k_run: float = 0.05                # Sigmoid steepness for run success
    fumble_base_rate: float = 0.012    # Base fumble rate per carry
    
    # Play calling
    pass_rate: float = 0.58            # Base pass play percentage
    plays_mean: int = 62               # Mean plays per team per game
    plays_stdev: int = 5               # Std dev for plays per team
    
    # Yardage distributions
    air_yards_mean: float = 8.0        # Mean air yards per target
    air_yards_stdev: float = 6.0       # Std dev air yards
    yac_mean: float = 4.5              # Mean yards after catch
    yac_stdev: float = 4.0             # Std dev YAC
    run_yards_mode: float = 3.0        # Mode for run yard distribution
    run_yards_scale: float = 4.0       # Scale for run explosiveness
    
    # Scoring
    fg_range: int = 45                 # Max FG attempt distance (yards from goal)
    go_for_it_yards: int = 2           # Go for it on 4th and this or less
    
    # Target share weights by position
    target_weights: dict = field(default_factory=lambda: {
        'WR1': 0.28, 'WR2': 0.22, 'WR3': 0.15, 
        'TE1': 0.20, 'RB1': 0.15
    })
    
    # Carry share weights
    carry_weights: dict = field(default_factory=lambda: {
        'RB1': 0.70, 'RB2': 0.25, 'QB': 0.05
    })
    
    # Randomness
    seed: Optional[int] = None


# Default config instance
DEFAULT_CONFIG = SimConfig()
