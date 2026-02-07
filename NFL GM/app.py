"""
NFL GM Simulator - Streamlit App
Main entry point for the NFL General Manager simulation game.
"""
import streamlit as st
import pandas as pd
from pathlib import Path

# Add engine to path
import sys
sys.path.insert(0, str(Path(__file__).parent))

from engine import db, ingest, ratings, elo, sim, transactions


# ─────────────────────────────────────────────────────────────────────────────
# App Configuration
# ─────────────────────────────────────────────────────────────────────────────

st.set_page_config(
    page_title="NFL GM Simulator",
    page_icon="🏈",
    layout="wide",
    initial_sidebar_state="expanded"
)

# Custom CSS for better styling
st.markdown("""
<style>
    .stApp {
        background: linear-gradient(135deg, #1a1a2e 0%, #16213e 50%, #0f3460 100%);
    }
    .main-header {
        font-size: 2.5rem;
        font-weight: 700;
        color: #e94560;
        text-align: center;
        margin-bottom: 1rem;
    }
    .sub-header {
        font-size: 1.5rem;
        color: #ffffff;
        margin-bottom: 0.5rem;
    }
    .stat-card {
        background: rgba(255,255,255,0.1);
        border-radius: 10px;
        padding: 1rem;
        margin: 0.5rem 0;
    }
    .player-card {
        background: rgba(255,255,255,0.05);
        border-radius: 8px;
        padding: 0.75rem;
        margin: 0.25rem 0;
        border-left: 4px solid #e94560;
    }
    .positive { color: #00d26a; }
    .negative { color: #e94560; }
    div[data-testid="stSidebar"] {
        background: rgba(0,0,0,0.3);
    }
</style>
""", unsafe_allow_html=True)


# ─────────────────────────────────────────────────────────────────────────────
# Session State Initialization
# ─────────────────────────────────────────────────────────────────────────────

def init_session_state():
    """Initialize session state variables."""
    if 'save_id' not in st.session_state:
        st.session_state.save_id = None
    if 'team' not in st.session_state:
        st.session_state.team = None
    if 'season' not in st.session_state:
        st.session_state.season = None
    if 'week' not in st.session_state:
        st.session_state.week = None
    if 'phase' not in st.session_state:
        st.session_state.phase = 'regular'
    if 'page' not in st.session_state:
        st.session_state.page = 'start'
    if 'data_loaded' not in st.session_state:
        st.session_state.data_loaded = False
    if 'last_game_result' not in st.session_state:
        st.session_state.last_game_result = None


def load_save_to_session(save: dict):
    """Load a save into session state."""
    st.session_state.save_id = save['id']
    st.session_state.team = save['team_abbr']
    st.session_state.season = save['season']
    st.session_state.week = save['week']
    st.session_state.phase = save.get('phase', 'regular')


# ─────────────────────────────────────────────────────────────────────────────
# Navigation
# ─────────────────────────────────────────────────────────────────────────────

def render_sidebar():
    """Render the navigation sidebar."""
    with st.sidebar:
        st.markdown("# 🏈 NFL GM")
        
        if st.session_state.save_id:
            st.markdown(f"**Team:** {st.session_state.team}")
            st.markdown(f"**Season:** {st.session_state.season}")
            st.markdown(f"**Week:** {st.session_state.week}")
            st.markdown(f"**Phase:** {st.session_state.phase.title()}")
            
            st.markdown("---")
            
            # Navigation buttons
            if st.button("🏠 Team Hub", use_container_width=True):
                st.session_state.page = 'hub'
                st.rerun()
            
            if st.session_state.phase == 'regular':
                if st.button("▶️ Sim Week", use_container_width=True):
                    st.session_state.page = 'sim'
                    st.rerun()
            
            if st.button("📊 Standings", use_container_width=True):
                st.session_state.page = 'standings'
                st.rerun()
            
            if st.button("📅 Schedule", use_container_width=True):
                st.session_state.page = 'schedule'
                st.rerun()
            
            st.markdown("---")
            st.markdown("**Roster Moves**")
            
            if st.button("🤝 Trade", use_container_width=True):
                st.session_state.page = 'trade'
                st.rerun()
            
            if st.button("✍️ Free Agents", use_container_width=True):
                st.session_state.page = 'free_agents'
                st.rerun()
            
            if st.button("❌ Release", use_container_width=True):
                st.session_state.page = 'release'
                st.rerun()
            
            if st.session_state.phase == 'offseason':
                st.markdown("---")
                if st.button("🎓 Draft", use_container_width=True):
                    st.session_state.page = 'draft'
                    st.rerun()
            
            st.markdown("---")
            if st.button("🚪 Main Menu", use_container_width=True):
                st.session_state.save_id = None
                st.session_state.page = 'start'
                st.rerun()
        else:
            st.markdown("Start or load a game to begin.")


