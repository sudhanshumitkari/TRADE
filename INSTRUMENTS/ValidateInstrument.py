# INSTRUMENTS/ValidateInstrument.py
"""
Stock Volume Validator using Upstox Live & Historical API.
Directly connects to Upstox API, checks prices and volumes, filters high-volume stocks,
and generates High_Volume_Stocks.csv & INSTRUMENTS.csv for trading and live feeds.
"""

import csv
import requests
import os
import time
import multiprocessing
import argparse
from datetime import datetime, timedelta
from dotenv import load_dotenv
import sys

# Fix for Windows console Unicode issues
if sys.platform == 'win32':
    import io
    try:
        if sys.stdout.encoding.lower() != 'utf-8':
            sys.stdout.reconfigure(encoding='utf-8', errors='replace')
        if sys.stderr.encoding.lower() != 'utf-8':
            sys.stderr.reconfigure(encoding='utf-8', errors='replace')
    except Exception:
        pass

base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
env_path = os.path.join(base_dir, "config", ".env")
load_dotenv(env_path)

# Parse CLI arguments if provided
parser = argparse.ArgumentParser(description="Stock Volume Validator")
parser.add_argument("--date", type=str, default="", help="Target date or preset (latest, yesterday, lastweek)")
parser.add_argument("--workers", type=int, default=0, help="Number of workers")
parser.add_argument("--volume", type=int, default=0, help="Volume threshold")
parser.add_argument("--non-interactive", action="store_true", help="Do not prompt for input")
cli_args, unknown = parser.parse_known_args()

def get_clean_token():
    """Dynamically load access token from .env or token.txt"""
    if os.path.exists(env_path):
        load_dotenv(env_path, override=True)
    raw_tok = (
        os.getenv("ACCESS_TOKEN", "") or
        os.getenv("UPSTOX_ACCESS_TOKEN", "") or
        os.getenv("UPSTOX_TOKEN", "")
    )
    if not raw_tok:
        tok_file = os.path.join(base_dir, "config", "token.txt")
        if os.path.exists(tok_file):
            try:
                with open(tok_file, "r", encoding="utf-8") as tf:
                    raw_tok = tf.read().strip()
            except Exception:
                pass
    if raw_tok:
        tok = raw_tok.strip().strip('"\'').strip()
        if tok.startswith("Bearer "):
            tok = tok[7:].strip()
        return tok
    return ""

# ==========================
# Configuration
# ==========================
ACCESS_TOKEN = get_clean_token()

path = os.path.dirname(os.path.abspath(__file__))
INPUT_path = os.path.join(path, "NSE_EQ_Stocks.csv")
OUTPUT_path = os.path.join(path, "High_Volume_Stocks.csv")

INPUT_CSV = INPUT_path
OUTPUT_CSV = OUTPUT_path

# Get configuration from CLI arguments or environment variables
ENV_DATE = cli_args.date or os.getenv("VALIDATE_DATE", "")
ENV_WORKERS = cli_args.workers or os.getenv("VALIDATE_WORKERS", "")
ENV_VOLUME = cli_args.volume or os.getenv("VALIDATE_VOLUME", "")

# Use environment/CLI values if provided, otherwise use defaults
NUM_WORKERS = int(ENV_WORKERS) if ENV_WORKERS else 4
VOLUME_THRESHOLD = int(ENV_VOLUME) if ENV_VOLUME else 400000

HEADERS = {
    "Accept": "application/json",
    "Authorization": f"Bearer {ACCESS_TOKEN}"
}

FIELDS = [
    "name",
    "segment",
    "exchange",
    "isin",
    "instrument_key",
    "exchange_token",
    "trading_symbol",
    "close_price",
    "volume",
    "trade_date"
]

# ==========================
# Date Selection Function
# ==========================
def get_latest_trading_day():
    """Get the most recent trading day"""
    today = datetime.now().date()
    if today.weekday() == 5:      # Saturday
        return (today - timedelta(days=1)).strftime("%Y-%m-%d")
    elif today.weekday() == 6:    # Sunday
        return (today - timedelta(days=2)).strftime("%Y-%m-%d")
    else:
        return today.strftime("%Y-%m-%d")

