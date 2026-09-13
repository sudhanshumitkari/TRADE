# DATA MEARGE\NEWS.py

import os
import sys
import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry
import json
import time
from datetime import datetime
from pathlib import Path

# ── Fix sys.path so imports work from any cwd ──
PROJECT_ROOT = str(Path(__file__).resolve().parent.parent)
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from dotenv import load_dotenv
from utils.structured_logger import get_logger

logger = get_logger(__name__)

# ERROR LOGGING SYSTEM
try:
    from error_logger import ErrorLogger
    error_logger = ErrorLogger('NEWS')
except ImportError:
    error_logger = None

# ── Load API key from config\.env ──
SCRIPT_DIR = Path(__file__).resolve().parent
CONFIG_DIR = SCRIPT_DIR.parent / 'config'  # Go up one level, then into config
ENV_PATH = CONFIG_DIR / '.env'

if not ENV_PATH.exists():
    logger.error("Config .env file not found at: %s", ENV_PATH)
    sys.exit(1)

load_dotenv(ENV_PATH)
API_KEY = os.environ.get('FDN_API_KEY', '')

if not API_KEY or API_KEY == 'YOUR_FINANCIALDATA_NET_API_KEY':
    logger.error("FDN_API_KEY not set! Check %s", ENV_PATH)
    sys.exit(1)

logger.info("Loaded .env from: %s", ENV_PATH)

# ── Paths ──
DATA_DIR = os.getenv("DATA_DIR", r"D:\DATA")
os.makedirs(DATA_DIR, exist_ok=True)
NEWS_DIR = os.path.join(DATA_DIR, 'news')
STOCKS_DIR = os.path.join(DATA_DIR, 'stocks')
os.makedirs(NEWS_DIR, exist_ok=True)
os.makedirs(STOCKS_DIR, exist_ok=True)

# ── API endpoints (Free tier) ──
# Symbol lists (no identifier needed, paginated with offset, 500/call)
SYMBOL_ENDPOINTS = {
    'international_stock_symbols': 'https://financialdata.net/api/v1/international-stock-symbols',
    'stock_symbols': 'https://financialdata.net/api/v1/stock-symbols',
    'commodity_symbols': 'https://financialdata.net/api/v1/commodity-symbols',
}

# Price endpoints available on Free tier
PRICE_ENDPOINTS = {
    'commodity_prices': 'https://financialdata.net/api/v1/commodity-prices',
    'otc_prices': 'https://financialdata.net/api/v1/otc-prices',
}
# NOTE: Indian stock prices need Standard tier ($9.99/mo):
#   'international-stock-prices' covers India/Bombay (.BO) and NSE (.NS)
#   'stock-prices' (Free) only works for US stocks like AAPL, MSFT, TSLA


def get_today_folder():
    """Create and return today's news data folder."""
    today = datetime.now().strftime('%Y-%m-%d')
    folder = os.path.join(NEWS_DIR, today)
    os.makedirs(folder, exist_ok=True)
    return folder


def get_nse_symbols(max_symbols=50):
    """Get NSE trading symbols from data/stocks/ folders."""
    symbols = []
    if os.path.isdir(STOCKS_DIR):
        symbols = sorted([
            d for d in os.listdir(STOCKS_DIR)
            if os.path.isdir(os.path.join(STOCKS_DIR, d))
        ])
    if not symbols:
        logger.warning("No stock folders found in %s", STOCKS_DIR)
        return []
    logger.info("Found %d NSE symbols in data/stocks/, using first %d", len(symbols), min(max_symbols, len(symbols)))
    return symbols[:max_symbols]


def save_json(data, file_path):
    """Save data as JSON."""
    with open(file_path, 'w', encoding='utf-8') as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


def _get_session():
    """Create a requests session with retry logic for flaky SSL."""
    session = requests.Session()
    retry = Retry(total=3, backoff_factor=1, status_forcelist=[429, 500, 502, 503, 504])
    adapter = HTTPAdapter(max_retries=retry)
    session.mount('https://', adapter)
    session.mount('http://', adapter)
    return session

SESSION = _get_session()


def fetch_data(endpoint, params=None, retries=2):
    """Fetch data from financialdata.net API with retry."""
    if params is None:
        params = {}
    params['key'] = API_KEY
    for attempt in range(retries + 1):
        try:
            response = SESSION.get(endpoint, params=params, timeout=30)
            if response.status_code == 200:
                return response.json()
            elif response.status_code == 429:
                wait = 5 * (attempt + 1)
                logger.warning("Rate limited (429), waiting %ds...", wait)
                time.sleep(wait)
                continue
            else:
                logger.warning("Error %s: %s %s", endpoint, response.status_code, response.text[:200])
                return None
        except requests.exceptions.Timeout:
            logger.warning("Timeout fetching %s (attempt %d)", endpoint, attempt + 1)
        except requests.exceptions.ConnectionError as e:
            logger.warning("Connection error (attempt %d): %s", attempt + 1, str(e)[:100])
            time.sleep(2)
        except Exception as e:
            logger.exception("Exception fetching %s", endpoint)
            return None
    return None


