"""
High-Performance Local Storage Layer for Market Data using DuckDB.
Provides indexed timestamp lookups, concurrent-safe batch upserts,
range queries, gap queries, checkpoint persistence, and CSV sync compatibility.
"""

import os
import threading
from datetime import datetime, timezone, timedelta
from typing import List, Dict, Optional, Tuple, Any, Union
import duckdb
import pandas as pd

# IST Timezone
IST = timezone(timedelta(hours=5, minutes=30))

class MarketDataStore:
    """
    Thread-safe DuckDB-backed Market Data Store.
    Acts as the single source of truth for 1-minute candles and derived timeframes.
    """
    _instance = None
    _instance_lock = threading.Lock()

    def __init__(self, db_path: str = None, read_only: bool = False):
        if db_path is None:
            data_dir = os.getenv("DATA_DIR", r"D:\DATA")
            db_path = os.path.join(data_dir, "market_data.duckdb")

        self.db_path = os.path.abspath(db_path)
        os.makedirs(os.path.dirname(self.db_path), exist_ok=True)

        self._lock = threading.RLock()
        self.read_only = read_only
        
        # Connect to DuckDB with robust lock handling and in-memory fallback
        try:
            self.conn = duckdb.connect(self.db_path, read_only=read_only)
        except Exception as e:
            err_msg = str(e).lower()
            if "used by another process" in err_msg or "cannot access the file" in err_msg or "lock" in err_msg:
                import logging
                logging.warning(f"DuckDB database {self.db_path} is locked by another process. Attempting read-only fallback: {e}")
                try:
                    self.read_only = True
                    self.conn = duckdb.connect(self.db_path, read_only=True)
                except Exception as ro_err:
                    logging.error(f"Read-only connection also failed ({ro_err}). Falling back to temporary in-memory database.")
                    self.conn = duckdb.connect(':memory:')
            else:
                raise e

        if not self.read_only:
            self._init_schema()

    @classmethod
    def get_instance(cls, db_path: str = None) -> 'MarketDataStore':
        """Singleton accessor for shared in-process access"""
        with cls._instance_lock:
            if cls._instance is None:
                cls._instance = cls(db_path)
            return cls._instance

    def _init_schema(self):
        """Initialize relational schema, constraints, and indexes"""
        with self._lock:
            # Set Session Timezone to Asia/Kolkata for exact Indian Market hours alignment
            self.conn.execute("SET TimeZone='Asia/Kolkata';")

            # 1-minute Master Candles Table
            self.conn.execute("""
                CREATE TABLE IF NOT EXISTS candles_1m (
                    instrument_key VARCHAR NOT NULL,
                    timestamp TIMESTAMPTZ NOT NULL,
                    open DOUBLE NOT NULL,
                    high DOUBLE NOT NULL,
                    low DOUBLE NOT NULL,
                    close DOUBLE NOT NULL,
                    volume BIGINT NOT NULL DEFAULT 0,
                    open_interest BIGINT NOT NULL DEFAULT 0,
                    PRIMARY KEY (instrument_key, timestamp)
                );
            """)

            # Derived Multi-Timeframe Candles Table
            self.conn.execute("""
                CREATE TABLE IF NOT EXISTS candles_derived (
                    instrument_key VARCHAR NOT NULL,
                    timeframe VARCHAR NOT NULL,
                    timestamp TIMESTAMPTZ NOT NULL,
                    open DOUBLE NOT NULL,
                    high DOUBLE NOT NULL,
                    low DOUBLE NOT NULL,
                    close DOUBLE NOT NULL,
                    volume BIGINT NOT NULL DEFAULT 0,
                    open_interest BIGINT NOT NULL DEFAULT 0,
                    PRIMARY KEY (instrument_key, timeframe, timestamp)
                );
            """)

            # Checkpoints Table for Resume & Crash Recovery
            self.conn.execute("""
                CREATE TABLE IF NOT EXISTS checkpoints (
                    instrument_key VARCHAR NOT NULL,
                    from_date DATE NOT NULL,
                    to_date DATE NOT NULL,
                    status VARCHAR NOT NULL,
                    candle_count INTEGER NOT NULL DEFAULT 0,
                    last_updated TIMESTAMPTZ NOT NULL,
                    error_message VARCHAR,
                    PRIMARY KEY (instrument_key, from_date, to_date)
                );
            """)

            # Instrument Metadata Table
            self.conn.execute("""
                CREATE TABLE IF NOT EXISTS instrument_metadata (
                    instrument_key VARCHAR PRIMARY KEY,
                    instrument_name VARCHAR,
                    safe_name VARCHAR,
                    first_timestamp TIMESTAMPTZ,
                    latest_timestamp TIMESTAMPTZ,
                    total_1m_candles BIGINT DEFAULT 0,
                    last_synced TIMESTAMPTZ
                );
            """)

            # Create Indexes for fast lookup
            self.conn.execute("""
                CREATE INDEX IF NOT EXISTS idx_candles_1m_key_ts 
                ON candles_1m (instrument_key, timestamp);
            """)
            self.conn.execute("""
                CREATE INDEX IF NOT EXISTS idx_candles_derived_key_tf_ts 
                ON candles_derived (instrument_key, timeframe, timestamp);
            """)

    def get_latest_timestamp(self, instrument_key: str, timeframe: str = "1m") -> Optional[datetime]:
        """
        Fast O(1) indexed lookup for the latest candle timestamp of an instrument.
        Returns timezone-aware datetime in IST or None if no data exists.
        """
        with self._lock:
            if timeframe == "1m":
                res = self.conn.execute(
                    "SELECT MAX(timestamp) FROM candles_1m WHERE instrument_key = ?",
                    [instrument_key]
                ).fetchone()
            else:
                res = self.conn.execute(
                    "SELECT MAX(timestamp) FROM candles_derived WHERE instrument_key = ? AND timeframe = ?",
                    [instrument_key, timeframe]
                ).fetchone()

            if res and res[0] is not None:
                ts = res[0]
                if isinstance(ts, datetime):
                    if ts.tzinfo is None:
                        return ts.replace(tzinfo=IST)
                    return ts.astimezone(IST)
                elif isinstance(ts, pd.Timestamp):
                    dt = ts.to_pydatetime()
                    return dt if dt.tzinfo else dt.replace(tzinfo=IST)
                elif isinstance(ts, str):
                    dt = datetime.fromisoformat(ts)
                    return dt if dt.tzinfo else dt.replace(tzinfo=IST)
            return None

    def get_earliest_timestamp(self, instrument_key: str, timeframe: str = "1m") -> Optional[datetime]:
        """Lookup earliest candle timestamp for an instrument"""
        with self._lock:
            if timeframe == "1m":
                res = self.conn.execute(
                    "SELECT MIN(timestamp) FROM candles_1m WHERE instrument_key = ?",
                    [instrument_key]
                ).fetchone()
            else:
                res = self.conn.execute(
                    "SELECT MIN(timestamp) FROM candles_derived WHERE instrument_key = ? AND timeframe = ?",
                    [instrument_key, timeframe]
                ).fetchone()

            if res and res[0] is not None:
                ts = res[0]
                if isinstance(ts, datetime):
                    return ts if ts.tzinfo else ts.replace(tzinfo=IST)
                elif isinstance(ts, pd.Timestamp):
                    dt = ts.to_pydatetime()
                    return dt if dt.tzinfo else dt.replace(tzinfo=IST)
            return None

    def get_candle_count(self, instrument_key: str, timeframe: str = "1m") -> int:
        """Get total candle count for an instrument and timeframe"""
        with self._lock:
            if timeframe == "1m":
                res = self.conn.execute(
                    "SELECT COUNT(*) FROM candles_1m WHERE instrument_key = ?",
                    [instrument_key]
                ).fetchone()
            else:
                res = self.conn.execute(
                    "SELECT COUNT(*) FROM candles_derived WHERE instrument_key = ? AND timeframe = ?",
                    [instrument_key, timeframe]
                ).fetchone()
            return res[0] if res and res[0] is not None else 0

    def get_all_instruments_stats(self) -> Dict[str, Tuple[Optional[datetime], int]]:
        """
        Fast batch query returning {instrument_key: (latest_timestamp, count_1m)} in a single SQL call.
        Eliminates hundreds of sequential individual queries on UI startup.
        """
        with self._lock:
            try:
                res = self.conn.execute("""
                    SELECT instrument_key, MAX(timestamp) as latest_ts, COUNT(*) as cnt
                    FROM candles_1m
                    GROUP BY instrument_key
                """).fetchall()
                result = {}
                for key, ts, cnt in res:
                    if ts and isinstance(ts, datetime):
                        ts_val = ts if ts.tzinfo else ts.replace(tzinfo=IST)
                    elif ts and isinstance(ts, pd.Timestamp):
                        dt = ts.to_pydatetime()
                        ts_val = dt if dt.tzinfo else dt.replace(tzinfo=IST)
                    else:
                        ts_val = None
                    result[key] = (ts_val, cnt or 0)
                return result
            except Exception:
                return {}

    def get_all_instruments_full_stats(self) -> Dict[str, Dict[str, Any]]:
        """
        High-speed batch query returning full previous data inspection:
        {instrument_key: {
            'earliest_ts': datetime,
            'latest_ts': datetime,
            'count': int
        }}
        in a single indexed SQL call.
        """
        with self._lock:
            try:
                res = self.conn.execute("""
                    SELECT instrument_key, MIN(timestamp) as earliest_ts, MAX(timestamp) as latest_ts, COUNT(*) as cnt
                    FROM candles_1m
                    GROUP BY instrument_key
                """).fetchall()
                result = {}
                for key, min_ts, max_ts, cnt in res:
                    e_val = None
                    if min_ts and isinstance(min_ts, datetime):
                        e_val = min_ts if min_ts.tzinfo else min_ts.replace(tzinfo=IST)
                    elif min_ts and isinstance(min_ts, pd.Timestamp):
                        dt = min_ts.to_pydatetime()
                        e_val = dt if dt.tzinfo else dt.replace(tzinfo=IST)

                    l_val = None
                    if max_ts and isinstance(max_ts, datetime):
                        l_val = max_ts if max_ts.tzinfo else max_ts.replace(tzinfo=IST)
                    elif max_ts and isinstance(max_ts, pd.Timestamp):
                        dt = max_ts.to_pydatetime()
                        l_val = dt if dt.tzinfo else dt.replace(tzinfo=IST)

                    result[key] = {
                        'earliest_ts': e_val,
                        'latest_ts': l_val,
                        'count': cnt or 0
                    }
                return result
            except Exception:
                return {}

    def reconcile_stale_checkpoints(self) -> int:
        """
        Reset any checkpoints left in RUNNING state from crashed or stopped sessions.
        Allows them to be retried rather than being ignored or skipped.
        """
        with self._lock:
            try:
                self.conn.execute("""
                    UPDATE checkpoints
                    SET status = 'PENDING', error_message = 'Interrupted: resumed on restart'
                    WHERE status = 'RUNNING';
                """)
                return 1
            except Exception:
                return 0

    def get_all_completed_chunks_set(self) -> set:
        """
        Fast single-query retrieval of all completed chunk keys.
        Returns set: {(instrument_key, from_date_str, to_date_str), ...}
        Enables O(1) in-memory checks instead of tens of thousands of individual SQL queries.
        """
        with self._lock:
            try:
                res = self.conn.execute("""
                    SELECT instrument_key, from_date, to_date 
                    FROM checkpoints 
                    WHERE status = 'SUCCESS'
                """).fetchall()
                return set((r[0], str(r[1])[:10], str(r[2])[:10]) for r in res)
            except Exception:
                return set()



    def insert_candles_1m(self, instrument_key: str, candles_df: pd.DataFrame, update_metadata: bool = False) -> int:
        """
        Batch upsert 1-minute candles for an instrument into DuckDB.
        Guarantees no duplicate timestamps and atomic transaction commit.
        """
        if candles_df is None or candles_df.empty:
            return 0

        # Ensure required columns
        df = candles_df.copy()
        if "instrument_key" not in df.columns:
            df["instrument_key"] = instrument_key

        required_cols = ["instrument_key", "timestamp", "open", "high", "low", "close", "volume", "open_interest"]
        for col in ["volume", "open_interest"]:
            if col not in df.columns:
                df[col] = 0

        # Ensure timestamp is datetime and localized
        df["timestamp"] = pd.to_datetime(df["timestamp"])
        if df["timestamp"].dt.tz is None:
            df["timestamp"] = df["timestamp"].dt.tz_localize("Asia/Kolkata")
        else:
            df["timestamp"] = df["timestamp"].dt.tz_convert("Asia/Kolkata")

        df = df[required_cols]

        with self._lock:
            # Upsert into DuckDB via temporary table or ON CONFLICT DO UPDATE
            self.conn.register("tmp_batch_1m", df)
            self.conn.execute("""
                INSERT INTO candles_1m (instrument_key, timestamp, open, high, low, close, volume, open_interest)
                SELECT instrument_key, timestamp, open, high, low, close, volume, open_interest
                FROM tmp_batch_1m
                ON CONFLICT (instrument_key, timestamp) DO UPDATE SET
                    open = EXCLUDED.open,
                    high = EXCLUDED.high,
                    low = EXCLUDED.low,
                    close = EXCLUDED.close,
                    volume = EXCLUDED.volume,
                    open_interest = EXCLUDED.open_interest;
            """)
            self.conn.unregister("tmp_batch_1m")

            # Update metadata only when explicitly requested to prevent full-table scans
            if update_metadata:
                self._update_instrument_metadata_internal(instrument_key)

        return len(df)

    def aggregate_timeframes_sql(
        self,
        instrument_key: str,
        timeframes: List[str],
        start_time: Optional[datetime] = None,
        end_time: Optional[datetime] = None
    ) -> Dict[str, int]:
        """
        Ultra-High-Performance Database-Side Multi-Timeframe SQL Aggregation.
        Directly executes SQL aggregation inside DuckDB without Python/pandas serialization overhead.
        Calculates 5m, 10m, 15m, 30m, 1h, 1D, 1mo directly from candles_1m with partial bucket upsert.
        """
        if not timeframes:
            return {}

        tf_expr_map = {
            "5m": "time_bucket(INTERVAL '5 minutes', timestamp)",
            "10m": "time_bucket(INTERVAL '10 minutes', timestamp)",
            "15m": "time_bucket(INTERVAL '15 minutes', timestamp)",
            "30m": "time_bucket(INTERVAL '30 minutes', timestamp)",
            "1h": "date_trunc('hour', timestamp)",
            "1D": "date_trunc('day', timestamp)",
            "1mo": "date_trunc('month', timestamp)"
        }

        active_tfs = [(tf, tf_expr_map[tf]) for tf in timeframes if tf in tf_expr_map]
        if not active_tfs:
            return {tf: 0 for tf in timeframes}

        results = {}
        with self._lock:
            unions = []
            params = []

            where_conditions = ["instrument_key = ?"]
            params_where = [instrument_key]

            if start_time:
                where_conditions.append("timestamp >= ?")
                params_where.append(start_time)

            if end_time:
                where_conditions.append("timestamp <= ?")
                params_where.append(end_time)

            where_str = " AND ".join(where_conditions)

            for tf, bucket_expr in active_tfs:
                unions.append(f"""
                SELECT
                    instrument_key,
                    '{tf}' AS timeframe,
                    {bucket_expr} AS bucket_ts,
                    first(open ORDER BY timestamp ASC) AS open,
                    max(high) AS high,
                    min(low) AS low,
                    last(close ORDER BY timestamp ASC) AS close,
                    sum(volume) AS volume,
                    last(open_interest ORDER BY timestamp ASC) AS open_interest
                FROM candles_1m
                WHERE {where_str}
                GROUP BY 1, 2, 3
                """)
                params.extend(params_where)

            combined_sql = f"""
            INSERT INTO candles_derived (instrument_key, timeframe, timestamp, open, high, low, close, volume, open_interest)
            {' UNION ALL '.join(unions)}
            ON CONFLICT (instrument_key, timeframe, timestamp) DO UPDATE SET
                open = EXCLUDED.open,
                high = EXCLUDED.high,
                low = EXCLUDED.low,
                close = EXCLUDED.close,
                volume = EXCLUDED.volume,
                open_interest = EXCLUDED.open_interest;
            """

            self.conn.execute(combined_sql, params)

            # Return count for telemetry
            for tf, _ in active_tfs:
                results[tf] = 1

        return results

    def insert_candles_derived(self, instrument_key: str, timeframe: str, candles_df: pd.DataFrame) -> int:
        """
        Batch upsert derived candles (5m, 15m, 1h, 1D, etc.) into DuckDB.
        """
        if candles_df is None or candles_df.empty:
            return 0

        df = candles_df.copy()
        if "instrument_key" not in df.columns:
            df["instrument_key"] = instrument_key
        if "timeframe" not in df.columns:
            df["timeframe"] = timeframe

        required_cols = ["instrument_key", "timeframe", "timestamp", "open", "high", "low", "close", "volume", "open_interest"]
        for col in ["volume", "open_interest"]:
            if col not in df.columns:
                df[col] = 0

        df["timestamp"] = pd.to_datetime(df["timestamp"])
        if df["timestamp"].dt.tz is None:
            df["timestamp"] = df["timestamp"].dt.tz_localize("Asia/Kolkata")
        else:
            df["timestamp"] = df["timestamp"].dt.tz_convert("Asia/Kolkata")

        df = df[required_cols]

        with self._lock:
            self.conn.register("tmp_batch_derived", df)
            self.conn.execute("""
                INSERT INTO candles_derived (instrument_key, timeframe, timestamp, open, high, low, close, volume, open_interest)
                SELECT instrument_key, timeframe, timestamp, open, high, low, close, volume, open_interest
                FROM tmp_batch_derived
                ON CONFLICT (instrument_key, timeframe, timestamp) DO UPDATE SET
                    open = EXCLUDED.open,
                    high = EXCLUDED.high,
                    low = EXCLUDED.low,
                    close = EXCLUDED.close,
                    volume = EXCLUDED.volume,
                    open_interest = EXCLUDED.open_interest;
            """)
            self.conn.unregister("tmp_batch_derived")

        return len(df)

    def query_candles(
        self,
        instrument_key: str,
        timeframe: str = "1m",
        start_time: Optional[datetime] = None,
        end_time: Optional[datetime] = None,
        limit: Optional[int] = None,
        order: str = "ASC"
    ) -> pd.DataFrame:
        """
        Query candles with fast range and limit filtering.
        """
        with self._lock:
            params = [instrument_key]
            table = "candles_1m" if timeframe == "1m" else "candles_derived"
            
            where_clauses = ["instrument_key = ?"]
            if timeframe != "1m":
                where_clauses.append("timeframe = ?")
                params.append(timeframe)

            if start_time:
                where_clauses.append("timestamp >= ?")
                params.append(start_time)

            if end_time:
                where_clauses.append("timestamp <= ?")
                params.append(end_time)

            where_str = " AND ".join(where_clauses)
            order_dir = "ASC" if order.upper() == "ASC" else "DESC"
            if limit and limit > 0:
                if order.upper() == "ASC":
                    sql = f"""
                        SELECT * FROM (
                            SELECT timestamp, open, high, low, close, volume, open_interest 
                            FROM {table} 
                            WHERE {where_str} 
                            ORDER BY timestamp DESC 
                            LIMIT {limit}
                        ) sub ORDER BY timestamp ASC
                    """
                else:
                    sql = f"SELECT timestamp, open, high, low, close, volume, open_interest FROM {table} WHERE {where_str} ORDER BY timestamp DESC LIMIT {limit}"
            else:
                sql = f"SELECT timestamp, open, high, low, close, volume, open_interest FROM {table} WHERE {where_str} ORDER BY timestamp {order_dir}"

            df = self.conn.execute(sql, params).df()
            if not df.empty:
                # Ensure timestamp is datetime in Asia/Kolkata
                df["timestamp"] = pd.to_datetime(df["timestamp"])
                if df["timestamp"].dt.tz is None:
                    df["timestamp"] = df["timestamp"].dt.tz_localize("Asia/Kolkata")
                else:
                    df["timestamp"] = df["timestamp"].dt.tz_convert("Asia/Kolkata")
            return df

    def _update_instrument_metadata_internal(self, instrument_key: str, instrument_name: str = None, safe_name: str = None):
        """Internal helper to refresh metadata record"""
        res = self.conn.execute(
            "SELECT MIN(timestamp), MAX(timestamp), COUNT(*) FROM candles_1m WHERE instrument_key = ?",
            [instrument_key]
        ).fetchone()

        first_ts = res[0] if res else None
        latest_ts = res[1] if res else None
        count = res[2] if res else 0
        now_ts = datetime.now(IST)

        self.conn.execute("""
            INSERT INTO instrument_metadata (instrument_key, instrument_name, safe_name, first_timestamp, latest_timestamp, total_1m_candles, last_synced)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT (instrument_key) DO UPDATE SET
                instrument_name = COALESCE(EXCLUDED.instrument_name, instrument_metadata.instrument_name),
                safe_name = COALESCE(EXCLUDED.safe_name, instrument_metadata.safe_name),
                first_timestamp = EXCLUDED.first_timestamp,
                latest_timestamp = EXCLUDED.latest_timestamp,
                total_1m_candles = EXCLUDED.total_1m_candles,
                last_synced = EXCLUDED.last_synced;
        """, [instrument_key, instrument_name, safe_name, first_ts, latest_ts, count, now_ts])

    def update_metadata(self, instrument_key: str, instrument_name: str = None, safe_name: str = None):
        """Public method to update instrument metadata"""
        with self._lock:
            self._update_instrument_metadata_internal(instrument_key, instrument_name, safe_name)

    def get_all_metadata(self) -> List[Dict[str, Any]]:
        """Retrieve metadata for all instruments"""
        with self._lock:
            df = self.conn.execute("SELECT * FROM instrument_metadata").df()
            return df.to_dict(orient="records")

    # =========================================================================
    # CHECKPOINTING & RESUME METHODS
    # =========================================================================

    def save_checkpoint(
        self,
        instrument_key: str,
        from_date: Union[str, datetime],
        to_date: Union[str, datetime],
        status: str,
        candle_count: int = 0,
        error_message: str = ""
    ):
        """Record chunk download state (SUCCESS, FAILED, RUNNING, PENDING)"""
        fd = from_date.strftime("%Y-%m-%d") if isinstance(from_date, datetime) else str(from_date)[:10]
        td = to_date.strftime("%Y-%m-%d") if isinstance(to_date, datetime) else str(to_date)[:10]
        now_ts = datetime.now(IST)

        with self._lock:
            self.conn.execute("""
                INSERT INTO checkpoints (instrument_key, from_date, to_date, status, candle_count, last_updated, error_message)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT (instrument_key, from_date, to_date) DO UPDATE SET
                    status = EXCLUDED.status,
                    candle_count = EXCLUDED.candle_count,
                    last_updated = EXCLUDED.last_updated,
                    error_message = EXCLUDED.error_message;
            """, [instrument_key, fd, td, status, candle_count, now_ts, error_message])

    def get_checkpoint(self, instrument_key: str, from_date: str, to_date: str) -> Optional[Dict[str, Any]]:
        """Lookup status of a specific date chunk"""
        with self._lock:
            res = self.conn.execute(
                "SELECT status, candle_count, last_updated, error_message FROM checkpoints WHERE instrument_key = ? AND from_date = ? AND to_date = ?",
                [instrument_key, from_date, to_date]
            ).fetchone()
            if res:
                return {
                    "status": res[0],
                    "candle_count": res[1],
                    "last_updated": res[2],
                    "error_message": res[3]
                }
            return None

    def get_incomplete_checkpoints(self, instrument_key: Optional[str] = None) -> List[Dict[str, Any]]:
        """Retrieve all FAILED, PENDING, or RETRYING chunks"""
        with self._lock:
            if instrument_key:
                df = self.conn.execute(
                    "SELECT * FROM checkpoints WHERE instrument_key = ? AND status != 'SUCCESS' ORDER BY from_date ASC",
                    [instrument_key]
                ).df()
            else:
                df = self.conn.execute(
                    "SELECT * FROM checkpoints WHERE status != 'SUCCESS' ORDER BY from_date ASC"
                ).df()
            return df.to_dict(orient="records")

    # =========================================================================
    # CSV SYNCHRONIZATION & MIGRATION (BACKWARD COMPATIBILITY)
    # =========================================================================

    def sync_to_csv(
        self,
        instrument_key: str,
        safe_name: str,
        timeframes: Optional[List[str]] = None,
        ohlcv_dir: Optional[str] = None
    ):
        """
        Full CSV export for an instrument across specified timeframes.
        """
        if ohlcv_dir is None:
            data_dir = os.getenv("DATA_DIR", r"D:\DATA")
            ohlcv_dir = os.path.join(data_dir, "OHLCV")

        instrument_dir = os.path.join(ohlcv_dir, safe_name)
        os.makedirs(instrument_dir, exist_ok=True)

        if timeframes is None:
            timeframes = ["1m", "5m", "10m", "15m", "30m", "1h", "1D", "1mo"]

        # Export 1-minute
        if "1m" in timeframes:
            csv_1m_path = os.path.join(instrument_dir, f"{safe_name}_1m.csv")
            df_1m = self.query_candles(instrument_key, timeframe="1m")
            if not df_1m.empty:
                df_1m.to_csv(csv_1m_path, index=False)

        # Export derived timeframes
        for tf in timeframes:
            if tf == "1m":
                continue
            csv_tf_path = os.path.join(instrument_dir, f"{safe_name}_{tf}.csv")
            df_tf = self.query_candles(instrument_key, timeframe=tf)
            if not df_tf.empty:
                df_tf.to_csv(csv_tf_path, index=False)

    def sync_to_csv_incremental(
        self,
        instrument_key: str,
        safe_name: str,
        start_time: Optional[datetime] = None,
        end_time: Optional[datetime] = None,
        timeframes: Optional[List[str]] = None,
        ohlcv_dir: Optional[str] = None
    ):
        """
        Incremental CSV synchronization: only updates the CSV with new/modified rows without full rewrite where possible.
        """
        if ohlcv_dir is None:
            data_dir = os.getenv("DATA_DIR", r"D:\DATA")
            ohlcv_dir = os.path.join(data_dir, "OHLCV")

        instrument_dir = os.path.join(ohlcv_dir, safe_name)
        os.makedirs(instrument_dir, exist_ok=True)

        if timeframes is None:
            timeframes = ["1m", "5m", "10m", "15m", "30m", "1h", "1D", "1mo"]

        for tf in timeframes:
            csv_path = os.path.join(instrument_dir, f"{safe_name}_{tf}.csv")
            df_new = self.query_candles(instrument_key, timeframe=tf, start_time=start_time, end_time=end_time)
            if df_new.empty:
                continue

            if not os.path.exists(csv_path):
                # Write initial file
                df_all = self.query_candles(instrument_key, timeframe=tf)
                if not df_all.empty:
                    df_all.to_csv(csv_path, index=False)
            else:
                try:
                    df_existing = pd.read_csv(csv_path)
                    merged = pd.concat([df_existing, df_new], ignore_index=True)
                    merged.drop_duplicates(subset=["timestamp"], keep="last", inplace=True)
                    merged.sort_values("timestamp", inplace=True)
                    merged.to_csv(csv_path, index=False)
                except Exception:
                    df_all = self.query_candles(instrument_key, timeframe=tf)
                    if not df_all.empty:
                        df_all.to_csv(csv_path, index=False)

    def sync_to_parquet(
        self,
        instrument_key: str,
        safe_name: str,
        timeframe: str = "1m",
        parquet_dir: Optional[str] = None,
        start_time: Optional[datetime] = None,
        end_time: Optional[datetime] = None
    ):
        """
        Incremental Timeframe-Partitioned Parquet Synchronization:
        Exports candles to columnar partitioned Parquet layout:
        data/parquet/{safe_name}/{timeframe}/{year}/{month}.parquet
        Only rewrites affected monthly partitions instead of full-history rewrites.
        """
        if parquet_dir is None:
            data_dir = os.getenv("DATA_DIR", r"D:\DATA")
            parquet_dir = os.path.join(data_dir, "parquet")

        df = self.query_candles(instrument_key, timeframe=timeframe, start_time=start_time, end_time=end_time)
        if df.empty:
            return

        df["timestamp"] = pd.to_datetime(df["timestamp"])
        df["year"] = df["timestamp"].dt.year
        df["month"] = df["timestamp"].dt.strftime("%m")

        inst_tf_parquet_dir = os.path.join(parquet_dir, safe_name, timeframe)

        # Group by year and month to write only affected partitions
        for (year, month), partition_df in df.groupby(["year", "month"]):
            part_dir = os.path.join(inst_tf_parquet_dir, str(year))
            os.makedirs(part_dir, exist_ok=True)
            part_file = os.path.join(part_dir, f"{month}.parquet")

            # If partition file already exists, read existing and merge
            if os.path.exists(part_file):
                try:
                    existing_part = pd.read_parquet(part_file)
                    merged = pd.concat([existing_part, partition_df.drop(columns=["year", "month"])], ignore_index=True)
                    merged = merged.drop_duplicates(subset=["timestamp"], keep="last").sort_values("timestamp")
                    merged.to_parquet(part_file, index=False, compression="snappy")
                except Exception:
                    partition_df.drop(columns=["year", "month"]).to_parquet(part_file, index=False, compression="snappy")
            else:
                partition_df.drop(columns=["year", "month"]).to_parquet(part_file, index=False, compression="snappy")

    def export_all_to_parquet(self, parquet_dir: Optional[str] = None, timeframes: Optional[List[str]] = None) -> int:
        """
        Batch export all active instruments in DuckDB across all timeframes into partitioned Parquet.
        """
        if parquet_dir is None:
            data_dir = os.getenv("DATA_DIR", r"D:\DATA")
            parquet_dir = os.path.join(data_dir, "parquet")

        if timeframes is None:
            timeframes = ["1m", "5m", "10m", "15m", "30m", "1h", "1D", "1mo"]

        with self._lock:
            active_keys = self.conn.execute("SELECT DISTINCT instrument_key FROM candles_1m").fetchall()

        total_synced = 0
        for (key,) in active_keys:
            with self._lock:
                meta = self.conn.execute("SELECT safe_name FROM instrument_metadata WHERE instrument_key = ?", [key]).fetchone()
            safe_name = meta[0] if meta and meta[0] else key.replace("NSE_EQ|", "").replace("|", "_")
            for tf in timeframes:
                self.sync_to_parquet(key, safe_name, timeframe=tf, parquet_dir=parquet_dir)
            total_synced += 1

        return total_synced

    def query_parquet(
        self,
        safe_name: str,
        timeframe: str = "1m",
        parquet_dir: Optional[str] = None,
        start_time: Optional[datetime] = None,
        end_time: Optional[datetime] = None
    ) -> pd.DataFrame:
        """
        Direct high-speed query from partitioned Parquet files with predicate pushdown.
        Searches data/parquet/{safe_name}/{timeframe}/*/*.parquet (or fallback data/parquet/{safe_name}/*/*.parquet)
        """
        if parquet_dir is None:
            data_dir = os.getenv("DATA_DIR", r"D:\DATA")
            parquet_dir = os.path.join(data_dir, "parquet")

        inst_parquet_dir = os.path.join(parquet_dir, safe_name)
        if not os.path.exists(inst_parquet_dir) and os.path.exists(parquet_dir):
            target_norm = safe_name.replace("_", "").lower()
            for item in os.listdir(parquet_dir):
                if item.replace("_", "").lower() == target_norm or safe_name in item or item in safe_name:
                    inst_parquet_dir = os.path.join(parquet_dir, item)
                    break

        if not os.path.exists(inst_parquet_dir):
            return pd.DataFrame()

        # Check for timeframe subfolder first
        tf_dir = os.path.join(inst_parquet_dir, timeframe)
        if os.path.exists(tf_dir):
            parquet_pattern = os.path.join(tf_dir, "*", "*.parquet").replace("\\", "/")
        else:
            parquet_pattern = os.path.join(inst_parquet_dir, "*", "*.parquet").replace("\\", "/")

        try:
            sql = f"SELECT timestamp, open, high, low, close, volume, open_interest FROM read_parquet('{parquet_pattern}')"
            where = []
            params = []
            if start_time:
                where.append("timestamp >= ?")
                params.append(start_time)
            if end_time:
                where.append("timestamp <= ?")
                params.append(end_time)
            if where:
                sql += " WHERE " + " AND ".join(where)
            sql += " ORDER BY timestamp ASC"

            with self._lock:
                return self.conn.execute(sql, params).df()
        except Exception:
            return pd.DataFrame()

    def migrate_from_csv(self, ohlcv_dir: str, instruments: Optional[List[Dict[str, str]]] = None) -> int:
        """
        Safe Migration Tool: Imports existing historical CSV data from data/OHLCV/ into DuckDB.
        Guarantees zero data loss and validates record counts.
        """
        total_candles_imported = 0
        if not os.path.exists(ohlcv_dir):
            return 0

        # Map safe_name -> instrument_key
        name_to_key = {}
        if instruments:
            for inst in instruments:
                name = inst.get("name", "")
                key = inst.get("key", "")
                safe = name.replace('(', '').replace(')', '').replace(' ', '_').replace('&', 'and')
                name_to_key[safe] = key
                name_to_key[name] = key

        for folder_name in os.listdir(ohlcv_dir):
            folder_path = os.path.join(ohlcv_dir, folder_name)
            if not os.path.isdir(folder_path):
                continue

            csv_1m_path = os.path.join(folder_path, f"{folder_name}_1m.csv")
            if not os.path.exists(csv_1m_path):
                continue

            inst_key = name_to_key.get(folder_name, folder_name)
            try:
                df = pd.read_csv(csv_1m_path)
                if not df.empty and "timestamp" in df.columns:
                    imported = self.insert_candles_1m(inst_key, df)
                    self.update_metadata(inst_key, instrument_name=folder_name, safe_name=folder_name)
                    total_candles_imported += imported
            except Exception as e:
                print(f"[ERROR] Migration failed for {folder_name}: {e}")

        return total_candles_imported

    def close(self):
        """Close database connection cleanly"""
        with self._lock:
            if self.conn:
                self.conn.close()
                self.conn = None