# ─────────────────────────────────────────────────────────────────────────────
# Start/Load Page
# ─────────────────────────────────────────────────────────────────────────────

def render_start_page():
    """Render the start/load game page."""
    st.markdown('<h1 class="main-header">🏈 NFL GM Simulator</h1>', unsafe_allow_html=True)
    st.markdown('<p style="text-align: center; font-size: 1.2rem; color: #aaa;">Build your dynasty. Make the calls. Win championships.</p>', unsafe_allow_html=True)
    
    col1, col2 = st.columns(2)
    
    with col1:
        st.markdown("### 🆕 New Game")
        
        # Check if data is loaded
        if not ingest.check_data_available():
            st.warning("NFL data missing or incomplete.")
            show_load_button = True
        else:
            st.success("NFL Data Loaded")
            show_load_button = st.toggle("Force Reload Data")
            
        if show_load_button:
            if st.button("📥 Load NFL Data", type="primary", use_container_width=True):
                try:
                    # Progress tracking
                    status_box = st.status("Loading data...", expanded=True)
                    progress_bar = status_box.progress(0, text="Starting ingestion...")
                    
                    def progress_callback(msg, pct):
                        status_box.write(msg)
                        progress_bar.progress(pct, text=msg)
                        
                    # Run ingestion
                    current_season = ingest.get_current_nfl_season()
                    result = ingest.ingest_all(current_season, on_progress=progress_callback)
                    
                    status_box.update(label="Data loaded successfully!", state="complete", expanded=False)
                    
                    # Generate ratings
                    with st.spinner("Generating ratings and history..."):
                        ratings.generate_all_player_ratings(seed=42)
                        ratings.initialize_all_team_ratings(current_season, week=1)
                        
                        # Apply historical Elo
                        elo.apply_historical_elo(current_season, 1)
                    
                    st.session_state.data_loaded = True
                    st.success(f"Loaded {result['players']} players, {result['rosters']} roster entries!")
                    st.rerun()
                except Exception as e:
                    st.error(f"Error loading data: {e}")
        else:
            st.session_state.data_loaded = True
            
            # Team selection
            teams = db.get_all_teams()
            if teams:
                selected_team = st.selectbox("Choose your team:", teams)
                
                season = ingest.get_current_nfl_season()
                
                if st.button("🎮 Start New Game", type="primary", use_container_width=True):
                    # Create new save
                    save_id = db.create_save(selected_team, season, week=1)
                    save = db.get_save(save_id)
                    load_save_to_session(save)
                    st.session_state.page = 'hub'
                    st.rerun()
            else:
                st.info("No teams found. Please load NFL data first.")
    
    with col2:
        st.markdown("### 📂 Load Game")
        
        latest_save = db.get_latest_save()
        if latest_save:
            st.markdown(f"""
            **Last Save:**
            - Team: {latest_save['team_abbr']}
            - Season: {latest_save['season']}
            - Week: {latest_save['week']}
            """)
            
            if st.button("▶️ Continue", type="secondary", use_container_width=True):
                load_save_to_session(latest_save)
                st.session_state.page = 'hub'
                st.rerun()
        else:
            st.info("No saved games found.")


# ─────────────────────────────────────────────────────────────────────────────
# Team Hub Page
# ─────────────────────────────────────────────────────────────────────────────

