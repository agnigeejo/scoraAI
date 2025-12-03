import asyncio
from playwright.async_api import async_playwright
from bs4 import BeautifulSoup
import pandas as pd
from pathlib import Path
import re
import warnings
from io import StringIO

# Suppress FutureWarnings from pandas
warnings.filterwarnings('ignore', category=FutureWarning)

# Team abbreviation mapping (URL -> HTML table ID)
TEAM_ABBR_MAP = {
    'CHO': 'CHA',  # Charlotte: URL uses CHO, HTML uses CHA
    'BRK': 'BKN',  # Brooklyn: URL uses BRK, HTML uses BKN
}


async def extract_full_html(url, output_path):
    """Download and save the full HTML of a boxscore page."""
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        page = await browser.new_page()
        await page.goto(url, timeout=60000)

        # Wait for scorebox to ensure page is loaded
        await page.wait_for_selector("div.scorebox", timeout=20000)

        # Get full rendered HTML
        html = await page.content()

        # Save file
        with open(output_path, "w", encoding="utf-8") as f:
            f.write(html)

        await browser.close()
        return html


def extract_game_metadata(soup):
    """Extract game date, teams, scores, and venue information."""
    metadata = {}
    
    # Extract date from the page
    try:
        # Date is typically in the format "November 1, 1996"
        date_elem = soup.find('div', class_='scorebox_meta')
        if date_elem:
            date_text = date_elem.find('div').text.strip()
            metadata['game_date'] = date_text
    except:
        metadata['game_date'] = None
    
    # Extract teams and scores from scorebox
    scorebox = soup.find('div', class_='scorebox')
    if scorebox:
        teams = scorebox.find_all('div', itemprop='performer')
        
        # Away team (first)
        if len(teams) > 0:
            away_team = teams[0]
            metadata['away_team'] = away_team.find('a', itemprop='name').text.strip()
            away_score = away_team.find('div', class_='score')
            metadata['away_score'] = int(away_score.text.strip()) if away_score else None
        
        # Home team (second)
        if len(teams) > 1:
            home_team = teams[1]
            metadata['home_team'] = home_team.find('a', itemprop='name').text.strip()
            home_score = home_team.find('div', class_='score')
            metadata['home_score'] = int(home_score.text.strip()) if home_score else None
    
    # Extract venue
    try:
        venue_elem = scorebox.find('div', itemprop='location')
        if venue_elem:
            metadata['venue'] = venue_elem.text.strip()
    except:
        metadata['venue'] = None
    
    # Extract attendance
    try:
        attendance_text = soup.find('div', string=re.compile(r'Attendance:'))
        if attendance_text:
            attendance = re.search(r'Attendance:\s*([\d,]+)', attendance_text.text)
            if attendance:
                metadata['attendance'] = int(attendance.group(1).replace(',', ''))
    except:
        metadata['attendance'] = None
    
    return metadata


