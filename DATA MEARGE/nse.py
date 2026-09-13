"""
dhan_fetcher_incremental.py

Dhan Fetcher — NSE Cash Market Equities (NIFTY Top 1000, incremental resume, rate-limit handling)

Features:
 - Filter to symbols listed in a NIFTY Top 1000 CSV (column 'symbol').
 - Incremental resume: skip already-downloaded data by reading the last timestamp in existing CSVs.
 - Dedup-safe appends (filters out any rows <= last saved timestamp).
 - Exponential backoff + jitter for 429/DH-904 errors; honors Retry-After.
 - Adaptive global throttle (increases on rate-limit, decays on success).
 - Robust loader that only keeps NSE cash/equity instruments by default.
 - Builds 1W and 1M CSVs from the saved 1D file (no extra API calls).
 - Auth hardening: token read from file, JWT expiry pre-check, fail-fast on 401/DH-901.
"""
from __future__ import annotations

import os
import sys
import traceback
import csv
import warnings
warnings.filterwarnings("ignore", category=FutureWarning)
import shutil
import pandas as pd

# ERROR LOGGING SYSTEM
try:
    from error_logger import ErrorLogger
    error_logger = ErrorLogger('nse')
except ImportError:
    error_logger = None
import time
import requests
import re
import argparse
import sys
import logging
import random
import base64
import json
from datetime import datetime, timedelta, timezone
from typing import List, Tuple, Set, Optional, Dict, Any

# ========================= DEFAULT CONFIG =========================
DEFAULT_ACCESS_TOKEN = ""
DEFAULT_CLIENT_ID = ""
START_DATE = datetime(2020, 1, 1)
END_DATE = datetime.now()
SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.dirname(SCRIPT_DIR)

# Updated folder structure - config folder for token, data folder for stocks
CONFIG_DIR = os.path.join(PROJECT_ROOT, "config")
DATA_DIR = os.getenv("DATA_DIR", r"D:\DATA")
DEFAULT_DATA_STOCKS_DIR = os.path.join(DATA_DIR, "stocks")
LEGACY_STOCKS_DIR = os.path.join(PROJECT_ROOT, "stocks")
BASE_DIR = DEFAULT_DATA_STOCKS_DIR if os.path.isdir(DEFAULT_DATA_STOCKS_DIR) else (DEFAULT_DATA_STOCKS_DIR if os.path.isdir(DATA_DIR) else LEGACY_STOCKS_DIR)

# Token file location in config folder
DEFAULT_TOKEN_FILE = os.path.join(CONFIG_DIR, "token.txt")

# Ensure config directory exists
os.makedirs(CONFIG_DIR, exist_ok=True)
os.makedirs(DATA_DIR, exist_ok=True)
os.makedirs(DEFAULT_DATA_STOCKS_DIR, exist_ok=True)

# Save data as parquet only (no CSV output)
PARQUET_ONLY = True
DATA_EXT = ".parquet" if PARQUET_ONLY else ".csv"

# Universe/exclusion config
UNIVERSE_FILE = os.path.join(PROJECT_ROOT, "universe.txt")
EXCLUDE_FILE = os.path.join(PROJECT_ROOT, "exclude.txt")

# API-backed labels (do not include 1W/1M here; those are post-processed from 1D)
RESOLUTIONS: Dict[str, str] = {
    "1D": "daily",  # historical endpoint
    "60": "60",     # intraday endpoint
    "5": "5",       # intraday endpoint
}

# Post-processed labels generated from saved 1D CSV
AGG_LABELS = ["1W", "1M"]

RANGE_LIMITS_DAYS = {"1D": 365, "60": 30, "5": 30}
API_BASE = "https://api.dhan.co/v2"
CSV_FILE = os.path.join(SCRIPT_DIR, "instruments_compact.csv")
MAX_SYMBOLS = 0
CHUNK_SLEEP = 0.0  # GlobalRateLimiter handles rate limiting; no extra chunk sleep
MAX_RETRIES = 10
AUTO_REFRESH_INSTRUMENTS = True  # Auto-download instruments on startup
INSTRUMENTS_CACHE_DAYS = 1  # Refresh if older than X days
NO_DATA_REPORT = os.path.join(DATA_DIR, "no_data_symbols.txt")
NO_DATA_LOG_FIRST = 3
NO_DATA_LOG_EVERY = 12
MAX_NO_DATA_WINDOWS = 3

# When MAX_NO_DATA_WINDOWS is hit with no prior data, skip ahead this many days
# instead of giving up entirely (handles IPOs, renames, relisted stocks)
NO_DATA_SKIP_AHEAD_DAYS = 365   # Skip 1 full year ahead per attempt
MAX_SKIP_AHEAD_ATTEMPTS = 7     # Max skips before truly giving up (covers 2020→2027)

# Auto-clean folders when 5-min data is missing
AUTO_PRUNE_NO_5MIN = False

# Only update symbols whose latest 5-min data is older than this many days (0 = before today)
DEFAULT_STALE_DAYS = 0

# Upstox Integration
try:
    import upstox_client
    UPSTOX_ENABLED = True
except ImportError:
    UPSTOX_ENABLED = False

UPSTOX_TOKEN_FILE = os.path.join(CONFIG_DIR, "upstox_token.json")
UPSTOX_KEYS_FILE = os.path.join(CONFIG_DIR, "upstox_keys.json")
UPSTOX_RPS = 10.0

# Adaptive throttle defaults (20 req/sec = 0.05s)
MIN_SLEEP = 0.05  # 20 requests per second
MAX_SLEEP = 15.0
THROTTLE_INCREASE_FACTOR = 2.0
THROTTLE_DECREASE_FACTOR = 0.5
THROTTLE_JITTER = 0.15  # 15% jitter
DEFAULT_FETCH_WORKERS = 3
TARGET_GLOBAL_RPS = 5.0  # Conservative: avoids 429 bursts

# Trading session bounds used for intraday requests (IST)
MARKET_OPEN = (9, 0)
MARKET_CLOSE = (16, 0)

# NSE series to EXCLUDE — set empty to fetch ALL stocks
# SM=SME, BE=Trade-to-Trade, BZ=Z-group(near-delisted), SZ=Suspended-Z, E1/X1=Special
EXCLUDED_SERIES = set()  # was {"SM", "BE", "BZ", "SZ", "E1", "X1"} — user wants ALL stocks
# ================================================================

_filename_safe = re.compile(r'[<>:"/\\|?*\x00-\x1f]')

# Lazy token holder (use get_token() to load from env or token file on demand)
_ACCESS_TOKEN: Optional[str] = None

def get_token(token_file: str = DEFAULT_TOKEN_FILE) -> str:
    """Return access token, loading from environment or token_file on first call.
    Returns empty string if no token found.
    """
    global _ACCESS_TOKEN
    if _ACCESS_TOKEN is not None:
        return _ACCESS_TOKEN
    # First prefer environment variable
    _ACCESS_TOKEN = os.environ.get("DHAN_ACCESS_TOKEN", "") or ""
    if _ACCESS_TOKEN:
        return _ACCESS_TOKEN
    # Next try token file
    try:
        if token_file and os.path.exists(token_file):
            with open(token_file, "r", encoding="utf-8", errors="replace") as fh:
                tok = fh.read().strip()
                if "\n" in tok:
                    tok = tok.splitlines()[-1].strip()
                _ACCESS_TOKEN = tok
                return _ACCESS_TOKEN
    except Exception:
        pass
    _ACCESS_TOKEN = ""
    return _ACCESS_TOKEN

_UPSTOX_ACCESS_TOKEN: Optional[str] = None
_UPSTOX_KEYS: Optional[dict] = None

def get_upstox_token() -> Optional[str]:
    global _UPSTOX_ACCESS_TOKEN
    if _UPSTOX_ACCESS_TOKEN: return _UPSTOX_ACCESS_TOKEN
    if os.path.exists(UPSTOX_TOKEN_FILE):
        try:
            with open(UPSTOX_TOKEN_FILE, "r") as f:
                data = json.load(f)
                _UPSTOX_ACCESS_TOKEN = data.get("access_token")
                return _UPSTOX_ACCESS_TOKEN
        except Exception: pass
    return None

def get_upstox_keys() -> dict:
    global _UPSTOX_KEYS
    if _UPSTOX_KEYS is not None: return _UPSTOX_KEYS
    if os.path.exists(UPSTOX_KEYS_FILE):
        try:
            with open(UPSTOX_KEYS_FILE, "r") as f:
                _UPSTOX_KEYS = json.load(f)
                return _UPSTOX_KEYS
        except Exception: pass
    _UPSTOX_KEYS = {}
    return _UPSTOX_KEYS

def set_token(token: str):
    """Set module-level access token (overrides env/file)."""
    global _ACCESS_TOKEN
    _ACCESS_TOKEN = token or ""

# ========================= INDICES CONFIG =========================
INDEX_MAP = {
    "13": "Nifty 50",
    "15": "NIFTY Private Bank",
    "17": "NIFTY 100",
    "18": "NIFTY 200",
    "19": "NIFTY 500",
    "20": "Nifty Mid Cap 50",
    "21": "India VIX",
    "22": "Nifty Small Cap 50",
    "25": "Nifty Bank",
    "27": "FinNifty",
    "28": "NIFTY FMCG",
    "29": "Nifty IT",
    "31": "NIFTY Metal",
    "32": "NIFTY Pharma",
    "33": "NIFTY PSU Bank",
    "37": "NIFTY Midcap 100",
    "38": "Nifty Next 50",
    "442": "Nifty Midcap Select",
    "443": "Nifty Total Market",
    "444": "Nifty Microcap 250",
    "447": "Nifty Healthcare",
    "466": "Nifty Consumer Durable",
    "467": "Nifty 500 Multicap 50:25:25",
    "468": "Nifty LargeMidcap 250",
    "469": "Nifty Financial Services 25/50",
    "470": "Nifty Oil and Gas",
    "471": "Nifty MidSmall Healthcare",
    "473": "Nifty India Digital",
    "474": "Nifty India Manufacturing",
    "475": "Nifty India Corporate Group Index - Tata",
    "476": "Nifty 500 Multicap India Manufacturing 5",
    "477": "Nifty 500 Multicap Infrastructure 50:30:",
    "478": "Nifty100 ESG",
    "479": "Nifty100 ESG Sector Leaders",
    "480": "Nifty 200 Momentum 30",
    "481": "Nifty 200 Alpha 30",
    "482": "Nifty Alpha Low Volatility 30",
    "483": "Nifty Midcap150 Momentum 50",
    "484": "Nifty 50 Dividend Points",
    "485": "Nifty 50 Equal Weight",
    "486": "Nifty 50 PR 1x Inverse",
    "487": "Nifty 50 PR 2x Leverage",
    "488": "Nifty 50 TR 1x Inverse",
    "489": "Nifty 50 TR 2x Leverage",
    "490": "Nifty 200 Quality 30",
    "5024": "Gift Nifty",
}
# ================================================================

# ------------------- Symbol aliases -------------------
# Map user/CSV symbols to actual trading symbols in the scrip master
SYMBOL_ALIASES = {
    "ARISINFRA": "ARIS",
    "SEQUENT": "VIYASH",
    "SGLTL": "SETL",
    "MEGASOFT": "SIGMAADV",
}

def resolve_symbol_alias(sym: str) -> str:
    sym_u = (sym or "").strip().upper()
    return SYMBOL_ALIASES.get(sym_u, sym_u)
# ================================================================

# ------------------- Auth helpers -------------------
class AuthError(Exception):
    pass

def _jwt_part_to_json(b64_part: str) -> dict:
    """Decode a JWT part (header/payload) without verification."""
    try:
        padding = '=' * (-len(b64_part) % 4)
        data = base64.urlsafe_b64decode(b64_part + padding)
        return json.loads(data.decode('utf-8', errors='ignore'))
    except Exception:
        return {}

def get_jwt_exp_utc(token: str) -> Optional[datetime]:
    """Return expiry (UTC) from JWT 'exp' if present, else None."""
    try:
        parts = token.split('.')
        if len(parts) < 2:
            return None
        payload = _jwt_part_to_json(parts[1])
        exp = payload.get('exp')
        if exp is None:
            return None
        return datetime.fromtimestamp(int(exp), tz=timezone.utc).replace(tzinfo=None)
    except Exception:
        return None