def render_team_hub():
    """Render the main team hub page."""
    team = st.session_state.team
    season = st.session_state.season
    week = st.session_state.week
    
    st.markdown(f'<h1 class="main-header">{team} Team Hub</h1>', unsafe_allow_html=True)
    
    # Team stats row
    team_rating = db.get_team_rating(team, season, week)
    
    if team_rating:
        col1, col2, col3, col4, col5 = st.columns(5)
        
        with col1:
            st.metric("Record", f"{team_rating['wins']}-{team_rating['losses']}")
        
        with col2:
            effective_elo = team_rating['elo_base'] + team_rating['elo_roster']
            st.metric("Elo Rating", f"{effective_elo:.0f}")
        
        with col3:
            st.metric("Base Elo", f"{team_rating['elo_base']:.0f}")
        
        with col4:
            roster_adj = team_rating['elo_roster']
            st.metric("Roster Adj", f"{roster_adj:+.1f}")
        
        with col5:
            diff = team_rating['points_for'] - team_rating['points_against']
            st.metric("Point Diff", f"{diff:+d}")
    
    # Salary Cap Widget
    cap_usage = transactions.get_salary_cap_usage(team, season, week)
    cap_limit = transactions.CAP_LIMIT
    cap_pct = min(1.0, cap_usage / cap_limit) if cap_limit else 0
    cap_space = cap_limit - cap_usage
    
    st.markdown("### 💰 Salary Cap")
    col1, col2 = st.columns([3, 1])
    with col1:
        st.progress(cap_pct, text=f"${cap_usage:,.0f} / ${cap_limit:,.0f}")
    with col2:
        color = "positive" if cap_space > 0 else "negative"
        st.markdown(f'<span class="{color}">${cap_space:,.0f} available</span>', unsafe_allow_html=True)
    
    st.markdown("---")
    
    # Show last game result if available
    if st.session_state.last_game_result:
        result = st.session_state.last_game_result
        st.markdown("### 📺 Last Game")
        
        is_home = result['home_team'] == team
        opponent = result['away_team'] if is_home else result['home_team']
        our_pts = result['home_pts'] if is_home else result['away_pts']
        their_pts = result['away_pts'] if is_home else result['home_pts']
        
        won = our_pts > their_pts
        result_text = "WIN" if won else "LOSS"
        result_color = "positive" if won else "negative"
        
        col1, col2, col3 = st.columns([2, 1, 2])
        with col1:
            st.markdown(f"### {team}")
            st.markdown(f"## {our_pts}")
        with col2:
            st.markdown(f'<p class="{result_color}" style="font-size: 1.5rem; text-align: center;">{result_text}</p>', unsafe_allow_html=True)
            st.markdown(f"{'vs' if is_home else '@'} {opponent}")
        with col3:
            st.markdown(f"### {opponent}")
            st.markdown(f"## {their_pts}")
    
    st.markdown("---")
    
    # Depth Chart display
    st.markdown("### 📋 Depth Chart")
    
    roster = db.get_roster(team, season, week)
    
    if roster:
        # Group by position and sort by OVR
        positions = {}
        for player in roster:
            pos = player.get('pos', 'UNK')
            if pos not in positions:
                positions[pos] = []
            positions[pos].append(player)
        
        # Sort each position group by OVR descending
        for pos in positions:
            positions[pos].sort(key=lambda x: x.get('ovr', 0), reverse=True)
        
        # Display in columns by position group with depth
        col1, col2, col3 = st.columns(3)
        
        offense_pos = ['QB', 'RB', 'WR', 'TE', 'OT', 'T', 'OG', 'G', 'C', 'FB']
        defense_pos = ['DE', 'DT', 'LB', 'CB', 'S']
        special_pos = ['K', 'P', 'LS']
        
        def render_depth_chart(pos_list, label):
            st.markdown(f"**{label}**")
            for pos in pos_list:
                if pos in positions:
                    players = positions[pos]
                    if players:
                        starter = players[0]
                        backup_str = ""
                        if len(players) > 1:
                            backups = [f"{p['name']} ({p.get('ovr', 50)})" for p in players[1:3]]
                            backup_str = f" | _Backup: {', '.join(backups)}_"
                        st.markdown(f"`{pos}` **{starter['name']}** ({starter.get('ovr', 50)}){backup_str}")
        
        with col1:
            render_depth_chart(offense_pos, "🏈 Offense")
        
        with col2:
            render_depth_chart(defense_pos, "🛡️ Defense")
        
        with col3:
            render_depth_chart(special_pos, "⚽ Special Teams")
        
        st.markdown(f"**Total Roster Size:** {len(roster)} / 53")
    else:
        st.info("No roster data available.")


