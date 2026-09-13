"""
Data Validation and Sanitization Engine for 1-Minute Candlestick Data.
Validates OHLCV integrity, ensures Asia/Kolkata timezone consistency,
filters corrupted / duplicate records, and guarantees chronological sorting.
"""

from datetime import datetime, timezone, timedelta
from typing import List, Tuple, Dict, Any, Optional
import pandas as pd
import numpy as np

IST = timezone(timedelta(hours=5, minutes=30))

class CandleValidator:
    """
    Validates and cleans raw API candles and DataFrames.
    """
    @staticmethod
    def raw_candles_to_dataframe(
        raw_candles: List[List[Any]],
        instrument_key: Optional[str] = None,
        strict_ohlc: bool = True
    ) -> Tuple[pd.DataFrame, int, int]:
        """
        Transforms raw Upstox candles list: [timestamp, open, high, low, close, volume, open_interest]
        into a clean, validated, sorted DataFrame.

        Returns:
            (df: pd.DataFrame, valid_count: int, dropped_count: int)
        """
        if not raw_candles:
            return pd.DataFrame(columns=["timestamp", "open", "high", "low", "close", "volume", "open_interest"]), 0, 0

        initial_count = len(raw_candles)

        # Build raw DataFrame
        df = pd.DataFrame(raw_candles, columns=[
            "timestamp", "open", "high", "low", "close", "volume", "open_interest"
        ])

        # 1. Parse and localize timestamp (vectorized ISO8601 parsing is ~7x faster)
        df["timestamp"] = pd.to_datetime(df["timestamp"], format="ISO8601", errors="coerce")
        df = df.dropna(subset=["timestamp"])

        if df.empty:
            return df, 0, initial_count

        # Ensure Asia/Kolkata timezone
        if df["timestamp"].dt.tz is None:
            df["timestamp"] = df["timestamp"].dt.tz_localize("Asia/Kolkata")
        else:
            df["timestamp"] = df["timestamp"].dt.tz_convert("Asia/Kolkata")

        # 2. Parse numeric fields
        numeric_cols = ["open", "high", "low", "close", "volume", "open_interest"]
        for col in numeric_cols:
            df[col] = pd.to_numeric(df[col], errors="coerce")

        df = df.dropna(subset=["open", "high", "low", "close"])

        # Default volume & open_interest to 0 if NaN
        df["volume"] = df["volume"].fillna(0).astype("int64")
        df["open_interest"] = df["open_interest"].fillna(0).astype("int64")

        # 3. OHLC Sanity Checks
        if strict_ohlc and not df.empty:
            valid_mask = (
                (df["open"] > 0) &
                (df["high"] > 0) &
                (df["low"] > 0) &
                (df["close"] > 0) &
                (df["high"] >= df["low"]) &
                (df["high"] >= df["open"]) &
                (df["high"] >= df["close"]) &
                (df["low"] <= df["open"]) &
                (df["low"] <= df["close"]) &
                (df["volume"] >= 0) &
                (df["open_interest"] >= 0)
            )
            df = df[valid_mask]

        if df.empty:
            return df, 0, initial_count

        # 4. Deduplication by timestamp (keep last)
        df = df.drop_duplicates(subset=["timestamp"], keep="last")

        # 5. Chronological sorting
        df = df.sort_values("timestamp", ascending=True).reset_index(drop=True)

        if instrument_key:
            df["instrument_key"] = instrument_key

        valid_count = len(df)
        dropped_count = initial_count - valid_count
        return df, valid_count, dropped_count

    @staticmethod
    def validate_dataframe(df: pd.DataFrame, strict_ohlc: bool = True) -> pd.DataFrame:
        """
        Validates an existing DataFrame and enforces timezone consistency and OHLC integrity.
        """
        if df is None or df.empty:
            return pd.DataFrame()

        df_clean = df.copy()
        if "timestamp" in df_clean.columns:
            df_clean["timestamp"] = pd.to_datetime(df_clean["timestamp"], errors="coerce")
            df_clean = df_clean.dropna(subset=["timestamp"])

            if df_clean["timestamp"].dt.tz is None:
                df_clean["timestamp"] = df_clean["timestamp"].dt.tz_localize("Asia/Kolkata")
            else:
                df_clean["timestamp"] = df_clean["timestamp"].dt.tz_convert("Asia/Kolkata")

        for col in ["open", "high", "low", "close", "volume", "open_interest"]:
            if col in df_clean.columns:
                df_clean[col] = pd.to_numeric(df_clean[col], errors="coerce")

        if strict_ohlc:
            mask = (
                (df_clean["open"] > 0) &
                (df_clean["high"] >= df_clean["low"]) &
                (df_clean["high"] >= df_clean["open"]) &
                (df_clean["high"] >= df_clean["close"]) &
                (df_clean["low"] <= df_clean["open"]) &
                (df_clean["low"] <= df_clean["close"])
            )
            df_clean = df_clean[mask]

        df_clean = df_clean.drop_duplicates(subset=["timestamp"], keep="last")
        df_clean = df_clean.sort_values("timestamp", ascending=True).reset_index(drop=True)
        return df_clean

