"""
LiveDuckDBStore: High-Performance DuckDB Storage for Market Depth & Live Chart Data.
Provides real-time persistence for 30-level market depth and live OHLCV candles
with an automated 2-day retention policy (keeping today's and yesterday's data,
and automatically deleting data older than yesterday).
"""

import os
import json
import threading
import time
import re
from datetime import datetime, timezone, timedelta, date
from typing import List, Dict, Optional, Tuple, Any, Union
import duckdb
import pandas as pd

# IST Timezone (Asia/Kolkata UTC+05:30)
IST = timezone(timedelta(hours=5, minutes=30))


class LiveDuckDBStore:
    """
    Thread-safe DuckDB storage for Live Market Depth and Live Chart Data.
    Automatically manages data retention (stores only Today & Yesterday,
    purging anything before yesterday).
    """
    _instance = None
    _instance_lock = threading.RLock()

    def __init__(self, db_path: Optional[str] = None, read_only: bool = False):
        if db_path is None:
            data_dir = os.getenv("DATA_DIR", r"D:\DATA")
            db_path = os.path.join(data_dir, "live_market_data.duckdb")

        self.db_path = os.path.abspath(db_path)
        os.makedirs(os.path.dirname(self.db_path), exist_ok=True)

        self._lock = threading.RLock()
        self.read_only = read_only
        self.last_purge_date: Optional[date] = None
        self.last_purge_time: float = 0.0

        # Connect to DuckDB with resilient locking
        try:
            self.conn = duckdb.connect(self.db_path, read_only=read_only)
        except Exception as e:
            err_msg = str(e).lower()
            if "used by another process" in err_msg or "cannot access the file" in err_msg or "lock" in err_msg:
                import logging
                logging.warning(f"DuckDB database {self.db_path} locked. Falling back to read-only or in-memory: {e}")
                try:
                    self.read_only = True
                    self.conn = duckdb.connect(self.db_path, read_only=True)
                except Exception:
                    self.conn = duckdb.connect(':memory:')
            else:
                raise e

        if not self.read_only:
            self._init_schema()
            # Perform initial purge of data older than yesterday
            self.purge_old_data()

    @classmethod
    def get_instance(cls, db_path: Optional[str] = None) -> 'LiveDuckDBStore':
        """Singleton accessor for in-process shared instance"""
        with cls._instance_lock:
            if cls._instance is None:
                cls._instance = cls(db_path)
            return cls._instance

    def _init_schema(self):
        """Initialize database schema, tables, and indexes for live data"""
        with self._lock:
            self.conn.execute("SET TimeZone='Asia/Kolkata';")

            # 1. Live Chart Data Table (OHLCV ticks and 1-minute snapshots)
            self.conn.execute("""
                CREATE TABLE IF NOT EXISTS live_chart_data (
                    instrument_key VARCHAR NOT NULL,
                    symbol VARCHAR NOT NULL,
                    timestamp TIMESTAMPTZ NOT NULL,
                    trade_date DATE NOT NULL,
                    interval VARCHAR NOT NULL DEFAULT 'I1',
                    open DOUBLE NOT NULL,
                    high DOUBLE NOT NULL,
                    low DOUBLE NOT NULL,
                    close DOUBLE NOT NULL,
                    volume DOUBLE NOT NULL DEFAULT 0,
                    ltp DOUBLE,
                    ltq BIGINT,
                    cp DOUBLE,
                    oi BIGINT DEFAULT 0,
                    atp DOUBLE,
                    vtt BIGINT DEFAULT 0,
                    iv DOUBLE,
                    best_bid DOUBLE,
                    best_ask DOUBLE,
                    bid_qty BIGINT,
                    ask_qty BIGINT,
                    received_at TIMESTAMPTZ NOT NULL,
                    PRIMARY KEY (instrument_key, timestamp, interval)
                );
            """)

            # 2. Live Market Depth Table (Full 30-Level Bid/Ask Quotes)
            self.conn.execute("""
                CREATE TABLE IF NOT EXISTS live_market_depth (
                    instrument_key VARCHAR NOT NULL,
                    symbol VARCHAR NOT NULL,
                    timestamp TIMESTAMPTZ NOT NULL,
                    trade_date DATE NOT NULL,
                    received_at TIMESTAMPTZ NOT NULL,
                    ltp DOUBLE,
                    ltq BIGINT,
                    cp DOUBLE,
                    vtt BIGINT DEFAULT 0,
                    oi BIGINT DEFAULT 0,
                    atp DOUBLE,
                    iv DOUBLE,
                    best_bid DOUBLE,
                    best_ask DOUBLE,
                    spread DOUBLE,
                    spread_pct DOUBLE,
                    total_buy_qty BIGINT DEFAULT 0,
                    total_sell_qty BIGINT DEFAULT 0,
                    bids_json VARCHAR,
                    asks_json VARCHAR,
                    PRIMARY KEY (instrument_key, timestamp)
                );
            """)

            # 3. Create Optimized Indexes for range filtering and auto-purging
            self.conn.execute("""
                CREATE INDEX IF NOT EXISTS idx_live_chart_key_ts 
                ON live_chart_data (instrument_key, timestamp);
            """)
            self.conn.execute("""
                CREATE INDEX IF NOT EXISTS idx_live_chart_date 
                ON live_chart_data (trade_date);
            """)
            self.conn.execute("""
                CREATE INDEX IF NOT EXISTS idx_live_depth_key_ts 
                ON live_market_depth (instrument_key, timestamp);
            """)
            self.conn.execute("""
                CREATE INDEX IF NOT EXISTS idx_live_depth_date 
                ON live_market_depth (trade_date);
            """)

    def purge_old_data(self, reference_date: Optional[Union[date, datetime]] = None) -> Dict[str, int]:
        """
        Automatic Retention Engine (Strictly Intraday Only):
        Deletes all data before today, retaining ONLY Today (T) in IST.
        When next day arrives (date rollover or next-day startup), previous day's data
        is automatically deleted because historical data will be fetched and stored in historicaldb.
        Returns the count of deleted rows from each table.
        """
        if self.read_only:
            return {"deleted_chart_rows": 0, "deleted_depth_rows": 0}

        now_ist = datetime.now(IST)
        if reference_date is None:
            today_date = now_ist.date()
        elif isinstance(reference_date, datetime):
            today_date = reference_date.astimezone(IST).date() if reference_date.tzinfo else reference_date.date()
        else:
            today_date = reference_date

        # Cutoff: strictly less than today (intraday only retention)
        cutoff_date = today_date

        deleted_chart = 0
        deleted_depth = 0

        with self._lock:
            try:
                # Count prior to delete
                res_chart = self.conn.execute(
                    "SELECT COUNT(*) FROM live_chart_data WHERE trade_date < ?", [cutoff_date]
                ).fetchone()
                if res_chart and res_chart[0] > 0:
                    deleted_chart = res_chart[0]
                    self.conn.execute("DELETE FROM live_chart_data WHERE trade_date < ?", [cutoff_date])

                res_depth = self.conn.execute(
                    "SELECT COUNT(*) FROM live_market_depth WHERE trade_date < ?", [cutoff_date]
                ).fetchone()
                if res_depth and res_depth[0] > 0:
                    deleted_depth = res_depth[0]
                    self.conn.execute("DELETE FROM live_market_depth WHERE trade_date < ?", [cutoff_date])

                if deleted_chart > 0 or deleted_depth > 0:
                    self.conn.execute("CHECKPOINT;")

                self.last_purge_date = today_date
                self.last_purge_time = time.time()

            except Exception as e:
                import logging
                logging.error(f"Error purging old data from LiveDuckDBStore: {e}")

        return {
            "deleted_chart_rows": deleted_chart,
            "deleted_depth_rows": deleted_depth,
            "cutoff_date": cutoff_date.isoformat(),
            "retained_dates": [today_date.isoformat()]
        }

    def cleanup_previous_days_files(self, data_dir: Optional[str] = None, reference_date: Optional[Union[date, datetime]] = None) -> Dict[str, int]:
        """
        Delete legacy daily JSON and CSV files from DETAILS and LIVED folders
        that are strictly older than today (or reference_date).
        Ensures disk space is preserved and only today's intraday files remain.
        """
        if data_dir is None:
            data_dir = os.getenv("DATA_DIR", r"D:\DATA")
        
        now_ist = datetime.now(IST)
        if reference_date is None:
            today_date = now_ist.date()
        elif isinstance(reference_date, datetime):
            today_date = reference_date.astimezone(IST).date() if reference_date.tzinfo else reference_date.date()
        else:
            today_date = reference_date

        today_str = today_date.strftime("%Y-%m-%d")
        deleted_files = 0

        for folder_name in ["DETAILS", "LIVED"]:
            folder_path = os.path.join(data_dir, folder_name)
            if not os.path.exists(folder_path):
                continue
            for root, dirs, files in os.walk(folder_path):
                for f in files:
                    match = re.match(r"^(\d{4}-\d{2}-\d{2})", f)
                    if match:
                        file_date_str = match.group(1)
                        if file_date_str < today_str:
                            try:
                                full_p = os.path.join(root, f)
                                os.remove(full_p)
                                deleted_files += 1
                            except Exception:
                                pass

        return {"deleted_files": deleted_files, "cutoff_date": today_str}

    def maybe_purge_periodic(self):
        """Helper to run purge periodically (e.g. hourly or upon date rollover) without blocking"""
        now = time.time()
        # Purge if date changed or at least 15 minutes elapsed since last check
        now_date = datetime.now(IST).date()
        if self.last_purge_date != now_date or (now - self.last_purge_time > 900):
            self.purge_old_data(now_date)

    def insert_live_chart_data(self, instrument_key: str, symbol: str, data_points: List[Dict[str, Any]]) -> int:
        """
        Batch upsert live chart data points into DuckDB.
        Guarantees conflict resolution and date alignment.
        """
        if not data_points or self.read_only:
            return 0

        records = []
        now_ist = datetime.now(IST)

        for pt in data_points:
            ts_raw = pt.get("timestamp") or pt.get("received_at") or now_ist
            # Parse timestamp to timezone-aware IST datetime
            if isinstance(ts_raw, (int, float)) or (isinstance(ts_raw, str) and str(ts_raw).isdigit()):
                num_ts = float(ts_raw)
                if num_ts > 10**11:  # Milliseconds
                    dt = datetime.fromtimestamp(num_ts / 1000, tz=timezone.utc).astimezone(IST)
                elif num_ts > 10**8:   # Seconds
                    dt = datetime.fromtimestamp(num_ts, tz=timezone.utc).astimezone(IST)
                else:
                    dt = now_ist
            elif isinstance(ts_raw, datetime):
                dt = ts_raw.astimezone(IST) if ts_raw.tzinfo else ts_raw.replace(tzinfo=IST)
            elif isinstance(ts_raw, str):
                try:
                    dt = pd.to_datetime(ts_raw).to_pydatetime()
                    if dt.tzinfo is None:
                        dt = dt.replace(tzinfo=IST)
                    else:
                        dt = dt.astimezone(IST)
                except Exception:
                    dt = now_ist
            else:
                dt = now_ist

            trade_date = dt.date()
            interval = str(pt.get("interval", "I1"))

            # Extract numeric fields safely
            def _to_float(v, default=0.0):
                if v is None:
                    return default
                try:
                    return float(v)
                except (ValueError, TypeError):
                    return default

            def _to_int(v, default=0):
                if v is None:
                    return default
                try:
                    return int(float(v))
                except (ValueError, TypeError):
                    return default

            open_val = _to_float(pt.get("open"), 0.0)
            high_val = _to_float(pt.get("high"), open_val)
            low_val = _to_float(pt.get("low"), open_val)
            close_val = _to_float(pt.get("close"), open_val)
            volume_val = _to_float(pt.get("volume"), 0.0)
            ltp_val = _to_float(pt.get("ltp"), close_val)
            ltq_val = _to_int(pt.get("ltq"), 0)
            cp_val = _to_float(pt.get("cp"), 0.0)
            oi_val = _to_int(pt.get("oi"), 0)
            atp_val = _to_float(pt.get("atp"), 0.0)
            vtt_val = _to_int(pt.get("vtt"), 0)
            iv_val = _to_float(pt.get("iv"), 0.0)
            best_bid_val = _to_float(pt.get("best_bid"), 0.0) if pt.get("best_bid") is not None else None
            best_ask_val = _to_float(pt.get("best_ask"), 0.0) if pt.get("best_ask") is not None else None
            bid_qty_val = _to_int(pt.get("bid_qty"), 0) if pt.get("bid_qty") is not None else None
            ask_qty_val = _to_int(pt.get("ask_qty"), 0) if pt.get("ask_qty") is not None else None

            recv_raw = pt.get("received_at")
            if recv_raw and isinstance(recv_raw, str):
                try:
                    recv_dt = pd.to_datetime(recv_raw).to_pydatetime()
                    recv_dt = recv_dt.astimezone(IST) if recv_dt.tzinfo else recv_dt.replace(tzinfo=IST)
                except Exception:
                    recv_dt = now_ist
            elif isinstance(recv_raw, datetime):
                recv_dt = recv_raw.astimezone(IST) if recv_raw.tzinfo else recv_raw.replace(tzinfo=IST)
            else:
                recv_dt = now_ist

            records.append({
                "instrument_key": str(instrument_key),
                "symbol": str(symbol),
                "timestamp": dt,
                "trade_date": trade_date,
                "interval": interval,
                "open": open_val,
                "high": high_val,
                "low": low_val,
                "close": close_val,
                "volume": volume_val,
                "ltp": ltp_val,
                "ltq": ltq_val,
                "cp": cp_val,
                "oi": oi_val,
                "atp": atp_val,
                "vtt": vtt_val,
                "iv": iv_val,
                "best_bid": best_bid_val,
                "best_ask": best_ask_val,
                "bid_qty": bid_qty_val,
                "ask_qty": ask_qty_val,
                "received_at": recv_dt
            })

        if not records:
            return 0

        df = pd.DataFrame(records)

        with self._lock:
            try:
                self.conn.register("tmp_live_chart_insert", df)
                self.conn.execute("""
                    INSERT INTO live_chart_data (
                        instrument_key, symbol, timestamp, trade_date, interval,
                        open, high, low, close, volume, ltp, ltq, cp, oi, atp,
                        vtt, iv, best_bid, best_ask, bid_qty, ask_qty, received_at
                    )
                    SELECT 
                        instrument_key, symbol, timestamp, trade_date, interval,
                        open, high, low, close, volume, ltp, ltq, cp, oi, atp,
                        vtt, iv, best_bid, best_ask, bid_qty, ask_qty, received_at
                    FROM tmp_live_chart_insert
                    ON CONFLICT (instrument_key, timestamp, interval) DO UPDATE SET
                        open = EXCLUDED.open,
                        high = EXCLUDED.high,
                        low = EXCLUDED.low,
                        close = EXCLUDED.close,
                        volume = EXCLUDED.volume,
                        ltp = EXCLUDED.ltp,
                        ltq = EXCLUDED.ltq,
                        cp = EXCLUDED.cp,
                        oi = EXCLUDED.oi,
                        atp = EXCLUDED.atp,
                        vtt = EXCLUDED.vtt,
                        iv = EXCLUDED.iv,
                        best_bid = EXCLUDED.best_bid,
                        best_ask = EXCLUDED.best_ask,
                        bid_qty = EXCLUDED.bid_qty,
                        ask_qty = EXCLUDED.ask_qty,
                        received_at = EXCLUDED.received_at;
                """)
                self.conn.unregister("tmp_live_chart_insert")
            except Exception as e:
                import logging
                logging.error(f"Error inserting live chart data into DuckDB: {e}")
                return 0

        self.maybe_purge_periodic()
        return len(records)

    def batch_insert_multi_instrument_chart_data(self, multi_instrument_points: Dict[str, Tuple[str, List[Dict[str, Any]]]]) -> int:
        """
        High-Performance Multi-Instrument Batch Upsert.
        Persists live OHLCV data for all instruments in a single DuckDB transaction.
        Args:
            multi_instrument_points: Dict[instrument_key -> (symbol, data_points_list)]
        """
        if not multi_instrument_points or self.read_only:
            return 0

        records = []
        now_ist = datetime.now(IST)

        def _to_float(v, default=0.0):
            if v is None:
                return default
            try:
                return float(v)
            except (ValueError, TypeError):
                return default

        def _to_int(v, default=0):
            if v is None:
                return default
            try:
                return int(float(v))
            except (ValueError, TypeError):
                return default

        for inst_key, (symbol, pts) in multi_instrument_points.items():
            if not pts:
                continue
            for pt in pts:
                ts_raw = pt.get("timestamp") or pt.get("received_at") or now_ist
                if isinstance(ts_raw, (int, float)) or (isinstance(ts_raw, str) and str(ts_raw).isdigit()):
                    num_ts = float(ts_raw)
                    if num_ts > 10**11:
                        dt = datetime.fromtimestamp(num_ts / 1000, tz=timezone.utc).astimezone(IST)
                    elif num_ts > 10**8:
                        dt = datetime.fromtimestamp(num_ts, tz=timezone.utc).astimezone(IST)
                    else:
                        dt = now_ist
                elif isinstance(ts_raw, datetime):
                    dt = ts_raw.astimezone(IST) if ts_raw.tzinfo else ts_raw.replace(tzinfo=IST)
                elif isinstance(ts_raw, str):
                    try:
                        dt = pd.to_datetime(ts_raw).to_pydatetime()
                        dt = dt.astimezone(IST) if dt.tzinfo else dt.replace(tzinfo=IST)
                    except Exception:
                        dt = now_ist
                else:
                    dt = now_ist

                trade_date = dt.date()
                interval = str(pt.get("interval", "I1"))

                open_val = _to_float(pt.get("open"), 0.0)
                high_val = _to_float(pt.get("high"), open_val)
                low_val = _to_float(pt.get("low"), open_val)
                close_val = _to_float(pt.get("close"), open_val)
                volume_val = _to_float(pt.get("volume"), 0.0)
                ltp_val = _to_float(pt.get("ltp"), close_val)
                ltq_val = _to_int(pt.get("ltq"), 0)
                cp_val = _to_float(pt.get("cp"), 0.0)
                oi_val = _to_int(pt.get("oi"), 0)
                atp_val = _to_float(pt.get("atp"), 0.0)
                vtt_val = _to_int(pt.get("vtt"), 0)
                iv_val = _to_float(pt.get("iv"), 0.0)
                best_bid_val = _to_float(pt.get("best_bid"), 0.0) if pt.get("best_bid") is not None else None
                best_ask_val = _to_float(pt.get("best_ask"), 0.0) if pt.get("best_ask") is not None else None
                bid_qty_val = _to_int(pt.get("bid_qty"), 0) if pt.get("bid_qty") is not None else None
                ask_qty_val = _to_int(pt.get("ask_qty"), 0) if pt.get("ask_qty") is not None else None

                recv_raw = pt.get("received_at")
                if recv_raw and isinstance(recv_raw, str):
                    try:
                        recv_dt = pd.to_datetime(recv_raw).to_pydatetime()
                        recv_dt = recv_dt.astimezone(IST) if recv_dt.tzinfo else recv_dt.replace(tzinfo=IST)
                    except Exception:
                        recv_dt = now_ist
                elif isinstance(recv_raw, datetime):
                    recv_dt = recv_raw.astimezone(IST) if recv_raw.tzinfo else recv_raw.replace(tzinfo=IST)
                else:
                    recv_dt = now_ist

                records.append({
                    "instrument_key": str(inst_key),
                    "symbol": str(symbol),
                    "timestamp": dt,
                    "trade_date": trade_date,
                    "interval": interval,
                    "open": open_val,
                    "high": high_val,
                    "low": low_val,
                    "close": close_val,
                    "volume": volume_val,
                    "ltp": ltp_val,
                    "ltq": ltq_val,
                    "cp": cp_val,
                    "oi": oi_val,
                    "atp": atp_val,
                    "vtt": vtt_val,
                    "iv": iv_val,
                    "best_bid": best_bid_val,
                    "best_ask": best_ask_val,
                    "bid_qty": bid_qty_val,
                    "ask_qty": ask_qty_val,
                    "received_at": recv_dt
                })

        if not records:
            return 0

        df = pd.DataFrame(records)

        with self._lock:
            try:
                self.conn.register("tmp_batch_chart_insert", df)
                self.conn.execute("""
                    INSERT INTO live_chart_data (
                        instrument_key, symbol, timestamp, trade_date, interval,
                        open, high, low, close, volume, ltp, ltq, cp, oi, atp,
                        vtt, iv, best_bid, best_ask, bid_qty, ask_qty, received_at
                    )
                    SELECT 
                        instrument_key, symbol, timestamp, trade_date, interval,
                        open, high, low, close, volume, ltp, ltq, cp, oi, atp,
                        vtt, iv, best_bid, best_ask, bid_qty, ask_qty, received_at
                    FROM tmp_batch_chart_insert
                    ON CONFLICT (instrument_key, timestamp, interval) DO UPDATE SET
                        open = EXCLUDED.open,
                        high = EXCLUDED.high,
                        low = EXCLUDED.low,
                        close = EXCLUDED.close,
                        volume = EXCLUDED.volume,
                        ltp = EXCLUDED.ltp,
                        ltq = EXCLUDED.ltq,
                        cp = EXCLUDED.cp,
                        oi = EXCLUDED.oi,
                        atp = EXCLUDED.atp,
                        vtt = EXCLUDED.vtt,
                        iv = EXCLUDED.iv,
                        best_bid = EXCLUDED.best_bid,
                        best_ask = EXCLUDED.best_ask,
                        bid_qty = EXCLUDED.bid_qty,
                        ask_qty = EXCLUDED.ask_qty,
                        received_at = EXCLUDED.received_at;
                """)
                self.conn.unregister("tmp_batch_chart_insert")
            except Exception as e:
                import logging
                logging.error(f"Error in batch_insert_multi_instrument_chart_data: {e}")
                return 0

        self.maybe_purge_periodic()
        return len(records)

    def insert_market_depth(self, instrument_key: str, symbol: str, depth_record: Dict[str, Any]) -> bool:
        """
        Upsert a 30-level market depth snapshot for an instrument into DuckDB.
        """
        if not depth_record or self.read_only:
            return False

        now_ist = datetime.now(IST)
        ts_raw = depth_record.get("timestamp") or now_ist

        if isinstance(ts_raw, (int, float)) or (isinstance(ts_raw, str) and str(ts_raw).isdigit()):
            num_ts = float(ts_raw)
            if num_ts > 10**11:
                dt = datetime.fromtimestamp(num_ts / 1000, tz=timezone.utc).astimezone(IST)
            elif num_ts > 10**8:
                dt = datetime.fromtimestamp(num_ts, tz=timezone.utc).astimezone(IST)
            else:
                dt = now_ist
        elif isinstance(ts_raw, datetime):
            dt = ts_raw.astimezone(IST) if ts_raw.tzinfo else ts_raw.replace(tzinfo=IST)
        else:
            try:
                dt = pd.to_datetime(ts_raw).to_pydatetime()
                dt = dt.astimezone(IST) if dt.tzinfo else dt.replace(tzinfo=IST)
            except Exception:
                dt = now_ist

        trade_date = dt.date()
        recv_dt = now_ist

        # Extract quotes and metrics
        bids = depth_record.get("bids", [])
        asks = depth_record.get("asks", [])
        bids_json = json.dumps(bids) if bids else "[]"
        asks_json = json.dumps(asks) if asks else "[]"

        ltp = float(depth_record.get("ltp", 0.0) or 0.0)
        ltq = int(float(depth_record.get("ltq", 0) or 0))
        cp = float(depth_record.get("cp", 0.0) or 0.0)
        vtt = int(float(depth_record.get("vtt", 0) or 0))
        oi = int(float(depth_record.get("oi", 0) or 0))
        atp = float(depth_record.get("atp", 0.0) or 0.0)
        iv = float(depth_record.get("iv", 0.0) or 0.0)
        best_bid = float(depth_record.get("best_bid", 0.0) or 0.0)
        best_ask = float(depth_record.get("best_ask", 0.0) or 0.0)
        spread = float(depth_record.get("spread", 0.0) or 0.0)
        spread_pct = float(depth_record.get("spread_pct", 0.0) or 0.0)
        total_buy_qty = int(float(depth_record.get("total_buy_qty", 0) or 0))
        total_sell_qty = int(float(depth_record.get("total_sell_qty", 0) or 0))

        row_df = pd.DataFrame([{
            "instrument_key": str(instrument_key),
            "symbol": str(symbol),
            "timestamp": dt,
            "trade_date": trade_date,
            "received_at": recv_dt,
            "ltp": ltp,
            "ltq": ltq,
            "cp": cp,
            "vtt": vtt,
            "oi": oi,
            "atp": atp,
            "iv": iv,
            "best_bid": best_bid,
            "best_ask": best_ask,
            "spread": spread,
            "spread_pct": spread_pct,
            "total_buy_qty": total_buy_qty,
            "total_sell_qty": total_sell_qty,
            "bids_json": bids_json,
            "asks_json": asks_json
        }])

        with self._lock:
            try:
                self.conn.register("tmp_depth_insert", row_df)
                self.conn.execute("""
                    INSERT INTO live_market_depth (
                        instrument_key, symbol, timestamp, trade_date, received_at,
                        ltp, ltq, cp, vtt, oi, atp, iv, best_bid, best_ask,
                        spread, spread_pct, total_buy_qty, total_sell_qty, bids_json, asks_json
                    )
                    SELECT 
                        instrument_key, symbol, timestamp, trade_date, received_at,
                        ltp, ltq, cp, vtt, oi, atp, iv, best_bid, best_ask,
                        spread, spread_pct, total_buy_qty, total_sell_qty, bids_json, asks_json
                    FROM tmp_depth_insert
                    ON CONFLICT (instrument_key, timestamp) DO UPDATE SET
                        ltp = EXCLUDED.ltp,
                        ltq = EXCLUDED.ltq,
                        cp = EXCLUDED.cp,
                        vtt = EXCLUDED.vtt,
                        oi = EXCLUDED.oi,
                        atp = EXCLUDED.atp,
                        iv = EXCLUDED.iv,
                        best_bid = EXCLUDED.best_bid,
                        best_ask = EXCLUDED.best_ask,
                        spread = EXCLUDED.spread,
                        spread_pct = EXCLUDED.spread_pct,
                        total_buy_qty = EXCLUDED.total_buy_qty,
                        total_sell_qty = EXCLUDED.total_sell_qty,
                        bids_json = EXCLUDED.bids_json,
                        asks_json = EXCLUDED.asks_json,
                        received_at = EXCLUDED.received_at;
                """)
                self.conn.unregister("tmp_depth_insert")
            except Exception as e:
                import logging
                logging.error(f"Error inserting market depth into DuckDB: {e}")
                return False

        self.maybe_purge_periodic()
        return True

    def query_live_candles(
        self,
        instrument_key: str,
        timeframe: str = "1m",
        start_time: Optional[Union[datetime, str]] = None,
        end_time: Optional[Union[datetime, str]] = None,
        limit: Optional[int] = 2000,
        only_today: bool = True
    ) -> pd.DataFrame:
        """
        Query live candles from DuckDB for today with dynamic SQL resampling.
        Strictly filters to current day when only_today=True.
        """
        with self._lock:
            where_clauses = ["instrument_key = ?"]
            params = [instrument_key]

            if only_today and not start_time:
                today_start = datetime.now(IST).replace(hour=0, minute=0, second=0, microsecond=0)
                where_clauses.append("timestamp >= ?")
                params.append(today_start)
            elif start_time:
                where_clauses.append("timestamp >= ?")
                params.append(start_time)

            if end_time:
                where_clauses.append("timestamp <= ?")
                params.append(end_time)

            where_str = " AND ".join(where_clauses)

            tf_norm = timeframe.lower()
            if tf_norm in ["1m", "1min", "i1"]:
                sql = f"""
                    SELECT timestamp, open, high, low, close, volume, oi, ltp, received_at
                    FROM live_chart_data
                    WHERE {where_str}
                    ORDER BY timestamp ASC
                """
                if limit and limit > 0:
                    sql += f" LIMIT {limit}"
                df = self.conn.execute(sql, params).df()
            else:
                # First check if candles exist for this specific timeframe interval directly
                direct_sql = f"""
                    SELECT timestamp, open, high, low, close, volume, oi, ltp, received_at
                    FROM live_chart_data
                    WHERE {where_str} AND interval = ?
                    ORDER BY timestamp ASC
                """
                if limit and limit > 0:
                    direct_sql += f" LIMIT {limit}"
                df = self.conn.execute(direct_sql, params + [timeframe]).df()

                if df.empty:
                    # Multi-timeframe SQL bucket aggregation from 1m ticks
                    tf_map = {
                        "3m": "time_bucket(INTERVAL '3 minutes', timestamp)",
                        "5m": "time_bucket(INTERVAL '5 minutes', timestamp)",
                        "10m": "time_bucket(INTERVAL '10 minutes', timestamp)",
                        "15m": "time_bucket(INTERVAL '15 minutes', timestamp)",
                        "30m": "time_bucket(INTERVAL '30 minutes', timestamp)",
                        "1h": "date_trunc('hour', timestamp)",
                        "1d": "date_trunc('day', timestamp)"
                    }
                    bucket_expr = tf_map.get(tf_norm, "time_bucket(INTERVAL '5 minutes', timestamp)")

                    sql = f"""
                        SELECT 
                            {bucket_expr} AS timestamp,
                            first(open ORDER BY timestamp ASC) AS open,
                            max(high) AS high,
                            min(low) AS low,
                            last(close ORDER BY timestamp ASC) AS close,
                            sum(volume) AS volume,
                            last(oi ORDER BY timestamp ASC) AS oi,
                            last(ltp ORDER BY timestamp ASC) AS ltp,
                            last(received_at ORDER BY timestamp ASC) AS received_at
                        FROM live_chart_data
                        WHERE {where_str}
                        GROUP BY 1
                        ORDER BY timestamp ASC
                    """
                    if limit and limit > 0:
                        sql += f" LIMIT {limit}"
                    df = self.conn.execute(sql, params).df()

            if not df.empty and "timestamp" in df.columns:
                df["timestamp"] = pd.to_datetime(df["timestamp"])
                if df["timestamp"].dt.tz is None:
                    df["timestamp"] = df["timestamp"].dt.tz_localize("Asia/Kolkata")
                else:
                    df["timestamp"] = df["timestamp"].dt.tz_convert("Asia/Kolkata")

            return df

    def upsert_live_candle(
        self,
        instrument_key: str,
        symbol: str,
        candle: Dict[str, Any],
        timeframe: str = "1m"
    ) -> bool:
        """
        Upsert a real-time live candle for a specific timeframe into live_chart_data table.
        """
        if self.read_only or not candle:
            return False

        now_ist = datetime.now(IST)
        t_val = candle.get("time")
        if isinstance(t_val, (int, float)):
            num_ts = float(t_val)
            if num_ts > 10**11:
                dt = datetime.fromtimestamp(num_ts / 1000, tz=timezone.utc).astimezone(IST)
            elif num_ts > 10**8:
                dt = datetime.fromtimestamp(num_ts, tz=timezone.utc).astimezone(IST)
            else:
                dt = now_ist
        elif isinstance(t_val, datetime):
            dt = t_val.astimezone(IST) if t_val.tzinfo else t_val.replace(tzinfo=IST)
        else:
            dt = now_ist

        trade_date = dt.date()
        open_val = float(candle.get("open", 0.0) or 0.0)
        high_val = float(candle.get("high", open_val) or open_val)
        low_val = float(candle.get("low", open_val) or open_val)
        close_val = float(candle.get("close", open_val) or open_val)
        volume_val = float(candle.get("volume", 0.0) or 0.0)
        ltp_val = float(candle.get("ltp", close_val) or close_val)
        interval = str(timeframe)

        row_df = pd.DataFrame([{
            "instrument_key": str(instrument_key),
            "symbol": str(symbol),
            "timestamp": dt,
            "trade_date": trade_date,
            "interval": interval,
            "open": open_val,
            "high": high_val,
            "low": low_val,
            "close": close_val,
            "volume": volume_val,
            "ltp": ltp_val,
            "ltq": 0,
            "cp": 0.0,
            "oi": 0,
            "atp": 0.0,
            "vtt": 0,
            "iv": 0.0,
            "best_bid": None,
            "best_ask": None,
            "bid_qty": None,
            "ask_qty": None,
            "received_at": now_ist
        }])

        with self._lock:
            try:
                self.conn.register("tmp_candle_upsert", row_df)
                self.conn.execute("""
                    INSERT INTO live_chart_data (
                        instrument_key, symbol, timestamp, trade_date, interval,
                        open, high, low, close, volume, ltp, ltq, cp, oi, atp, vtt, iv,
                        best_bid, best_ask, bid_qty, ask_qty, received_at
                    )
                    SELECT 
                        instrument_key, symbol, timestamp, trade_date, interval,
                        open, high, low, close, volume, ltp, ltq, cp, oi, atp, vtt, iv,
                        best_bid, best_ask, bid_qty, ask_qty, received_at
                    FROM tmp_candle_upsert
                    ON CONFLICT (instrument_key, timestamp, interval) DO UPDATE SET
                        high = GREATEST(live_chart_data.high, EXCLUDED.high),
                        low = LEAST(live_chart_data.low, EXCLUDED.low),
                        close = EXCLUDED.close,
                        volume = EXCLUDED.volume,
                        ltp = EXCLUDED.ltp,
                        received_at = EXCLUDED.received_at;
                """)
                self.conn.unregister("tmp_candle_upsert")
                return True
            except Exception as e:
                import logging
                logging.error(f"Error upserting live candle into DuckDB: {e}")
                return False

    def get_latest_market_depth(self, instrument_key: str) -> Optional[Dict[str, Any]]:
        """
        Get latest 30-level market depth record for an instrument.
        """
        with self._lock:
            res = self.conn.execute("""
                SELECT 
                    instrument_key, symbol, timestamp, trade_date, received_at,
                    ltp, ltq, cp, vtt, oi, atp, iv, best_bid, best_ask,
                    spread, spread_pct, total_buy_qty, total_sell_qty,
                    bids_json, asks_json
                FROM live_market_depth
                WHERE instrument_key = ?
                ORDER BY timestamp DESC
                LIMIT 1
            """, [instrument_key]).fetchone()

            if not res:
                return None

            bids = json.loads(res[18]) if res[18] else []
            asks = json.loads(res[19]) if res[19] else []

            return {
                "instrument_key": res[0],
                "symbol": res[1],
                "timestamp": res[2],
                "trade_date": str(res[3]),
                "received_at": res[4],
                "ltp": res[5],
                "ltq": res[6],
                "cp": res[7],
                "vtt": res[8],
                "oi": res[9],
                "atp": res[10],
                "iv": res[11],
                "best_bid": res[12],
                "best_ask": res[13],
                "spread": res[14],
                "spread_pct": res[15],
                "total_buy_qty": res[16],
                "total_sell_qty": res[17],
                "bids": bids,
                "asks": asks
            }

    def get_database_stats(self) -> Dict[str, Any]:
        """Return diagnostic statistics on current database size and date coverage"""
        with self._lock:
            chart_cnt = self.conn.execute("SELECT COUNT(*) FROM live_chart_data").fetchone()[0]
            depth_cnt = self.conn.execute("SELECT COUNT(*) FROM live_market_depth").fetchone()[0]
            chart_dates = [str(r[0]) for r in self.conn.execute("SELECT DISTINCT trade_date FROM live_chart_data ORDER BY trade_date ASC").fetchall()]
            depth_dates = [str(r[0]) for r in self.conn.execute("SELECT DISTINCT trade_date FROM live_market_depth ORDER BY trade_date ASC").fetchall()]

            return {
                "total_live_chart_rows": chart_cnt,
                "total_market_depth_rows": depth_cnt,
                "chart_dates_present": chart_dates,
                "depth_dates_present": depth_dates,
                "db_path": self.db_path
            }

    @property
    def lock(self):
        """Thread safety lock accessor"""
        return self._lock

    def get_record_count(self, table_name: str = "live_chart_data") -> int:
        """Return the current total row count in the specified table"""
        safe_tables = {"live_chart_data", "live_market_depth"}
        target_table = table_name.strip().lower()
        if target_table not in safe_tables:
            target_table = "live_chart_data"
            
        with self._lock:
            try:
                count = self.conn.execute(f"SELECT COUNT(*) FROM {target_table}").fetchone()[0]
                return int(count)
            except Exception:
                return 0

    def close(self):
        """Close database connection cleanly"""
        with self._lock:
            try:
                self.conn.close()
            except Exception:
                pass