# ─────────────────────────────────────────────────────────────────────────────
# Sim Week Page
# ─────────────────────────────────────────────────────────────────────────────

def render_sim_week():
    """Render the simulate week page."""
    team = st.session_state.team
    season = st.session_state.season
    week = st.session_state.week
    
    st.markdown(f'<h1 class="main-header">Week {week} - Simulation</h1>', unsafe_allow_html=True)
    
    # Get opponent
    opponent_info = sim.get_user_opponent(team, season, week)
    
    if not opponent_info:
        st.warning("No game scheduled this week.")
        if st.button("Skip to Next Week"):
            new_save = sim.advance_to_next_week(st.session_state.save_id)
            load_save_to_session(new_save)
            st.rerun()
        return
    
    opponent, is_home = opponent_info
    
    # Pre-game analysis
    team_elo = elo.get_effective_elo(team, season, week)
    opp_elo = elo.get_effective_elo(opponent, season, week)
    
    if is_home:
        win_prob = elo.win_probability(team_elo, opp_elo)
        spread = elo.expected_spread(team_elo, opp_elo)
    else:
        win_prob = 1 - elo.win_probability(opp_elo, team_elo)
        spread = -elo.expected_spread(opp_elo, team_elo)
    
    col1, col2, col3 = st.columns([2, 1, 2])
    
    with col1:
        st.markdown(f"### {'🏠' if is_home else '✈️'} {team}")
        st.markdown(f"**Elo:** {team_elo:.0f}")
        team_rating = db.get_team_rating(team, season, week)
        if team_rating:
            st.markdown(f"**Record:** {team_rating['wins']}-{team_rating['losses']}")
    
    with col2:
        st.markdown("### VS")
        st.markdown(f"**Win Prob:** {win_prob:.1%}")
        st.markdown(f"**Spread:** {spread:+.1f}")
    
    with col3:
        st.markdown(f"### {'✈️' if is_home else '🏠'} {opponent}")
        st.markdown(f"**Elo:** {opp_elo:.0f}")
        opp_rating = db.get_team_rating(opponent, season, week)
        if opp_rating:
            st.markdown(f"**Record:** {opp_rating['wins']}-{opp_rating['losses']}")
    
    st.markdown("---")
    
    # Check if we have a result to display
    if 'last_game_result' in st.session_state and st.session_state.last_game_result:
        result = st.session_state.last_game_result
        
        # Show final score
        st.markdown("## 🏈 Game Result")
        home = result.get('home_team', team if is_home else opponent)
        away = result.get('away_team', opponent if is_home else team)
        home_pts = result.get('home_pts', 0)
        away_pts = result.get('away_pts', 0)
        
        st.markdown(f"### **{away}** {away_pts} @ **{home}** {home_pts}")
        
        # Team Stats
        with st.expander("📊 Team Stats", expanded=True):
            team_stats = result.get('box', {}).get('stats', {})
            if team_stats:
                cols = st.columns(2)
                for i, (t, stats) in enumerate(team_stats.items()):
                    with cols[i]:
                        st.markdown(f"**{t}**")
                        if isinstance(stats, dict):
                            st.write(f"Plays: {stats.get('plays', 'N/A')}")
                            st.write(f"Total Yards: {stats.get('total_yds', stats.get('total_yds', 'N/A'))}")
                            st.write(f"Pass Yards: {stats.get('pass_yds', 'N/A')}")
                            st.write(f"Rush Yards: {stats.get('rush_yds', 'N/A')}")
                            st.write(f"Turnovers: {stats.get('turnovers', 0)}")
        
        # Player Stats
        player_stats = result.get('player_stats', {})
        if player_stats:
            # Get player names
            player_names = {}
            with db.get_connection() as conn:
                for pid in player_stats.keys():
                    row = conn.execute("SELECT name FROM players WHERE player_id = ?", (pid,)).fetchone()
                    if row:
                        player_names[pid] = row['name']
                    else:
                        player_names[pid] = pid[:12]
            
            # Passing Stats
            passers = [(pid, ps) for pid, ps in player_stats.items() if ps.get('pass_att', 0) > 0]
            if passers:
                with st.expander("🎯 Passing Stats", expanded=True):
                    passing_data = []
                    for pid, ps in sorted(passers, key=lambda x: x[1].get('pass_yds', 0), reverse=True):
                        passing_data.append({
                            'Player': player_names.get(pid, pid),
                            'Team': ps.get('team', ''),
                            'Cmp/Att': f"{ps.get('pass_cmp', 0)}/{ps.get('pass_att', 0)}",
                            'Yards': ps.get('pass_yds', 0),
                            'TD': ps.get('pass_tds', 0),
                            'INT': ps.get('pass_int', 0),
                        })
                    st.dataframe(pd.DataFrame(passing_data), hide_index=True, use_container_width=True)
            
            # Rushing Stats
            rushers = [(pid, ps) for pid, ps in player_stats.items() if ps.get('rush_att', 0) > 0]
            if rushers:
                with st.expander("🏃 Rushing Stats", expanded=True):
                    rushing_data = []
                    for pid, ps in sorted(rushers, key=lambda x: x[1].get('rush_yds', 0), reverse=True):
                        rushing_data.append({
                            'Player': player_names.get(pid, pid),
                            'Team': ps.get('team', ''),
                            'Carries': ps.get('rush_att', 0),
                            'Yards': ps.get('rush_yds', 0),
                            'TD': ps.get('rush_tds', 0),
                            'Fumbles': ps.get('fumbles', 0),
                        })
                    st.dataframe(pd.DataFrame(rushing_data), hide_index=True, use_container_width=True)
            
            # Receiving Stats
            receivers = [(pid, ps) for pid, ps in player_stats.items() if ps.get('targets', 0) > 0]
            if receivers:
                with st.expander("📡 Receiving Stats", expanded=True):
                    receiving_data = []
                    for pid, ps in sorted(receivers, key=lambda x: x[1].get('rec_yds', 0), reverse=True):
                        receiving_data.append({
                            'Player': player_names.get(pid, pid),
                            'Team': ps.get('team', ''),
                            'Tgt': ps.get('targets', 0),
                            'Rec': ps.get('receptions', 0),
                            'Yards': ps.get('rec_yds', 0),
                            'TD': ps.get('rec_tds', 0),
                        })
                    st.dataframe(pd.DataFrame(receiving_data), hide_index=True, use_container_width=True)
        
        st.markdown("---")
        
        if st.button("➡️ Continue to Next Week", type="primary", use_container_width=True):
            # Also simulate remaining games
            sim.simulate_week(season, week, user_team=team)
            
            # Clear result and advance
            st.session_state.last_game_result = None
            new_save = sim.advance_to_next_week(st.session_state.save_id)
            load_save_to_session(new_save)
            st.session_state.page = 'hub'
            st.rerun()
    else:
        # No result yet - show Simulate button
        if st.button("🎮 Simulate Game", type="primary", use_container_width=True):
            with st.spinner("Simulating game..."):
                # Simulate the user's game
                result = sim.simulate_user_game_only(team, season, week)
                
                if result:
                    st.session_state.last_game_result = result
                    st.rerun()