def get_client_id_from_token(token: str) -> Optional[str]:
    """Return 'dhanClientId' from JWT 'dhanClientId' if present, else None."""
    try:
        parts = token.split('.')
        if len(parts) < 2:
            return None
        payload = _jwt_part_to_json(parts[1])
        return str(payload.get('dhanClientId') or "") or None
    except Exception:
        return None

# ------------------- Utils -------------------
def sanitize(name: str) -> str:
    name = _filename_safe.sub("_", name)
    return name.replace("&", "and").strip()

def ensure_dir(path: str):
    if not path:
        return
    os.makedirs(path, exist_ok=True)

def _get_pandas():
    try:
        import pandas as pd
        return pd
    except Exception:
        return None

def data_path(folder: str, safe_symbol: str, label: str) -> str:
    return os.path.join(folder, f"{safe_symbol}_{label}{DATA_EXT}")

def read_rows_from_file(path: str) -> List[List[Any]]:
    if not os.path.exists(path):
        return []
    if path.lower().endswith(".parquet"):
        pd = _get_pandas()
        if pd is None:
            return []
        try:
            df = pd.read_parquet(path)
            return df[["timestamp", "open", "high", "low", "close", "volume"]].values.tolist()
        except Exception:
            return []
    out: List[List[Any]] = []
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as fh:
            reader = csv.reader(fh)
            header_seen = False
            for row in reader:
                if not row:
                    continue
                if not header_seen:
                    header_seen = True
                    continue
                if len(row) < 6:
                    continue
                out.append(row[:6])
    except Exception:
        return []
    return out

def write_rows_to_file(path: str, rows: List[List[Any]]):
    if not rows:
        return
    ensure_dir(os.path.dirname(path))
    if path.lower().endswith(".parquet"):
        pd = _get_pandas()
        if pd is None:
            return
        try:
            df = pd.DataFrame(rows, columns=["timestamp", "open", "high", "low", "close", "volume"])
            df.to_parquet(path, index=False)
            return
        except Exception:
            return
    with open(path, "w", newline="", encoding="utf-8") as fh:
        wr = csv.writer(fh)
        wr.writerow(["timestamp", "open", "high", "low", "close", "volume"])
        wr.writerows(rows)

def append_no_data_report(symbol: str, last_dt: Optional[datetime], start_dt: datetime, end_dt: datetime, no_data_windows: int):
    try:
        stamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        last_str = last_dt.strftime("%Y-%m-%d %H:%M:%S") if last_dt else "NONE"
        line = f"{stamp}\t{symbol}\tlast_saved={last_str}\tstart={start_dt:%Y-%m-%d}\tend={end_dt:%Y-%m-%d}\tno_data_windows={no_data_windows}\n"
        with open(NO_DATA_REPORT, "a", encoding="utf-8") as fh:
            fh.write(line)
    except Exception:
        return

def configure_session(retries: int = 3) -> requests.Session:
    s = requests.Session()
    # Increase pool size to handle concurrent threads without "Connection pool is full"
    adapter = requests.adapters.HTTPAdapter(max_retries=retries, pool_connections=50, pool_maxsize=50)
    s.mount("https://", adapter)
    s.mount("http://", adapter)
    return s

def post_json(session: requests.Session, api_base: str, endpoint: str, payload: dict, headers: dict, timeout: int = 60):
    """
    POST JSON and return dict augmented with:
      - '__status__': HTTP status code (or None on transport error)
      - '__error__': exception message if any
      - '__headers__': response headers dict (if available)
    """
    url = f"{api_base}{endpoint}"
    try:
        r = session.post(url, json=payload, headers=headers, timeout=timeout)
    except Exception as e:
        return {"__error__": str(e), "__status__": None, "__headers__": {}}
    try:
        js = r.json()
    except Exception:
        js = {"__raw__": r.text}
    js["__status__"] = r.status_code
    try:
        js["__headers__"] = {k.lower(): v for k, v in r.headers.items()}
    except Exception:
        js["__headers__"] = {}
    return js

def rows_from_resp(resp: dict) -> List[List[Any]]:
    if not isinstance(resp, dict) or resp.get("__status__") != 200:
        return []
    try:
        def _epoch_to_dt(ts_val: Any) -> datetime:
            ts_int = int(ts_val)
            # Detect ms epoch
            if ts_int > 1_000_000_000_000:
                ts_int = ts_int // 1000
            return datetime.fromtimestamp(ts_int)

        opens = resp.get("open", []) or []
        highs = resp.get("high", []) or []
        lows  = resp.get("low", []) or []
        closes= resp.get("close", []) or []
        vols  = resp.get("volume", []) or []
        ts    = resp.get("timestamp", []) or []
        rows: List[List[Any]] = []
        for i, t in enumerate(ts):
            dt = _epoch_to_dt(t)  # epoch seconds/ms -> local time
            rows.append([
                dt.strftime("%Y-%m-%d %H:%M:%S"),
                opens[i] if i < len(opens) else None,
                highs[i] if i < len(highs) else None,
                lows[i]  if i < len(lows)  else None,
                closes[i]if i < len(closes)else None,
                vols[i]  if i < len(vols)  else None
            ])
        return rows
    except Exception:
        return []

def parse_csv_ts(ts_str: str) -> Optional[datetime]:
    if not ts_str:
        return None
    s = ts_str.strip()
    try:
        return datetime.strptime(s, "%Y-%m-%d %H:%M:%S")
    except ValueError:
        # Fallback for date-only strings
        try:
            return datetime.strptime(s, "%Y-%m-%d")
        except ValueError:
            return None
    except Exception:
        return None

def read_last_timestamp(path: str) -> Optional[datetime]:
    """Read the last timestamp from an existing parquet/CSV file."""
    if not os.path.exists(path):
        return None
    if path.lower().endswith(".parquet"):
        pd = _get_pandas()
        if pd is None:
            return None
        try:
            df = pd.read_parquet(path, columns=["timestamp"])
            if df.empty:
                return None
            last_val = df["timestamp"].dropna().iloc[-1]
            return parse_csv_ts(str(last_val))
        except Exception:
            return None
    try:
        with open(path, "rb") as f:
            f.seek(0, os.SEEK_END)
            pos = f.tell() - 1
            if pos < 0:
                return None
            buffer = bytearray()
            while pos >= 0:
                f.seek(pos)
                byte = f.read(1)
                if byte == b"\n" and buffer:
                    line = buffer[::-1].decode("utf-8", errors="ignore").strip()
                    if line and not line.lower().startswith("timestamp"):
                        parts = line.split(",")
                        if parts:
                            dt = parse_csv_ts(parts[0])
                            if dt:
                                return dt
                        buffer = bytearray()
                    else:
                        buffer = bytearray()
                else:
                    if byte:
                        buffer.extend(byte)
                pos -= 1
        # fallback
        with open(path, "r", encoding="utf-8", errors="replace") as fh:
            reader = csv.reader(fh)
            last_ts = None
            header_skipped = False
            for row in reader:
                if not row:
                    continue
                if not header_skipped and row[0].lower() == "timestamp":
                    header_skipped = True
                    continue
                dt = parse_csv_ts(row[0])
                if dt:
                    last_ts = dt
            return last_ts
    except Exception:
        return None

def filter_stale_symbols(stocks: List[Tuple[str, str]], base_dir: str, stale_days: int) -> List[Tuple[str, str]]:
    """Keep only symbols whose 5-min file is missing or older than the threshold date."""
    if stale_days < 0:
        stale_days = 0
    threshold_date = (datetime.now() - timedelta(days=stale_days)).date()
    stale: List[Tuple[str, str]] = []
    for sym, secid in stocks:
        safe = sanitize(sym)
        folder = os.path.join(base_dir, safe)
        path_5 = data_path(folder, safe, "5")
        last_dt = read_last_timestamp(path_5)
        if last_dt is None or last_dt.date() < threshold_date:
            stale.append((sym, secid))
    return stale

def remove_last_row(path: str):
    """Remove the last row from a parquet/CSV file (used for updating today's candle)."""
    if not os.path.exists(path):
        return
    if path.lower().endswith(".parquet"):
        pd = _get_pandas()
        if pd is None:
            return
        try:
            df = pd.read_parquet(path)
            if df.empty:
                return
            df = df.iloc[:-1]
            df.to_parquet(path, index=False)
            return
        except Exception as e:
            logging.warning(f"Failed to remove last row from {path}: {e}")
            return
    try:
        lines = []
        with open(path, "r", encoding="utf-8", errors="replace") as f:
            lines = f.readlines()
        if len(lines) > 1: # Keep header
            if not lines[-1].strip():
                lines.pop()
            if len(lines) > 1:
                lines.pop()
            with open(path, "w", encoding="utf-8", newline="") as f:
                f.writelines(lines)
    except Exception as e:
        logging.warning(f"Failed to remove last row from {path}: {e}")


def to_float(x) -> Optional[float]:
    try:
        if x in (None, ""):
            return None
        return float(x)
    except Exception:
        return None

def to_int(x) -> int:
    try:
        if x in (None, ""):
            return 0
        return int(float(x))
    except Exception:
        return 0

def filter_new_rows(rows: List[List], last_dt: Optional[datetime]) -> List[List]:
    """Keep only rows with timestamp strictly greater than last_dt."""
    if last_dt is None:
        return rows
    out = []
    for r in rows:
        dt = parse_csv_ts(r[0])
        if dt and dt > last_dt:
            out.append(r)
    return out

def save_rows_append_dedup(path: str, rows: List[List], last_dt: Optional[datetime]):
    """Append only new rows (> last_dt) to parquet/CSV. Overwrite if last_dt is None."""
    new_rows = filter_new_rows(rows, last_dt)
    if not new_rows:
        return
    ensure_dir(os.path.dirname(path))

    if path.lower().endswith(".parquet"):
        pd = _get_pandas()
        if pd is None:
            return
        try:
            df_new = pd.DataFrame(new_rows, columns=["timestamp", "open", "high", "low", "close", "volume"])
            if os.path.exists(path):
                try:
                    df_old = pd.read_parquet(path)
                    df = pd.concat([df_old, df_new], ignore_index=True)
                except Exception:
                    df = df_new
            else:
                df = df_new
            if "timestamp" in df.columns:
                df = df.drop_duplicates(subset=["timestamp"], keep="last")
                df = df.sort_values("timestamp")
            df.to_parquet(path, index=False)
            return
        except Exception:
            return

    mode = "a"
    if last_dt is None:
        mode = "w"
    write_header = (mode == "w") or (not os.path.exists(path))
    with open(path, mode, newline="", encoding="utf-8") as fh:
        wr = csv.writer(fh)
        if write_header:
            wr.writerow(["timestamp", "open", "high", "low", "close", "volume"])
        wr.writerows(new_rows)

# ------------------- Indices Fetcher -------------------
def safe_filename(name: str) -> str:
    """Convert index name into a filesystem-safe filename."""
    return "".join(c if c.isalnum() or c in (" ", "_", "-") else "_" for c in name)

