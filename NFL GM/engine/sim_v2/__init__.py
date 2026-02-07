"""
NFL GM Simulator - Core Simulation Engine v2
Play-by-play probabilistic game simulation.
"""
from .game_sim import simulate_game, GameResult
from .config import SimConfig

__all__ = ['simulate_game', 'GameResult', 'SimConfig']