# ─────────────────────────────────────────────────────────────────────────────
# Standings Page
# ─────────────────────────────────────────────────────────────────────────────

def render_standings():
    """Render the league standings page."""
    season = st.session_state.season
    week = st.session_state.week
    
    st.markdown(f'<h1 class="main-header">League Standings</h1>', unsafe_allow_html=True)
    st.markdown(f"**Season {season} - Week {week}**")
    
    standings = db.get_standings(season, week)
    
    if standings:
        # Convert to DataFrame for display
        df_data = []
        for i, team in enumerate(standings, 1):
            eff_elo = team['elo_base'] + team['elo_roster']
            diff = team['points_for'] - team['points_against']
            df_data.append({
                'Rank': i,
                'Team': team['team_abbr'],
                'W': team['wins'],
                'L': team['losses'],
                'PF': team['points_for'],
                'PA': team['points_against'],
                'Diff': f"{diff:+d}",
                'Elo': f"{eff_elo:.0f}"
            })
        
        df = pd.DataFrame(df_data)
        
        # Highlight user's team
        def highlight_user_team(row):
            if row['Team'] == st.session_state.team:
                return ['background-color: rgba(233, 69, 96, 0.3)'] * len(row)
            return [''] * len(row)
        
        styled_df = df.style.apply(highlight_user_team, axis=1)
        st.dataframe(styled_df, hide_index=True, use_container_width=True)
    else:
        st.info("No standings data available.")


