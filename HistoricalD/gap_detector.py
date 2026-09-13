"""
Historical 1-Minute Candle Gap Detection and Repair Engine.
Scans stored 1-minute historical data during NSE market hours (09:15 to 15:30 IST)
to detect missing periods and generate targeted repair jobs.
"""

from datetime import datetime, timezone, timedelta, time as dtime
from typing import List, Dict, Tuple, Optional, Any
import pandas as pd
from HistoricalD.storage import MarketDataStore

IST = timezone(timedelta(hours=5, minutes=30))

MARKET_OPEN_TIME = dtime(9, 15)
MARKET_CLOSE_TIME = dtime(15, 30)

class GapDetector:
    """
    Scans 1-minute historical market data for missing intervals during trading sessions.
    """
    def __init__(self, store: Optional[MarketDataStore] = None):
        self.store = store or MarketDataStore.get_instance()

    def find_gaps(
        self,
        instrument_key: str,
        start_date: Optional[datetime] = None,
        end_date: Optional[datetime] = None,
        max_allowed_gap_minutes: int = 5
    ) -> List[Dict[str, Any]]:
        """
        Scans for gaps in 1-minute candles during regular market hours (09:15 - 15:30 IST on weekdays).
        
        Returns:
            List of gap dictionaries: [{"start": datetime, "end": datetime, "missing_minutes": int, "from_date_str": str, "to_date_str": str}]
        """
        df = self.store.query_candles(
            instrument_key=instrument_key,
            timeframe="1m",
            start_time=start_date,
            end_time=end_date,
            order="ASC"
        )

        if df.empty or len(df) < 2:
            return []

        df["timestamp"] = pd.to_datetime(df["timestamp"])
        if df["timestamp"].dt.tz is None:
            df["timestamp"] = df["timestamp"].dt.tz_localize("Asia/Kolkata")
        else:
            df["timestamp"] = df["timestamp"].dt.tz_convert("Asia/Kolkata")

        # Group by trading date
        df["date"] = df["timestamp"].dt.date
        gaps = []

        for date_val, group in df.groupby("date"):
            # Check weekday (Monday=0, Friday=4)
            if date_val.weekday() >= 5:
                continue

            timestamps = group["timestamp"].tolist()
            if not timestamps:
                continue

            # Check intra-day consecutive timestamp differences
            for i in range(len(timestamps) - 1):
                t1 = timestamps[i]
                t2 = timestamps[i + 1]

                diff_seconds = (t2 - t1).total_seconds()
                diff_minutes = int(diff_seconds / 60)

                # If within the same trading session (between 09:15 and 15:30) and gap > max_allowed_gap_minutes
                if diff_minutes > max_allowed_gap_minutes:
                    # Verify both are on the same day and within session
                    if t1.time() >= MARKET_OPEN_TIME and t2.time() <= MARKET_CLOSE_TIME:
                        gaps.append({
                            "instrument_key": instrument_key,
                            "gap_start": t1,
                            "gap_end": t2,
                            "missing_minutes": diff_minutes - 1,
                            "from_date": t1.strftime("%Y-%m-%d"),
                            "to_date": t2.strftime("%Y-%m-%d")
                        })

        return gaps

    def find_gaps_incremental(
        self,
        instrument_key: str,
        start_date: datetime,
        end_date: datetime,
        max_allowed_gap_minutes: int = 5
    ) -> List[Dict[str, Any]]:
        """
        Fast incremental gap scan targeting only the recently updated date range.
        """
        return self.find_gaps(
            instrument_key=instrument_key,
            start_date=start_date,
            end_date=end_date,
            max_allowed_gap_minutes=max_allowed_gap_minutes
        )

    def find_gaps_full(
        self,
        instrument_key: str,
        max_allowed_gap_minutes: int = 5
    ) -> List[Dict[str, Any]]:
        """
        Complete historical gap scan across all stored history for an instrument.
        """
        return self.find_gaps(
            instrument_key=instrument_key,
            start_date=None,
            end_date=None,
            max_allowed_gap_minutes=max_allowed_gap_minutes
        )