def extract_team_stats(soup, team_abbr, team_name):
    """Extract both basic and advanced stats for a team."""
    
    # Find the basic stats table
    basic_table_id = f"box-{team_abbr}-game-basic"
    basic_table = soup.find('table', id=basic_table_id)
    
    # Find the advanced stats table
    advanced_table_id = f"box-{team_abbr}-game-advanced"
    advanced_table = soup.find('table', id=advanced_table_id)
    
    if not basic_table:
        return None
    
    # Extract basic stats
    basic_stats = []
    
    # Find all player rows (both starters and reserves)
    rows = basic_table.find('tbody').find_all('tr')
    
    for row in rows:
        # Skip header rows (like "Reserves")
        if row.get('class') and 'thead' in row.get('class'):
            continue
        
        player_data = {'team': team_name, 'team_abbr': team_abbr}
        
        # Extract player name
        player_cell = row.find('th', {'data-stat': 'player'})
        if player_cell:
            player_link = player_cell.find('a')
            if player_link:
                player_data['player'] = player_link.text.strip()
                player_data['player_id'] = player_link.get('href', '').split('/')[-1].replace('.html', '')
            else:
                player_data['player'] = player_cell.text.strip()
        
        # Extract all basic stats
        basic_stat_cols = [
            'mp', 'fg', 'fga', 'fg_pct', 'fg3', 'fg3a', 'fg3_pct',
            'ft', 'fta', 'ft_pct', 'orb', 'drb', 'trb', 'ast',
            'stl', 'blk', 'tov', 'pf', 'pts', 'game_score', 'plus_minus'
        ]
        
        for stat in basic_stat_cols:
            cell = row.find('td', {'data-stat': stat})
            if cell:
                value = cell.text.strip()
                # Handle empty cells and convert to appropriate type
                if value == '':
                    player_data[stat] = None
                elif stat in ['fg_pct', 'fg3_pct', 'ft_pct', 'game_score']:
                    try:
                        player_data[stat] = float(value)
                    except:
                        player_data[stat] = None
                elif stat == 'mp':
                    player_data[stat] = value  # Keep as string (MM:SS format)
                elif stat == 'plus_minus':
                    try:
                        player_data[stat] = int(value.replace('+', ''))
                    except:
                        player_data[stat] = None
                else:
                    try:
                        player_data[stat] = int(value)
                    except:
                        player_data[stat] = None
        
        basic_stats.append(player_data)
    
    # Create DataFrame from basic stats
    df_basic = pd.DataFrame(basic_stats)
    
    # Extract advanced stats if available
    if advanced_table:
        advanced_stats = []
        rows = advanced_table.find('tbody').find_all('tr')
        
        for row in rows:
            # Skip header rows
            if row.get('class') and 'thead' in row.get('class'):
                continue
            
            adv_data = {}
            
            # Extract player name for matching
            player_cell = row.find('th', {'data-stat': 'player'})
            if player_cell:
                player_link = player_cell.find('a')
                if player_link:
                    adv_data['player'] = player_link.text.strip()
                else:
                    adv_data['player'] = player_cell.text.strip()
            
            # Extract advanced stats
            advanced_stat_cols = [
                'ts_pct', 'efg_pct', 'fg3a_per_fga_pct', 'fta_per_fga_pct',
                'orb_pct', 'drb_pct', 'trb_pct', 'ast_pct', 'stl_pct',
                'blk_pct', 'tov_pct', 'usg_pct', 'off_rtg', 'def_rtg', 'bpm'
            ]
            
            for stat in advanced_stat_cols:
                cell = row.find('td', {'data-stat': stat})
                if cell:
                    value = cell.text.strip()
                    if value == '':
                        adv_data[stat] = None
                    else:
                        try:
                            adv_data[stat] = float(value)
                        except:
                            adv_data[stat] = None
            
            advanced_stats.append(adv_data)
        
        # Create DataFrame from advanced stats
        df_advanced = pd.DataFrame(advanced_stats)
        
        # Merge basic and advanced stats on player name
        df_combined = pd.merge(df_basic, df_advanced, on='player', how='left')
    else:
        df_combined = df_basic
    
    return df_combined


def extract_four_factors(soup, team_abbr):
    """Extract Four Factors stats for a team."""
    four_factors = {}
    
    # Find the Four Factors table
    four_factors_div = soup.find('div', id='all_four_factors')
    
    if not four_factors_div:
        return four_factors
    
    # The Four Factors are in a table
    table = four_factors_div.find('table')
    if not table:
        return four_factors
    
    rows = table.find('tbody').find_all('tr')
    
    for row in rows:
        # Check if this is the row for our team
        team_cell = row.find('th', {'data-stat': 'team_id'})
        if team_cell and team_abbr in team_cell.text:
            stat_cols = ['pace', 'efg_pct', 'tov_pct', 'orb_pct', 'ft_rate', 'off_rtg']
            
            for stat in stat_cols:
                cell = row.find('td', {'data-stat': stat})
                if cell:
                    value = cell.text.strip()
                    try:
                        four_factors[f'team_{stat}'] = float(value)
                    except:
                        four_factors[f'team_{stat}'] = None
    
    return four_factors