def select_date():
    """Date selection with CLI and non-interactive handling"""
    date_choice = cli_args.date or ENV_DATE
    if date_choice:
        if date_choice == "latest":
            target_date = get_latest_trading_day()
            print(f"[Date Config] Using latest trading day: {target_date}", flush=True)
            return target_date
        elif date_choice == "yesterday":
            target_date = (datetime.now().date() - timedelta(days=1)).strftime("%Y-%m-%d")
            print(f"[Date Config] Using yesterday's date: {target_date}", flush=True)
            return target_date
        elif date_choice == "lastweek":
            target_date = (datetime.now().date() - timedelta(days=7)).strftime("%Y-%m-%d")
            print(f"[Date Config] Using last week's date: {target_date}", flush=True)
            return target_date
        else:
            try:
                datetime.strptime(date_choice, "%Y-%m-%d")
                print(f"[Date Config] Using custom date: {date_choice}", flush=True)
                return date_choice
            except ValueError:
                target_date = get_latest_trading_day()
                print(f"[WARN] Invalid custom date '{date_choice}'. Defaulting to latest trading day: {target_date}", flush=True)
                return target_date

    # Default to latest trading day for automatic and non-interactive runs
    target_date = get_latest_trading_day()
    print(f"[Date Config] Non-interactive execution: Using latest trading day ({target_date})", flush=True)
    return target_date

# ==========================
# Fast Upstox Batch Quotes Validator (No 429 Rate Limit)
# ==========================
def fetch_data_batch_quotes(stocks, target_date, volume_threshold, batch_size=350):
    """
    Ultra-fast Upstox Market Quotes validator.
    Batches up to 350 instrument keys per single HTTP call.
    Validates thousands of equities in seconds without triggering 429 rate limits.
    """
    print(f"\n[Upstox API] Starting Batch Quotes Ingestion for {len(stocks)} stocks...", flush=True)
    high_volume = []
    total = len(stocks)
    session = requests.Session()
    session.headers.update(HEADERS)
    
    total_batches = (total + batch_size - 1) // batch_size
    
    for b_idx in range(total_batches):
        start_i = b_idx * batch_size
        end_i = min(start_i + batch_size, total)
        chunk = stocks[start_i:end_i]
        
        keys = ",".join([s["instrument_key"] for s in chunk])
        url = f"https://api.upstox.com/v3/market-quote/quotes?instrument_key={keys}"
        
        # Retry with backoff on 429
        max_retries = 3
        backoff = 1.0
        data = {}
        
        for attempt in range(max_retries):
            try:
                resp = session.get(url, timeout=15)
                if resp.status_code == 200:
                    data = resp.json().get("data", {})
                    break
                elif resp.status_code == 429:
                    print(f"  [Rate Limit 429] Batch {b_idx+1}/{total_batches} throttled. Waiting {backoff:.1f}s...", flush=True)
                    time.sleep(backoff)
                    backoff *= 2
                elif resp.status_code in (401, 403):
                    print(f"  [Auth Error {resp.status_code}] Upstox token unauthorized. Check config/.env", flush=True)
                    break
                else:
                    print(f"  [HTTP {resp.status_code}] Batch {b_idx+1}/{total_batches} failed", flush=True)
                    break
            except Exception as req_err:
                print(f"  [Request Error] Batch {b_idx+1}: {req_err}", flush=True)
                time.sleep(0.5)

        matched_in_batch = 0
        for s in chunk:
            inst_key = s.get("instrument_key", "")
            symbol = s.get("trading_symbol", "")
            quote = data.get(inst_key) or data.get(f"NSE_EQ:{symbol}") or data.get(f"NSE_INDEX:{symbol}")
            
            if quote:
                vol = quote.get("volume", 0) or 0
                close_p = quote.get("ohlc", {}).get("close") or quote.get("last_price", 0) or 0
                if vol >= volume_threshold:
                    s_copy = dict(s)
                    s_copy["volume"] = int(vol)
                    s_copy["close_price"] = float(close_p)
                    s_copy["trade_date"] = str(target_date)
                    high_volume.append(s_copy)
                    matched_in_batch += 1
                    print(f"  [+] High Vol: {symbol:12} | Vol: {vol:10,} | Price: {close_p:.2f}", flush=True)

        print(f"[Batch {b_idx+1}/{total_batches}] Processed {end_i}/{total} stocks | {matched_in_batch} met threshold (Total so far: {len(high_volume)})", flush=True)
        time.sleep(0.1)

    return high_volume

