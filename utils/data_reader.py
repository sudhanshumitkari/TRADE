# =============================================================================
# utils/data_reader.py  —  UNIFIED DATA READER
# Reads parquet/CSV for any symbol+timeframe. Used by all stage files.
# =============================================================================

import os, sys
import pandas as pd
import numpy as np
from functools import lru_cache
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
import config as cfg
from utils.structured_logger import get_logger
logger = get_logger(__name__)

REQUIRED = {"open","high","low","close","volume"}
MAX_AGE  = {"1M":45,"1W":14,"1D":2,"375":2,"125":2,"75":2,"60":2,"30":2,"15":2,"5":2}


def read_ohlcv(symbol: str, tf: str, base_dir=None, tail_rows=500):
    # Always use cfg.BASE_DIR if base_dir is None
    base = base_dir or cfg.BASE_DIR
    sym_dir = os.path.join(base, symbol)
    import datetime
    try:
        log_path = os.path.join(cfg.LOGS_DIR, 'diagnostic_output.txt')
        with open(log_path, 'a') as f:
            f.write(f"[DATA_READER] {datetime.datetime.now()} symbol={symbol} tf={tf} base_dir={base_dir} (resolved base={base}) sym_dir={sym_dir}\n")
    except Exception:
        pass
    if not os.path.isdir(sym_dir):
        try:
            log_path = os.path.join(cfg.LOGS_DIR, 'diagnostic_output.txt')
            with open(log_path, 'a') as f:
                f.write(f"[DATA_READER] {datetime.datetime.now()} MISSING DIR: {sym_dir}\n")
        except Exception:
            pass
        return None
    # prefer cleaned files if present
    parquet_candidates = [
        os.path.join(sym_dir, f"{symbol}_{tf}_clean.parquet"),
        os.path.join(sym_dir, f"{symbol}_{tf}.parquet"),
        os.path.join(sym_dir, f"{symbol}_{tf.upper()}.parquet"),
        os.path.join(sym_dir, f"{symbol}_{tf.lower()}.parquet"),
    ]
    csv_candidates = [
        os.path.join(sym_dir, f"{symbol}_{tf}_clean.csv"),
        os.path.join(sym_dir, f"{symbol}_{tf}.csv"),
        os.path.join(sym_dir, f"{symbol}_{tf.upper()}.csv"),
        os.path.join(sym_dir, f"{symbol}_{tf.lower()}.csv"),
    ]
    parquet = next((p for p in parquet_candidates if os.path.exists(p)), None)
    csv_ = next((p for p in csv_candidates if os.path.exists(p)), None)
    df      = None
    if parquet:
        try:
            df = pd.read_parquet(parquet)
            print(f"[DATA_READER] Loaded parquet: {parquet}, shape={df.shape}")
            log_path = os.path.join(cfg.LOGS_DIR, 'diagnostic_output.txt')
            with open(log_path, 'a') as f:
                f.write(f"[DATA_READER] Loaded parquet: {parquet}, shape={df.shape}\n")
        except Exception as e:
            print(f"[DATA_READER] Failed to load parquet: {parquet}, error={e}")
            log_path = os.path.join(cfg.LOGS_DIR, 'diagnostic_output.txt')
            with open(log_path, 'a') as f:
                f.write(f"[DATA_READER] Failed to load parquet: {parquet}, error={e}\n")
    if df is None and csv_:
        try:
            df = pd.read_csv(csv_, low_memory=False)
            print(f"[DATA_READER] Loaded csv: {csv_}, shape={df.shape}")
            log_path = os.path.join(cfg.LOGS_DIR, 'diagnostic_output.txt')
            with open(log_path, 'a') as f:
                f.write(f"[DATA_READER] Loaded csv: {csv_}, shape={df.shape}\n")
        except Exception as e:
            print(f"[DATA_READER] Failed to load csv: {csv_}, error={e}")
            log_path = os.path.join(cfg.LOGS_DIR, 'diagnostic_output.txt')
            with open(log_path, 'a') as f:
                f.write(f"[DATA_READER] Failed to load csv: {csv_}, error={e}\n")
    if df is None:
        print(f"[DATA_READER] No data loaded for {symbol} {tf}")
        try:
            log_path = os.path.join(cfg.LOGS_DIR, 'diagnostic_output.txt')
            with open(log_path, 'a') as f:
                f.write(f"[DATA_READER] No data loaded for {symbol} {tf}\n")
        except Exception:
            pass
        return None
    print(f"[DATA_READER] Before normalization: {symbol} {tf} shape={df.shape} columns={list(df.columns)}")
    df = _normalize(df)
    if df is None:
        print(f"[DATA_READER] Normalization failed for {symbol} {tf}")
        try:
            log_path = os.path.join(cfg.LOGS_DIR, 'diagnostic_output.txt')
            with open(log_path, 'a') as f:
                f.write(f"[DATA_READER] Normalization failed for {symbol} {tf}\n")
        except Exception:
            pass
        return None
    print(f"[DATA_READER] After normalization: {symbol} {tf} shape={df.shape} columns={list(df.columns)}")
    # stale check is informational only; don't fail because of staleness
    _stale_check(df, symbol, tf)
    
    # ELITE FIX: Automatically trigger feature engineering if data is raw (only 6 columns)
    # This prevents 'Invisible Stocks' where RSI/ADX are missing for small caps.
    if len(df.columns) < 10:
        print(f"[DATA_READER] Raw data detected for {symbol}. Triggering Elite Feature Engineering...")
        from ml.features import engineer_advanced
        df = engineer_advanced(df)
        
    if tail_rows and len(df) > tail_rows: df = df.tail(tail_rows).reset_index(drop=True)
    return df


