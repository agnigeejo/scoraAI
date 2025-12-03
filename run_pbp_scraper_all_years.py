import pandas as pd
import asyncio
from playwright.async_api import async_playwright
from bs4 import BeautifulSoup
import os
from pathlib import Path
import re

# Load the schedule data
file_loc = 'pbp.csv'
df = pd.read_csv(file_loc)

async def scrape_pbp(url, out_dir="pbp_html"):
    """Scrape a single game's HTML"""
    os.makedirs(out_dir, exist_ok=True)

    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        page = await browser.new_page()

        try:
            await page.goto(url, timeout=60000)
            await page.wait_for_selector("table#pbp", timeout=15000)

            html = await page.content()
            filename = url.split("/")[-1]  # e.g. 199611010NJN.html
            file_path = os.path.join(out_dir, filename)

            with open(file_path, "w", encoding="utf-8") as f:
                f.write(html)
            return file_path

        except Exception as e:
            print(f"Failed: {url.split('/')[-1]}")
            return None
        finally:
            await browser.close()

def parse_pbp_basketball_reference(html_file_path):
    """Parse Basketball-Reference play-by-play HTML into a DataFrame"""
    with open(html_file_path, 'r', encoding='utf-8') as f:
        soup = BeautifulSoup(f.read(), 'html.parser')

    rows = []
    current_quarter = None

    pbp_section = soup.find('div', {'id': 'all_pbp'}) or soup.find('table', {'id': 'pbp'})

    if not pbp_section:
        pbp_section = soup.find(text=re.compile('Play-By-Play'))
        if pbp_section:
            pbp_section = pbp_section.find_parent('table')

    if not pbp_section:
        print("Could not find play-by-play section")
        return None

    table = pbp_section if pbp_section.name == 'table' else pbp_section.find('table')

    for tr in table.find_all('tr'):
        if 'class' in tr.attrs and 'thead' in ' '.join(tr.attrs.get('class', [])):
            th = tr.find('th')
            if th:
                quarter_text = th.get_text(strip=True)
                if 'Q' in quarter_text or 'quarter' in quarter_text.lower():
                    current_quarter = quarter_text
            continue

        tds = tr.find_all('td')

        if len(tds) == 0:
            continue

        time = tds[0].get_text(separator=' ', strip=True)

        if time == 'Time' or time == '':
            continue

        away_action = ""
        score = ""
        home_action = ""

        if len(tds) == 2:
            colspan = tds[1].get('colspan')
            if colspan and int(colspan) > 1:
                away_action = tds[1].get_text(separator=' ', strip=True)
                score = ""
        elif len(tds) >= 6:
            away_action = tds[1].get_text(separator=' ', strip=True)
            score = tds[3].get_text(separator=' ', strip=True)
            home_action = tds[5].get_text(separator=' ', strip=True)
        elif len(tds) >= 3:
            away_action = tds[1].get_text(separator=' ', strip=True) if len(tds) > 1 else ""
            score = tds[3].get_text(separator=' ', strip=True) if len(tds) > 3 else ""
            home_action = tds[5].get_text(separator=' ', strip=True) if len(tds) > 5 else ""

        rows.append({
            'quarter': current_quarter,
            'time': time,
            'away_action': away_action,
            'score': score,
            'home_action': home_action
        })

    df = pd.DataFrame(rows)
    return df

async def process_season_pbp(schedule_df, season):
    """
    Main pipeline: scrape and parse all games for a given season

    Args:
        schedule_df: DataFrame with columns including 'season', 'Date', 'Home_Abbrev', 'pbp_url'
        season: int, e.g., 1997 or 2025
    """
    # Filter for the specified season
    season_games = schedule_df[schedule_df['season'] == season].copy()

    print(f"\n{'='*60}")
    print(f"Processing {len(season_games)} games for season {season}")
    print(f"{'='*60}\n")

    # Create output directories
    html_dir = "pbp_html_temp"
    csv_dir = Path(f"{season}_pbp")
    csv_dir.mkdir(parents=True, exist_ok=True)

    # Process each game
    games_processed = 0
    games_failed = 0
    failed_games = []  # Track failed games

    for idx, row in season_games.iterrows():
        date = row['Date']
        home_abbrev = row['Home_Abbrev']
        pbp_url = row['pbp_url']
        away_team = row.get('Visitor/Neutral', '')
        home_team = row.get('Home/Neutral', '')

        # Format: YYYY-MM-DD-HOME.csv
        csv_filename = f"{date}-{home_abbrev}.csv"
        csv_path = csv_dir / csv_filename

        # Skip if already exists
        if csv_path.exists():
            continue

        # Scrape HTML
        html_path = await scrape_pbp(pbp_url, out_dir=html_dir)

        if html_path is None:
            games_failed += 1
            failed_games.append({
                'date': date,
                'home_abbrev': home_abbrev,
                'away_team': away_team,
                'home_team': home_team,
                'url': pbp_url,
                'reason': 'scrape_failed'
            })
            continue

        # Parse HTML to DataFrame
        pbp_df = parse_pbp_basketball_reference(html_path)

        if pbp_df is None or len(pbp_df) == 0:
            games_failed += 1
            failed_games.append({
                'date': date,
                'home_abbrev': home_abbrev,
                'away_team': away_team,
                'home_team': home_team,
                'url': pbp_url,
                'reason': 'parse_failed'
            })
            continue

        # Save to CSV
        pbp_df.to_csv(csv_path, index=False)
        games_processed += 1

        # Progress update every 50 games
        if games_processed % 50 == 0:
            print(f"Season {season}: {games_processed} games completed")

        # Small delay to be respectful to the server
        await asyncio.sleep(1)

    # Log failed games to file
    if failed_games:
        import pandas as pd
        failed_df = pd.DataFrame(failed_games)
        failed_log_path = csv_dir / f"_failed_games_{season}.csv"
        failed_df.to_csv(failed_log_path, index=False)
        print(f"Failed games logged to: {failed_log_path}")

    print(f"\nSeason {season} complete: {games_processed} saved, {games_failed} failed")

async def main(start_year=1997, end_year=2025):
    """Process all seasons from start_year to end_year (inclusive)

    Args:
        start_year: First season to process (default: 1997)
        end_year: Last season to process (default: 2025)
    """
    print(f"\n{'='*60}")
    print(f"Scraping seasons {start_year} to {end_year}")
    print(f"{'='*60}\n")

    for season in range(start_year, end_year + 1):
        await process_season_pbp(df, season=season)

    print("\n" + "="*60)
    print("ALL SEASONS COMPLETED!")
    print("="*60)

# Run the script
if __name__ == "__main__":
    import sys

    # Check for command-line arguments
    if len(sys.argv) == 1:
        # No arguments - use defaults (1997-2025)
        print("Usage: python run_pbp_scraper_all_years.py [start_year] [end_year]")
        print("No years specified, using defaults: 1997-2025\n")
        asyncio.run(main())
    elif len(sys.argv) == 2:
        # One argument - single year
        year = int(sys.argv[1])
        asyncio.run(main(year, year))
    elif len(sys.argv) == 3:
        # Two arguments - year range
        start = int(sys.argv[1])
        end = int(sys.argv[2])
        asyncio.run(main(start, end))
    else:
        print("Usage: python run_pbp_scraper_all_years.py [start_year] [end_year]")
        print("Examples:")
        print("  python run_pbp_scraper_all_years.py           # All years (1997-2025)")
        print("  python run_pbp_scraper_all_years.py 2020      # Just 2020")
        print("  python run_pbp_scraper_all_years.py 2020 2023 # Years 2020-2023")
        sys.exit(1)