# ==========================
# Worker Function for Historical Candle Validation (with 429 Backoff)
# ==========================
def fetch_data_historical_worker(args):
    """Worker function for historical candle date with rate limit backoff"""
    worker_id, stocks, target_date, volume_threshold = args
    print(f"[Worker {worker_id}] Processing {len(stocks)} stocks for {target_date}...", flush=True)
    
    high_volume = []
    session = requests.Session()
    session.headers.update(HEADERS)
    
    for i, stock in enumerate(stocks, start=1):
        instrument_key = stock["instrument_key"]
        symbol = stock.get("trading_symbol", instrument_key)
        url = f"https://api.upstox.com/v3/historical-candle/{instrument_key}/days/1/{target_date}/{target_date}"
        
        # Retry with exponential backoff on 429
        max_retries = 3
        backoff = 1.0
        
        for attempt in range(max_retries):
            try:
                response = session.get(url, timeout=12)
                if response.status_code == 200:
                    data = response.json()
                    candles = data.get("data", {}).get("candles", [])
                    if candles:
                        latest = candles[0]
                        candle_date = latest[0]
                        close_price = latest[4]
                        volume = latest[5]
                        
                        if volume >= volume_threshold:
                            s_copy = dict(stock)
                            s_copy["close_price"] = close_price
                            s_copy["volume"] = volume
                            s_copy["trade_date"] = candle_date
                            high_volume.append(s_copy)
                            print(f"[Worker {worker_id}] [+] {symbol:12} | Vol: {volume:10,} | Close: {close_price}", flush=True)
                    break
                elif response.status_code == 429:
                    time.sleep(backoff)
                    backoff *= 2
                elif response.status_code in (401, 403):
                    print(f"[Worker {worker_id}] Auth Error {response.status_code} - Check ACCESS_TOKEN in .env", flush=True)
                    return high_volume
                else:
                    break
            except Exception:
                time.sleep(0.3)
                
        if i % 50 == 0:
            print(f"[Worker {worker_id}] Progress: {i}/{len(stocks)} stocks completed", flush=True)
        time.sleep(0.1)
        
    print(f"[Worker {worker_id}] Finished! Found {len(high_volume)} high-volume stocks", flush=True)
    return high_volume

