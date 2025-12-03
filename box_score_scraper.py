#for before and including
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
# ============================================================
# SCRAPE FULL HTML
# ============================================================
async def scrape_boxscore_html(url, output_path):
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        page = await browser.new_page()
        await page.goto(url, timeout=60000)
        await page.wait_for_selector("div.scorebox", timeout=20000)
        html = await page.content()
        with open(output_path, "w", encoding="utf-8") as f:
            f.write(html)
        await browser.close()
        return output_path
# ============================================================
# PARSE LINE SCORE
# ============================================================
def parse_line_score(soup):
    header = soup.find("h2", string=re.compile("Line Score"))
    if not header:
        raise ValueError("Line Score not found")
    table = header.find_next("table")
    df = pd.read_html(StringIO(str(table)))[0]
    df.columns = ["team", "q1", "q2", "q3", "q4", "total"]
    return df
# ============================================================
# PARSE BASIC BOX SCORES (pre-1984)
# ============================================================
def parse_basic_box_scores(soup):
    tables = soup.select('table[id$="-game-basic"]')
    if len(tables) < 2:
        raise ValueError("Could not locate both basic box score tables")
    all_rows = []
    for table in tables:
        table_id = table.get("id")                  # e.g., box-GSW-game-basic
        team_abbrev = table_id.split("-")[1]        # e.g., GSW
        h2 = table.find_previous("h2")
        team_name = h2.text.replace("Basic and Advanced Stats", "").strip()
        df = pd.read_html(StringIO(str(table)))[0]
        # Flatten multilevel header
        df.columns = [c if not isinstance(c, tuple) else c[-1] for c in df.columns]
        # First column is player name
        df.rename(columns={df.columns[0]: "player"}, inplace=True)
        # Keep Starters/Reserves
        df["player"] = df["player"].astype(str).str.strip()
        # Add team columns
        df["team"] = team_name
        df["team_abbrev"] = team_abbrev
        all_rows.append(df)
    final_df = pd.concat(all_rows, ignore_index=True)
    return final_df
# ============================================================
# PROCESS ONE GAME (used by season scraper)
# ============================================================
async def process_single_game(url, html_dir, ls_dir, bs_dir, skip_existing=True):
    game_id = url.split("/")[-1].replace(".html", "")
    html_path = html_dir / f"{game_id}.html"
    ls_path = ls_dir / f"{game_id}_ls.csv"
    bs_path = bs_dir / f"{game_id}_box.csv"

    # Skip if all files already exist
    if skip_existing and html_path.exists() and ls_path.exists() and bs_path.exists():
        return "skipped"

    # Download HTML
    await scrape_boxscore_html(url, html_path)
    # Parse HTML
    with open(html_path, "r", encoding="utf-8") as f:
        soup = BeautifulSoup(f.read(), "html.parser")
    # Parse line score
    df_ls = parse_line_score(soup)
    df_ls.to_csv(ls_path, index=False)
    # Parse box score
    df_box = parse_basic_box_scores(soup)
    df_box.to_csv(bs_path, index=False)
    return "completed"
# ============================================================
# NEW: SEASON SCRAPER
# ============================================================
async def scrape_season(df, season_id):
    """Loop through schedule df and scrape all games for a given season."""
    season_games = df[df["season"] == season_id]

    # Create directories (in same folder as script)
    base = Path(__file__).parent / "boxscores" / str(season_id)
    html_dir = base / "html"
    ls_dir = base / "line_scores"
    bs_dir = base / "box_scores"
    html_dir.mkdir(parents=True, exist_ok=True)
    ls_dir.mkdir(parents=True, exist_ok=True)
    bs_dir.mkdir(parents=True, exist_ok=True)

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
            result = await process_single_game(url, html_dir, ls_dir, bs_dir)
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