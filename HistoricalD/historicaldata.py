# HistoricalD/historicaldata.py
"""
High-Performance Historical Data Updater CLI & Headless Pipeline.
Leverages the new modular engine with DuckDB master store, dynamic job queue,
centralized rate limiting, incremental timeframe aggregation, and checkpointing.
"""

import sys
import os
import pandas as pd
from datetime import datetime, timedelta, timezone

# Ensure project root is on sys.path
base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if base_dir not in sys.path:
    sys.path.insert(0, base_dir)

from HistoricalD.config import AppConfig
from HistoricalD.storage import MarketDataStore
from HistoricalD.downloader import HistoricalDownloadEngine

def load_instruments(instruments_csv_path: str):
    """Load instruments configuration from CSV"""
    if not os.path.exists(instruments_csv_path):
        print(f"[ERROR] Instruments file not found at {instruments_csv_path}")
        return []

    instruments_df = pd.read_csv(instruments_csv_path, header=None)
    instruments = []

    for index, row in instruments_df.iterrows():
        line = str(row[0]).strip()
        if line and ':' in line:
            parts = line.split(':', 1)
            instrument_key = parts[0].strip()
            instrument_name = parts[1].strip() if len(parts) > 1 else instrument_key

            instruments.append({
                'key': instrument_key,
                'name': instrument_name
            })
    return instruments

def main():
    print("=" * 65)
    print("    UPSTOX HISTORICAL MARKET DATA UPDATER (HIGH-PERFORMANCE)   ")
    print("=" * 65)

    config = AppConfig(base_dir=base_dir)

    if not config.access_token:
        print("[ERROR] ACCESS_TOKEN not found in config/.env file!")
        print("Please configure ACCESS_TOKEN in config/.env before running.")
        sys.exit(1)

    instruments = load_instruments(config.instruments_file)
    if not instruments:
        print("[ERROR] No instruments loaded. Exiting.")
        sys.exit(1)

    print(f"Loaded {len(instruments)} instruments from {config.instruments_file}:")
    for inst in instruments[:10]:
        print(f"  {inst['key']} -> {inst['name']}")
    if len(instruments) > 10:
        print(f"  ... and {len(instruments) - 10} more.")

    # Initialize Engine
    engine = HistoricalDownloadEngine(
        config=config,
        log_callback=lambda msg, lvl: print(f"[{lvl}] {msg}")
    )

    print("\nStarting parallel download & incremental update...")
    start_time = datetime.now()

    summary = engine.run(
        instruments=instruments,
        num_workers=config.workers.num_workers
    )

    elapsed = datetime.now() - start_time
    print(f"\nCompleted in {elapsed.total_seconds():.2f}s.")
    print("=" * 65)

if __name__ == "__main__":
    main()