def fetch_index_daily(session, headers, security_id: str, name: str, from_date: str, to_date: str):
    """
    Fetch historical data for one index with retries on 429/5xx.
    For HTTP 400 with errorCode=DH-905, do not retry (permanent 'no data / incorrect params').
    Returns tuple (name, rows, error_str)
    """
    payload = {
        "securityId": security_id,
        "exchangeSegment": "IDX_I",
        "instrument": "INDEX",
        "expiryCode": 0,
        "oi": False,
        "fromDate": from_date,
        "toDate": to_date,
    }

    last_err = None
    RETRY_COUNT = 5
    REQUEST_DELAY = 0.3
    BASE_BACKOFF = 1.0
    MAX_BACKOFF = 30.0
    JITTER = 0.25

    rows = []
    # --- PHASE 1: Historical API ---
    for attempt in range(1, RETRY_COUNT + 1):
        try:
            if attempt > 1:
                backoff = min(MAX_BACKOFF, BASE_BACKOFF * (2 ** (attempt - 1)))
                time.sleep(backoff + random.uniform(0, JITTER))
            
            res = session.post(f"{API_BASE}/charts/historical", json=payload, headers=headers, timeout=20)
            if res.status_code == 200:
                data = res.json()
                timestamps = data.get("timestamp", [])
                if timestamps:
                    opens, highs, lows, closes, volumes = data.get("open", []), data.get("high", []), data.get("low", []), data.get("close", []), data.get("volume", [])
                    for i in range(len(timestamps)):
                        ts_int = int(timestamps[i])
                        if ts_int > 1_000_000_000_000: ts_int //= 1000
                        dt = datetime.fromtimestamp(ts_int, tz=timezone.utc).strftime('%Y-%m-%d %H:%M:%S')
                        rows.append([dt, opens[i], highs[i], lows[i], closes[i], volumes[i]])
                break # Exit retry loop on success
            elif res.status_code == 400:
                break # Don't retry 400 (DH-905 is common)
        except Exception:
            pass # Continue to next retry

    # --- PHASE 2: Gap Fill Patching ---
    gap_start = None
    now = datetime.now()
    if rows:
        last_hist_dt = parse_csv_ts(rows[-1][0])
        if last_hist_dt: gap_start = last_hist_dt + timedelta(seconds=1)
    else:
        gap_start = now - timedelta(days=29)

    if gap_start and (now - gap_start).total_seconds() > 3600:
        logging.info(f"   [GAP FILL] {name}: Gap detected from {gap_start.date()} to {now.date()}. Fetching intraday...")
        try:
            intra_start = max(gap_start, now - timedelta(days=29))
            resp_intra = fetch_intraday(session, headers, security_id, "5", intra_start, now, exchange_segment="IDX_I", instrument="INDEX")
            if resp_intra.get("__status__") == 200:
                intra_rows = rows_from_resp(resp_intra)
                if intra_rows:
                    daily_patched = aggregate_intraday_to_daily(intra_rows)
                    existing_dates = {r[0].split(" ")[0] for r in rows}
                    new_daily_rows = [r for r in daily_patched if r[0].split(" ")[0] not in existing_dates]
                    if new_daily_rows:
                        logging.info(f"   [PATCHED] {name}: Added {len(new_daily_rows)} days from intraday gap-fill.")
                        rows.extend(new_daily_rows)
        except Exception as e:
            logging.warning(f"   [WARNING] {name}: Failed to fill index gap: {e}")

    if not rows:
        return name, None, "No data found in historical or intraday"
    return name, rows, None

def run_indices_fetch(session, headers):
    from concurrent.futures import ThreadPoolExecutor, as_completed
    
    OUTPUT_DIR = os.path.join(DATA_DIR, "indices")
    ensure_dir(OUTPUT_DIR)
    
    from_date = "2020-01-01"
    # Use tomorrow's date to ensure today's data is included (if API treats toDate as exclusive or midnight)
    to_date = (datetime.now() + timedelta(days=1)).strftime("%Y-%m-%d")
    to_dt = datetime.now() + timedelta(days=1)
    from_dt = datetime(2020, 1, 1)
    
    MAX_WORKERS = 3
    
    logging.info(f"Starting parallel fetch for {len(INDEX_MAP)} indices with max_workers={MAX_WORKERS}...")
    
    failed = []

    def fetch_task(sec_id, name):
        # Try Upstox first for indices (High Reliability)
        if _upstox_rate_limiter is not None:
            _upstox_rate_limiter.acquire()
            rows = fetch_upstox_stock_data(name, "1D", from_dt, to_dt)
            if rows:
                return name, rows, None, "[UPSTOX]"
        
        # Fallback to Dhan
        res_name, rows, err = fetch_index_daily(session, headers, sec_id, name, from_date, to_date)
        return res_name, rows, err, "[DHAN]"

    with ThreadPoolExecutor(max_workers=MAX_WORKERS) as exe:
        futures = {
            exe.submit(fetch_task, sec_id, name): (sec_id, name)
            for sec_id, name in INDEX_MAP.items()
        }

        for fut in as_completed(futures):
            sec_id, name = futures[fut]
            try:
                name, rows, err, source = fut.result()
            except Exception as e:
                logging.error(f"[ERROR] {name} - unexpected exception: {e}")
                failed.append((sec_id, name, f"exception: {e}"))
                continue

            if err:
                logging.error(f"[ERROR] {name} - failed: {err}")
                failed.append((sec_id, name, err))
                continue

            fname = safe_filename(name)
            file_name = os.path.join(OUTPUT_DIR, f"{fname}_DAILY{DATA_EXT}")
            write_rows_to_file(file_name, rows)
            logging.info(f"{source} [OK] {name} - saved {len(rows)} rows to {file_name}")

# ------------------- Fetch functions -------------------
def fetch_daily(session, headers, secid: str, frm: datetime, to: datetime):
    payload = {
        "securityId": str(secid),
        "exchangeSegment": "NSE_EQ",
        "instrument": "EQUITY",
        "expiryCode": 0,
        "oi": False,
        "fromDate": frm.strftime("%Y-%m-%d"),
        "toDate": to.strftime("%Y-%m-%d")
    }
    return post_json(session, API_BASE, "/charts/historical", payload, headers)

def fetch_intraday(session, headers, secid: str, interval: str, frm: datetime, to: datetime, exchange_segment="NSE_EQ", instrument="EQUITY"):
    payload = {
        "securityId": str(secid),
        "exchangeSegment": exchange_segment,
        "instrument": instrument,
        "interval": str(interval),
        "oi": False,
        "fromDate": frm.strftime("%Y-%m-%d %H:%M:%S"),
        "toDate": to.strftime("%Y-%m-%d %H:%M:%S")
    }
    return post_json(session, API_BASE, "/charts/intraday", payload, headers)

# ------------------- Throttle -------------------
class Throttle:
    def __init__(self, base_sleep: float, min_sleep: float, max_sleep: float):
        self.base_sleep = max(base_sleep, min_sleep)
        self.min_sleep = min_sleep
        self.max_sleep = max_sleep
        self.current = self.base_sleep

    def increase(self, factor: float = THROTTLE_INCREASE_FACTOR):
        self.current = min(self.current * factor, self.max_sleep)
        logging.debug(f"Throttle increased to {self.current:.3f}s")

    def decrease(self, factor: float = THROTTLE_DECREASE_FACTOR):
        new_val = max(self.min_sleep, self.current * factor)
        self.current = new_val  # Allow recovery to min_sleep; GlobalRateLimiter guards rate
        logging.debug(f"Throttle decreased to {self.current:.3f}s")

    def get_sleep(self) -> float:
        jitter = 1.0 + random.uniform(-THROTTLE_JITTER, THROTTLE_JITTER)
        return min(max(self.min_sleep, self.current * jitter), self.max_sleep)

# ------------------- Global Rate Limiter (token bucket) -------------------
import threading as _threading

class GlobalRateLimiter:
    """
    Thread-safe token-bucket rate limiter.
    All fetch workers call acquire() before each API request.
    This serialises burst, preventing thundering-herd 429 loops.
    """
    def __init__(self, rps: float = 10.0):
        self._lock = _threading.Lock()
        self._min_interval = 1.0 / max(rps, 0.1)
        self._last_call = 0.0

    def set_rps(self, rps: float):
        with self._lock:
            self._min_interval = 1.0 / max(rps, 0.1)

    def acquire(self):
        """Block until enough time has passed since the last call."""
        with self._lock:
            now = time.monotonic()
            wait = self._min_interval - (now - self._last_call)
            if wait > 0:
                time.sleep(wait)
            self._last_call = time.monotonic()

    def back_off(self, seconds: float):
        """Called after a 429 — push last_call forward to gate all workers."""
        with self._lock:
            self._last_call = time.monotonic() + seconds

# Module-level singletons
_global_rate_limiter: Optional['GlobalRateLimiter'] = None
_upstox_rate_limiter: Optional['GlobalRateLimiter'] = None

# ------------------- Time helpers -------------------
def next_start_from_last(label: str, user_start: datetime, last_dt: Optional[datetime]) -> datetime:
    """
    Compute next start time considering existing last timestamp and user-specified start.
    - For daily: start from max(user_start, last_dt + 1 day)
      UNLESS last_dt is today, in which case we retry today to update the candle.
    - For 60/5:   start from max(user_start, last_dt + interval)
    """
    if last_dt is None:
        return user_start
    
    if label == "1D":
        # If last_dt is today, we want to re-fetch today to update the candle.
        if last_dt.date() == datetime.now().date():
            candidate = last_dt
        else:
            candidate = last_dt + timedelta(days=1)
    elif label == "60":
        candidate = last_dt + timedelta(minutes=60)
    elif label == "5":
        candidate = last_dt + timedelta(minutes=5)
    else:
        candidate = last_dt
    return max(user_start, candidate)

def session_bounds(d: datetime):
    """Build market open/close datetimes for a given date (local)."""
    fs = datetime(d.year, d.month, d.day, MARKET_OPEN[0], MARKET_OPEN[1])
    fe = datetime(d.year, d.month, d.day, MARKET_CLOSE[0], MARKET_CLOSE[1])
    return fs, fe

# ------------------- Resampling (1W / 1M from 1D) -------------------
def read_daily_csv_rows(daily_csv_path: str) -> List[List[Any]]:
    """Read rows (excluding header) from a 1D parquet/CSV if present."""
    try:
        return read_rows_from_file(daily_csv_path)
    except Exception as e:
        logging.warning(f"Could not read daily file '{daily_csv_path}': {e}")
        return []

def resample_daily_rows(rows_1d: List[List[Any]], mode: str) -> List[List[Any]]:
    """
    Convert 1D rows -> weekly/monthly aggregated OHLCV.
    rows: [["timestamp","open","high","low","close","volume"], ...] (strings)
    mode: "1W" or "1M"
    """
    if not rows_1d:
        return []

    buckets: Dict[str, Dict[str, Any]] = {}
    for r in rows_1d:
        dt = parse_csv_ts(str(r[0]))
        if not dt:
            continue

        o = to_float(r[1]); h = to_float(r[2]); l = to_float(r[3]); c = to_float(r[4]); v = to_int(r[5])
        if o is None or h is None or l is None or c is None:
            continue

        if mode == "1W":
            iso_year, iso_week, _ = dt.isocalendar()
            key = f"{iso_year}-W{iso_week:02d}"
        else:
            key = f"{dt.year}-{dt.month:02d}"

        b = buckets.get(key)
        if b is None:
            buckets[key] = {
                "open": o, "high": h, "low": l, "close": c, "volume": v,
                "first_dt": dt, "last_dt": dt,
            }
        else:
            b["high"] = max(b["high"], h)
            b["low"]  = min(b["low"],  l)
            b["close"] = c
            b["volume"] = b["volume"] + v
            if dt < b["first_dt"]:
                b["first_dt"] = dt
            if dt > b["last_dt"]:
                b["last_dt"] = dt

    out: List[List[Any]] = []
    for _, b in buckets.items():
        if mode == "1W":
            first = b["first_dt"]
            monday = first - timedelta(days=first.weekday())
            stamp = monday.replace(hour=0, minute=0, second=0, microsecond=0)
        else:
            first = b["first_dt"]
            stamp = datetime(first.year, first.month, 1)
        out.append([
            stamp.strftime("%Y-%m-%d 00:00:00"),
            f"{b['open']}", f"{b['high']}", f"{b['low']}", f"{b['close']}", f"{b['volume']}",
        ])

    out.sort(key=lambda x: x[0])
    return out

def aggregate_intraday_to_daily(intraday_rows: List[List[Any]]) -> List[List[Any]]:
    """
    Aggregate intraday rows (e.g. 60min) into daily rows.
    """
    if not intraday_rows:
        return []
    
    daily_map = {} # date_str -> {open, high, low, close, volume, first_ts, last_ts}
    
    for r in intraday_rows:
        ts_str = str(r[0])
        dt = parse_csv_ts(ts_str)
        if not dt:
            continue
        
        date_key = dt.strftime("%Y-%m-%d")
        
        o = to_float(r[1])
        h = to_float(r[2])
        l = to_float(r[3])
        c = to_float(r[4])
        v = to_int(r[5])
        
        if o is None or h is None or l is None or c is None:
            continue
            
        if date_key not in daily_map:
            daily_map[date_key] = {
                "high": h, "low": l, "volume": v,
                "first_ts": dt, "last_ts": dt,
                "open_val": o, "close_val": c
            }
        else:
            d = daily_map[date_key]
            d["high"] = max(d["high"], h)
            d["low"] = min(d["low"], l)
            d["volume"] += v
            
            if dt < d["first_ts"]:
                d["first_ts"] = dt
                d["open_val"] = o
            if dt > d["last_ts"]:
                d["last_ts"] = dt
                d["close_val"] = c
                
    # Convert back to list of lists
    out_rows = []
    sorted_dates = sorted(daily_map.keys())
    for dk in sorted_dates:
        d = daily_map[dk]
        # Use 00:00:00 for daily timestamp
        ts_out = datetime.strptime(dk, "%Y-%m-%d").strftime("%Y-%m-%d 00:00:00")
        
        out_rows.append([
            ts_out,
            d["open_val"],
            d["high"],
            d["low"],
            d["close_val"],
            d["volume"]
        ])
        
    return out_rows

