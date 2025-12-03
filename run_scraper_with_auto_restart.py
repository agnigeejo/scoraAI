import subprocess
import time
import sys
from datetime import datetime

def run_scraper_with_restart(max_retries=None, year_args=None):
    """
    Run the scraper with automatic restart on failure.

    Args:
        max_retries: Maximum number of restart attempts (None for unlimited)
        year_args: List of year arguments to pass to scraper (e.g., ['2020'] or ['2020', '2023'])
    """
    retry_count = 0

    while True:
        print(f"\n{'='*80}")
        print(f"Starting scraper (Attempt #{retry_count + 1})")
        print(f"Time: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
        print(f"{'='*80}\n")

        try:
            # Build command with year arguments if provided
            cmd = [sys.executable, "run_pbp_scraper_all_years.py"]
            if year_args:
                cmd.extend(year_args)

            # Run the scraper
            result = subprocess.run(
                cmd,
                check=False  # Don't raise exception on non-zero exit
            )

            # Check exit code
            if result.returncode == 0:
                print(f"\n{'='*80}")
                print("Scraper completed successfully!")
                print(f"Time: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
                print(f"{'='*80}\n")
                break  # Exit loop on successful completion
            else:
                print(f"\n{'='*80}")
                print(f"Scraper exited with code {result.returncode}")
                print("Will restart in 10 seconds...")
                print(f"{'='*80}\n")

        except KeyboardInterrupt:
            print(f"\n{'='*80}")
            print("Interrupted by user (Ctrl+C)")
            print("Exiting...")
            print(f"{'='*80}\n")
            sys.exit(0)

        except Exception as e:
            print(f"\n{'='*80}")
            print(f"Error occurred: {e}")
            print("Will restart in 10 seconds...")
            print(f"{'='*80}\n")

        # Check max retries
        retry_count += 1
        if max_retries is not None and retry_count >= max_retries:
            print(f"\n{'='*80}")
            print(f"Maximum retry attempts ({max_retries}) reached")
            print("Exiting...")
            print(f"{'='*80}\n")
            sys.exit(1)

        # Wait before restarting
        time.sleep(10)

if __name__ == "__main__":
    # Parse command-line arguments for years
    year_args = sys.argv[1:]  # Get all arguments after script name

    if year_args:
        # Show what years will be scraped
        if len(year_args) == 1:
            year_info = f"Year: {year_args[0]}"
        elif len(year_args) == 2:
            year_info = f"Years: {year_args[0]} to {year_args[1]}"
        else:
            year_info = f"Arguments: {' '.join(year_args)}"
    else:
        year_info = "Years: 1997 to 2025 (default)"

    print(f"""
╔════════════════════════════════════════════════════════════════════════╗
║                   NBA Play-by-Play Scraper                             ║
║                   Auto-Restart Mode Enabled                            ║
╚════════════════════════════════════════════════════════════════════════╝

{year_info}

This script will automatically restart the scraper if it crashes or stops.
Press Ctrl+C to stop the scraper.

Usage:
  python run_scraper_with_auto_restart.py              # All years (1997-2025)
  python run_scraper_with_auto_restart.py 2020         # Just 2020
  python run_scraper_with_auto_restart.py 2020 2023    # Years 2020-2023

""")

    # Run with unlimited retries
    run_scraper_with_restart(max_retries=None, year_args=year_args)
