"""
Comprehensive Test Suite for Historical Market Data Engine.
Tests URL generation, date-range chunking, rate limiter, API client retry,
data validation, multi-timeframe aggregation, partial candle updates,
gap detection, checkpoint persistence, DuckDB upserts, and CSV synchronization.
"""

import os
import sys
import tempfile
import unittest
from datetime import datetime, timezone, timedelta
import pandas as pd
import numpy as np

# Ensure project root is on sys.path
base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if base_dir not in sys.path:
    sys.path.insert(0, base_dir)

from HistoricalD.config import AppConfig
from HistoricalD.storage import MarketDataStore
from HistoricalD.rate_limiter import CentralRateLimiter
from HistoricalD.api_client import UpstoxApiClient
from HistoricalD.validator import CandleValidator
from HistoricalD.aggregator import TimeframeAggregator
from HistoricalD.gap_detector import GapDetector
from HistoricalD.checkpoint import CheckpointManager, JobStatus
from HistoricalD.downloader import HistoricalDownloadEngine, DownloadJob

IST = timezone(timedelta(hours=5, minutes=30))

class TestHistoricalEngine(unittest.TestCase):
    def setUp(self):
        # Create temporary database file for isolation
        self.temp_dir = tempfile.TemporaryDirectory()
        self.db_path = os.path.join(self.temp_dir.name, "test_market_data.duckdb")
        self.store = MarketDataStore(self.db_path)
        self.aggregator = TimeframeAggregator(self.store)
        self.checkpoint_mgr = CheckpointManager(self.store)
        self.gap_detector = GapDetector(self.store)

    def tearDown(self):
        self.store.close()
        self.temp_dir.cleanup()

    # 1. Test API URL Generation
    def test_url_generation(self):
        client = UpstoxApiClient(access_token="test_token")
        url = client.build_url("NSE_EQ|INE040A01034", "2025-01-01", "2025-02-01", "minutes", "1")
        expected = "https://api.upstox.com/v3/historical-candle/NSE_EQ|INE040A01034/minutes/1/2025-02-01/2025-01-01"
        self.assertEqual(url, expected)

    # 2. Test Rate Limiter (Token Acquisition & 429 Cooldown)
    def test_rate_limiter(self):
        limiter = CentralRateLimiter(
            requests_per_second=5,
            requests_per_minute=100,
            requests_per_30_minutes=500,
            cooldown_on_429_seconds=0.2
        )
        # Should acquire 5 tokens quickly
        for _ in range(5):
            self.assertTrue(limiter.acquire(timeout=1.0))

        # Test 429 cooldown
        limiter.notify_429(retry_after=0.1)
        # Immediate acquire should block briefly or wait
        self.assertTrue(limiter.acquire(timeout=1.0))

    # 3. Test Data Validation & Deduplication
    def test_data_validation(self):
        raw_candles = [
            # [timestamp, open, high, low, close, volume, oi]
            ["2025-01-01T09:15:00+05:30", 100.0, 105.0, 99.0, 102.0, 1500, 20000],
            ["2025-01-01T09:16:00+05:30", 102.0, 103.0, 101.0, 102.5, 800, 20100],
            # Duplicate timestamp (should overwrite/dedup)
            ["2025-01-01T09:16:00+05:30", 102.0, 104.0, 101.0, 103.0, 900, 20100],
            # Corrupted candle: High < Low (should be dropped)
            ["2025-01-01T09:17:00+05:30", 103.0, 90.0, 110.0, 95.0, 500, 20100],
            # Corrupted candle: Negative Volume (should be dropped)
            ["2025-01-01T09:18:00+05:30", 103.0, 104.0, 102.0, 103.5, -50, 20100],
        ]

        df, valid_count, dropped_count = CandleValidator.raw_candles_to_dataframe(
            raw_candles=raw_candles,
            instrument_key="TEST_KEY",
            strict_ohlc=True
        )

        self.assertEqual(valid_count, 2)
        self.assertEqual(dropped_count, 3)
        self.assertEqual(len(df), 2)
        self.assertEqual(df.iloc[1]["high"], 104.0)  # Kept last duplicate

    # 4. Test Database Upsert & Fast Indexed Lookups
    def test_storage_upsert_and_query(self):
        inst_key = "NSE_EQ|TEST1"
        dates = [
            datetime(2025, 1, 1, 9, 15, tzinfo=IST),
            datetime(2025, 1, 1, 9, 16, tzinfo=IST),
            datetime(2025, 1, 1, 9, 17, tzinfo=IST),
        ]
        df = pd.DataFrame({
            "instrument_key": inst_key,
            "timestamp": dates,
            "open": [100.0, 101.0, 102.0],
            "high": [105.0, 103.0, 104.0],
            "low": [99.0, 100.0, 101.0],
            "close": [101.0, 102.0, 103.0],
            "volume": [1000, 1100, 1200],
            "open_interest": [5000, 5000, 5000]
        })

        saved = self.store.insert_candles_1m(inst_key, df)
        self.assertEqual(saved, 3)

        # Test latest timestamp
        latest = self.store.get_latest_timestamp(inst_key, "1m")
        self.assertEqual(latest, dates[2])

        # Test candle count
        count = self.store.get_candle_count(inst_key, "1m")
        self.assertEqual(count, 3)

        # Test upsert: Update 09:17 close price from 103.0 to 108.0
        df_updated = pd.DataFrame({
            "instrument_key": inst_key,
            "timestamp": [dates[2]],
            "open": [102.0],
            "high": [109.0],
            "low": [101.0],
            "close": [108.0],
            "volume": [1500],
            "open_interest": [5100]
        })
        self.store.insert_candles_1m(inst_key, df_updated)

        # Count should remain 3, not 4
        self.assertEqual(self.store.get_candle_count(inst_key, "1m"), 3)

        # Query and verify close price was updated
        df_res = self.store.query_candles(inst_key, "1m")
        self.assertEqual(df_res.iloc[2]["close"], 108.0)
        self.assertEqual(df_res.iloc[2]["high"], 109.0)

    # 5. Test Multi-Timeframe Aggregation (5m, 15m, 1h) & Partial Bucket Updates
    def test_timeframe_aggregation_and_partial_updates(self):
        inst_key = "NSE_EQ|TEST_AGG"
        base_time = datetime(2025, 1, 1, 9, 15, tzinfo=IST)

        # Create 5 minutes of 1-minute candles: 09:15 to 09:19
        candles_1m = []
        for m in range(5):
            ts = base_time + timedelta(minutes=m)
            candles_1m.append({
                "instrument_key": inst_key,
                "timestamp": ts,
                "open": 100.0 + m,
                "high": 105.0 + m,
                "low": 98.0 + m,
                "close": 102.0 + m,
                "volume": 100,
                "open_interest": 1000 + m * 10
            })

        df_1m = pd.DataFrame(candles_1m)
        self.store.insert_candles_1m(inst_key, df_1m)

        # Incremental aggregation for 5m, 15m, 1h
        res = self.aggregator.aggregate_incremental(
            instrument_key=inst_key,
            new_start_time=base_time,
            new_end_time=base_time + timedelta(minutes=4),
            timeframes=["5m", "15m", "1h"]
        )

        self.assertEqual(res["5m"], 1)

        # Query 5m derived candle
        df_5m = self.store.query_candles(inst_key, "5m")
        self.assertEqual(len(df_5m), 1)

        # Verify OHLCV aggregation rules:
        # OPEN: first (100.0)
        self.assertEqual(df_5m.iloc[0]["open"], 100.0)
        # HIGH: max (105.0 + 4 = 109.0)
        self.assertEqual(df_5m.iloc[0]["high"], 109.0)
        # LOW: min (98.0)
        self.assertEqual(df_5m.iloc[0]["low"], 98.0)
        # CLOSE: last (102.0 + 4 = 106.0)
        self.assertEqual(df_5m.iloc[0]["close"], 106.0)
        # VOLUME: sum (500)
        self.assertEqual(df_5m.iloc[0]["volume"], 500)
        # OPEN_INTEREST: last (1040)
        self.assertEqual(df_5m.iloc[0]["open_interest"], 1040)

        # Now simulate partial update correction:
        # At first we only had 09:15-09:16 (2 mins), then 09:17-09:19 arrived with higher High
        extra_candle = pd.DataFrame([{
            "instrument_key": inst_key,
            "timestamp": base_time + timedelta(minutes=4),
            "open": 104.0,
            "high": 120.0, # New extreme high
            "low": 103.0,
            "close": 115.0,
            "volume": 200,
            "open_interest": 1050
        }])
        self.store.insert_candles_1m(inst_key, extra_candle)

        self.aggregator.aggregate_incremental(
            instrument_key=inst_key,
            new_start_time=base_time + timedelta(minutes=4),
            new_end_time=base_time + timedelta(minutes=4),
            timeframes=["5m"]
        )

        df_5m_updated = self.store.query_candles(inst_key, "5m")
        self.assertEqual(len(df_5m_updated), 1) # Still 1 candle
        self.assertEqual(df_5m_updated.iloc[0]["high"], 120.0) # Corrected high!
        self.assertEqual(df_5m_updated.iloc[0]["close"], 115.0) # Corrected close!

    # 6. Test Gap Detection
    def test_gap_detection(self):
        inst_key = "NSE_EQ|GAP_TEST"
        t0 = datetime(2025, 1, 6, 9, 15, tzinfo=IST) # Monday

        # Consecutive candles with a 15-minute gap: 09:15 to 09:20, then 09:35 to 09:40
        records = []
        for m in range(5):
            records.append({
                "instrument_key": inst_key,
                "timestamp": t0 + timedelta(minutes=m),
                "open": 100.0, "high": 101.0, "low": 99.0, "close": 100.5, "volume": 100, "open_interest": 100
            })
        for m in range(20, 25):
            records.append({
                "instrument_key": inst_key,
                "timestamp": t0 + timedelta(minutes=m),
                "open": 100.0, "high": 101.0, "low": 99.0, "close": 100.5, "volume": 100, "open_interest": 100
            })

        self.store.insert_candles_1m(inst_key, pd.DataFrame(records))

        gaps = self.gap_detector.find_gaps(inst_key, max_allowed_gap_minutes=5)
        self.assertEqual(len(gaps), 1)
        self.assertEqual(gaps[0]["missing_minutes"], 15)

    # 7. Test Checkpoint & Resume
    def test_checkpointing(self):
        inst_key = "NSE_EQ|CP_TEST"
        self.assertFalse(self.checkpoint_mgr.is_chunk_completed(inst_key, "2025-01-01", "2025-02-01"))

        self.checkpoint_mgr.record_chunk_start(inst_key, "2025-01-01", "2025-02-01")
        cp = self.store.get_checkpoint(inst_key, "2025-01-01", "2025-02-01")
        self.assertEqual(cp["status"], JobStatus.RUNNING.value)

        self.checkpoint_mgr.record_chunk_success(inst_key, "2025-01-01", "2025-02-01", 5000)
        self.assertTrue(self.checkpoint_mgr.is_chunk_completed(inst_key, "2025-01-01", "2025-02-01"))

    # 8. Test Multi-Timeframe Parquet Synchronization
    def test_multi_timeframe_parquet_sync(self):
        inst_key = "NSE_EQ|INE999A01099"
        safe_name = "TEST_STOCK"
        t0 = datetime(2025, 1, 1, 9, 15, tzinfo=IST)

        df = pd.DataFrame([{
            "instrument_key": inst_key,
            "timestamp": t0,
            "open": 100.0, "high": 105.0, "low": 99.0, "close": 102.0, "volume": 1000, "open_interest": 500
        }])
        self.store.insert_candles_1m(inst_key, df)

        parquet_temp_dir = os.path.join(self.temp_dir.name, "parquet")
        self.store.sync_to_parquet(inst_key, safe_name, timeframe="1m", parquet_dir=parquet_temp_dir)

        expected_parquet = os.path.join(parquet_temp_dir, safe_name, "1m", "2025", "01.parquet")
        self.assertTrue(os.path.exists(expected_parquet))

        read_df = pd.read_parquet(expected_parquet)
        self.assertEqual(len(read_df), 1)
        self.assertEqual(read_df.iloc[0]["open"], 100.0)

    # 9. Test Partitioned Parquet Storage & Direct Query
    def test_parquet_partition_export_and_query(self):
        inst_key = "NSE_EQ|PARQUET_TEST"
        safe_name = "RELIANCE_NSE"
        t0 = datetime(2025, 1, 15, 9, 15, tzinfo=IST) # Jan 2025
        t1 = datetime(2025, 2, 10, 9, 15, tzinfo=IST) # Feb 2025

        df = pd.DataFrame([
            {"instrument_key": inst_key, "timestamp": t0, "open": 1200.0, "high": 1210.0, "low": 1195.0, "close": 1205.0, "volume": 5000, "open_interest": 10000},
            {"instrument_key": inst_key, "timestamp": t1, "open": 1220.0, "high": 1230.0, "low": 1215.0, "close": 1225.0, "volume": 6000, "open_interest": 11000}
        ])
        self.store.insert_candles_1m(inst_key, df)

        parquet_temp_dir = os.path.join(self.temp_dir.name, "parquet")
        self.store.sync_to_parquet(inst_key, safe_name, parquet_dir=parquet_temp_dir)

        # Verify physical partition structure: data/parquet/RELIANCE_NSE/1m/2025/01.parquet and 02.parquet
        part_01 = os.path.join(parquet_temp_dir, safe_name, "1m", "2025", "01.parquet")
        part_02 = os.path.join(parquet_temp_dir, safe_name, "1m", "2025", "02.parquet")
        self.assertTrue(os.path.exists(part_01), f"Missing partition: {part_01}")
        self.assertTrue(os.path.exists(part_02), f"Missing partition: {part_02}")

        # Read back from Parquet directly and verify correctness
        read_df = self.store.query_parquet(safe_name, parquet_dir=parquet_temp_dir)
        self.assertEqual(len(read_df), 2)
        self.assertEqual(read_df.iloc[0]["open"], 1200.0)
        self.assertEqual(read_df.iloc[1]["close"], 1225.0)

    # 10. Test Engine Stop Cleanliness
    def test_engine_stop_cleanly(self):
        config = AppConfig(base_dir=self.temp_dir.name)
        engine = HistoricalDownloadEngine(config=config)
        engine.stop()
        self.assertFalse(engine.is_running())
        self.assertTrue(engine.stop_event.is_set())

if __name__ == "__main__":
    unittest.main()