def fetch_all_pages(endpoint, page_size=500, max_pages=20):
    """Fetch all pages from a paginated endpoint."""
    all_data = []
    for page in range(max_pages):
        offset = page * page_size
        data = fetch_data(endpoint, params={'offset': offset})
        if not data or len(data) == 0:
            break
        all_data.extend(data)
        logger.info("  Page %d: +%d records (total: %d)", page + 1, len(data), len(all_data))
        if len(data) < page_size:
            break
        time.sleep(0.5)  # Be nice to the API
    return all_data


def filter_indian_symbols(symbols_data):
    """Filter international symbols for Indian exchanges (.BO = Bombay, .NS = NSE)."""
    indian = [
        s for s in symbols_data
        if isinstance(s, dict) and (
            s.get('trading_symbol', '').endswith('.BO') or
            s.get('trading_symbol', '').endswith('.NS')
        )
    ]
    return indian


def fetch_symbol_lists(folder):
    """Fetch and save symbol lists, filtering Indian stocks."""
    for name, endpoint in SYMBOL_ENDPOINTS.items():
        file_path = os.path.join(folder, f'{name}.json')
        if os.path.exists(file_path):
            logger.info("  %s already saved for today.", name)
            continue

        logger.info("Fetching %s (paginated)...", name)
        data = fetch_all_pages(endpoint)
        if not data:
            logger.warning("  No data for %s", name)
            continue

        # Save full dataset
        save_json(data, file_path)
        logger.info("  Saved %s: %d records", name, len(data))

        # For international symbols, also save Indian-only subset
        if name == 'international_stock_symbols':
            indian = filter_indian_symbols(data)
            if indian:
                indian_path = os.path.join(folder, 'indian_stock_symbols.json')
                save_json(indian, indian_path)
                logger.info("  Saved indian_stock_symbols: %d Indian stocks (NSE+BSE)", len(indian))


def fetch_commodity_prices(folder):
    """Fetch commodity and OTC price data (available on Free tier).
    
    Commodities include: BZ (Brent), CL (Crude Oil), GC (Gold), SI (Silver),
    NG (Natural Gas), CT (Cotton), etc.
    """
    # Load commodity symbols we already fetched
    comm_path = os.path.join(folder, 'commodity_symbols.json')
    if not os.path.exists(comm_path):
        logger.warning("  No commodity_symbols.json found - fetch symbol lists first")
        return

    with open(comm_path, 'r', encoding='utf-8') as f:
        commodities = json.load(f)

    if not commodities:
        logger.info("  No commodities to fetch prices for")
        return

    prices_dir = os.path.join(folder, 'commodity_prices')
    os.makedirs(prices_dir, exist_ok=True)

    fetched = 0
    for comm in commodities:
        sym = comm.get('trading_symbol', '')
        if not sym:
            continue
        file_path = os.path.join(prices_dir, f'{sym}.json')
        if os.path.exists(file_path):
            fetched += 1
            continue

        data = fetch_data(PRICE_ENDPOINTS['commodity_prices'], params={'identifier': sym})
        if data:
            save_json(data, file_path)
            fetched += 1
            logger.info("  %s: %d price records", sym, len(data))
        time.sleep(0.3)

    logger.info("  Commodity prices: %d/%d fetched", fetched, len(commodities))


def print_tier_summary():
    """Print a summary of what data is available on each tier."""
    logger.info("")
    logger.info("╔══════════════════════════════════════════════════════════╗")
    logger.info("║  FREE TIER DATA AVAILABLE (current plan):               ║")
    logger.info("║  ✅ Symbol lists: US + International + Commodities + OTC║")
    logger.info("║  ✅ Indian stocks filtered: .BO (BSE) + .NS (NSE)      ║")
    logger.info("║  ✅ US stock prices (AAPL, MSFT, etc.)                  ║")
    logger.info("║  ✅ Commodity prices (Gold, Crude Oil, etc.)            ║")
    logger.info("║  ❌ Indian stock prices → need Standard ($9.99/mo)      ║")
    logger.info("║  ❌ Company financials → need Standard ($9.99/mo)       ║")
    logger.info("║  ❌ Market news → need Premium ($29.99/mo)              ║")
    logger.info("╚══════════════════════════════════════════════════════════╝")


def main():
    logger.info("=" * 60)
    logger.info("Financial Data Fetcher - %s", datetime.now().strftime('%Y-%m-%d %H:%M'))
    logger.info("API Key: %s...%s", API_KEY[:4], API_KEY[-4:])
    logger.info("Output:  %s", NEWS_DIR)
    logger.info("=" * 60)

    folder = get_today_folder()

    # 1. Fetch symbol lists (includes Indian stock symbols)
    logger.info("\n[1/2] Fetching symbol lists...")
    fetch_symbol_lists(folder)

    # 2. Fetch commodity prices (Free tier)
    logger.info("\n[2/2] Fetching commodity prices (Free tier)...")
    fetch_commodity_prices(folder)

    # Summary of what's available
    print_tier_summary()

    logger.info("\nDone! Data saved to: %s", folder)


if __name__ == '__main__':
    main()