# Global cache for OHLCV data to prevent redundant disk reads
@lru_cache(maxsize=5000)
def _read_ohlcv_internal(symbol: str, tf: str, base_dir: str, tail_rows: int):
    return read_ohlcv(symbol, tf, base_dir=base_dir, tail_rows=tail_rows)

def clear_ohlcv_cache():
    """Flushes the data cache. Call this at the start of every new screening run."""
    _read_ohlcv_internal.cache_clear()
    logger.info("[DATA_READER] OHLCV Cache Cleared. Fetching fresh data from disk.")

def read_ohlcv_cached(symbol: str, tf: str, base_dir=None, tail_rows=500):
    """Cached wrapper around `read_ohlcv`. Returns a copy of cached DataFrame."""
    base = base_dir or cfg.BASE_DIR
    df_cached = _read_ohlcv_internal(symbol, tf, base, int(tail_rows))
    return df_cached.copy() if df_cached is not None else None


def get_available_symbols(base_dir=None, timeframe="1D"):
    """
    Get list of all available symbols that have data for the specified timeframe.
    
    Args:
        base_dir: Base directory containing symbol folders (default: cfg.BASE_DIR)
        timeframe: Timeframe to check (default: "1D")
    
    Returns:
        List of symbol names that have data for the specified timeframe
    """
    base = base_dir or cfg.BASE_DIR
    if not os.path.isdir(base):
        logger.warning(f"[DATA_READER] Base directory not found: {base}")
        return []
    
    symbols = []
    for symbol in os.listdir(base):
        sym_dir = os.path.join(base, symbol)
        if not os.path.isdir(sym_dir):
            continue
            
        # Check if data exists for this timeframe
        parquet_path = os.path.join(sym_dir, f"{symbol}_{timeframe}.parquet")
        parquet_clean_path = os.path.join(sym_dir, f"{symbol}_{timeframe}_clean.parquet")
        csv_path = os.path.join(sym_dir, f"{symbol}_{timeframe}.csv")
        csv_clean_path = os.path.join(sym_dir, f"{symbol}_{timeframe}_clean.csv")
        
        if (os.path.exists(parquet_path) or os.path.exists(parquet_clean_path) or
            os.path.exists(csv_path) or os.path.exists(csv_clean_path)):
            symbols.append(symbol)
    
    logger.info(f"[DATA_READER] Found {len(symbols)} available symbols for timeframe {timeframe}")
    return sorted(symbols)


