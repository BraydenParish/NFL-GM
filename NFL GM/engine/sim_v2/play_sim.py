"""
Play simulator for individual run/pass plays.
"""
import random
import math
from typing import Dict, List, Tuple, Optional
from dataclasses import dataclass

from .config import SimConfig
from .matchup import matchup_prob, pressure_probability, run_lane_probability, sigmoid
from .rating_adapter import RatingAdapter
from .stat_accumulator import StatAccumulator

# Optional import for TalentService
try:
    from .talent import TalentService
except ImportError:
    TalentService = None


@dataclass
class PlayResult:
    """Result of a single play."""
    play_type: str  # 'pass', 'run', 'sack', 'scramble'
    yards: int
    success: bool  # Gained positive yards or first down
    touchdown: bool
    turnover: bool
    turnover_type: Optional[str] = None  # 'int', 'fumble'
    passer_id: Optional[str] = None
    receiver_id: Optional[str] = None
    runner_id: Optional[str] = None
    defender_id: Optional[str] = None  # For sacks/INTs


class PlaySimulator:
    """
    Simulates individual plays using matchup-based probabilities.
    Optionally uses talent estimates from calibration for base rates.
    """
    
    def __init__(
        self, 
        config: SimConfig,
        ratings: RatingAdapter,
        rng: random.Random = None,
        talent: 'TalentService' = None
    ):
        self.config = config
        self.ratings = ratings
        self.rng = rng or random.Random()
        self.talent = talent  # Optional talent service for calibrated estimates
    
    def simulate_pass(
        self,
        qb_id: str,
        receivers: Dict[str, str],  # role -> player_id (WR1, WR2, TE1, RB1)
        ol_ids: List[str],          # OL player_ids
        defenders: Dict[str, str],  # CB1, CB2, LB1, DE1, etc.
        dl_ids: List[str],          # DL player_ids
        yards_to_go: int,
        field_position: int         # Yards from own goal
    ) -> PlayResult:
        """
        Simulate a pass play.
        
        Returns PlayResult with yards, completion, TD, INT, etc.
        """
        # 1. Calculate pressure
        ol_ratings = [self.ratings.get_ovr(pid) for pid in ol_ids[:5]]
        dl_ratings = [self.ratings.get_ovr(pid) for pid in dl_ids[:4]]
        
        p_pressure = pressure_probability(
            ol_ratings, dl_ratings, 
            self.config.k, self.config.sigma, self.rng
        )
        
        # Sack check (pressure * sack conversion rate)
        sack_rate = p_pressure * 0.15  # ~15% of pressures become sacks
        if self.rng.random() < sack_rate:
            sack_yards = self.rng.randint(3, 10)
            sacker_id = dl_ids[0] if dl_ids else None
            return PlayResult(
                play_type='sack',
                yards=-sack_yards,
                success=False,
                touchdown=False,
                turnover=False,
                passer_id=qb_id,
                defender_id=sacker_id
            )
        
        # 2. Select target based on weights
        target_role, receiver_id = self._select_target(receivers)
        
        # 3. Get matchup defender
        defender_map = {
            'WR1': 'CB1', 'WR2': 'CB2', 'WR3': 'CB3',
            'TE1': 'LB1', 'RB1': 'LB2'
        }
        defender_role = defender_map.get(target_role, 'CB1')
        defender_id = defenders.get(defender_role)
        
        # 4. Calculate separation (receiver vs defender)
        rec_rating = self.ratings.get_ovr(receiver_id)
        def_rating = self.ratings.get_ovr(defender_id) if defender_id else 70
        
        p_open = matchup_prob(rec_rating, def_rating, self.config.k, self.config.sigma, self.rng)
        
        # 5. Calculate completion probability
        qb_ovr = self.ratings.get_ovr(qb_id)
        
        # Use talent service for base completion if available
        if self.talent:
            base_comp = self.talent.get_rate(qb_id, 'comp_rate', pos_group='QB')
        else:
            # Fallback: Base completion from QB OVR (scaled to 0.4-0.8 range)
            qb_accuracy = qb_ovr
            base_comp = 0.40 + (qb_accuracy - 50) * 0.008
        
        # Separation bonus
        sep_effect = self.config.sep_bonus * (p_open - 0.5)
        
        # Pressure penalty
        pressure_effect = self.config.pressure_penalty * p_pressure
        
        # Final completion probability
        p_complete = base_comp + sep_effect - pressure_effect
        p_complete = max(0.20, min(0.85, p_complete))
        
        # 6. Resolve completion
        is_complete = self.rng.random() < p_complete
        
        if is_complete:
            # Calculate yards - use talent service if available
            if self.talent:
                air_yards_mean = self.talent.get_mean(qb_id, 'ypa', pos_group='QB')
            else:
                air_yards_mean = self.config.air_yards_mean
            
            air_yards = max(0, self.rng.gauss(air_yards_mean, self.config.air_yards_stdev))
            
            # YAC based on receiver talent + speed vs defender tackling
            rec_speed = self.ratings.get_speed(receiver_id)
            def_tackle = self.ratings.get_ovr(defender_id) if defender_id else 70
            
            if self.talent:
                yac_base = self.talent.get_mean(receiver_id, 'yac_mean', pos_group='WR')
            else:
                yac_base = self.config.yac_mean
            
            yac_mult = 1.0 + (rec_speed - def_tackle) * 0.01
            yac = max(0, self.rng.gauss(yac_base * yac_mult, self.config.yac_stdev))
            
            total_yards = int(air_yards + yac)
            
            # Touchdown check
            is_td = (field_position + total_yards) >= 100
            if is_td:
                total_yards = 100 - field_position  # Cap at goal line
            
            return PlayResult(
                play_type='pass',
                yards=total_yards,
                success=total_yards >= yards_to_go or is_td,
                touchdown=is_td,
                turnover=False,
                passer_id=qb_id,
                receiver_id=receiver_id
            )
        else:
            # Incomplete - check for INT
            # Higher INT chance under pressure and when receiver isn't open
            int_chance = self.config.int_base_rate
            int_chance += p_pressure * 0.02  # +2% per pressure level
            int_chance += (0.5 - p_open) * 0.03  # +3% if covered
            
            if self.rng.random() < int_chance:
                return PlayResult(
                    play_type='pass',
                    yards=0,
                    success=False,
                    touchdown=False,
                    turnover=True,
                    turnover_type='int',
                    passer_id=qb_id,
                    receiver_id=receiver_id,
                    defender_id=defender_id
                )
            
            return PlayResult(
                play_type='pass',
                yards=0,
                success=False,
                touchdown=False,
                turnover=False,
                passer_id=qb_id,
                receiver_id=receiver_id
            )
    
    def simulate_run(
        self,
        runner_id: str,
        ol_ids: List[str],
        dl_ids: List[str],
        lb_ids: List[str],
        yards_to_go: int,
        field_position: int
    ) -> PlayResult:
        """
        Simulate a run play.
        """
        # 1. Calculate run lane success
        ol_avg = sum(self.ratings.get_ovr(pid) for pid in ol_ids[:5]) / max(1, len(ol_ids[:5]))
        dl_avg = sum(self.ratings.get_ovr(pid) for pid in dl_ids[:4]) / max(1, len(dl_ids[:4]))
        lb_avg = sum(self.ratings.get_ovr(pid) for pid in lb_ids[:3]) / max(1, len(lb_ids[:3]))
        
        p_lane = run_lane_probability(ol_avg, dl_avg, lb_avg, self.config.k_run, self.config.sigma, self.rng)
        
        # 2. Calculate yards
        runner_speed = self.ratings.get_speed(runner_id)
        runner_ovr = self.ratings.get_ovr(runner_id)
        
        # Base yards from lane success
        if self.rng.random() < p_lane:
            # Good lane - positive yards
            base_yards = self.rng.expovariate(1.0 / self.config.run_yards_mode)
            
            # Explosive play chance based on speed
            if self.rng.random() < (runner_speed - 70) * 0.005:
                base_yards += self.rng.uniform(10, 30)
            
            yards = int(max(1, base_yards))
        else:
            # Lane stuffed
            yards = self.rng.choice([-2, -1, 0, 1, 2])
        
        # 3. Touchdown check
        is_td = (field_position + yards) >= 100
        if is_td:
            yards = 100 - field_position
        
        # 4. Fumble check - use talent service if available
        if self.talent:
            fumble_chance = self.talent.get_rate(runner_id, 'fumble_rate', pos_group='RB')
        else:
            fumble_chance = self.config.fumble_base_rate
            fumble_chance -= (runner_ovr - 70) * 0.0003  # Better backs fumble less
        
        fumble_chance = max(0.005, min(0.03, fumble_chance))
        
        is_fumble = self.rng.random() < fumble_chance
        fumble_lost = is_fumble and self.rng.random() < 0.5  # 50% of fumbles are lost
        
        tackler_id = lb_ids[0] if lb_ids else (dl_ids[0] if dl_ids else None)
        
        return PlayResult(
            play_type='run',
            yards=yards,
            success=yards >= yards_to_go or is_td,
            touchdown=is_td and not fumble_lost,
            turnover=fumble_lost,
            turnover_type='fumble' if fumble_lost else None,
            runner_id=runner_id,
            defender_id=tackler_id
        )
    
    def _select_target(self, receivers: Dict[str, str]) -> Tuple[str, str]:
        """Select target based on configured weights."""
        weights = self.config.target_weights
        
        available = [(role, pid) for role, pid in receivers.items() if pid]
        if not available:
            return ('WR1', 'unknown')
        
        total_weight = sum(weights.get(role, 0.10) for role, _ in available)
        roll = self.rng.random() * total_weight
        
        cumulative = 0.0
        for role, pid in available:
            cumulative += weights.get(role, 0.10)
            if roll <= cumulative:
                return (role, pid)
        
        return available[0]
    
    def select_runner(self, rb1_id: str, rb2_id: str, qb_id: str) -> str:
        """Select ball carrier for a run play."""
        weights = self.config.carry_weights
        roll = self.rng.random()
        
        if roll < weights.get('RB1', 0.70):
            return rb1_id
        elif roll < weights.get('RB1', 0.70) + weights.get('RB2', 0.25):
            return rb2_id if rb2_id else rb1_id
        else:
            return qb_id
