"""
Apply schema updates to the database.
"""
from engine import db

def main():
    print(f"Applying schema to {db.DB_PATH}...")
    db.init_db()
    print("Schema applied successfully.")

if __name__ == "__main__":
    main()