def parse_boxscore_html(html, url=None):
    """Parse the HTML and extract all data into a structured format."""
    soup = BeautifulSoup(html, 'html.parser')

    # Extract game metadata
    metadata = extract_game_metadata(soup)
    
    # Determine team abbreviations from the URL or tables
    if url:
        # Extract from URL pattern: /boxscores/199611010BOS.html
        match = re.search(r'/boxscores/\d{9}([A-Z]{3})\.html', url)
        if match:
            home_abbr = match.group(1)
            # Map URL abbreviation to HTML table abbreviation
            home_abbr = TEAM_ABBR_MAP.get(home_abbr, home_abbr)
        else:
            home_abbr = None
    else:
        home_abbr = None
    
    # Find team abbreviations from table IDs
    tables = soup.find_all('table', id=re.compile(r'box-[A-Z]{3}-game-basic'))
    team_abbrs = []
    for table in tables:
        table_id = table.get('id')
        abbr = re.search(r'box-([A-Z]{3})-game-basic', table_id)
        if abbr:
            team_abbrs.append(abbr.group(1))
    
    if len(team_abbrs) != 2:
        return None

    # Determine which is home and which is away
    # The second team in the list is typically home (matches the URL)
    away_abbr = team_abbrs[0]
    if home_abbr and home_abbr in team_abbrs:
        away_abbr = [t for t in team_abbrs if t != home_abbr][0]
    else:
        home_abbr = team_abbrs[1]
    
    # Extract stats for both teams
    away_stats = extract_team_stats(soup, away_abbr, metadata.get('away_team'))
    home_stats = extract_team_stats(soup, home_abbr, metadata.get('home_team'))
    
    if away_stats is None or home_stats is None:
        return None
    
    # Extract Four Factors
    away_four_factors = extract_four_factors(soup, away_abbr)
    home_four_factors = extract_four_factors(soup, home_abbr)
    
    # Combine both teams' data
    combined_stats = pd.concat([away_stats, home_stats], ignore_index=True)
    
    # Add game metadata to each row
    for col, value in metadata.items():
        combined_stats[col] = value
    
    # Add team-level Four Factors
    for idx, row in combined_stats.iterrows():
        if row['team_abbr'] == away_abbr:
            for stat, value in away_four_factors.items():
                combined_stats.at[idx, stat] = value
        else:
            for stat, value in home_four_factors.items():
                combined_stats.at[idx, stat] = value
    
    # Reorder columns for better readability
    col_order = [
        'game_date', 'away_team', 'home_team', 'away_score', 'home_score',
        'team', 'team_abbr', 'player', 'player_id', 'mp'
    ]
    
    # Get remaining columns
    remaining_cols = [col for col in combined_stats.columns if col not in col_order]
    col_order.extend(remaining_cols)
    
    # Filter to only existing columns
    col_order = [col for col in col_order if col in combined_stats.columns]
    combined_stats = combined_stats[col_order]

    return combined_stats


async def scrape_boxscore(url, save_html=True, output_dir=None):
    """
    Main function to scrape a Basketball Reference boxscore.
    
    Args:
        url: Basketball Reference boxscore URL
        save_html: Whether to save the HTML file
        output_dir: Directory to save outputs (default: ~/Desktop/bbr_boxscores)
    
    Returns:
        pandas DataFrame with all player stats
    """
    if output_dir is None:
        output_dir = Path.home() / "Desktop" / "bbr_boxscores"
    
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    
    # Extract game ID from URL
    game_id = url.split('/')[-1].replace('.html', '')
    
    # Download HTML
    if save_html:
        html_path = output_dir / f"{game_id}.html"
        html = await extract_full_html(url, html_path)
    else:
        async with async_playwright() as p:
            browser = await p.chromium.launch(headless=True)
            page = await browser.new_page()
            await page.goto(url, timeout=60000)
            await page.wait_for_selector("div.scorebox", timeout=20000)
            html = await page.content()
            await browser.close()
    
    # Parse the HTML
    df = parse_boxscore_html(html, url)
    
    if df is not None:
        # Save to CSV
        csv_path = output_dir / f"{game_id}.csv"
        df.to_csv(csv_path, index=False)

    return df


