"""
Stat accumulator for tracking per-player and team statistics.
"""
from collections import defaultdict
from typing import Dict, Any, List
from dataclasses import dataclass, field


@dataclass
class PlayerGameStats:
    """Stats for a single player in a single game."""
    player_id: str
    team: str
    
    # Passing
    pass_att: int = 0
    pass_cmp: int = 0
    pass_yds: int = 0
    pass_tds: int = 0
    pass_int: int = 0
    sacks_taken: int = 0
    sack_yds_lost: int = 0
    
    # Rushing
    rush_att: int = 0
    rush_yds: int = 0
    rush_tds: int = 0
    fumbles: int = 0
    fumbles_lost: int = 0
    
    # Receiving
    targets: int = 0
    receptions: int = 0
    rec_yds: int = 0
    rec_tds: int = 0
    
    # Defense
    tackles: int = 0
    sacks: float = 0.0
    interceptions: int = 0
    forced_fumbles: int = 0
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary."""
        return {
            'player_id': self.player_id,
            'team': self.team,
            'pass_att': self.pass_att,
            'pass_cmp': self.pass_cmp,
            'pass_yds': self.pass_yds,
            'pass_tds': self.pass_tds,
            'pass_int': self.pass_int,
            'sacks_taken': self.sacks_taken,
            'rush_att': self.rush_att,
            'rush_yds': self.rush_yds,
            'rush_tds': self.rush_tds,
            'fumbles': self.fumbles,
            'targets': self.targets,
            'receptions': self.receptions,
            'rec_yds': self.rec_yds,
            'rec_tds': self.rec_tds,
            'tackles': self.tackles,
            'sacks': self.sacks,
            'interceptions': self.interceptions,
        }


@dataclass
class TeamGameStats:
    """Aggregate stats for a team in a single game."""
    team: str
    
    # Totals
    plays: int = 0
    total_yds: int = 0
    first_downs: int = 0
    
    # Passing
    pass_att: int = 0
    pass_cmp: int = 0
    pass_yds: int = 0
    pass_tds: int = 0
    
    # Rushing
    rush_att: int = 0
    rush_yds: int = 0
    rush_tds: int = 0
    
    # Turnovers
    interceptions_thrown: int = 0
    fumbles_lost: int = 0
    
    # Scoring
    points: int = 0
    touchdowns: int = 0
    field_goals: int = 0
    
    # Time
    time_of_possession: float = 0.0  # minutes
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary."""
        return {
            'team': self.team,
            'plays': self.plays,
            'total_yds': self.total_yds,
            'first_downs': self.first_downs,
            'pass_att': self.pass_att,
            'pass_cmp': self.pass_cmp,
            'pass_yds': self.pass_yds,
            'pass_tds': self.pass_tds,
            'rush_att': self.rush_att,
            'rush_yds': self.rush_yds,
            'rush_tds': self.rush_tds,
            'turnovers': self.interceptions_thrown + self.fumbles_lost,
            'points': self.points,
        }