def fetch_upstox_stock_data(symbol: str, res_label: str, from_dt: datetime, to_dt: datetime) -> List[List[Any]]:
    """
    Fetch data for a stock from Upstox API.
    res_label: "1D", "5", "60"
    """
    token = get_upstox_token()
    keys = get_upstox_keys()
    if not token or not keys: return []
    
    # Map symbol to Upstox instrument key
    # Most stocks are NSE_EQ|SYMBOL
    # But we check the map first
    inst_key = keys.get(symbol.upper())
    if not inst_key:
        inst_key = f"NSE_EQ|{symbol.upper()}"
    
    # Map resolution
    # Upstox supports: 1minute, 30minute, day, week, month
    interval = "day"
    if res_label == "5": interval = "1minute" # Fetch 1m for highest precision, we can resample later
    if res_label == "60": interval = "30minute" # Upstox doesn't have 60m directly
    
    configuration = upstox_client.Configuration()
    configuration.access_token = token
    api_instance = upstox_client.HistoryApi(upstox_client.ApiClient(configuration))
    
    # Upstox requires YYYY-MM-DD
    to_date_str = to_dt.strftime("%Y-%m-%d")
    from_date_str = from_dt.strftime("%Y-%m-%d")
    
    try:
        # Rate limiting handled by global limiter outside
        res = api_instance.get_historical_candle_data1(inst_key, interval, to_date_str, from_date_str, "2.0")
        if res.status == "success" and res.data and res.data.candles:
            rows = []
            for c in res.data.candles:
                # [timestamp, open, high, low, close, volume, oi]
                ts = pd.to_datetime(c[0]).strftime('%Y-%m-%d %H:%M:%S')
                rows.append([ts, c[1], c[2], c[3], c[4], int(c[5])])
            return rows
    except Exception as e:
        logging.debug(f"   [UPSTOX] {symbol}: fetch failed: {e}")
        raise e
    return []

