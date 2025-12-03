import pandas as pd
from pathlib import Path
import os

# Load the schedule data
file_loc = 'pbp.csv'
df = pd.read_csv(file_loc)

print("Checking for missing games...\n")
print("=" * 80)

total_expected = 0
total_found = 0
total_missing = 0

# Check each season from 1997 to 2025
for season in range(1997, 2026):
    season_dir = Path(f"{season}_pbp")

    # Skip if folder doesn't exist yet
    if not season_dir.exists():
        season_games = df[df['season'] == season]
        print(f"\nSeason {season}: Folder not created yet ({len(season_games)} games expected)")
        continue

    # Get expected games for this season
    season_games = df[df['season'] == season].copy()

    # Get actual CSV files in the folder
    csv_files = set(f.name for f in season_dir.glob("*.csv"))

    # Track missing games
    missing_games = []

    for idx, row in season_games.iterrows():
        date = row['Date']
        home_abbrev = row['Home_Abbrev']
        expected_filename = f"{date}-{home_abbrev}.csv"

        if expected_filename not in csv_files:
            missing_games.append({
                'date': date,
                'home': row['Home/Neutral'],
                'away': row['Visitor/Neutral'],
                'filename': expected_filename,
                'url': row['pbp_url']
            })

    # Update totals
    expected_count = len(season_games)
    found_count = expected_count - len(missing_games)
    total_expected += expected_count
    total_found += found_count
    total_missing += len(missing_games)

    # Print season summary
    print(f"\nSeason {season}:")
    print(f"  Expected: {expected_count} games")
    print(f"  Found:    {found_count} games ({found_count/expected_count*100:.1f}%)")
    print(f"  Missing:  {len(missing_games)} games")

    # Print missing games if any
    if missing_games:
        print(f"\n  Missing games:")
        for game in missing_games[:10]:  # Show first 10
            print(f"    {game['date']}: {game['away']} @ {game['home']} ({game['filename']})")

        if len(missing_games) > 10:
            print(f"    ... and {len(missing_games) - 10} more")

        # Save full list to file
        missing_df = pd.DataFrame(missing_games)
        missing_file = season_dir / f"_missing_games_{season}.csv"
        missing_df.to_csv(missing_file, index=False)
        print(f"\n  Full list saved to: {missing_file}")

print("\n" + "=" * 80)
print(f"\nOVERALL SUMMARY:")
print(f"  Total Expected: {total_expected} games")
print(f"  Total Found:    {total_found} games ({total_found/total_expected*100:.1f}%)")
print(f"  Total Missing:  {total_missing} games")
print("=" * 80)
