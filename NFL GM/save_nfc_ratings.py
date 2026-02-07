"""Script to save scraped NFC ratings and apply all to database."""
import json
from engine import madden_ratings

# NFC West/East data from successful scrape
nfc_data = [
  {"name":"Lane Johnson","position":"RT","ovr":65,"team_abbr":"PHI"},
  {"name":"Saquon Barkley","position":"HB","ovr":92,"team_abbr":"PHI"},
  {"name":"DeVonta Smith","position":"WR","ovr":91,"team_abbr":"PHI"},
  {"name":"Jordan Mailata","position":"LT","ovr":68,"team_abbr":"PHI"},
  {"name":"Zack Baun","position":"WILL","ovr":53,"team_abbr":"PHI"},
  {"name":"A.J. Brown","position":"WR","ovr":89,"team_abbr":"PHI"},
  {"name":"Jalen Carter","position":"DT","ovr":98,"team_abbr":"PHI"},
  {"name":"Quinyon Mitchell","position":"CB","ovr":89,"team_abbr":"PHI"},
  {"name":"Dallas Goedert","position":"TE","ovr":88,"team_abbr":"PHI"},
  {"name":"Cooper DeJean","position":"CB","ovr":85,"team_abbr":"PHI"},
  {"name":"Landon Dickerson","position":"LG","ovr":69,"team_abbr":"PHI"},
  {"name":"Jalen Hurts","position":"QB","ovr":83,"team_abbr":"PHI"},
  {"name":"Nolan Smith Jr","position":"LEDG","ovr":83,"team_abbr":"PHI"},
  {"name":"Jordan Davis","position":"DT","ovr":90,"team_abbr":"PHI"},
  {"name":"Jaelan Phillips","position":"REDG","ovr":50,"team_abbr":"PHI"},
  {"name":"Braden Mann","position":"P","ovr":79,"team_abbr":"PHI"},
  {"name":"Jake Elliott","position":"K","ovr":79,"team_abbr":"PHI"},
  {"name":"Jihaad Campbell","position":"MIKE","ovr":79,"team_abbr":"PHI"},
  {"name":"Reed Blankenship","position":"FS","ovr":79,"team_abbr":"PHI"},
  {"name":"Jaire Alexander","position":"CB","ovr":78,"team_abbr":"PHI"},
  {"name":"Nakobe Dean","position":"MIKE","ovr":78,"team_abbr":"PHI"},
  {"name":"Brandon Graham","position":"LEDG","ovr":55,"team_abbr":"PHI"},
  {"name":"Cam Jurgens","position":"C","ovr":51,"team_abbr":"PHI"},
  {"name":"Tank Bigsby","position":"HB","ovr":77,"team_abbr":"PHI"},
  {"name":"Michael Carter II","position":"CB","ovr":76,"team_abbr":"PHI"},
  {"name":"A.J. Dillon","position":"HB","ovr":75,"team_abbr":"PHI"},
  {"name":"Adoree' Jackson","position":"CB","ovr":75,"team_abbr":"PHI"},
  {"name":"Josh Uche","position":"REDG","ovr":75,"team_abbr":"PHI"},
  {"name":"Marcus Epps","position":"FS","ovr":75,"team_abbr":"PHI"},
  {"name":"Moro Ojomo","position":"DT","ovr":97,"team_abbr":"PHI"},
  {"name":"Andrew Mukuba","position":"SS","ovr":74,"team_abbr":"PHI"},
  {"name":"Jahan Dotson","position":"WR","ovr":74,"team_abbr":"PHI"},
  {"name":"CeeDee Lamb","position":"WR","ovr":88,"team_abbr":"DAL"},
  {"name":"Dak Prescott","position":"QB","ovr":91,"team_abbr":"DAL"},
  {"name":"Quinnen Williams","position":"DT","ovr":92,"team_abbr":"DAL"},
  {"name":"George Pickens","position":"WR","ovr":88,"team_abbr":"DAL"},
  {"name":"Tyler Smith","position":"LG","ovr":73,"team_abbr":"DAL"},
  {"name":"Brandon Aubrey","position":"K","ovr":87,"team_abbr":"DAL"},
  {"name":"Javonte Williams","position":"HB","ovr":85,"team_abbr":"DAL"},
  {"name":"DaRon Bland","position":"CB","ovr":82,"team_abbr":"DAL"},
  {"name":"Jake Ferguson","position":"TE","ovr":87,"team_abbr":"DAL"},
  {"name":"Bryan Anger","position":"P","ovr":79,"team_abbr":"DAL"},
  {"name":"Kenny Clark","position":"DT","ovr":95,"team_abbr":"DAL"},
  {"name":"Malik Hooker","position":"FS","ovr":78,"team_abbr":"DAL"},
  {"name":"DeMarvion Overshown","position":"WILL","ovr":77,"team_abbr":"DAL"},
  {"name":"Osa Odighizuwa","position":"DT","ovr":97,"team_abbr":"DAL"},
  {"name":"Jonathan Mingo","position":"WR","ovr":81,"team_abbr":"DAL"},
  {"name":"Andrew Thomas","position":"LT","ovr":78,"team_abbr":"NYG"},
  {"name":"Dexter Lawrence II","position":"DT","ovr":97,"team_abbr":"NYG"},
  {"name":"Brian Burns","position":"REDG","ovr":89,"team_abbr":"NYG"},
  {"name":"Malik Nabers","position":"WR","ovr":86,"team_abbr":"NYG"},
  {"name":"Jevon Holland","position":"FS","ovr":83,"team_abbr":"NYG"},
  {"name":"Wan'Dale Robinson","position":"WR","ovr":83,"team_abbr":"NYG"},
  {"name":"Tyrone Tracy Jr.","position":"HB","ovr":79,"team_abbr":"NYG"},
  {"name":"Kayvon Thibodeaux","position":"LEDG","ovr":78,"team_abbr":"NYG"},
  {"name":"Theo Johnson","position":"TE","ovr":84,"team_abbr":"NYG"},
  {"name":"Dane Belton","position":"SS","ovr":76,"team_abbr":"NYG"},
  {"name":"Devin Singletary","position":"HB","ovr":76,"team_abbr":"NYG"},
  {"name":"Jon Runyan","position":"LG","ovr":76,"team_abbr":"NYG"},
  {"name":"Deonte Banks","position":"CB","ovr":75,"team_abbr":"NYG"},
  {"name":"Roy Robertson-Harris","position":"DT","ovr":95,"team_abbr":"NYG"},
  {"name":"Laremy Tunsil","position":"LT","ovr":78,"team_abbr":"WAS"},
  {"name":"Terry McLaurin","position":"WR","ovr":90,"team_abbr":"WAS"},
  {"name":"Da'Ron Payne","position":"DT","ovr":94,"team_abbr":"WAS"},
  {"name":"Marshon Lattimore","position":"CB","ovr":84,"team_abbr":"WAS"},
  {"name":"Deebo Samuel","position":"WR","ovr":81,"team_abbr":"WAS"},
  {"name":"Von Miller","position":"LEDG","ovr":81,"team_abbr":"WAS"},
  {"name":"Dorance Armstrong","position":"LEDG","ovr":92,"team_abbr":"WAS"},
  {"name":"Frankie Luvu","position":"WILL","ovr":79,"team_abbr":"WAS"},
  {"name":"Jayden Daniels","position":"QB","ovr":79,"team_abbr":"WAS"},
  {"name":"Zach Ertz","position":"TE","ovr":86,"team_abbr":"WAS"},
  {"name":"Austin Ekeler","position":"HB","ovr":76,"team_abbr":"WAS"},
  {"name":"Jer'Zhan Newton","position":"DT","ovr":95,"team_abbr":"WAS"},
  {"name":"George Kittle","position":"TE","ovr":85,"team_abbr":"SF"},
  {"name":"Christian McCaffrey","position":"HB","ovr":96,"team_abbr":"SF"},
  {"name":"Nick Bosa","position":"LEDG","ovr":97,"team_abbr":"SF"},
  {"name":"Brock Purdy","position":"QB","ovr":86,"team_abbr":"SF"},
  {"name":"Brandon Aiyuk","position":"WR","ovr":84,"team_abbr":"SF"},
  {"name":"Deommodore Lenoir","position":"CB","ovr":81,"team_abbr":"SF"},
  {"name":"Jauan Jennings","position":"WR","ovr":81,"team_abbr":"SF"},
  {"name":"Ricky Pearsall","position":"WR","ovr":80,"team_abbr":"SF"},
  {"name":"Kendrick Bourne","position":"WR","ovr":84,"team_abbr":"SF"},
  {"name":"Mykel Williams","position":"REDG","ovr":98,"team_abbr":"SF"},
  {"name":"Yetur Gross-Matos","position":"LEDG","ovr":94,"team_abbr":"SF"},
  {"name":"Clelin Ferrell","position":"REDG","ovr":96,"team_abbr":"SF"},
  {"name":"Kevin Givens","position":"DT","ovr":90,"team_abbr":"SF"},
  {"name":"Alfred Collins","position":"DT","ovr":95,"team_abbr":"SF"},
  {"name":"Jaxon Smith-Njigba","position":"WR","ovr":94,"team_abbr":"SEA"},
  {"name":"Devon Witherspoon","position":"CB","ovr":90,"team_abbr":"SEA"},
  {"name":"Kenneth Walker","position":"HB","ovr":88,"team_abbr":"SEA"},
  {"name":"Leonard Williams","position":"DT","ovr":99,"team_abbr":"SEA"},
  {"name":"DeMarcus Lawrence","position":"LEDG","ovr":85,"team_abbr":"SEA"},
  {"name":"Julian Love","position":"FS","ovr":85,"team_abbr":"SEA"},
  {"name":"Michael Dickson","position":"P","ovr":85,"team_abbr":"SEA"},
  {"name":"Cooper Kupp","position":"WR","ovr":84,"team_abbr":"SEA"},
  {"name":"Ernest Jones","position":"MIKE","ovr":82,"team_abbr":"SEA"},
  {"name":"Jason Myers","position":"K","ovr":82,"team_abbr":"SEA"},
  {"name":"Zach Charbonnet","position":"HB","ovr":82,"team_abbr":"SEA"},
  {"name":"Byron Murphy","position":"DT","ovr":91,"team_abbr":"SEA"},
  {"name":"Tariq Woolen","position":"CB","ovr":81,"team_abbr":"SEA"},
  {"name":"Rashid Shaheed","position":"WR","ovr":79,"team_abbr":"SEA"},
  {"name":"Jarran Reed","position":"DT","ovr":90,"team_abbr":"SEA"},
  {"name":"AJ Barner","position":"TE","ovr":88,"team_abbr":"SEA"},
  {"name":"Matthew Stafford","position":"QB","ovr":98,"team_abbr":"LA"},
  {"name":"Puka Nacua","position":"WR","ovr":97,"team_abbr":"LA"},
  {"name":"Davante Adams","position":"WR","ovr":90,"team_abbr":"LA"},
  {"name":"Kyren Williams","position":"HB","ovr":89,"team_abbr":"LA"},
  {"name":"Jared Verse","position":"LEDG","ovr":88,"team_abbr":"LA"},
  {"name":"Kobie Turner","position":"DT","ovr":91,"team_abbr":"LA"},
  {"name":"Byron Young","position":"REDG","ovr":84,"team_abbr":"LA"},
  {"name":"Kamren Curl","position":"SS","ovr":84,"team_abbr":"LA"},
  {"name":"Poona Ford","position":"DT","ovr":95,"team_abbr":"LA"},
  {"name":"Kamren Kinchens","position":"FS","ovr":81,"team_abbr":"LA"},
  {"name":"Decobie Durant","position":"CB","ovr":80,"team_abbr":"LA"},
  {"name":"Rob Havenstein","position":"RT","ovr":79,"team_abbr":"LA"},
  {"name":"Blake Corum","position":"HB","ovr":78,"team_abbr":"LA"},
  {"name":"Roger McCreary","position":"CB","ovr":78,"team_abbr":"LA"},
  {"name":"Tyler Davis","position":"DT","ovr":90,"team_abbr":"LA"},
  {"name":"Colby Parkinson","position":"TE","ovr":84,"team_abbr":"LA"},
  {"name":"Tyler Higbee","position":"TE","ovr":89,"team_abbr":"LA"},
  {"name":"Jordan Whittington","position":"WR","ovr":88,"team_abbr":"LA"},
  {"name":"Trey McBride","position":"TE","ovr":85,"team_abbr":"ARI"},
  {"name":"Budda Baker","position":"SS","ovr":90,"team_abbr":"ARI"},
  {"name":"Josh Sweat","position":"REDG","ovr":84,"team_abbr":"ARI"},
  {"name":"Jalen Thompson","position":"FS","ovr":83,"team_abbr":"ARI"},
  {"name":"James Conner","position":"HB","ovr":83,"team_abbr":"ARI"},
  {"name":"Calais Campbell","position":"DT","ovr":93,"team_abbr":"ARI"},
  {"name":"Michael Wilson","position":"WR","ovr":81,"team_abbr":"ARI"},
  {"name":"Marvin Harrison Jr.","position":"WR","ovr":80,"team_abbr":"ARI"},
  {"name":"Mack Wilson","position":"WILL","ovr":79,"team_abbr":"ARI"},
  {"name":"Walter Nolen","position":"DT","ovr":97,"team_abbr":"ARI"},
  {"name":"Trey Benson","position":"HB","ovr":77,"team_abbr":"ARI"},
  {"name":"Dalvin Tomlinson","position":"DT","ovr":94,"team_abbr":"ARI"},
  {"name":"Kyler Murray","position":"QB","ovr":75,"team_abbr":"ARI"},
  {"name":"Bilal Nichols","position":"DT","ovr":92,"team_abbr":"ARI"}
]

