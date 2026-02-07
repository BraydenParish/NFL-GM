"""
Ingest NFL schedule from CSV.
"""
import csv
from pathlib import Path
from engine import db

def ingest_schedule(csv_path: str, season: int = 2025):
    """Parse schedule CSV and populate database."""
    count = 0
    with open(csv_path, 'r', encoding='utf-8-sig') as f:
        reader = csv.DictReader(f)
        for row in reader:
            week = int(row['week'])
            home = row['home_team']
            away = row['away_team']
            
            # Use existing db function
            db.add_schedule_game(season, week, home, away)
            count += 1
            
    print(f"Imported {count} games for {season} season.")

if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("csv", help="Path to schedule.csv")
    args = parser.parse_args()
    
    ingest_schedule(args.csv)
