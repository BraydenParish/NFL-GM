"""
Drive simulator for managing game flow and scoring.
Groups plays into drives with downs tracking.
"""
import random
from typing import Dict, List, Optional, Tuple
from dataclasses import dataclass

from .config import SimConfig
from .rating_adapter import RatingAdapter
from .play_sim import PlaySimulator, PlayResult
from .stat_accumulator import StatAccumulator


@dataclass
class DriveResult:
    """Result of a single drive."""
    start_field_position: int
    end_field_position: int
    plays: int
    yards: int
    result: str  # 'td', 'fg', 'punt', 'turnover', 'downs', 'end_half'
    points: int
    time_elapsed: float  # Minutes


class DriveSimulator:
    """
    Simulates drives with down-and-distance tracking.
    Handles scoring decisions (FG vs go for it).
    """
    
    def __init__(
        self,
        config: SimConfig,
        play_sim: PlaySimulator,
        stats: StatAccumulator,
        rng: random.Random = None
    ):
        self.config = config
        self.play_sim = play_sim
        self.stats = stats
        self.rng = rng or random.Random()
    
    def simulate_drive(
        self,
        offense_team: str,
        defense_team: str,
        offense_personnel: Dict,
        defense_personnel: Dict,
        start_position: int = 25,
        time_remaining: float = 30.0
    ) -> DriveResult:
        """
        Simulate a single offensive drive.
        
        Args:
            offense_team: Team abbreviation
            defense_team: Opponent abbreviation
            offense_personnel: Dict with QB, RB1, RB2, WR1-3, TE1, OL ids
            defense_personnel: Dict with CB1-3, LB1-3, DE1-2, DT1-2 ids
            start_position: Field position (yards from own goal, 0-100)
            time_remaining: Game time remaining in minutes
        
        Returns:
            DriveResult with outcome and stats
        """
        field_pos = start_position
        down = 1
        yards_to_go = 10
        plays = 0
        total_yards = 0
        time_elapsed = 0.0
        
        while True:
            # Check for end of half / game
            if time_remaining - time_elapsed <= 0:
                return DriveResult(
                    start_field_position=start_position,
                    end_field_position=field_pos,
                    plays=plays,
                    yards=total_yards,
                    result='end_half',
                    points=0,
                    time_elapsed=time_elapsed
                )
            
            # 4th down decision
            if down == 4:
                yards_from_goal = 100 - field_pos
                
                # Go for it on 4th and short in opponent territory
                if yards_to_go <= self.config.go_for_it_yards and yards_from_goal <= 40:
                    pass  # Continue to play
                elif yards_from_goal <= self.config.fg_range:
                    # Field goal attempt
                    fg_prob = 0.95 - (yards_from_goal - 20) * 0.015
                    fg_prob = max(0.40, min(0.95, fg_prob))
                    
                    made = self.rng.random() < fg_prob
                    self.stats.record_field_goal(offense_team, made)
                    
                    return DriveResult(
                        start_field_position=start_position,
                        end_field_position=field_pos,
                        plays=plays,
                        yards=total_yards,
                        result='fg' if made else 'fg_miss',
                        points=3 if made else 0,
                        time_elapsed=time_elapsed + 0.1
                    )
                else:
                    # Punt
                    return DriveResult(
                        start_field_position=start_position,
                        end_field_position=field_pos,
                        plays=plays,
                        yards=total_yards,
                        result='punt',
                        points=0,
                        time_elapsed=time_elapsed + 0.1
                    )
            
            # Choose play type
            is_pass = self.rng.random() < self.config.pass_rate
            
            if is_pass:
                result = self.play_sim.simulate_pass(
                    qb_id=offense_personnel.get('QB'),
                    receivers={
                        'WR1': offense_personnel.get('WR1'),
                        'WR2': offense_personnel.get('WR2'),
                        'WR3': offense_personnel.get('WR3'),
                        'TE1': offense_personnel.get('TE1'),
                        'RB1': offense_personnel.get('RB1'),
                    },
                    ol_ids=offense_personnel.get('OL', []),
                    defenders={
                        'CB1': defense_personnel.get('CB1'),
                        'CB2': defense_personnel.get('CB2'),
                        'CB3': defense_personnel.get('CB3'),
                        'LB1': defense_personnel.get('LB1'),
                        'LB2': defense_personnel.get('LB2'),
                    },
                    dl_ids=defense_personnel.get('DL', []),
                    yards_to_go=yards_to_go,
                    field_position=field_pos
                )
                
                # Record stats
                if result.play_type == 'sack':
                    self.stats.record_sack(
                        result.passer_id, offense_team,
                        abs(result.yards), result.defender_id
                    )
                else:
                    self.stats.record_pass(
                        result.passer_id, result.receiver_id, offense_team,
                        result.yards, result.yards > 0,
                        result.touchdown, result.turnover,
                        result.defender_id if result.turnover else None
                    )
            else:
                runner_id = self.play_sim.select_runner(
                    offense_personnel.get('RB1'),
                    offense_personnel.get('RB2'),
                    offense_personnel.get('QB')
                )
                
                result = self.play_sim.simulate_run(
                    runner_id=runner_id,
                    ol_ids=offense_personnel.get('OL', []),
                    dl_ids=defense_personnel.get('DL', []),
                    lb_ids=defense_personnel.get('LB', []),
                    yards_to_go=yards_to_go,
                    field_position=field_pos
                )
                
                self.stats.record_rush(
                    result.runner_id, offense_team,
                    result.yards, result.touchdown,
                    result.turnover, result.turnover,
                    result.defender_id
                )
            
            plays += 1
            total_yards += result.yards
            field_pos += result.yards
            time_elapsed += self.rng.uniform(0.3, 0.7)  # ~25-40 seconds per play
            
            # Handle touchdown
            if result.touchdown:
                return DriveResult(
                    start_field_position=start_position,
                    end_field_position=100,
                    plays=plays,
                    yards=total_yards,
                    result='td',
                    points=7,  # TD + XP assumed
                    time_elapsed=time_elapsed
                )
            
            # Handle turnover
            if result.turnover:
                return DriveResult(
                    start_field_position=start_position,
                    end_field_position=field_pos,
                    plays=plays,
                    yards=total_yards,
                    result='turnover',
                    points=0,
                    time_elapsed=time_elapsed
                )
            
            # Handle safety (backed up past own goal)
            if field_pos <= 0:
                return DriveResult(
                    start_field_position=start_position,
                    end_field_position=0,
                    plays=plays,
                    yards=total_yards,
                    result='safety',
                    points=-2,  # Safety gives opponent 2 points
                    time_elapsed=time_elapsed
                )
            
            # Update downs
            if result.yards >= yards_to_go:
                down = 1
                yards_to_go = min(10, 100 - field_pos)
            else:
                down += 1
                yards_to_go -= result.yards
                yards_to_go = max(1, yards_to_go)
            
            # Turnover on downs (handled at top of loop for 4th down)
            if down > 4:
                return DriveResult(
                    start_field_position=start_position,
                    end_field_position=field_pos,
                    plays=plays,
                    yards=total_yards,
                    result='downs',
                    points=0,
                    time_elapsed=time_elapsed
                )
            
            # Safety valve: max 20 plays per drive
            if plays >= 20:
                return DriveResult(
                    start_field_position=start_position,
                    end_field_position=field_pos,
                    plays=plays,
                    yards=total_yards,
                    result='punt',
                    points=0,
                    time_elapsed=time_elapsed
                )
