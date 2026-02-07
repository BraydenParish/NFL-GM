"""
Rating adapter for reading Madden-style player attributes.
Provides safe fallbacks if attributes are missing.
"""
import json
from typing import Dict, Optional, Any
from .. import db


class RatingAdapter:
    """
    Wraps player ratings to provide attribute getters with fallbacks.
    Caches loaded ratings for performance.
    """
    
    def __init__(self, db_path: Optional[str] = None):
        self.db_path = db_path
        self._cache: Dict[str, Dict] = {}
    
    def _load_player(self, player_id: str) -> Dict:
        """Load and cache player rating data."""
        if player_id in self._cache:
            return self._cache[player_id]
        
        with db.get_connection(self.db_path) as conn:
            row = conn.execute("""
                SELECT pr.ovr, pr.traits_json, p.pos
                FROM player_ratings pr
                JOIN players p ON pr.player_id = p.player_id
                WHERE pr.player_id = ?
            """, (player_id,)).fetchone()
        
        if row:
            traits = {}
            try:
                traits = json.loads(row['traits_json']) if row['traits_json'] else {}
            except (json.JSONDecodeError, TypeError):
                pass
            
            data = {
                'ovr': row['ovr'] or 70,
                'pos': row['pos'] or 'UNK',
                **traits
            }
        else:
            data = {'ovr': 70, 'pos': 'UNK'}
        
        self._cache[player_id] = data
        return data
    
    def get_ovr(self, player_id: str) -> int:
        """Get overall rating."""
        return self._load_player(player_id).get('ovr', 70)
    
    def get_speed(self, player_id: str) -> int:
        """Get speed rating (fallback to ovr * 0.85)."""
        data = self._load_player(player_id)
        return data.get('speed', int(data.get('ovr', 70) * 0.85))
    
    def get_strength(self, player_id: str) -> int:
        """Get strength rating."""
        data = self._load_player(player_id)
        return data.get('strength', int(data.get('ovr', 70) * 0.80))
    
    def get_agility(self, player_id: str) -> int:
        """Get agility rating."""
        data = self._load_player(player_id)
        return data.get('agility', int(data.get('ovr', 70) * 0.85))
    
    def get_awareness(self, player_id: str) -> int:
        """Get awareness rating."""
        data = self._load_player(player_id)
        return data.get('awareness', int(data.get('ovr', 70) * 0.90))
    
    def get_attr(self, player_id: str, attr: str, default: Optional[int] = None) -> int:
        """Get any attribute with fallback."""
        data = self._load_player(player_id)
        if default is None:
            default = int(data.get('ovr', 70) * 0.80)
        return data.get(attr, default)
    
    def get_position(self, player_id: str) -> str:
        """Get player position."""
        return self._load_player(player_id).get('pos', 'UNK')
    
    def clear_cache(self):
        """Clear the rating cache."""
        self._cache.clear()