def read_index(name: str, indices_dir=None):
    d = indices_dir or cfg.INDICES_DIR
    for path in [os.path.join(d, f"{name}.csv"), os.path.join(d, f"{name}_DAILY.csv"),
                 os.path.join(d, name, f"{name}.csv"), os.path.join(d, name, f"{name}_DAILY.csv"),
                 os.path.join(d, f"{name}.parquet"), os.path.join(d, name, f"{name}.parquet")]:
        if os.path.exists(path):
            try:
                df = pd.read_parquet(path) if path.endswith(".parquet") else pd.read_csv(path, low_memory=False)
                df = _normalize(df)
                if df is not None and len(df) > 5: return df
            except Exception:
                continue
    return None


def read_fundamentals(symbol: str, fund_dir=None) -> dict:
    d      = fund_dir or cfg.FUNDAMENTALS_DIR
    sym_d  = os.path.join(d, symbol)
    result = {}
    if os.path.isdir(sym_d):
        for f in os.listdir(sym_d):
            if f.lower().endswith(".csv"):
                result.update(_parse_fund(os.path.join(sym_d, f)))
    else:
        flat = os.path.join(d, f"{symbol}.csv")
        if os.path.exists(flat): result = _parse_fund(flat)
    return result


def read_sector_map(path=None) -> dict:
    try:
        df = pd.read_csv(path or cfg.SECTOR_MAP_CSV)
        if "symbol" in df.columns and "sector_symbol" in df.columns:
            return dict(zip(df["symbol"], df["sector_symbol"]))
    except Exception:
        pass
    return {}


def list_symbols(base_dir=None) -> list:
    base = base_dir or cfg.BASE_DIR
    if not os.path.isdir(base): return []
    return sorted([n for n in os.listdir(base)
                   if os.path.isdir(os.path.join(base,n)) and
                   any(os.path.exists(os.path.join(base,n,f"{n}_{tf}.parquet"))
                       or os.path.exists(os.path.join(base,n,f"{n}_{tf}.csv"))
                       for tf in ["1D"])])


def _normalize(df):
    import datetime
    if df is None:
        print("[DATA_READER] _normalize: input df is None")
        try:
            log_path = os.path.join(cfg.LOGS_DIR, 'diagnostic_output.txt')
            with open(log_path, 'a') as f:
                f.write(f"[DATA_READER] _normalize: input df is None\n")
        except Exception:
            pass
        return None
    df = df.copy()
    df.columns = [c.strip().lower() for c in df.columns]
    for tc in ["timestamp","datetime","date","time"]:
        if tc in df.columns:
            df = df.rename(columns={tc:"timestamp"}); break
    missing_cols = []
    for col in ["timestamp","close","volume"]:
        if col not in df.columns:
            missing_cols.append(col)
    if missing_cols:
        print(f"[DATA_READER] _normalize: missing columns {missing_cols}, columns present: {list(df.columns)}")
        try:
            log_path = os.path.join(cfg.LOGS_DIR, 'diagnostic_output.txt')
            with open(log_path, 'a') as f:
                f.write(f"[DATA_READER] _normalize: missing columns {missing_cols}, columns present: {list(df.columns)}\n")
        except Exception:
            pass
        return None
    if not pd.api.types.is_datetime64_any_dtype(df["timestamp"]):
        df["timestamp"] = pd.to_datetime(df["timestamp"], errors="coerce")
    df = df.dropna(subset=["timestamp"])
    for col in ["open","high","low","close","volume"]:
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors="coerce")
    before_drop = len(df)
    df = df.dropna(subset=["close","volume"])
    after_drop = len(df)
    if after_drop == 0:
        print(f"[DATA_READER] _normalize: all rows dropped after dropna close/volume. Columns: {list(df.columns)}")
        try:
            log_path = os.path.join(cfg.LOGS_DIR, 'diagnostic_output.txt')
            with open(log_path, 'a') as f:
                f.write(f"[DATA_READER] _normalize: all rows dropped after dropna close/volume. Columns: {list(df.columns)}\n")
        except Exception:
            pass
        return None
    # ELITE FIX: Split/Bonus Detection (Simple)
    # If price drops > 40% in one bar but volume is NOT extreme, it's likely a split.
    # We don't drop the data; we just don't flag it as an outlier.
    df["_r"] = df["close"].pct_change().abs()
    df["_vol_z"] = (df["volume"] - df["volume"].rolling(20).mean()) / (df["volume"].rolling(20).std() + 1e-9)
    
    # Genuine junk: huge move + no volume change
    is_junk = (df["_r"] > 0.50) & (df["_vol_z"] < 2.0)
    df = df[~is_junk].drop(columns=["_r", "_vol_z"])
    
    if len(df) == 0:
        print(f"[DATA_READER] _normalize: all rows dropped after anomaly filter. Columns: {list(df.columns)}")
        try:
            log_path = os.path.join(cfg.LOGS_DIR, 'diagnostic_output.txt')
            with open(log_path, 'a') as f:
                f.write(f"[DATA_READER] _normalize: all rows dropped after pct_change filter. Columns: {list(df.columns)}\n")
        except Exception:
            pass
        return None
    return df.sort_values("timestamp").reset_index(drop=True)


