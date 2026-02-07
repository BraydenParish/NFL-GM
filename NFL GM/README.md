# NFL GM Simulator

A single-player NFL General Manager simulation game built with Python, Streamlit, and nflverse data.

## Features

- **Team Management**: Choose any NFL team and manage their roster
- **Roster Moves**: Sign free agents, release players, execute trades
- **Game Simulation**: Elo-based game simulation with realistic scoring
- **Season Progression**: Play through 18-week regular seasons
- **Draft**: Run offseason drafts with generated prospect classes
- **Standings**: Track league-wide standings and records

## Requirements

- Python 3.11+
- Dependencies in `requirements.txt`

## Installation

1. Clone or download this repository
2. Install dependencies:

```bash
pip install -r requirements.txt
```

## Running the App

```bash
streamlit run app.py
```

The app will open in your browser at `http://localhost:8501`.

## How to Play

1. **Start New Game**: Click "Load NFL Data" to import player/team data from nflverse
2. **Choose Your Team**: Select any NFL team to manage
3. **Manage Your Roster**:
   - **Trade**: Swap players with other teams
   - **Free Agents**: Sign available players (max 53 roster)
   - **Release**: Cut players to free up roster space
4. **Simulate Games**: Use "Sim Week" to play through the season
5. **Offseason**: After Week 18, enter the draft to add new talent
6. **Repeat**: Start a new season and keep building your dynasty!

## Technical Details

### Data Sources
- Player and roster data from [nflverse](https://github.com/nflverse) via `nfl_data_py`
- Historical schedules and game results for Elo computation

### Key Systems
- **Elo Ratings**: 538-style Elo with margin-of-victory adjustments
- **Synthetic Player Ratings**: Position-based OVR generation (50-99 scale)
- **Roster Elo**: Team strength adjusted by player quality above replacement

### Project Structure

```
NFL GM/
├── app.py              # Streamlit UI entry point
├── requirements.txt    # Python dependencies
├── gm_sim.db          # SQLite database (created on first run)
└── engine/            # Game engine package
    ├── db.py          # Database schema and queries
    ├── ingest.py      # nflverse data loading
    ├── ratings.py     # Player/roster rating system
    ├── elo.py         # Elo calculations
    ├── sim.py         # Game/week simulation
    └── transactions.py # Roster moves
```

## License

MIT License - Feel free to modify and extend!