def main():
    cache_path = madden_ratings.get_madden_ratings_cache_path()
    
    # Load existing data
    if cache_path.exists():
        with open(cache_path, 'r') as f:
            existing = json.load(f)
        print(f"Existing records: {len(existing)}")
    else:
        existing = []
        print("No existing cache, starting fresh")
    
    # Track existing teams to avoid duplicates
    existing_teams = set(p.get('team_abbr') for p in existing)
    new_teams = set(p.get('team_abbr') for p in nfc_data)
    
    # Only add teams that don't already exist
    teams_to_add = new_teams - existing_teams
    if teams_to_add:
        new_players = [p for p in nfc_data if p.get('team_abbr') in teams_to_add]
        existing.extend(new_players)
        print(f"Added {len(new_players)} players from teams: {teams_to_add}")
    else:
        print(f"Teams {new_teams} already in cache, skipping")
    
    # Save
    with open(cache_path, 'w') as f:
        json.dump(existing, f, indent=2)
    print(f"Total records in cache: {len(existing)}")
    
    # Show summary by team
    from collections import Counter
    team_counts = Counter(p.get('team_abbr') for p in existing)
    print(f"\nTeams in cache ({len(team_counts)} total):")
    for team, count in sorted(team_counts.items()):
        print(f"  {team}: {count} players")

if __name__ == "__main__":
    main()
