"""
High-Performance Incremental Multi-Timeframe Aggregation Engine.
Aggregates 1-minute master data into 5m, 10m, 15m, 30m, 1h, 1D, 1mo directly.
Computes ONLY affected timeframe buckets incrementally and updates partial candles.
"""

from datetime import datetime, timezone, timedelta
from typing import List, Dict, Optional, Tuple, Any
import pandas as pd
from HistoricalD.storage import MarketDataStore

IST = timezone(timedelta(hours=5, minutes=30))

TIMEFRAME_RULES = {
    "5m": "5min",
    "10m": "10min",
    "15m": "15min",
    "30m": "30min",
    "1h": "1h",
    "1D": "1D",
    "1mo": "MS"
}

TIMEFRAME_BUCKET_MINUTES = {
    "5m": 5,
    "10m": 10,
    "15m": 15,
    "30m": 30,
    "1h": 60,
    "1D": 1440,
    "1mo": 43200
}

class TimeframeAggregator:
    """
    Engine for generating derived timeframes from 1-minute master data.
    """
    def __init__(self, store: Optional[MarketDataStore] = None):
        self.store = store or MarketDataStore.get_instance()

    @staticmethod
    def get_bucket_start(ts: datetime, timeframe: str) -> datetime:
        """
        Calculate the exact start timestamp of the bucket containing `ts`.
        """
        if ts.tzinfo is None:
            ts = ts.replace(tzinfo=IST)
        else:
            ts = ts.astimezone(IST)

        if timeframe == "1mo":
            return datetime(ts.year, ts.month, 1, 0, 0, 0, tzinfo=IST)
        elif timeframe == "1D":
            return datetime(ts.year, ts.month, ts.day, 0, 0, 0, tzinfo=IST)
        elif timeframe == "1h":
            return datetime(ts.year, ts.month, ts.day, ts.hour, 0, 0, tzinfo=IST)
        else:
            mins = TIMEFRAME_BUCKET_MINUTES.get(timeframe, 5)
            bucket_minute = (ts.minute // mins) * mins
            return datetime(ts.year, ts.month, ts.day, ts.hour, bucket_minute, 0, tzinfo=IST)

    @classmethod
    def resample_1m_dataframe(cls, df_1m: pd.DataFrame, timeframe: str) -> pd.DataFrame:
        """
        Resamples a 1-minute DataFrame into a higher timeframe DataFrame.
        """
        if df_1m is None or df_1m.empty:
            return pd.DataFrame(columns=["timestamp", "open", "high", "low", "close", "volume", "open_interest"])

        rule = TIMEFRAME_RULES.get(timeframe)
        if not rule:
            raise ValueError(f"Unsupported timeframe: {timeframe}")

        df = df_1m.copy()
        df["timestamp"] = pd.to_datetime(df["timestamp"])
        df = df.set_index("timestamp").sort_index()

        # Resample aggregation rules:
        # OPEN: first, HIGH: max, LOW: min, CLOSE: last, VOLUME: sum, OPEN_INTEREST: last
        agg_rules = {
            "open": "first",
            "high": "max",
            "low": "min",
            "close": "last",
            "volume": "sum",
            "open_interest": "last"
        }

        # Filter only existing columns
        active_aggs = {k: v for k, v in agg_rules.items() if k in df.columns}

        resampled = df.resample(rule, closed="left", label="left").agg(active_aggs).dropna(subset=["open", "close"])

        if resampled.empty:
            return pd.DataFrame(columns=["timestamp", "open", "high", "low", "close", "volume", "open_interest"])

        resampled = resampled.reset_index()
        return resampled

    @staticmethod
    def coalesce_dirty_ranges(ranges: List[Tuple[datetime, datetime]]) -> List[Tuple[datetime, datetime]]:
        """
        Coalesces overlapping or contiguous dirty time ranges into minimal contiguous intervals.
        """
        if not ranges:
            return []

        sorted_ranges = sorted(ranges, key=lambda r: r[0])
        coalesced = [sorted_ranges[0]]

        for cur_start, cur_end in sorted_ranges[1:]:
            prev_start, prev_end = coalesced[-1]
            if cur_start <= prev_end + timedelta(minutes=1):
                # Overlapping or adjacent: merge
                coalesced[-1] = (prev_start, max(prev_end, cur_end))
            else:
                coalesced.append((cur_start, cur_end))

        return coalesced

    def aggregate_incremental(
        self,
        instrument_key: str,
        new_start_time: datetime,
        new_end_time: datetime,
        timeframes: Optional[List[str]] = None
    ) -> Dict[str, int]:
        """
        Incrementally recalculates only the affected timeframe buckets starting from the bucket
        that contains `new_start_time` through `new_end_time`.
        Uses ultra-fast database-side DuckDB SQL aggregation with partial bucket upsert.
        """
        if timeframes is None:
            timeframes = ["5m", "10m", "15m", "30m", "1h", "1D", "1mo"]

        active_tfs = [tf for tf in timeframes if tf != "1m"]
        if not active_tfs:
            return {}

        # 1. Determine earliest affected bucket start across all requested timeframes
        earliest_start = min(self.get_bucket_start(new_start_time, tf) for tf in active_tfs)

        try:
            # 2. High-speed database-side SQL aggregation in DuckDB
            return self.store.aggregate_timeframes_sql(
                instrument_key=instrument_key,
                timeframes=active_tfs,
                start_time=earliest_start,
                end_time=new_end_time
            )
        except Exception as e:
            # Fallback to Python resample if SQL fails
            results = {}
            for tf in active_tfs:
                bucket_start = self.get_bucket_start(new_start_time, tf)
                df_1m = self.store.query_candles(
                    instrument_key=instrument_key,
                    timeframe="1m",
                    start_time=bucket_start,
                    end_time=new_end_time
                )
                if df_1m.empty:
                    results[tf] = 0
                    continue
                derived_df = self.resample_1m_dataframe(df_1m, tf)
                if not derived_df.empty:
                    count = self.store.insert_candles_derived(instrument_key, tf, derived_df)
                    results[tf] = count
                else:
                    results[tf] = 0
            return results

    def aggregate_all(
        self,
        instrument_key: str,
        timeframes: Optional[List[str]] = None
    ) -> Dict[str, int]:
        """
        Full rebuild of derived timeframes directly from the complete 1-minute master dataset.
        This is an explicit rebuild operation and is never run during incremental updates.
        """
        if timeframes is None:
            timeframes = ["5m", "10m", "15m", "30m", "1h", "1D", "1mo"]

        active_tfs = [tf for tf in timeframes if tf != "1m"]
        if not active_tfs:
            return {}

        try:
            return self.store.aggregate_timeframes_sql(
                instrument_key=instrument_key,
                timeframes=active_tfs,
                start_time=None,
                end_time=None
            )
        except Exception:
            df_1m = self.store.query_candles(instrument_key=instrument_key, timeframe="1m")
            if df_1m.empty:
                return {tf: 0 for tf in active_tfs}

            results = {}
            for tf in active_tfs:
                derived_df = self.resample_1m_dataframe(df_1m, tf)
                if not derived_df.empty:
                    count = self.store.insert_candles_derived(instrument_key, tf, derived_df)
                    results[tf] = count
                else:
                    results[tf] = 0
            return results