def _stale_check(df, sym, tf):
    try:
        last = df["timestamp"].iloc[-1]
        now = datetime.now()
        age_days = (now - last.to_pydatetime()).days
        
        if age_days > 1 and str(tf) == '1D':
            # Critical warning for daily data lagging
            print(f"!!! [DATA_LAG] {sym} ({tf}) is {age_days} days OLD (Last: {last.date()}) !!!")
    except Exception:
        pass


def _parse_fund(path):
    r = {}
    try:
        df = pd.read_csv(path, low_memory=False)
        df.columns = [c.strip().lower().replace(" ","_") for c in df.columns]
        MAP = {
            "eps_growth":["eps_growth","eps_yoy"],
            "de_ratio":["debt_equity","de_ratio","d_e_ratio"],
            "revenue_growth":["revenue_growth","sales_growth"],
            "profit_margin":["profit_margin","net_margin","npm"],
            "promoter_holding":["promoter_holding","promoter_%"],
            "promoter_pledge":["promoter_pledge","pledge_%"],
            "roe":["roe","return_on_equity"],
            "roce":["roce","return_on_capital"],
        }
        for k, aliases in MAP.items():
            for a in aliases:
                if a in df.columns:
                    v = pd.to_numeric(df[a], errors="coerce").dropna()
                    if not v.empty: r[k] = float(v.iloc[-1])
                    break
    except Exception:
        pass
    return r


# =============================================================================
# FAST DATE HELPERS  —  merged from train_incremental_smart.py
# get_latest_csv_date_fast and get_latest_parquet_date_fast
# Used by ml/trainer.py to skip re-training when no new data exists.
# =============================================================================

import csv as _csv

def get_latest_csv_date_fast(path: str):
    """
    Returns latest date from a CSV by reading only the header + last line.
    O(1) — does NOT load the full file. Returns pd.Timestamp or None.
    """
    try:
        with open(path, 'r', encoding='utf-8', errors='ignore') as f:
            hdr = f.readline().strip()
        if not hdr:
            return None
        header = next(_csv.reader([hdr]))
        dcol   = ('date'      if 'date'      in header else
                  'timestamp' if 'timestamp' in header else None)
        if not dcol:
            return None
        idx = header.index(dcol)
        # Read last non-empty line efficiently
        with open(path, 'rb') as f:
            f.seek(0, 2); end = f.tell()
            size = min(131072, end); f.seek(end - size)
            lines = f.read().splitlines()
        for line in reversed(lines):
            if line.strip():
                row = next(_csv.reader([line.decode('utf-8', 'ignore')]))
                if idx < len(row):
                    dt = pd.to_datetime(row[idx], errors='coerce')
                    if not pd.isna(dt):
                        return dt
    except Exception:
        pass
    return None


def get_latest_parquet_date_fast(path: str):
    """
    Returns latest date from a parquet by reading only the date/timestamp column.
    Returns pd.Timestamp or None.
    """
    if not os.path.exists(path):
        return None
    try:
        for col in ['date', 'timestamp']:
            try:
                df_ = pd.read_parquet(path, columns=[col])
                if not df_.empty:
                    dt = pd.to_datetime(df_[col].iloc[-1], errors='coerce')
                    if not pd.isna(dt):
                        return dt
            except Exception:
                continue
    except Exception:
        pass
    return None


def get_latest_date_for_path(path: str):
    """Dispatch to CSV or parquet fast reader based on file extension."""
    try:
        if path.lower().endswith('.parquet'):
            return get_latest_parquet_date_fast(path)
        return get_latest_csv_date_fast(path)
    except Exception:
        return None