# ─────────────────────────────────────────────────────────────────────────────
# Schedule Page
# ─────────────────────────────────────────────────────────────────────────────

def render_schedule():
    """Render the full season schedule page."""
    team = st.session_state.team
    season = st.session_state.season
    current_week = st.session_state.week
    
    st.markdown(f'<h1 class="main-header">{team} {season} Schedule</h1>', unsafe_allow_html=True)
    
    # Get team schedule
    schedule = db.get_team_schedule(team, season)
    
    if schedule:
        for game in schedule:
            week_num = game['week']
            is_home = game['home_team'] == team
            opponent = game['away_team'] if is_home else game['home_team']
            location = "vs" if is_home else "@"
            
            # Determine status
            played = game.get('simulated', 0) == 1
            home_pts = game.get('home_pts')
            away_pts = game.get('away_pts')
            
            col1, col2, col3, col4 = st.columns([1, 2, 2, 1])
            
            with col1:
                if week_num == current_week:
                    st.markdown(f"**➡️ Week {week_num}**")
                else:
                    st.markdown(f"Week {week_num}")
            
            with col2:
                st.markdown(f"{location} **{opponent}**")
            
            with col3:
                if played and home_pts is not None:
                    our_pts = home_pts if is_home else away_pts
                    their_pts = away_pts if is_home else home_pts
                    won = our_pts > their_pts
                    result = "W" if won else "L"
                    color = "positive" if won else "negative"
                    st.markdown(f'<span class="{color}">{result} {our_pts}-{their_pts}</span>', unsafe_allow_html=True)
                else:
                    st.markdown("_Pending_")
            
            with col4:
                if week_num == current_week and not played:
                    if st.button("Sim", key=f"sim_week_{week_num}"):
                        st.session_state.page = 'sim'
                        st.rerun()
    else:
        st.info("No schedule data available.")


# ─────────────────────────────────────────────────────────────────────────────
# Trade Page
# ─────────────────────────────────────────────────────────────────────────────

def render_trade_page():
    """Render the trade page."""
    team = st.session_state.team
    season = st.session_state.season
    week = st.session_state.week
    
    st.markdown(f'<h1 class="main-header">Trade Center</h1>', unsafe_allow_html=True)
    
    # Get roster
    roster = db.get_roster(team, season, week)
    
    if not roster:
        st.warning("No players on roster to trade.")
        return
    
    col1, col2 = st.columns(2)
    
    with col1:
        st.markdown("### Your Players")
        player_options = {f"{p['name']} ({p['pos']}) - {p.get('ovr', 50)} OVR": p for p in roster}
        selected_outgoing = st.selectbox("Select player to trade:", list(player_options.keys()))
        outgoing_player = player_options.get(selected_outgoing)
    
    with col2:
        st.markdown("### Trade Partner")
        all_teams = db.get_all_teams()
        other_teams = [t for t in all_teams if t != team]
        partner_team = st.selectbox("Select team:", other_teams)
        
        if partner_team:
            partner_roster = db.get_roster(partner_team, season, week)
            incoming_options = {f"{p['name']} ({p['pos']}) - {p.get('ovr', 50)} OVR": p for p in partner_roster}
            selected_incoming = st.selectbox("Select player to receive:", list(incoming_options.keys()))
            incoming_player = incoming_options.get(selected_incoming)
    
    st.markdown("---")
    
    if outgoing_player and incoming_player:
        # Trade evaluation
        eval_result = transactions.propose_trade_value(outgoing_player, incoming_player)
        
        col1, col2, col3 = st.columns(3)
        with col1:
            st.metric("You Send", outgoing_player['name'], f"{outgoing_player.get('ovr', 50)} OVR")
        with col2:
            st.markdown(f"**{eval_result['fairness']}**")
            st.markdown(f"Recommendation: **{eval_result['recommendation'].upper()}**")
        with col3:
            st.metric("You Receive", incoming_player['name'], f"{incoming_player.get('ovr', 50)} OVR")
        
        # Cap Impact Analysis
        with db.get_connection() as conn:
            c_out = conn.execute("SELECT salary FROM contracts WHERE player_id = ?", (outgoing_player['player_id'],)).fetchone()
            c_in = conn.execute("SELECT salary FROM contracts WHERE player_id = ?", (incoming_player['player_id'],)).fetchone()
        
        sal_out = c_out['salary'] if c_out else 0
        sal_in = c_in['salary'] if c_in else 0
        net_cap = sal_out - sal_in
        
        st.markdown("### 💰 Cap Impact")
        col_cap1, col_cap2 = st.columns(2)
        with col_cap1:
            st.markdown(f"Outgoing Salary: ${sal_out:,.0f}")
            st.markdown(f"Incoming Salary: ${sal_in:,.0f}")
        with col_cap2:
            color = "positive" if net_cap >= 0 else "negative"
            st.markdown(f'Net Cap Impact: <span class="{color}">${net_cap:+,.0f}</span>', unsafe_allow_html=True)
        
        if st.button("✅ Execute Trade", type="primary"):
            try:
                result = transactions.execute_trade(
                    team, outgoing_player['player_id'],
                    partner_team, incoming_player['player_id'],
                    season, week
                )
                st.success(f"Trade completed! You traded {outgoing_player['name']} for {incoming_player['name']}.")
                st.rerun()
            except Exception as e:
                st.error(f"Trade failed: {e}")


