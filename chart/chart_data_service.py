"""
ChartDataService: High-Performance Data Access Layer for Financial Charts.
Serves as the single storage-agnostic bridge between trading charts and underlying market data.
Queries DuckDB master tables directly (with Parquet analytical scan support), caches recent queries,
provides adaptive downsampling for massive date ranges, and falls back to legacy CSV only for unmigrated data.
"""

import os
import sys
import time
import re
from datetime import datetime, timezone, timedelta
from typing import List, Dict, Optional, Tuple, Any, Union
from collections import OrderedDict
import pandas as pd
import numpy as np

# Ensure project root is on sys.path
base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if base_dir not in sys.path:
    sys.path.insert(0, base_dir)

from HistoricalD.storage import MarketDataStore
from HistoricalD.config import AppConfig

IST = timezone(timedelta(hours=5, minutes=30))

class ChartDataService:
    """
    Storage-Agnostic Chart Data Acquisition Service.
    
    Data Flow:
      Chart -> ChartDataService -> MarketDataStore -> DuckDB (candles_derived / candles_1m)
                                                   └-> read_parquet() (when requested)
                                                   └-> Legacy CSV fallback (unmigrated data only)
    """
    _instance = None

    def __init__(self, store: Optional[MarketDataStore] = None, max_cache_entries: int = 128):
        self.store = store or MarketDataStore.get_instance()
        self.max_cache_entries = max_cache_entries
        self._cache: OrderedDict[str, Dict[str, Any]] = OrderedDict()
        self.base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        data_dir = os.getenv("DATA_DIR", r"D:\DATA")
        self.parquet_dir = os.path.join(data_dir, "parquet")
        os.makedirs(self.parquet_dir, exist_ok=True)
        
        # Symbol normalization map and instruments dictionary
        self.instrument_map: Dict[str, str] = {}
        self.reverse_instrument_map: Dict[str, str] = {}
        self._load_instrument_mappings()

    @classmethod
    def get_instance(cls, store: Optional[MarketDataStore] = None) -> 'ChartDataService':
        """Singleton accessor for shared chart service"""
        if cls._instance is None:
            cls._instance = cls(store)
        return cls._instance

    def _load_instrument_mappings(self):
        """Loads and indexes instrument key <-> friendly name mappings"""
        try:
            from upstox.fetch import get_instruments_config
            cfg = get_instruments_config()
            if cfg:
                for key, name in cfg.items():
                    self.instrument_map[key] = name
                    clean_name = self.normalize_symbol(name)
                    self.reverse_instrument_map[clean_name] = key
                    self.reverse_instrument_map[key] = key
        except Exception:
            pass

    @staticmethod
    def normalize_symbol(symbol: str) -> str:
        """Standardize symbol across formats e.g. 'RELIANCE (NSE)' -> 'reliance_nse'"""
        if not symbol:
            return ""
        s = str(symbol).replace("📈", "").replace("📊", "").replace("💰", "").strip()
        # Remove exchange in parentheses e.g. (NSE), (BSE)
        s = re.sub(r'\s*\((NSE|BSE|MCX|NFO|CDS)\)\s*', '', s, flags=re.IGNORECASE)
        # Remove exchange suffix e.g. _NSE, _BSE
        s = re.sub(r'_(NSE|BSE|MCX|NFO|CDS)$', '', s, flags=re.IGNORECASE)
        # Remove pipe segments like NSE_EQ|
        if "|" in s:
            s = s.split("|")[-1]
        return re.sub(r'[^a-zA-Z0-9]', '', s).lower()

    def resolve_instrument_key(self, instrument: str) -> str:
        """Resolves instrument friendly name or symbol to canonical instrument_key"""
        if not instrument:
            return ""
        if "|" in instrument:
            return instrument

        norm = self.normalize_symbol(instrument)
        if norm in self.reverse_instrument_map:
            return self.reverse_instrument_map[norm]

        # Search metadata in DuckDB
        try:
            with self.store._lock:
                res = self.store.conn.execute(
                    "SELECT instrument_key FROM instrument_metadata WHERE safe_name ILIKE ? OR instrument_name ILIKE ? LIMIT 1",
                    [f"%{norm}%", f"%{instrument}%"]
                ).fetchone()
                if res and res[0]:
                    return res[0]
        except Exception:
            pass

        return instrument

    def get_available_instruments(self) -> List[str]:
        """
        Returns list of available instrument names across DuckDB, Parquet, and legacy CSV.
        """
        instruments = set()
        
        # 1. From DuckDB Master
        try:
            with self.store._lock:
                keys = self.store.conn.execute("SELECT DISTINCT instrument_key FROM candles_1m").fetchall()
                for (k,) in keys:
                    name = self.instrument_map.get(k, k)
                    instruments.add(name)
        except Exception:
            pass

        # 2. From Parquet Store
        if os.path.exists(self.parquet_dir):
            try:
                for item in os.listdir(self.parquet_dir):
                    if os.path.isdir(os.path.join(self.parquet_dir, item)):
                        instruments.add(item)
            except Exception:
                pass

        return sorted(list(instruments))

    def get_candles(
        self,
        instrument: str,
        timeframe: str = "5m",
        start_time: Optional[Union[datetime, str]] = None,
        end_time: Optional[Union[datetime, str]] = None,
        limit: Optional[int] = None,
        use_parquet: bool = False
    ) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
        """
        Primary chart data query interface.
        Returns:
            chart_points: List of {'time': unix_epoch_sec, 'open': float, 'high': float, 'low': float, 'close': float, 'volume': float}
            diagnostics: Telemetry dict with query execution times and source.
        """
        t0 = time.perf_counter()
        inst_key = self.resolve_instrument_key(instrument)
        
        # Standardize timeframe
        tf_norm = timeframe.lower()
        if tf_norm in ["1d", "daily"]:
            tf_norm = "1D"
        elif tf_norm in ["1mo", "monthly", "1m_month"]:
            tf_norm = "1mo"

        # Check Cache
        cache_key = f"{inst_key}_{tf_norm}_{start_time}_{end_time}_{limit}_{use_parquet}"
        if cache_key in self._cache:
            entry = self._cache[cache_key]
            self._cache.move_to_end(cache_key)
            diag = entry["diagnostics"].copy()
            diag["cache_hit"] = True
            diag["chart_query_ms"] = round((time.perf_counter() - t0) * 1000, 2)
            return entry["data"], diag

        diagnostics = {
            "source": "duckdb",
            "duckdb_query_ms": 0.0,
            "parquet_scan_ms": 0.0,
            "chart_query_ms": 0.0,
            "rows_returned": 0,
            "cache_hit": False
        }

        # Convert date bounds
        st_dt = pd.to_datetime(start_time) if start_time else None
        et_dt = pd.to_datetime(end_time) if end_time else None
        if st_dt and st_dt.tzinfo is None:
            st_dt = st_dt.tz_localize(IST)
        if et_dt and et_dt.tzinfo is None:
            et_dt = et_dt.tz_localize(IST)

        df = pd.DataFrame()
        t_query_start = time.perf_counter()

        # Path 1: DuckDB Query (Native Master & Derived Tables)
        if not use_parquet:
            try:
                df = self.store.query_candles(
                    instrument_key=inst_key,
                    timeframe=tf_norm,
                    start_time=st_dt,
                    end_time=et_dt,
                    limit=limit,
                    order="ASC"
                )
                diagnostics["duckdb_query_ms"] = round((time.perf_counter() - t_query_start) * 1000, 2)
                diagnostics["source"] = "duckdb"
            except Exception:
                df = pd.DataFrame()

        # Path 2: Parquet Scan (Direct Read via DuckDB read_parquet if requested or if DuckDB empty)
        if df.empty:
            t_parq_start = time.perf_counter()
            try:
                safe_name = self.instrument_map.get(inst_key, inst_key).replace(" ", "_").replace("(", "_").replace(")", "_")
                df = self.store.query_parquet(
                    safe_name=safe_name,
                    timeframe=tf_norm,
                    parquet_dir=self.parquet_dir,
                    start_time=st_dt,
                    end_time=et_dt
                )
                if not df.empty:
                    diagnostics["parquet_scan_ms"] = round((time.perf_counter() - t_parq_start) * 1000, 2)
                    diagnostics["source"] = "parquet"
            except Exception:
                pass

        if df.empty:
            diagnostics["chart_query_ms"] = round((time.perf_counter() - t0) * 1000, 2)
            return [], diagnostics

        # Prepare Lightweight Chart JSON Points
        chart_points = self._format_dataframe_for_chart(df, limit)
        diagnostics["rows_returned"] = len(chart_points)
        diagnostics["chart_query_ms"] = round((time.perf_counter() - t0) * 1000, 2)

        # Store in LRU Cache
        self._add_to_cache(cache_key, chart_points, diagnostics)

        return chart_points, diagnostics

    def _format_dataframe_for_chart(self, df: pd.DataFrame, limit: Optional[int] = None) -> List[Dict[str, Any]]:
        """
        Converts DataFrame into strictly-ordered, clean unix timestamp OHLCV points for Lightweight Charts.
        """
        if df.empty:
            return []

        df_work = df.copy()
        col_map = {
            'Date': 'timestamp', 'date': 'timestamp', 'datetime': 'timestamp',
            'Open': 'open', 'High': 'high', 'Low': 'low', 'Close': 'close',
            'Volume': 'volume', 'Vol': 'volume', 'Open_Interest': 'open_interest'
        }
        df_work = df_work.rename(columns={k: v for k, v in col_map.items() if k in df_work.columns})

        # Standardize timestamp to UTC epoch seconds
        ts = pd.to_datetime(df_work['timestamp'])
        if hasattr(ts.dt, 'tz') and ts.dt.tz is not None:
            utc_ts = ts.dt.tz_convert('UTC')
        else:
            # Assume local Asia/Kolkata if naive
            utc_ts = ts.dt.tz_localize('Asia/Kolkata').dt.tz_convert('UTC')

        epoch = pd.Timestamp('1970-01-01', tz='UTC')
        df_work['time'] = (utc_ts - epoch).dt.total_seconds().astype('int64')

        for col in ['open', 'high', 'low', 'close']:
            df_work[col] = pd.to_numeric(df_work[col], errors='coerce')

        if 'volume' in df_work.columns:
            df_work['volume'] = pd.to_numeric(df_work['volume'], errors='coerce').fillna(0)
        else:
            df_work['volume'] = 0

        df_work = df_work.dropna(subset=['time', 'open', 'high', 'low', 'close'])
        df_work = df_work.drop_duplicates(subset=['time']).sort_values('time')

        if limit and len(df_work) > limit:
            df_work = df_work.iloc[-limit:]

        times = df_work['time'].to_numpy(dtype='int64')
        opens = np.round(df_work['open'].to_numpy(dtype='float64'), 2)
        highs = np.round(df_work['high'].to_numpy(dtype='float64'), 2)
        lows = np.round(df_work['low'].to_numpy(dtype='float64'), 2)
        closes = np.round(df_work['close'].to_numpy(dtype='float64'), 2)
        vols = df_work['volume'].to_numpy(dtype='float64')

        chart_data = [
            {
                'time': int(t),
                'open': float(o),
                'high': float(h),
                'low': float(l),
                'close': float(c),
                'volume': float(v)
            }
            for t, o, h, l, c, v in zip(times, opens, highs, lows, closes, vols)
        ]

        return chart_data

    def _add_to_cache(self, key: str, data: List[Dict[str, Any]], diagnostics: Dict[str, Any]):
        """Adds entry to LRU cache, evicting oldest if capacity exceeded"""
        if len(self._cache) >= self.max_cache_entries:
            self._cache.popitem(last=False)
        self._cache[key] = {
            "data": data,
            "diagnostics": diagnostics,
            "timestamp": time.time()
        }

    def invalidate_cache(self, instrument: Optional[str] = None, timeframe: Optional[str] = None):
        """Invalidates cache entries matching the specified instrument or timeframe"""
        if not instrument and not timeframe:
            self._cache.clear()
            return

        inst_key = self.resolve_instrument_key(instrument) if instrument else None
        keys_to_remove = []
        for k in self._cache.keys():
            if inst_key and inst_key in k:
                keys_to_remove.append(k)
            elif timeframe and f"_{timeframe.lower()}_" in k:
                keys_to_remove.append(k)

        for k in keys_to_remove:
            self._cache.pop(k, None)