# ---- EXAMPLE USAGE ----
if __name__ == "__main__":
    # Test URLs
    test_urls = [
        "https://www.basketball-reference.com/boxscores/199611010BOS.html",
        # Add more URLs here to scrape multiple games
    ]
    
    async def main():
        for url in test_urls:
            print(f"\n{'='*80}")
            print(f"Scraping: {url}")
            print('='*80)
            
            df = await scrape_boxscore(url)
            
            if df is not None:
                # Display sample of the data
                print("\n--- Sample Data ---")
                print(df.head(10))
                print(f"\n--- DataFrame Info ---")
                print(f"Shape: {df.shape}")
                print(f"Columns: {list(df.columns)}")
    
    # Run the scraper
    asyncio.run(main())

async def process_single_game(url, html_dir, csv_dir, skip_existing=True):
    """Process a single game - download HTML and save CSV."""
    game_id = url.split("/")[-1].replace(".html", "")
    html_path = html_dir / f"{game_id}.html"
    csv_path = csv_dir / f"{game_id}_box.csv"

    # Skip if both files already exist
    if skip_existing and html_path.exists() and csv_path.exists():
        return "skipped"

    # Download HTML
    html = await extract_full_html(url, html_path)

    # Parse the HTML
    soup = BeautifulSoup(html, 'html.parser')
    df = parse_boxscore_html(html, url)

    if df is not None:
        # Save to CSV
        df.to_csv(csv_path, index=False)
        return "completed"
    else:
        raise ValueError("Could not parse boxscore data")


async def scrape_season(df, season_id):
    """Loop through schedule df and scrape all games for a given season (post-1984)."""
    season_games = df[df["season"] == season_id]

    # Create directories (in same folder as script)
    base = Path(__file__).parent / "boxscores" / str(season_id)
    html_dir = base / "html"
    csv_dir = base / "box_scores"
    html_dir.mkdir(parents=True, exist_ok=True)
    csv_dir.mkdir(parents=True, exist_ok=True)

    # Check for failed scrapes CSV and retry only those
    failed_csv_path = base / f"{season_id}_failed_scrapes.csv"
    if failed_csv_path.exists():
        print(f"\n======== RETRYING FAILED SCRAPES FOR {season_id} ========\n")
        failed_df = pd.read_csv(failed_csv_path)
        # Filter season_games to only include failed URLs
        season_games = season_games[season_games["boxscore_url"].isin(failed_df["url"])]
        print(f"Found {len(season_games)} previously failed games to retry\n")
    else:
        print(f"\n======== {season_id} SEASON | {len(season_games)} games ========\n")

    # Track failures
    failed_scrapes = []
    successful = 0
    skipped = 0

    # Loop through each game
    for idx, (i, row) in enumerate(season_games.iterrows(), start=1):
        url = row["boxscore_url"]
        game_id = url.split("/")[-1].replace(".html", "")
        print(f"[{idx}/{len(season_games)}] {game_id}", end=" ... ")
        try:
            result = await process_single_game(url, html_dir, csv_dir)
            if result == "skipped":
                print("SKIP")
                skipped += 1
            else:
                print("OK")
                successful += 1
        except Exception as e:
            error_msg = str(e)
            # Truncate very long error messages
            if len(error_msg) > 100:
                error_msg = error_msg[:100] + "..."
            print(f"FAILED: {error_msg}")
            failed_scrapes.append({"url": url, "game_id": game_id, "error": error_msg})
        await asyncio.sleep(1)   # respect rate limits

    # Summary
    print(f"\n{'='*60}")
    print(f"SEASON {season_id} COMPLETE")
    print(f"Successful: {successful}/{len(season_games)}")
    print(f"Skipped: {skipped}/{len(season_games)}")
    print(f"Failed: {len(failed_scrapes)}/{len(season_games)}")
    print(f"{'='*60}")

    # Save failed scrapes to CSV
    if failed_scrapes:
        failed_df = pd.DataFrame(failed_scrapes)
        failed_df.to_csv(failed_csv_path, index=False)
        print(f"\nFailed scrapes saved to: {failed_csv_path}")
    elif failed_csv_path.exists():
        # Delete the failed CSV if all retries succeeded
        failed_csv_path.unlink()
        print(f"\nAll failed scrapes completed! Removed: {failed_csv_path}")

    return failed_scrapes 