# ─────────────────────────────────────────────────────────────────────────────
# Free Agents Page
# ─────────────────────────────────────────────────────────────────────────────

def render_free_agents():
    """Render the free agents page."""
    team = st.session_state.team
    season = st.session_state.season
    week = st.session_state.week
    
    st.markdown(f'<h1 class="main-header">Free Agents</h1>', unsafe_allow_html=True)
    
    # Cap Space Display
    cap_usage = transactions.get_salary_cap_usage(team, season, week)
    cap_limit = transactions.CAP_LIMIT
    cap_space = cap_limit - cap_usage
    
    col_cap1, col_cap2 = st.columns(2)
    with col_cap1:
        st.metric("Available Cap Space", f"${cap_space:,.0f}")
    with col_cap2:
        roster = db.get_roster(team, season, week)
        roster_size = len(roster)
        st.metric("Roster Spots", f"{53 - roster_size} open")
    
    st.markdown("---")
    
    # Position filter
    positions = ['All', 'QB', 'RB', 'WR', 'TE', 'OT', 'OG', 'C', 'DE', 'DT', 'LB', 'CB', 'S', 'K', 'P']
    selected_pos = st.selectbox("Filter by position:", positions)
    
    # Get free agents
    pos_filter = None if selected_pos == 'All' else selected_pos
    fas = db.get_free_agents(season, position=pos_filter, limit=50)
    
    if fas:
        for fa in fas:
            # Get contract info for salary
            with db.get_connection() as conn:
                contract = conn.execute("SELECT salary FROM contracts WHERE player_id = ?", (fa['player_id'],)).fetchone()
                fa_data = conn.execute("SELECT previous_team, market_value, fa_type FROM free_agents_data WHERE player_id = ?", (fa['player_id'],)).fetchone()
            
            salary = contract['salary'] if contract else 1_000_000
            prev_team = fa_data['previous_team'] if fa_data else "Unknown"
            market_val = fa_data['market_value'] if fa_data else salary
            fa_type = fa_data['fa_type'] if fa_data else "UFA"
            
            col1, col2, col3, col4 = st.columns([3, 1, 2, 1])
            
            with col1:
                age = fa.get('age', '--')
                st.markdown(f"**{fa['name']}** - `{fa['pos']}` | Age: {age}")
                st.markdown(f"_Prev: {prev_team} | Type: {fa_type}_")
            
            with col2:
                st.markdown(f"**{fa.get('ovr', 50)} OVR**")
            
            with col3:
                st.markdown(f"Salary: ${salary:,.0f}")
                if market_val:
                    st.markdown(f"_Market: ${market_val:,.0f}_")
            
            with col4:
                can_sign = roster_size < 53 and cap_space >= salary
                if can_sign:
                    if st.button("Sign", key=f"sign_{fa['player_id']}"):
                        try:
                            transactions.sign_player(team, fa['player_id'], season, week)
                            st.success(f"Signed {fa['name']}!")
                            st.rerun()
                        except Exception as e:
                            st.error(str(e))
                elif roster_size >= 53:
                    st.markdown("Roster Full")
    else:
        st.info("No free agents available.")


# ─────────────────────────────────────────────────────────────────────────────
# Release Page
# ─────────────────────────────────────────────────────────────────────────────

