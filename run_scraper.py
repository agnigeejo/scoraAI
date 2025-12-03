"""
Run the box score scraper on pre-1984 schedule

Usage:
    python run_scraper.py 1983              # Scrape 1982-83 season
    python run_scraper.py 1980 1983         # Scrape 1979-80 through 1982-83
    python run_scraper.py all               # Scrape all seasons
"""
import asyncio
import pandas as pd
import sys
from box_score_scraper import scrape_season

async def main():
    # Load the schedule
    df = pd.read_csv("box_score_url.csv", low_memory=False)

    # Rename column to match what scraper expects
    df = df.rename(columns={'season_id': 'season', 'box_score_url': 'boxscore_url'})

    print(f"Loaded {len(df)} total games")
    print(f"Seasons available: {min(df['season'].unique())}-{max(df['season'].unique())}")

    # Parse command line arguments
    if len(sys.argv) == 1:
        # No arguments - show usage
        print("\nUsage:")
        print("  python run_scraper.py 1983              # Scrape 1982-83 season")
        print("  python run_scraper.py 1980 1983         # Scrape 1979-80 through 1982-83")
        print("  python run_scraper.py all               # Scrape all seasons")
        return

    elif sys.argv[1].lower() == 'all':
        # Scrape all seasons
        print("\nScraping all seasons...")
        for season in sorted(df['season'].unique()):
            await scrape_season(df, season)

    elif len(sys.argv) == 2:
        # Single season
        season = int(sys.argv[1])
        print(f"\nScraping {season-1}-{season} season...")
        await scrape_season(df, season)

    elif len(sys.argv) == 3:
        # Range of seasons
        start_year = int(sys.argv[1])
        end_year = int(sys.argv[2])
        print(f"\nScraping seasons {start_year-1}-{start_year} through {end_year-1}-{end_year}...")
        for season in range(start_year, end_year + 1):
            await scrape_season(df, season)

    else:
        print("Invalid arguments. Use: python run_scraper.py [year|start_year end_year|all]")

if __name__ == "__main__":
    max_retries = 3
    retry_count = 0

    while retry_count < max_retries:
        try:
            asyncio.run(main())
            break  # Success, exit loop
        except KeyboardInterrupt:
            print("\n\nStopped by user (Ctrl+C)")
            break
        except Exception as e:
            retry_count += 1
            print(f"\n\nError occurred: {e}")
            if retry_count < max_retries:
                print(f"Restarting... (attempt {retry_count + 1}/{max_retries})")
                import time
                time.sleep(5)  # Wait 5 seconds before retrying
            else:
                print(f"Max retries ({max_retries}) reached. Exiting.")
                raise