def resample_intraday(rows: List[List[Any]], interval_minutes: int) -> List[List[Any]]:
    """
    Resample 5-minute rows to a custom interval (in minutes).
    Aligns to MARKET_OPEN.
    """
    if not rows:
        return []

    # Group by day, then by bucket
    grouped = {} # (date_str, bucket_index) -> { ... }

    for r in rows:
        dt = parse_csv_ts(str(r[0]))
        if not dt:
            continue
        
        # Align to market open
        market_open = dt.replace(hour=MARKET_OPEN[0], minute=MARKET_OPEN[1], second=0, microsecond=0)
        
        diff = (dt - market_open).total_seconds() / 60.0
        # If data is before MARKET_OPEN, we can either skip it or bucket it into the first bucket.
        # For now, let's skip pre-market data to keep alignment clean.
        if diff < 0:
            continue 
            
        bucket_idx = int(diff // interval_minutes)
        
        # Calculate bucket start time
        bucket_start = market_open + timedelta(minutes=bucket_idx * interval_minutes)
        
        # Key for aggregation
        key = (dt.date(), bucket_idx)
        
        o = to_float(r[1])
        h = to_float(r[2])
        l = to_float(r[3])
        c = to_float(r[4])
        v = to_int(r[5])
        
        if o is None or h is None or l is None or c is None:
            continue

        if key not in grouped:
            grouped[key] = {
                "ts": bucket_start,
                "open": o, "high": h, "low": l, "close": c, "volume": v,
                "first_dt": dt, "last_dt": dt
            }
        else:
            g = grouped[key]
            g["high"] = max(g["high"], h)
            g["low"] = min(g["low"], l)
            g["volume"] += v
            # Update close
            if dt > g["last_dt"]:
                g["last_dt"] = dt
                g["close"] = c
            # Update open (if data arrived out of order)
            if dt < g["first_dt"]:
                g["first_dt"] = dt
                g["open"] = o

    # Convert to list
    out = []
    # Sort by timestamp
    sorted_keys = sorted(grouped.keys())
    for k in sorted_keys:
        g = grouped[k]
        out.append([
            g["ts"].strftime("%Y-%m-%d %H:%M:%S"),
            g["open"], g["high"], g["low"], g["close"], g["volume"]
        ])
    return out

def write_agg_file(path: str, rows: List[List[Any]]):
    write_rows_to_file(path, rows)

def build_week_month_from_daily(folder: str, safe_symbol: str):
    """Rebuild 1W and 1M files from the saved 1D file."""
    daily_file = data_path(folder, safe_symbol, "1D")
    if not os.path.exists(daily_file):
        logging.debug(f"No 1D file yet for {safe_symbol}; skipping 1W/1M build.")
        return
    rows_1d = read_daily_csv_rows(daily_file)
    if not rows_1d:
        logging.debug(f"Daily file empty for {safe_symbol}; skipping 1W/1M build.")
        return

    rows_1w = resample_daily_rows(rows_1d, "1W")
    week_file = data_path(folder, safe_symbol, "1W")
    write_agg_file(week_file, rows_1w)
    logging.info(f"   [WEEKLY] File updated: {week_file} ({len(rows_1w)} rows)")

    rows_1m = resample_daily_rows(rows_1d, "1M")
    month_file = data_path(folder, safe_symbol, "1M")
    write_agg_file(month_file, rows_1m)
    logging.info(f"   [MONTHLY] File updated: {month_file} ({len(rows_1m)} rows)")

# ------------------- Fetch core -------------------
def fetch_and_save(session, headers, symbol: str, secid: str, label: str,
                   start_dt: datetime, end_dt: datetime,
                   chunk_sleep: float, max_retries: int, throttle: Throttle,
                   use_upstox: bool = False):
    safe = sanitize(symbol)
    folder = os.path.join(BASE_DIR, safe)
    out = data_path(folder, safe, label)

    last_dt = read_last_timestamp(out)
    eff_start = next_start_from_last(label, start_dt, last_dt)

    attempted_fetch = False
    had_new_rows = False
    no_data_windows = 0
    stop_due_no_data = False
    skip_ahead_count = 0
    # After a skip-ahead, only need 1 empty window (not 3) before skipping again
    no_data_threshold = MAX_NO_DATA_WINDOWS

    if eff_start > end_dt:
        logging.info(f"   [OK] {symbol} {label} already up-to-date through {end_dt.date()}.")
        return
    if last_dt:
        logging.info(f"   [RESUME] {symbol} {label} from {eff_start} (last saved {last_dt})")

    chunk_days = RANGE_LIMITS_DAYS.get(label, 90)
    cur = eff_start
    while cur <= end_dt:
        attempted_fetch = True
        window_end = min(cur + timedelta(days=chunk_days - 1), end_dt)
        attempt = 0
        while attempt < max_retries:
            attempt += 1

            if use_upstox and _upstox_rate_limiter is not None:
                _upstox_rate_limiter.acquire()
                try:
                    rows_up = fetch_upstox_stock_data(symbol, label, cur, window_end)
                    status = 200
                    # If empty, just don't put 'timestamp' in resp, so it naturally hits the 'is_no_data' logic
                    resp = {"timestamp": rows_up} if rows_up else {}
                except Exception as e:
                    status = 400
                    resp = {"__error__": str(e)}
            else:
                if _global_rate_limiter is not None:
                    _global_rate_limiter.acquire()

                # Adaptive throttle (per-symbol extra sleep when errors accumulate)
                sleep_before = throttle.get_sleep()
                if sleep_before > MIN_SLEEP:
                    logging.debug(f"Sleeping {sleep_before:.2f}s before request for {symbol} {label} (attempt {attempt})")
                    time.sleep(sleep_before - MIN_SLEEP)  # subtract the gate sleep already done

                if label == "1D":
                    resp = fetch_daily(session, headers, secid, cur, window_end)
                else:
                    fs, _ = session_bounds(cur)
                    _, fe = session_bounds(window_end)
                    resp = fetch_intraday(session, headers, secid, RESOLUTIONS[label], fs, fe)

                status = resp.get("__status__")
            
            headers_resp = resp.get("__headers__", {}) or {} if not use_upstox else {}

            # ---- FAIL-FAST AUTH ----
            if status == 401 or resp.get("errorCode") == "DH-901" or resp.get("errorType") == "Invalid_Authentication":
                msg = resp.get("errorMessage") or "Invalid or expired token."
                logging.error(f"   [AUTH ERROR] {symbol} {label} aborted: {msg} "
                              f"(status={status}). Refresh token (token.txt or --token) and ensure correct client-id.")
                raise AuthError(msg)

            rows = []
            if status == 200 and "timestamp" in resp:
                rows = rows_from_resp(resp)

            # ---- FALLBACK LOGIC (Generic) ----
            # If primary fetch failed (empty or DH-905), try to build from finer resolutions.
            # Fallback chain: 1D -> [60, 5], 60 -> [5]
            FALLBACK_CHAIN = {
                "1D": ["60", "5"],
                "60": ["5"]
            }
            
            is_no_data = (status == 200 and not rows) or (resp.get("errorCode") == "DH-905")
            
            if is_no_data and label in FALLBACK_CHAIN:
                # Skip fallback if this is a single-day window for today
                # (market not yet open / no intraday data will exist either)
                today_date = datetime.now().date()
                is_today_only = (cur.date() == today_date and window_end.date() == today_date)
                if is_today_only:
                    logging.info(f"   [NO DATA] {symbol} {label} no data (today, market may be closed — skipping fallback)")
                else:
                    candidates = FALLBACK_CHAIN[label]
                    logging.info(f"   [WARNING] {symbol} {label} returned 0 rows/no-data. Attempting fallbacks: {candidates}...")
                
                    for fb_label in candidates:
                        # Rate-limit fallback requests too
                        if _global_rate_limiter is not None:
                            _global_rate_limiter.acquire()
                    
                        # Try fetching fallback label for the same period
                        fs, _ = session_bounds(cur)
                        _, fe = session_bounds(window_end)
                    
                        # Use fetch_intraday for 60/5
                        # Note: fetch_intraday handles "60" and "5" correctly via RESOLUTIONS map if passed, 
                        # but here we pass literal "60" or "5" which matches RESOLUTIONS keys/values mostly.
                        # RESOLUTIONS = {"1D": "daily", "60": "60", "5": "5"}
                        # fetch_intraday expects the API interval string.
                        fb_interval = RESOLUTIONS.get(fb_label, fb_label)
                    
                        resp_fb = fetch_intraday(session, headers, secid, fb_interval, fs, fe)
                    
                        if resp_fb.get("__status__") == 200 and "timestamp" in resp_fb:
                            rows_fb = rows_from_resp(resp_fb)
                            if rows_fb:
                                logging.info(f"   [FALLBACK] Found {len(rows_fb)} rows from {fb_label}. Aggregating to {label}...")
                            
                                if label == "1D":
                                    rows = aggregate_intraday_to_daily(rows_fb)
                                elif label == "60":
                                    rows = resample_intraday(rows_fb, 60)
                            
                                if rows:
                                    logging.info(f"   [OK] Fallback successful: generated {len(rows)} {label} rows from {fb_label}.")
                                    status = 200
                                    resp = resp_fb # pretend success
                                    break # Stop trying other fallbacks
                            else:
                                logging.debug(f"   [WARNING] Fallback {fb_label} also empty.")
                        else:
                            logging.debug(f"   [WARNING] Fallback {fb_label} failed (status={resp_fb.get('__status__')}).")

            if rows:
                # Special handling for 1D updates of the current day
                if label == "1D" and last_dt and rows[0][0].startswith(last_dt.strftime("%Y-%m-%d")):
                    # We are re-fetching the same day (likely today). Remove the old row to allow update.
                    logging.info(f"   [UPDATE] Updating existing daily candle for {symbol} ({last_dt.date()})")
                    remove_last_row(out)
                    # Adjust last_dt so filter_new_rows allows this row
                    last_dt = last_dt - timedelta(days=1)

                save_rows_append_dedup(out, rows, last_dt)
                last_saved = parse_csv_ts(rows[-1][0]) if rows else None
                if last_saved and (last_dt is None or last_saved > last_dt):
                    last_dt = last_saved
                logging.info(f"   [SAVED] {symbol} {label} {len(rows)} rows fetched (saved); file updated")
                had_new_rows = True
                if no_data_windows > 0:
                    logging.info(f"   [INFO] {symbol} {label} had {no_data_windows} empty window(s) before data resumed")
                no_data_windows = 0
                no_data_threshold = MAX_NO_DATA_WINDOWS  # Reset to normal tolerance after finding data
                throttle.decrease()
                break
            elif status == 200:
                 # 200 OK but empty rows (and fallback failed or wasn't applicable)
                 no_data_windows += 1
                 if no_data_windows <= NO_DATA_LOG_FIRST or (no_data_windows % NO_DATA_LOG_EVERY == 0):
                     logging.info(f"   [WARNING] {symbol} {label} response ok but no rows ({cur.date()}-{window_end.date()})")
                 else:
                     logging.debug(f"   [NO DATA] {symbol} {label} suppressed log ({cur.date()}-{window_end.date()})")
                 if no_data_windows >= no_data_threshold:
                     if last_dt is None:
                         # --- SKIP-AHEAD STRATEGY (same as DH-905 case) ---
                         if skip_ahead_count < MAX_SKIP_AHEAD_ATTEMPTS:
                             skip_ahead_count += 1
                             skip_target = cur + timedelta(days=NO_DATA_SKIP_AHEAD_DAYS)
                             if skip_target <= end_dt:
                                 logging.info(f"   [SKIP-AHEAD] {symbol} {label} skipping to {skip_target.date()} (attempt {skip_ahead_count}/{MAX_SKIP_AHEAD_ATTEMPTS})")
                                 cur = skip_target
                                 no_data_windows = 0
                                 no_data_threshold = 1  # After first skip, only 1 probe per year
                                 throttle.decrease()
                                 break
                             else:
                                 logging.info(f"   [SKIP] {symbol} {label} empty rows and skip-ahead past end date; giving up.")
                                 stop_due_no_data = True
                         else:
                             logging.info(f"   [SKIP] {symbol} {label} exhausted {MAX_SKIP_AHEAD_ATTEMPTS} skip-ahead attempts; no data found.")
                             stop_due_no_data = True
                     else:
                         logging.info(f"   [INFO] {symbol} {label} hit {no_data_threshold} empty windows but has prior data; continuing to scan until end date")
                         no_data_windows = 0
                 throttle.decrease()
                 break

            # Rate limit handling
            if status == 429 or (resp.get("errorCode") == "DH-904") or (resp.get("errorType") == "Rate_Limit"):
                retry_after = None
                try:
                    ra = headers_resp.get("retry-after")
                    if ra is not None:
                        retry_after = int(float(ra))
                except Exception:
                    retry_after = None
                throttle.increase()
                # Staggered per-worker jitter so workers don't all wake at the same time
                per_worker_jitter = random.uniform(0.5, 3.0)
                if retry_after:
                    wait = min(max(retry_after, throttle.get_sleep()), throttle.max_sleep)
                    logging.warning(f"   [WARNING] {symbol} {label} rate-limited (DH-904/429). Retry-After: {retry_after}s - waiting {wait:.1f}s (attempt {attempt}/{max_retries})")
                    # Push global gate so ALL workers pause
                    if _global_rate_limiter is not None:
                        _global_rate_limiter.back_off(wait + per_worker_jitter)
                    time.sleep(wait + per_worker_jitter)
                else:
                    backoff = min(throttle.get_sleep() * (2 ** (attempt - 1)), throttle.max_sleep)
                    logging.warning(f"   [WARNING] {symbol} {label} rate-limited (DH-904/429). Backing off {backoff:.1f}s (attempt {attempt}/{max_retries})")
                    if _global_rate_limiter is not None:
                        _global_rate_limiter.back_off(backoff + per_worker_jitter)
                    time.sleep(backoff + per_worker_jitter)
                continue

            # Known 'no data'
            if resp.get("errorCode") == "DH-905":
                no_data_windows += 1
                if no_data_windows <= NO_DATA_LOG_FIRST or (no_data_windows % NO_DATA_LOG_EVERY == 0):
                    logging.info(f"   [NO DATA] {symbol} {label} no data ({cur.date()}-{window_end.date()})")
                else:
                    logging.debug(f"   [NO DATA] {symbol} {label} suppressed log ({cur.date()}-{window_end.date()})")
                if no_data_windows >= no_data_threshold:
                    if last_dt is None:
                        # --- SKIP-AHEAD STRATEGY ---
                        # Instead of giving up, skip ahead (handles IPOs, renames, relisted stocks)
                        if skip_ahead_count < MAX_SKIP_AHEAD_ATTEMPTS:
                            skip_ahead_count += 1
                            skip_target = cur + timedelta(days=NO_DATA_SKIP_AHEAD_DAYS)
                            if skip_target <= end_dt:
                                logging.info(f"   [SKIP-AHEAD] {symbol} {label} skipping to {skip_target.date()} (attempt {skip_ahead_count}/{MAX_SKIP_AHEAD_ATTEMPTS})")
                                cur = skip_target
                                no_data_windows = 0
                                no_data_threshold = 1  # After first skip, only 1 probe per year
                                throttle.decrease()
                                break  # break inner retry loop, outer while will continue from new cur
                            else:
                                logging.info(f"   [SKIP] {symbol} {label} no data and skip-ahead past end date; giving up.")
                                stop_due_no_data = True
                        else:
                            logging.info(f"   [SKIP] {symbol} {label} exhausted {MAX_SKIP_AHEAD_ATTEMPTS} skip-ahead attempts; no data found across entire date range.")
                            stop_due_no_data = True
                    else:
                        logging.info(f"   [INFO] {symbol} {label} hit {no_data_threshold} empty windows but has prior data; continuing to scan until end date")
                        no_data_windows = 0
                throttle.decrease()
                break

            # Other transient errors
            err = resp.get("__error__", resp)
            logging.warning(f"   [RETRY] {symbol} {label} retry {attempt}/{max_retries}: {err}")
            throttle.increase(factor=1.5)
            backoff = min((2 ** (attempt - 1)) * throttle.get_sleep(), throttle.max_sleep)
            jitter = backoff * random.uniform(0.2, 0.5)
            time.sleep(min(backoff + jitter, throttle.max_sleep))

        # advance chunk window
        if stop_due_no_data:
            break
        # If skip-ahead set cur to a new position, don't overwrite it
        expected_next = window_end + timedelta(days=1)
        if cur <= window_end:
            # cur was NOT moved by skip-ahead, advance normally
            cur = expected_next
        # else: cur was already moved by skip-ahead, keep it
        time.sleep(max(0.0, float(chunk_sleep)))

    if label == "5" and attempted_fetch and not had_new_rows:
        append_no_data_report(symbol, last_dt, eff_start, end_dt, no_data_windows)

def parse_raw_rows(rows: List[List[Any]]) -> List[Tuple[datetime, float, float, float, float, int]]:
    """
    Parse raw CSV rows into typed tuples (dt, o, h, l, c, v) ONCE to save CPU.
    """
    out = []
    for r in rows:
        if len(r) < 6: continue
        dt = parse_csv_ts(str(r[0]))
        if not dt: continue
        o = to_float(r[1])
        h = to_float(r[2])
        l = to_float(r[3])
        c = to_float(r[4])
        v = to_int(r[5])
        if o is None or h is None or l is None or c is None: continue
        out.append((dt, o, h, l, c, v))
    return out

def resample_from_parsed(parsed_rows: List[Tuple], interval_minutes: int) -> List[List[Any]]:
    """
    Resample from already-parsed data. Much faster.
    """
    if not parsed_rows:
        return []

    grouped = {} 

    for (dt, o, h, l, c, v) in parsed_rows:
        # Align to market open
        market_open = dt.replace(hour=MARKET_OPEN[0], minute=MARKET_OPEN[1], second=0, microsecond=0)
        diff = (dt - market_open).total_seconds() / 60.0
        if diff < 0: continue 
            
        bucket_idx = int(diff // interval_minutes)
        bucket_start = market_open + timedelta(minutes=bucket_idx * interval_minutes)
        key = (dt.date(), bucket_idx)

        if key not in grouped:
            grouped[key] = {
                "ts": bucket_start,
                "open": o, "high": h, "low": l, "close": c, "volume": v,
                "first_dt": dt, "last_dt": dt
            }
        else:
            g = grouped[key]
            g["high"] = max(g["high"], h)
            g["low"] = min(g["low"], l)
            g["volume"] += v
            if dt > g["last_dt"]:
                g["last_dt"] = dt
                g["close"] = c
            if dt < g["first_dt"]:
                g["first_dt"] = dt
                g["open"] = o

    out = []
    for k in sorted(grouped.keys()):
        g = grouped[k]
        out.append([
            g["ts"].strftime("%Y-%m-%d %H:%M:%S"),
            g["open"], g["high"], g["low"], g["close"], g["volume"]
        ])
    return out

def aggregate_parsed_to_daily(parsed_rows: List[Tuple]) -> List[List[Any]]:
    """
    Aggregate parsed intraday rows to daily.
    """
    if not parsed_rows:
        return []
    
    daily_map = {} 
    
    for (dt, o, h, l, c, v) in parsed_rows:
        date_key = dt.date() # use date object as key
        
        if date_key not in daily_map:
            daily_map[date_key] = {
                "high": h, "low": l, "volume": v,
                "first_ts": dt, "last_ts": dt,
                "open_val": o, "close_val": c
            }
        else:
            d = daily_map[date_key]
            d["high"] = max(d["high"], h)
            d["low"] = min(d["low"], l)
            d["volume"] += v
            
            if dt < d["first_ts"]:
                d["first_ts"] = dt
                d["open_val"] = o
            if dt > d["last_ts"]:
                d["last_ts"] = dt
                d["close_val"] = c
                
    out_rows = []
    for dk in sorted(daily_map.keys()):
        d = daily_map[dk]
        ts_out = dk.strftime("%Y-%m-%d 00:00:00")
        out_rows.append([ts_out, d["open_val"], d["high"], d["low"], d["close_val"], d["volume"]])
        
    return out_rows

def generate_derived_timeframes(folder: str, safe: str, symbol: str, prune_no_5: bool = False):
    """
    Always generate 1D, 60, 1W, 1M and custom timeframes from 5-min data.
    Optimized to parse once.
    """
    def file_path(tf):
        return data_path(folder, safe, tf)

    def load_rows(path):
        return read_rows_from_file(path)

    path_5  = file_path("5")
    rows5 = load_rows(path_5)
    
    if not rows5:
        # No 5-min data — check if we have 1D data (from daily fallback fetch)
        # and at least generate 1W/1M from it.
        path_1d = file_path("1D")
        if os.path.exists(path_1d):
            rows_1d = load_rows(path_1d)
            if rows_1d:
                logging.info(f"   ℹ️ No 5-min data for {symbol}, but 1D exists ({len(rows_1d)} rows). Generating 1W/1M from 1D...")
                try:
                    build_week_month_from_daily(folder, safe)
                    logging.info(f"   ✅ 1W/1M generated from 1D for {symbol} (no intraday data)")
                except Exception as e:
                    logging.error(f"   ❌ Error building 1W/1M from 1D for {symbol}: {e}")
                return
        logging.warning(f"   ⚠️ No 5-min or 1D data found for {symbol}. Cannot generate any timeframes.")
        if prune_no_5:
            try:
                if os.path.isdir(folder):
                    shutil.rmtree(folder, ignore_errors=True)
                    logging.info(f"   [CLEANUP] Removed {folder} (missing 5-min data)")
            except Exception as e:
                logging.warning(f"   [CLEANUP] Failed to remove {folder}: {e}")
        return

    # OPTIMIZATION: Parse once!
    parsed_5min = parse_raw_rows(rows5)
    if not parsed_5min:
        return

    # 1. Generate Custom TFs (15, 30, 75, 125, 375)
    custom_tfs = [15, 30, 75, 125, 375]
    for minutes in custom_tfs:
        tf_label = str(minutes)
        out_path = file_path(tf_label)
        # Use optimized function
        resampled = resample_from_parsed(parsed_5min, minutes)
        if resampled:
            write_agg_file(out_path, resampled)
            logging.info(f"   ✅ {tf_label}-min generated from 5-min")

    # 2. Generate 60-min — only if API-fetched 60-min file is missing/empty
    #    (real API 60-min is preferred over resampled-from-5-min)
    path_60 = file_path("60")
    existing_60 = load_rows(path_60)
    if not existing_60:
        resampled_60 = resample_from_parsed(parsed_5min, 60)
        if resampled_60:
            write_agg_file(path_60, resampled_60)
            logging.info(f"   ✅ 60-min generated from 5-min (no API 60-min available)")
    else:
        logging.info(f"   ✅ 60-min already has {len(existing_60)} rows from API (kept as-is)")

    # 3. Generate 1D — only if API-fetched 1D file is missing/empty
    #    (real API historical daily is preferred: handles corporate actions, splits, pre/post market)
    path_1d = file_path("1D")
    existing_1d = load_rows(path_1d)
    if not existing_1d:
        repaired_1d = aggregate_parsed_to_daily(parsed_5min)
        if repaired_1d:
            write_agg_file(path_1d, repaired_1d)
            logging.info(f"   ✅ 1D generated from 5-min (no API 1D available)")
    else:
        logging.info(f"   ✅ 1D already has {len(existing_1d)} rows from API (kept as-is)")

    # 4. Generate 1W, 1M from 1D (whether API-fetched or derived)
    try:
        build_week_month_from_daily(folder, safe)
        logging.info(f"   ✅ 1W/1M generated from 1D")
    except Exception as e:
        logging.error(f"   ❌ Error building 1W/1M: {e}")


# ------------------- Auto-refresh instruments -------------------
def should_refresh_instruments(csv_path: str, cache_days: int) -> bool:
    """Check if instruments CSV needs refresh (older than cache_days)."""
    if not os.path.exists(csv_path):
        return True
    try:
        file_age_days = (time.time() - os.path.getmtime(csv_path)) / 86400
        logging.info(f"[INSTRUMENTS] {csv_path} age: {file_age_days:.2f} days (threshold: {cache_days})")
        return file_age_days > cache_days
    except Exception:
        return True

# Public CDN URLs for Dhan scrip-master (no auth required)
SCRIP_MASTER_URLS = {
    "detailed": "https://images.dhan.co/api-data/api-scrip-master-detailed.csv",
    "compact":  "https://images.dhan.co/api-data/api-scrip-master.csv",
}

def download_scrip_master_csv(session: requests.Session, variant: str = "detailed",
                               save_dir: str = ".", cache_hours: float = 20) -> Optional[str]:
    """
    Download the latest scrip-master CSV from Dhan's public CDN.
    Returns the saved file path on success, None on failure.
    Skips download if local file is fresher than cache_hours.
    """
    url = SCRIP_MASTER_URLS.get(variant)
    if not url:
        logging.warning(f"   [WARNING] Unknown scrip-master variant: {variant}")
        return None

    filename = os.path.basename(url)  # e.g. api-scrip-master-detailed.csv
    save_path = os.path.join(save_dir, filename)

    # Skip if recently downloaded
    if os.path.exists(save_path):
        age_hours = (time.time() - os.path.getmtime(save_path)) / 3600
        if age_hours < cache_hours:
            logging.info(f"   [SCRIP-MASTER] {filename} is {age_hours:.1f}h old (threshold {cache_hours}h) — using cached")
            return save_path

    try:
        logging.info(f"   [SCRIP-MASTER] Downloading {filename} from {url} ...")
        resp = session.get(url, timeout=60, stream=True)
        if resp.status_code != 200:
            logging.warning(f"   [WARNING] Download failed (HTTP {resp.status_code})")
            return save_path if os.path.exists(save_path) else None

        # Stream to temp file then rename (atomic-ish)
        tmp_path = save_path + ".tmp"
        total_bytes = 0
        with open(tmp_path, "wb") as fh:
            for chunk in resp.iter_content(chunk_size=256 * 1024):
                fh.write(chunk)
                total_bytes += len(chunk)

        # Basic sanity: must have at least 1 KB
        if total_bytes < 1024:
            logging.warning(f"   [WARNING] Downloaded file too small ({total_bytes} bytes), keeping old copy")
            os.remove(tmp_path)
            return save_path if os.path.exists(save_path) else None

        # Replace old file
        if os.path.exists(save_path):
            os.replace(tmp_path, save_path)
        else:
            os.rename(tmp_path, save_path)

        mb = total_bytes / (1024 * 1024)
        logging.info(f"   [SCRIP-MASTER] Downloaded {filename} ({mb:.1f} MB)")
        return save_path

    except Exception as e:
        logging.warning(f"   [WARNING] Failed to download {filename}: {e}")
        # Clean up temp if exists
        tmp_path = save_path + ".tmp"
        if os.path.exists(tmp_path):
            try: os.remove(tmp_path)
            except: pass
        return save_path if os.path.exists(save_path) else None


def fetch_instruments_from_api(session: requests.Session, headers: dict, output_path: str) -> bool:
    """
    Fetch instruments list from Dhan API and save as CSV.
    Returns True if successful, False otherwise.
    """
    try:
        logging.info(f"[AUTO-REFRESH] Downloading fresh instruments list from Dhan API...")
        
        # Get old count for comparison
        old_count = 0
        if os.path.exists(output_path):
            try:
                with open(output_path, "r", encoding="utf-8", errors="replace") as fh:
                    old_count = sum(1 for _ in fh) - 1  # -1 for header
            except Exception:
                old_count = 0
        
        # Dhan instruments endpoint
        # This fetches all available instruments
        payload = {}
        resp = session.post(
            f"{API_BASE}/instruments",
            json=payload,
            headers=headers,
            timeout=30
        )
        
        if resp.status_code != 200:
            logging.warning(f"   [WARNING] Failed to fetch instruments (status={resp.status_code}). Using existing CSV.")
            return False
        
        data = resp.json()
        instruments = data.get("data", [])
        
        if not instruments:
            logging.warning(f"   [WARNING] No instruments returned from API. Using existing CSV.")
            return False
        
        # Save to CSV
        ensure_dir(os.path.dirname(output_path))
        with open(output_path, "w", newline="", encoding="utf-8") as fh:
            if instruments and isinstance(instruments, list) and len(instruments) > 0:
                # Write header from first instrument's keys
                first_inst = instruments[0]
                if isinstance(first_inst, dict):
                    writer = csv.DictWriter(fh, fieldnames=first_inst.keys())
                    writer.writeheader()
                    writer.writerows(instruments)
        
        new_count = len(instruments)
        delta = new_count - old_count
        delta_str = f"+{delta}" if delta > 0 else f"{delta}"
        logging.info(f"   [DOWNLOAD OK] {new_count:,} total instruments ({delta_str} new/changed)")
        if old_count > 0:
            logging.info(f"   [STATS] Previous: {old_count:,} -> Current: {new_count:,}")
        
        return True
        
    except Exception as e:
        logging.warning(f"   [WARNING] Failed to fetch instruments from API: {e}. Using existing CSV.")
        return False

# ------------------- CSV loader (accept many series) -------------------
def build_instruments_from_scrip_master(source_path: str, output_path: str) -> bool:
    """
    Build instruments_compact.csv from a local scrip-master CSV.
    Auto-detects column names to support both formats:
      - Old: SEM_EXM_EXCH_ID, SEM_SEGMENT, SEM_SMST_SECURITY_ID, SEM_EXCH_INSTRUMENT_TYPE, SEM_TRADING_SYMBOL, SEM_SERIES, SEM_INSTRUMENT_NAME
      - Detailed: EXCH_ID, SEGMENT, SECURITY_ID, INSTRUMENT_TYPE, SYMBOL_NAME, SERIES, INSTRUMENT
    Filters to NSE equity (segment E) and instrument types ES/EQ/EQUITY.
    """
    if not os.path.exists(source_path):
        return False
    try:
        logging.info(f"[AUTO-REFRESH] Building instruments from scrip-master: {source_path}")
        with open(source_path, "r", encoding="utf-8", errors="replace", newline="") as fh:
            reader = csv.DictReader(fh)
            if not reader.fieldnames:
                logging.warning("   [WARNING] Scrip-master has no header. Skipping.")
                return False

            cols_l = {c.lower(): c for c in reader.fieldnames}

            def find_col(*candidates):
                for c in candidates:
                    if c.lower() in cols_l:
                        return cols_l[c.lower()]
                return None

            exch_k = find_col("SEM_EXM_EXCH_ID", "EXCH_ID")
            seg_k = find_col("SEM_SEGMENT", "SEGMENT")
            type_k = find_col("SEM_EXCH_INSTRUMENT_TYPE", "INSTRUMENT_TYPE")
            inst_name_k = find_col("SEM_INSTRUMENT_NAME", "INSTRUMENT")
            sym_k = find_col("SEM_TRADING_SYMBOL", "UNDERLYING_SYMBOL")
            secid_k = find_col("SEM_SMST_SECURITY_ID", "SECURITY_ID")
            series_k = find_col("SEM_SERIES", "SERIES")

            if not exch_k or not type_k:
                logging.warning(f"   [WARNING] Scrip-master missing required columns (exch={exch_k}, type={type_k}). Skipping.")
                return False
            if not sym_k or not secid_k:
                logging.warning(f"   [WARNING] Scrip-master missing symbol/security-id columns (sym={sym_k}, secid={secid_k}). Skipping.")
                return False

            # Determine format for logging
            is_detailed = "EXCH_ID" in [c.upper() for c in reader.fieldnames]
            fmt_label = "detailed" if is_detailed else "compact"
            logging.info(f"   [FORMAT] Detected {fmt_label} scrip-master format")

            allowed_exchanges = {"NSE"}
            allowed_instr_types = {"ES", "EQ", "EQUITY"}
            allowed_instr_names = {"EQUITY"}

            rows = []
            total = 0
            kept = 0
            excluded_series_count = 0
            for row in reader:
                total += 1
                exch = (row.get(exch_k) or "").strip().upper()
                seg = (row.get(seg_k) or "").strip().upper() if seg_k else ""
                itype = (row.get(type_k) or "").strip().upper()

                if exch not in allowed_exchanges:
                    continue
                if seg and seg != "E":
                    continue
                if itype not in allowed_instr_types:
                    continue
                if inst_name_k:
                    inst_name = (row.get(inst_name_k) or "").strip().upper()
                    if inst_name and inst_name not in allowed_instr_names:
                        continue
                # Exclude restricted series (SM, BE, BZ etc.) — no candle data on API
                if series_k:
                    series = (row.get(series_k) or "").strip().upper()
                    if series in EXCLUDED_SERIES:
                        excluded_series_count += 1
                        continue

                rows.append(row)
                kept += 1

        if not rows:
            logging.warning(f"   [WARNING] No NSE equity rows found in scrip-master: {source_path}")
            return False

        # Write output in a NORMALISED format that load_nse_cash_only can always read
        out_fields = ["SEM_EXM_EXCH_ID", "SEM_SEGMENT", "SEM_SMST_SECURITY_ID",
                       "SEM_INSTRUMENT_NAME", "SEM_EXCH_INSTRUMENT_TYPE",
                       "SEM_TRADING_SYMBOL", "SEM_SERIES"]
        ensure_dir(os.path.dirname(output_path))
        with open(output_path, "w", encoding="utf-8", errors="replace", newline="") as fh:
            writer = csv.DictWriter(fh, fieldnames=out_fields)
            writer.writeheader()
            for row in rows:
                writer.writerow({
                    "SEM_EXM_EXCH_ID": (row.get(exch_k) or "").strip(),
                    "SEM_SEGMENT": (row.get(seg_k) or "").strip() if seg_k else "",
                    "SEM_SMST_SECURITY_ID": (row.get(secid_k) or "").strip(),
                    "SEM_INSTRUMENT_NAME": (row.get(inst_name_k) or "").strip() if inst_name_k else "",
                    "SEM_EXCH_INSTRUMENT_TYPE": (row.get(type_k) or "").strip(),
                    "SEM_TRADING_SYMBOL": (row.get(sym_k) or "").strip(),
                    "SEM_SERIES": (row.get(series_k) or "").strip() if series_k else "",
                })

        logging.info(f"   [BUILD OK] {kept:,} NSE equity rows written (from {total:,} total, "
                     f"{excluded_series_count} excluded by series: {EXCLUDED_SERIES})")
        return True
    except Exception as e:
        logging.warning(f"   [WARNING] Failed to build instruments from scrip-master: {e}")
        return False

# ------------------- CSV loader (accept many series) -------------------
def load_nse_cash_only(csv_file: str,
                       allowed_exchanges: Optional[Set[str]] = None,
                       allowed_instr_types: Optional[Set[str]] = None) -> List[Tuple[str, str]]:
    """
    Load NSE cash market equities from instruments CSV.
    Tries multiple common column names to be robust to CSV variations.

    Returns list of (symbol, secid).
    """
    if allowed_exchanges is None:
        allowed_exchanges = {"NSE"}
    if allowed_instr_types is None:
        allowed_instr_types = {"ES", "EQ", "EQUITY"}

    if not os.path.exists(csv_file):
        raise FileNotFoundError(f"{csv_file} not found.")

    total = 0
    matched = []
    exclusions = {"not_nse": 0, "not_es": 0, "missing_fields": 0}
    try:
        with open(csv_file, newline="", encoding="utf-8", errors="replace") as fh:
            reader = csv.DictReader(fh)
            if not reader.fieldnames:
                raise ValueError("CSV has no header")
            cols_l = {c.lower(): c for c in reader.fieldnames}

            exch_keys = ["sem_exm_exch_id", "exchange", "exch", "exch_id"]
            type_keys = ["sem_exch_instrument_type", "instrument_type", "instr_type", "series"]
            inst_name_keys = ["sem_instrument_name", "instrument_name", "instrument"]
            sym_keys = ["sem_trading_symbol", "trading_symbol", "symbol", "sym", "ticker"]
            secid_keys = ["sem_smst_security_id", "security_id", "secid", "securityid"]
            series_keys = ["sem_series"]

            def find_key(candidates):
                for k in candidates:
                    if k in cols_l:
                        return cols_l[k]
                return None

            exch_k = find_key(exch_keys)
            type_k = find_key(type_keys)
            inst_name_k = find_key(inst_name_keys)
            sym_k  = find_key(sym_keys)
            secid_k= find_key(secid_keys)
            series_k = find_key(series_keys)

            if not sym_k or not secid_k:
                raise ValueError(f"Missing required symbol/security-id columns. Found: sym={sym_k}, secid={secid_k}")

            for row in reader:
                total += 1
                exch = (row.get(exch_k) or "").strip().upper() if exch_k else ""
                itype= (row.get(type_k) or "").strip().upper() if type_k else ""
                sym  = (row.get(sym_k)  or "").strip()
                secid= (row.get(secid_k)or "").strip()

                if exch and exch not in allowed_exchanges:
                    exclusions["not_nse"] += 1
                    continue
                if itype and itype not in allowed_instr_types:
                    exclusions["not_es"] += 1
                    continue
                if inst_name_k:
                    inst_name = (row.get(inst_name_k) or "").strip().upper()
                    if inst_name and inst_name != "EQUITY":
                        exclusions["not_es"] += 1
                        continue
                # Exclude restricted series (SM, BE, BZ etc.) — rarely have candle data
                if series_k:
                    series_val = (row.get(series_k) or "").strip().upper()
                    if series_val in EXCLUDED_SERIES:
                        exclusions["excluded_series"] = exclusions.get("excluded_series", 0) + 1
                        continue
                if not (sym and secid):
                    exclusions["missing_fields"] += 1
                    continue
                matched.append((sym, secid))
    except Exception:
        raise

    # dedupe keeping first occurrence
    unique: List[Tuple[str, str]] = []
    seen = set()
    for s, sid in matched:
        key = (s.upper(), sid)
        if key not in seen:
            seen.add(key)
            unique.append((s, sid))

    logging.info(f"Total rows in CSV: {total}")
    logging.info(f"Matched NSE equities (ES/EQ): {len(unique)} (excluded: {exclusions})")
    return unique

def load_nifty_symbols_from_csv(nifty_csv_path: str) -> Set[str]:
    """
    Load NIFTY symbols from a CSV file. Expect a header with column 'symbol' (case-insensitive).
    Returns a set of uppercase symbols.
    """
    symbols = set()
    if not os.path.exists(nifty_csv_path):
        return symbols
    try:
        with open(nifty_csv_path, newline="", encoding="utf-8", errors="replace") as fh:
            reader = csv.DictReader(fh)
            cols = [c.lower() for c in reader.fieldnames] if reader.fieldnames else []
            sym_key = None
            if "symbol" in cols:
                sym_key = reader.fieldnames[cols.index("symbol")]
            else:
                sym_key = reader.fieldnames[0] if reader.fieldnames and len(reader.fieldnames) > 0 else None
            if not sym_key:
                return symbols
            for row in reader:
                val = (row.get(sym_key) or "").strip().upper()
                if val:
                    symbols.add(val)
    except Exception:
        return set()
    return symbols

# ------------------- Main / CLI -------------------
def generate_phase_task(idx, total, s_sym, base_dir, prune_no_5: bool):
    try:
        logging.info(f"[Phase 2: Gen {idx}/{total}] {s_sym}")
        safe = sanitize(s_sym)
        folder = os.path.join(base_dir, safe)
        generate_derived_timeframes(folder, safe, s_sym, prune_no_5=prune_no_5)
    except Exception:
        logging.exception(f"Generation failed for {s_sym}")

def parse_args():
    p = argparse.ArgumentParser(prog="dhan_fetcher_incremental.py")
    p.add_argument("--token", help="Dhan access token (or set DHAN_ACCESS_TOKEN env var)", default=os.environ.get("DHAN_ACCESS_TOKEN", DEFAULT_ACCESS_TOKEN))
    p.add_argument("--token-file", default=DEFAULT_TOKEN_FILE, help="file containing access token (used if --token not provided)")
    p.add_argument("--auth-grace-mins", type=int, default=5, help="if token expires within this many minutes, abort early")
    p.add_argument("--client-id", help="client id", default=os.environ.get("DHAN_CLIENT_ID", DEFAULT_CLIENT_ID))
    p.add_argument("--csv", help="instruments CSV file", default=CSV_FILE)
    p.add_argument("--nifty-csv", help="CSV file with NIFTY Top 1000 symbols (column 'symbol')", default=os.path.join(PROJECT_ROOT, "nifty1000.csv"))
    p.add_argument("--base-dir", help="output base directory", default=BASE_DIR)
    p.add_argument("--start", help="start date YYYY-MM-DD", default=START_DATE.strftime("%Y-%m-%d"))
    p.add_argument("--end", help="end date YYYY-MM-DD or 'now'", default=END_DATE.strftime("%Y-%m-%d"))
    p.add_argument("--max-symbols", type=int, default=MAX_SYMBOLS, help="limit number of symbols (0 = all)")
    p.add_argument("--chunk-sleep", type=float, default=CHUNK_SLEEP, help="base sleep between chunks/requests")
    p.add_argument("--min-sleep", type=float, default=MIN_SLEEP, help="minimum throttle sleep")
    p.add_argument("--max-sleep", type=float, default=MAX_SLEEP, help="maximum throttle sleep")
    p.add_argument("--fetch-workers", type=int, default=DEFAULT_FETCH_WORKERS,
                   help="parallel fetch workers in phase 1")
    p.add_argument("--target-rps", type=float, default=TARGET_GLOBAL_RPS,
                   help="target global API requests/second across all fetch workers")
    p.add_argument("--max-retries", type=int, default=MAX_RETRIES)
    p.add_argument("--dry-run", action="store_true", help="do not call API; only list matched symbols")
    p.add_argument("--verbose", action="store_true", help="verbose logging")
    p.add_argument("--log", help="log file path (optional)")
    p.add_argument("--only-nse-cash", action="store_true", default=True,
                   help="(default) restrict to NSE cash/equity instruments from the instruments CSV")
    p.add_argument("--symbol", help="Fetch only this specific symbol (e.g. OFSS)")
    p.add_argument("--no-auto-refresh", action="store_true",
                   help="skip auto-refresh of instruments CSV (use existing)")
    p.add_argument("--instruments-cache-days", type=int, default=INSTRUMENTS_CACHE_DAYS,
                   help="refresh instruments if older than this many days")
    p.add_argument("--skip-indices", action="store_true",
                   help="skip indices fetch step (useful for per-symbol patching)")
    p.add_argument("--single-line-progress", action="store_true",
                   help="Show a single-line carriage-return progress counter for Phase 1 (compact)")
    p.add_argument("--rebuild-derived", action="store_true",
                   help="skip API fetch; rebuild all derived timeframes from existing 5-min data")
    p.add_argument("--prune-no-5", action="store_true", default=AUTO_PRUNE_NO_5MIN,
                   help="delete symbol folder if 5-min data is missing")
    p.add_argument("--keep-no-5", action="store_true",
                   help="do not delete folder when 5-min data is missing")
    p.add_argument("--update-stale-only", action="store_true",
                   help="only update symbols whose 5-min data is older than the threshold date")
    p.add_argument("--stale-days", type=int, default=DEFAULT_STALE_DAYS,
                   help="days old to consider stale (0 = before today)")
    return p.parse_args()

def main():
    args = parse_args()
    log_level = logging.DEBUG if args.verbose else logging.INFO
    log_handlers = []
    if args.log:
        log_handlers.append(logging.FileHandler(args.log))
    log_handlers.append(logging.StreamHandler(sys.stdout))
    logging.basicConfig(level=log_level, handlers=log_handlers, format="%(asctime)s %(levelname)s: %(message)s")

    rebuild_only = bool(args.rebuild_derived)
    if rebuild_only:
        logging.info("[REBUILD] Rebuilding derived timeframes from existing 5-min data (no API fetch).")

    # ---- Load token (CLI > token.txt > env default) ----
    token = ""
    client_id = ""
    if not rebuild_only:
        token = args.token or ""
        if not token and args.token_file and os.path.exists(args.token_file):
            try:
                with open(args.token_file, "r", encoding="utf-8", errors="replace") as fh:
                    token = fh.read().strip()
                    if "\n" in token:
                        token = token.splitlines()[-1].strip()
                logging.info(f"Loaded token from {args.token_file}")
            except Exception:
                pass
        if not token:
            logging.error("No access token provided. Use --token, or create token.txt with the token, or set DHAN_ACCESS_TOKEN.")
            return

        # ---- Pre-check token expiry ----
        exp_utc = get_jwt_exp_utc(token)
        if exp_utc:
            # FIXED: Use timezone-aware UTC now instead of deprecated utcnow()
            now_utc = datetime.now(timezone.utc).replace(tzinfo=None)
            delta = exp_utc - now_utc
            mins_left = int(delta.total_seconds() // 60)
            if delta.total_seconds() <= 0:
                logging.error(f"Token is expired (exp UTC: {exp_utc}). Paste a fresh token into {args.token_file} or pass --token.")
                return
            if mins_left <= args.auth_grace_mins:
                logging.error(f"Token expires in ~{mins_left} min (exp UTC: {exp_utc}). Refresh token to avoid mid-run failure.")
                return
            else:
                logging.info(f"Token valid; expires in ~{mins_left} min (exp UTC: {exp_utc}).")
        else:
            logging.warning("Could not read expiry from token (non-JWT or missing 'exp'); proceeding.")

        client_id = args.client_id
        if not client_id:
            client_id = get_client_id_from_token(token)
            if client_id:
                logging.info(f"Auto-detected client-id from token: {client_id}")
        # Set module-level token for other callers
        try:
            set_token(token)
        except Exception:
            
            pass
    global BASE_DIR
    BASE_DIR = args.base_dir
    logging.info(f"Using output base directory: {BASE_DIR}")

    # parse dates
    try:
        user_start = datetime.strptime(args.start, "%Y-%m-%d")
    except Exception:
        logging.error("Invalid --start date. Use YYYY-MM-DD.")
        return
    if isinstance(args.end, str) and args.end.lower() == "now":
        user_end = datetime.now()
    else:
        try:
            user_end = datetime.strptime(args.end, "%Y-%m-%d")
            # If user specified a date, assume they want data THROUGH that date (end of day)
            user_end = user_end.replace(hour=23, minute=59, second=59)
        except Exception:
            logging.error("Invalid --end date. Use YYYY-MM-DD or 'now'.")
            return
    if user_end < user_start:
        logging.error("--end must be >= --start")
        return

    # Prepare headers/session
    HEADERS = {}
    session = None
    if not rebuild_only:
        HEADERS = {
            "Content-Type": "application/json",
            "access-token": str(token)
        }
        if client_id:
            HEADERS["client-id"] = str(client_id)
            logging.info(f"Using client-id: {client_id}")

        # ---- AUTO-REFRESH INSTRUMENTS ----
        # 1) Download latest scrip-master from Dhan CDN (cached 20h)
        # 2) Build instruments_compact.csv from it
        # Only skip if --no-auto-refresh or single-symbol mode.
        session = configure_session(retries=3)
        auto_refresh = AUTO_REFRESH_INSTRUMENTS and not args.no_auto_refresh
        if args.symbol and auto_refresh:
            auto_refresh = False
            logging.info("[INFO] Auto-refresh disabled for single-symbol run to avoid repeated instruments refresh.")
        if auto_refresh:
            logging.info(f"[REFRESH] Auto-updating scrip-master & instruments...")

            # Step 1: Download latest scrip-master CSVs from Dhan CDN
            detailed_path = download_scrip_master_csv(session, "detailed", save_dir=SCRIPT_DIR, cache_hours=20)
            compact_path  = download_scrip_master_csv(session, "compact",  save_dir=SCRIPT_DIR, cache_hours=20)

            # Step 2: Build instruments_compact.csv (prefer detailed)
            success = False
            if detailed_path and build_instruments_from_scrip_master(detailed_path, args.csv):
                success = True
            elif compact_path and build_instruments_from_scrip_master(compact_path, args.csv):
                success = True
            # Step 3: Fallback to Dhan instruments API if CSVs failed
            if not success:
                logging.info("[REFRESH] Scrip-master build failed, trying Dhan instruments API...")
                success = fetch_instruments_from_api(session, HEADERS, args.csv)
            if success:
                logging.info(f"[OK] Instruments auto-updated — new IPOs, series changes & correct security IDs applied")
            else:
                logging.info(f"[INFO] Using existing instruments CSV (download & API both unavailable)")
        else:
            if not auto_refresh:
                logging.info(f"[INFO] Auto-refresh disabled (--no-auto-refresh)")
    else:
        logging.info("[REBUILD] Skipping instruments auto-refresh (offline mode)")

    # Load instruments
    try:
        if args.only_nse_cash:
            stocks = load_nse_cash_only(args.csv)
        else:
            stocks = load_nse_cash_only(args.csv)
    except Exception as e:
        logging.error(f"Failed to load instruments CSV: {e}")
        return

    if not stocks:
        logging.error("No NSE cash/equity instruments found in the instruments CSV. Check CSV format and headers.")
        return

    logging.info(f"[STOCKS READY] Total NSE equities to process: {len(stocks):,}")
    logging.info(f"[EXPLANATION] 2,734 = filtered NSE equities (ES/EQ only). CSV has 200K+ total instruments.")

    # --- Universe/Exclusion logic ---
    universe_syms = set()
    exclude_syms = set()
    # Load universe.txt if present
    if os.path.exists(UNIVERSE_FILE):
        with open(UNIVERSE_FILE, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line and not line.startswith("#"):
                    universe_syms.add(line.upper())
    # Load exclude.txt if present
    if os.path.exists(EXCLUDE_FILE):
        with open(EXCLUDE_FILE, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line and not line.startswith("#"):
                    exclude_syms.add(line.upper())

    # Filter by single symbol if requested
    if args.symbol:
        target = args.symbol.strip().upper()
        target_alias = resolve_symbol_alias(target)
        targets = {target, target_alias}
        stocks = [(s, sid) for s, sid in stocks if s.strip().upper() in targets]
        logging.info(f"Filtered to single symbol: {target} (alias: {target_alias}) (found {len(stocks)} matches)")
    else:
        # Filter by NIFTY Top 1000 (optional)
        nifty_symbols = load_nifty_symbols_from_csv(args.nifty_csv)
        if nifty_symbols:
            # Expand with aliases so mismatched symbols still resolve
            for k, v in SYMBOL_ALIASES.items():
                if k in nifty_symbols:
                    nifty_symbols.add(v)
            before = len(stocks)
            stocks = [(s, sid) for s, sid in stocks if s.strip().upper() in nifty_symbols]
            logging.info(f"Filtered to NIFTY Top 1000: {len(stocks)}/{before} retained using '{args.nifty_csv}'")
        else:
            logging.warning(f"NIFTY Top 1000 file not found or empty: '{args.nifty_csv}'. Proceeding with all matched NSE equities.")

    # Apply universe filter if present
    if universe_syms:
        before = len(stocks)
        stocks = [(s, sid) for s, sid in stocks if s.strip().upper() in universe_syms]
        logging.info(f"Filtered to universe.txt: {len(stocks)}/{before} retained.")

    # Apply exclusions if present
    if exclude_syms:
        before = len(stocks)
        stocks = [(s, sid) for s, sid in stocks if s.strip().upper() not in exclude_syms]
        logging.info(f"Filtered to exclude.txt: {len(stocks)}/{before} retained.")

    if args.max_symbols and args.max_symbols > 0:
        stocks = stocks[:args.max_symbols]
        logging.info(f"Limited to {len(stocks)} stocks for testing (--max-symbols).")

    if args.update_stale_only:
        before = len(stocks)
        stocks = filter_stale_symbols(stocks, args.base_dir, int(args.stale_days))
        logging.info(
            f"Filtered to stale-only (>{args.stale_days} day(s) old): {len(stocks)}/{before} retained."
        )

    logging.info(f"Will fetch {len(stocks)} NSE equities (range {user_start.date()} - {user_end.date()})")

    if args.dry_run:
        logging.info("Dry-run: listing matched symbols (no API calls):")
        for i, (sym, sid) in enumerate(stocks[:10000], start=1):
            logging.info(f"{i:4d} {sym:20s} {sid}")
        return

    fetch_workers = max(1, int(args.fetch_workers))
    target_rps = max(0.1, float(args.target_rps))
    # GlobalRateLimiter handles rate; per-worker throttle is only for adaptive backoff
    derived_base_sleep = float(args.min_sleep)
    logging.info(
        f"Fetch tuning: workers={fetch_workers}, target-rps={target_rps:.2f}, "
        f"base-sleep={derived_base_sleep:.3f}s, min-sleep={float(args.min_sleep):.3f}s"
    )

    # throttle
    throttle = None
    if not rebuild_only:
        throttle = Throttle(base_sleep=max(derived_base_sleep, args.min_sleep), min_sleep=args.min_sleep, max_sleep=args.max_sleep)
        # Initialise global rate limiter singleton
        global _global_rate_limiter, _upstox_rate_limiter
        _global_rate_limiter = GlobalRateLimiter(rps=target_rps)
        logging.info(f"Dhan rate limiter active: {target_rps:.1f} req/s")
        
        if UPSTOX_ENABLED and get_upstox_token():
            _upstox_rate_limiter = GlobalRateLimiter(rps=UPSTOX_RPS)
            logging.info(f"Upstox rate limiter active: {UPSTOX_RPS:.1f} req/s [TURBO MODE ON]")
        else:
            logging.info("Upstox disabled or token missing. [TURBO MODE OFF]")

    # Fetch loop
    ensure_dir(BASE_DIR)
    
    from concurrent.futures import ThreadPoolExecutor, ProcessPoolExecutor, as_completed

    fetched_symbols = []
    if not rebuild_only:
        # --- PHASE 1: FETCH ---
        def fetch_phase_task(idx, total, s_sym, s_secid):
            try:
                # Stagger start slightly to avoid thundering herd
                time.sleep(random.uniform(0.05, 0.3))

                # Log task start (idx is the assigned submission index, not completion count)
                # Determine if we use Upstox for this stock (Turbo Mode)
                # We use Upstox for approx 30% of stocks (1 in 3) if enabled
                use_upstox = False
                if _upstox_rate_limiter is not None and (idx % 3 == 0):
                    use_upstox = True
                
                api_label = "[UPSTOX]" if use_upstox else "[DHAN]"
                logging.info(f"[Phase 1: Fetch start {idx}/{total}] {s_sym} {api_label}")
                
                safe = sanitize(s_sym)
                folder = os.path.join(BASE_DIR, safe)
                ensure_dir(folder)

                # 1) Fetch real 1D first — very cheap (~6 API calls for 6 years)
                #    Real API daily data is more accurate: handles corporate actions,
                #    splits, pre/post market adjustments.
                try:
                    fetch_and_save(session, HEADERS, s_sym, s_secid, "1D", user_start, user_end,
                                   float(args.chunk_sleep), int(args.max_retries), throttle, use_upstox=use_upstox)
                except Exception as e_daily:
                    logging.debug(f"   [1D FETCH] {s_sym}: 1D fetch failed: {e_daily}")

                # 2) Fetch 5-min (primary intraday data — most API calls)
                fetch_and_save(session, HEADERS, s_sym, s_secid, "5", user_start, user_end,
                               float(args.chunk_sleep), int(args.max_retries), throttle, use_upstox=use_upstox)

                # 3) Fetch 60-min ONLY if 5-min data is missing/empty.
                #    When 5-min exists, Phase 2 derives 60-min from it for free.
                #    This saves ~72 API calls per stock that has 5-min data.
                path_5 = data_path(folder, safe, "5")
                has_5min = os.path.exists(path_5) and os.path.getsize(path_5) >= 100
                if not has_5min:
                    logging.info(f"   [60-MIN FETCH] {s_sym}: No 5-min data — fetching 60-min from API...")
                    try:
                        fetch_and_save(session, HEADERS, s_sym, s_secid, "60", user_start, user_end,
                                       float(args.chunk_sleep), int(args.max_retries), throttle, use_upstox=use_upstox)
                    except Exception as e_60:
                        logging.debug(f"   [60-MIN FETCH] {s_sym}: 60-min fetch also failed: {e_60}")

                return s_sym
            except AuthError:
                raise
            except Exception:
                logging.exception(f"Fetch failed for {s_sym}")
                return None

        logging.info(f"Starting Phase 1: Fetching 5-min + 1D + 60-min data - {fetch_workers} Workers")
        with ThreadPoolExecutor(max_workers=fetch_workers) as executor:
            futures = [executor.submit(fetch_phase_task, i, len(stocks), sym, secid) 
                       for i, (sym, secid) in enumerate(stocks, start=1)]
            
            # Track completed count and optionally display compact single-line progress
            completed = 0
            compact = bool(getattr(args, "single_line_progress", False))
            for f in as_completed(futures):
                try:
                    res = f.result()
                    if res:
                        fetched_symbols.append(res)
                        completed += 1
                        if compact:
                            # Overwrite single line with progress
                            try:
                                sys.stdout.write(f"\rPhase 1: Completed {completed}/{len(stocks)}: {res}\n")
                                sys.stdout.flush()
                            except Exception:
                                # fallback to logging
                                logging.info(f"[Phase 1: Completed {completed}/{len(stocks)}] {res}")
                        else:
                            logging.info(f"[Phase 1: Completed {completed}/{len(stocks)}] {res}")
                except AuthError:
                    logging.error("Stopping: authentication failed.")
                    os._exit(1)
                except Exception:
                    pass
    else:
        fetched_symbols = [sym for sym, _ in stocks]

    # --- PHASE 2: GENERATE ---
    logging.info(f"Starting Phase 2: Generating Timeframes for {len(fetched_symbols)} stocks")
    phase2_start_time = time.time()
    # Use ProcessPoolExecutor for CPU bound tasks
    cpu_workers = os.cpu_count() or 4
    prune_no_5 = bool(args.prune_no_5) and not bool(args.keep_no_5)

    with ProcessPoolExecutor(max_workers=cpu_workers) as executor:
        futures = [executor.submit(generate_phase_task, i, len(fetched_symbols), sym, BASE_DIR, prune_no_5) 
                   for i, sym in enumerate(fetched_symbols, start=1)]
        for f in as_completed(futures):
            pass
    phase2_duration = time.time() - phase2_start_time
    logging.info(f"Phase 2 completed in {phase2_duration:.2f} seconds")

    logging.info("Completed all NSE company fetches.")

    # --- Fetch Indices ---
    if rebuild_only:
        logging.info("Skipping Indices Fetch (rebuild-derived mode)")
    elif args.skip_indices:
        logging.info("Skipping Indices Fetch (--skip-indices)")
    else:
        logging.info("Starting Indices Fetch...")
        run_indices_fetch(session, HEADERS)
        logging.info("Completed Indices Fetch.")

if __name__ == "__main__":
    try:
        main()
    except Exception:
        import traceback
        traceback.print_exc()