def render_release_page():
    """Render the release player page."""
    team = st.session_state.team
    season = st.session_state.season
    week = st.session_state.week
    
    st.markdown(f'<h1 class="main-header">Release Player</h1>', unsafe_allow_html=True)
    
    roster = db.get_roster(team, season, week)
    
    if roster:
        st.markdown(f"**Roster Size:** {len(roster)} / 53")
        st.markdown("---")
        
        for player in roster:
            col1, col2, col3 = st.columns([3, 1, 1])
            
            with col1:
                st.markdown(f"**{player['name']}** - `{player['pos']}`")
            
            with col2:
                st.markdown(f"{player.get('ovr', 50)} OVR")
            
            with col3:
                if st.button("Release", key=f"release_{player['player_id']}", type="secondary"):
                    try:
                        transactions.release_player(team, player['player_id'], season, week)
                        st.success(f"Released {player['name']}")
                        st.rerun()
                    except Exception as e:
                        st.error(str(e))
    else:
        st.info("No players on roster.")


# ─────────────────────────────────────────────────────────────────────────────
# Draft Page
# ─────────────────────────────────────────────────────────────────────────────

def render_draft_page():
    """Render the draft page."""
    team = st.session_state.team
    season = st.session_state.season
    
    st.markdown(f'<h1 class="main-header">{season} NFL Draft</h1>', unsafe_allow_html=True)
    
    # Check if draft class exists
    prospects = db.get_available_prospects(season)
    
    if not prospects:
        st.info("Generating draft class...")
        ratings.generate_draft_class(season, num_prospects=260)
        st.rerun()
    
    # Position filter
    positions = ['All', 'QB', 'RB', 'WR', 'TE', 'OT', 'OG', 'C', 'DE', 'DT', 'LB', 'CB', 'S']
    selected_pos = st.selectbox("Filter by position:", positions)
    
    # Filter prospects
    if selected_pos != 'All':
        prospects = [p for p in prospects if p['pos'] == selected_pos]
    
    st.markdown(f"**Available Prospects:** {len(prospects)}")
    st.markdown("---")
    
    # Draft board
    for prospect in prospects[:30]:  # Show top 30
        col1, col2, col3, col4 = st.columns([3, 1, 2, 1])
        
        with col1:
            st.markdown(f"**{prospect['name']}** - `{prospect['pos']}`")
            st.markdown(f"*{prospect.get('college', 'Unknown')}*")
        
        with col2:
            st.markdown(f"**{prospect['ovr']} OVR**")
        
        with col3:
            st.markdown(prospect.get('summary', ''))
        
        with col4:
            if st.button("Draft", key=f"draft_{prospect['id']}"):
                try:
                    # Get current draft position (simplified)
                    drafted = db.get_draft_results(season)
                    pick_num = len(drafted) + 1
                    round_num = (pick_num - 1) // 32 + 1
                    
                    result = transactions.draft_player(team, prospect['id'], round_num, pick_num, season)
                    st.success(f"Drafted {prospect['name']}!")
                    st.rerun()
                except Exception as e:
                    st.error(str(e))
    
    st.markdown("---")
    
    # Start new season button
    if st.button("🏈 Start New Season", type="primary"):
        new_save = sim.advance_to_next_season(st.session_state.save_id)
        load_save_to_session(new_save)
        st.session_state.page = 'hub'
        st.rerun()


# ─────────────────────────────────────────────────────────────────────────────
# Main App
# ─────────────────────────────────────────────────────────────────────────────

def main():
    """Main app entry point."""
    init_session_state()
    
    # Initialize database
    db.init_db()
    
    # Render sidebar
    render_sidebar()
    
    # Route to appropriate page
    page = st.session_state.page
    
    if page == 'start' or not st.session_state.save_id:
        render_start_page()
    elif page == 'hub':
        render_team_hub()
    elif page == 'sim':
        render_sim_week()
    elif page == 'standings':
        render_standings()
    elif page == 'schedule':
        render_schedule()
    elif page == 'trade':
        render_trade_page()
    elif page == 'free_agents':
        render_free_agents()
    elif page == 'release':
        render_release_page()
    elif page == 'draft':
        render_draft_page()
    else:
        render_start_page()


if __name__ == "__main__":
    main()