class StatAccumulator:
    """
    Accumulates stats during game simulation.
    Tracks both per-player and team-level statistics.
    """
    
    def __init__(self, home_team: str, away_team: str):
        self.home_team = home_team
        self.away_team = away_team
        
        # Player stats by player_id
        self._player_stats: Dict[str, PlayerGameStats] = {}
        
        # Team stats
        self._team_stats: Dict[str, TeamGameStats] = {
            home_team: TeamGameStats(team=home_team),
            away_team: TeamGameStats(team=away_team),
        }
    
    def _get_player(self, player_id: str, team: str) -> PlayerGameStats:
        """Get or create player stats."""
        if player_id not in self._player_stats:
            self._player_stats[player_id] = PlayerGameStats(player_id=player_id, team=team)
        return self._player_stats[player_id]
    
    def record_pass(
        self, 
        qb_id: str, 
        receiver_id: str, 
        team: str,
        yards: int, 
        complete: bool, 
        touchdown: bool = False,
        intercepted: bool = False,
        interceptor_id: str = None
    ):
        """Record a pass play."""
        qb = self._get_player(qb_id, team)
        team_stats = self._team_stats[team]
        
        qb.pass_att += 1
        team_stats.pass_att += 1
        team_stats.plays += 1
        
        if complete:
            qb.pass_cmp += 1
            qb.pass_yds += yards
            team_stats.pass_cmp += 1
            team_stats.pass_yds += yards
            team_stats.total_yds += yards
            
            rec = self._get_player(receiver_id, team)
            rec.targets += 1
            rec.receptions += 1
            rec.rec_yds += yards
            
            if yards >= 10:
                team_stats.first_downs += 1
            
            if touchdown:
                qb.pass_tds += 1
                rec.rec_tds += 1
                team_stats.pass_tds += 1
                team_stats.touchdowns += 1
                team_stats.points += 7  # TD + XP assumed
        else:
            rec = self._get_player(receiver_id, team)
            rec.targets += 1
            
            if intercepted:
                qb.pass_int += 1
                team_stats.interceptions_thrown += 1
                if interceptor_id:
                    def_team = self.away_team if team == self.home_team else self.home_team
                    defender = self._get_player(interceptor_id, def_team)
                    defender.interceptions += 1
    
    def record_rush(
        self, 
        runner_id: str, 
        team: str,
        yards: int, 
        touchdown: bool = False,
        fumbled: bool = False,
        fumble_lost: bool = False,
        tackler_id: str = None
    ):
        """Record a rush play."""
        runner = self._get_player(runner_id, team)
        team_stats = self._team_stats[team]
        
        runner.rush_att += 1
        runner.rush_yds += yards
        team_stats.rush_att += 1
        team_stats.rush_yds += yards
        team_stats.total_yds += yards
        team_stats.plays += 1
        
        if yards >= 10:
            team_stats.first_downs += 1
        
        if touchdown:
            runner.rush_tds += 1
            team_stats.rush_tds += 1
            team_stats.touchdowns += 1
            team_stats.points += 7
        
        if fumbled:
            runner.fumbles += 1
            if fumble_lost:
                runner.fumbles_lost += 1
                team_stats.fumbles_lost += 1
        
        if tackler_id:
            def_team = self.away_team if team == self.home_team else self.home_team
            tackler = self._get_player(tackler_id, def_team)
            tackler.tackles += 1
    
    def record_sack(
        self, 
        qb_id: str, 
        team: str,
        yards_lost: int,
        sacker_id: str = None
    ):
        """Record a sack."""
        qb = self._get_player(qb_id, team)
        team_stats = self._team_stats[team]
        
        qb.sacks_taken += 1
        qb.sack_yds_lost += yards_lost
        team_stats.plays += 1
        team_stats.total_yds -= yards_lost
        
        if sacker_id:
            def_team = self.away_team if team == self.home_team else self.home_team
            sacker = self._get_player(sacker_id, def_team)
            sacker.sacks += 1.0
    
    def record_field_goal(self, team: str, made: bool):
        """Record a field goal attempt."""
        team_stats = self._team_stats[team]
        if made:
            team_stats.field_goals += 1
            team_stats.points += 3
    
    def get_player_stats(self) -> Dict[str, Dict]:
        """Get all player stats as dictionaries."""
        return {pid: ps.to_dict() for pid, ps in self._player_stats.items()}
    
    def get_team_stats(self) -> Dict[str, Dict]:
        """Get team stats as dictionaries."""
        return {team: ts.to_dict() for team, ts in self._team_stats.items()}
    
    def get_score(self) -> Dict[str, int]:
        """Get final score."""
        return {
            self.home_team: self._team_stats[self.home_team].points,
            self.away_team: self._team_stats[self.away_team].points,
        }