# ==========================
# Main Execution
# ==========================
if __name__ == "__main__":
    print("\n" + "="*60, flush=True)
    print("     UPSTOX STOCK VOLUME VALIDATOR (LIVE & HISTORICAL API)", flush=True)
    print("="*60, flush=True)
    print(f"[CONFIGURATION]", flush=True)
    print(f"   Workers: {NUM_WORKERS}", flush=True)
    print(f"   Volume Threshold: {VOLUME_THRESHOLD:,}", flush=True)
    print(f"   Input File: {INPUT_CSV}", flush=True)
    print(f"   Output File: {OUTPUT_CSV}", flush=True)
    
    TARGET_DATE = select_date()
    today_str = datetime.now().strftime("%Y-%m-%d")
    latest_day = get_latest_trading_day()
    
    print(f"\n[INFO] Validating stocks for Date: {TARGET_DATE}", flush=True)
    print("="*60, flush=True)
    
    # Load stocks from CSV
    if not os.path.exists(INPUT_CSV):
        print(f"[WARN] {INPUT_CSV} not found. Attempting to build from config/NSE.json...", flush=True)
        try:
            from get_instrument import main as get_inst_main
            get_inst_main()
        except Exception:
            pass

    try:
        with open(INPUT_CSV, "r", encoding="utf-8") as f:
            reader = csv.DictReader(f)
            raw_stocks = list(reader)
        print(f"[LOAD] Loaded {len(raw_stocks)} total instruments from {INPUT_CSV}", flush=True)
    except Exception as e:
        print(f"[ERROR] Failed reading input CSV {INPUT_CSV}: {e}", flush=True)
        sys.exit(1)
        
    # Filter to real equities/ETFs (ISIN starting with INE or INF)
    stocks = [s for s in raw_stocks if str(s.get("isin", "")).startswith(("INE", "INF"))]
    print(f"[FILTER] Extracted {len(stocks)} active equity/ETF stocks for volume validation", flush=True)
    
    start_time = time.time()
    high_volume = []
    
    # If target date is today or latest trading day, use high-speed batch quotes (no 429 limits)
    if TARGET_DATE in (today_str, latest_day, "latest"):
        high_volume = fetch_data_batch_quotes(stocks, TARGET_DATE, VOLUME_THRESHOLD)
    else:
        # Use multi-worker historical candle fetch with backoff
        total = len(stocks)
        chunk_size = (total + NUM_WORKERS - 1) // NUM_WORKERS
        chunks = []
        for i in range(NUM_WORKERS):
            start = i * chunk_size
            end = min(start + chunk_size, total)
            chunk_stocks = stocks[start:end]
            chunks.append((i + 1, chunk_stocks, TARGET_DATE, VOLUME_THRESHOLD))
        
        with multiprocessing.Pool(processes=NUM_WORKERS) as pool:
            results = pool.map(fetch_data_historical_worker, chunks)
            for res in results:
                high_volume.extend(res)
                
    elapsed_time = time.time() - start_time
    
    # Sort by volume descending so most active stocks are top
    high_volume.sort(key=lambda x: int(x.get("volume", 0)), reverse=True)
    
    print("\n" + "="*60, flush=True)
    print(f"[COMPLETE] Upstox validation finished in {elapsed_time:.2f} seconds", flush=True)
    print(f"[RESULT] Total high-volume stocks found: {len(high_volume)} out of {len(stocks)}", flush=True)
    
    # Save results to High_Volume_Stocks.csv
    if high_volume:
        try:
            with open(OUTPUT_CSV, "w", newline="", encoding="utf-8") as f:
                writer = csv.DictWriter(f, fieldnames=FIELDS)
                writer.writeheader()
                for row in high_volume:
                    writer.writerow({
                        "name": row.get("name", ""),
                        "segment": row.get("segment", "NSE_EQ"),
                        "exchange": row.get("exchange", "NSE"),
                        "isin": row.get("isin", ""),
                        "instrument_key": row.get("instrument_key", ""),
                        "exchange_token": row.get("exchange_token", ""),
                        "trading_symbol": row.get("trading_symbol", ""),
                        "close_price": row.get("close_price", 0),
                        "volume": row.get("volume", 0),
                        "trade_date": row.get("trade_date", TARGET_DATE)
                    })
            print(f"\n[SUCCESS] Successfully saved {len(high_volume)} high-volume stocks to:\n   {OUTPUT_CSV}", flush=True)
            
            # Print top 15 high-volume stocks table
            print("\n[TOP 15 HIGH-VOLUME STOCKS FROM UPSTOX API]", flush=True)
            print("Rank | Symbol        | Volume         | Close Price", flush=True)
            print("-" * 52, flush=True)
            for i, stock in enumerate(high_volume[:15], 1):
                sym = stock.get("trading_symbol", "")
                vol = int(stock.get("volume", 0))
                price = float(stock.get("close_price", 0))
                print(f"{i:4} | {sym:13} | {vol:14,} | {price:10.2f}", flush=True)
                
        except Exception as e:
            print(f"\n[ERROR] Failed to save High_Volume_Stocks.csv: {e}", flush=True)
    else:
        print(f"\n[WARNING] No stocks met the volume threshold of {VOLUME_THRESHOLD:,}.", flush=True)
        print("   Consider lowering the volume threshold in Performance Settings.", flush=True)
        
    # Automatically generate INSTRUMENTS.csv directly from Upstox output for next process
    try:
        from extract_instrument import extract_instruments
        inst_file = extract_instruments(input_file=OUTPUT_CSV, min_volume=VOLUME_THRESHOLD)
        print(f"\n[NEXT PROCESS READY] Generated '{inst_file}' ready for Feed Data & Trading!", flush=True)
    except Exception as e:
        print(f"[WARN] Error updating INSTRUMENTS.csv: {e}", flush=True)

    print("\n" + "="*60, flush=True)
    print("[DONE] Stock validation completed successfully!", flush=True)
    print("="*60 + "\n", flush=True)
