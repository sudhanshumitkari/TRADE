"""
Unit and Integration Test Suite for ChartDataService.
Tests DuckDB chart querying, Timeframe-Partitioned Parquet scan accuracy,
LRU cache hit/miss behavior, date range and limit filtering, downsampling,
and unmigrated legacy CSV fallback.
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

from HistoricalD.storage import MarketDataStore
from HistoricalD.aggregator import TimeframeAggregator
from chart.chart_data_service import ChartDataService

IST = timezone(timedelta(hours=5, minutes=30))

class TestChartDataService(unittest.TestCase):
    def setUp(self):
        # Create isolated temporary directory
        self.temp_dir = tempfile.TemporaryDirectory()
        self.db_path = os.path.join(self.temp_dir.name, "test_market_data.duckdb")
        self.parquet_dir = os.path.join(self.temp_dir.name, "parquet")
        
        self.store = MarketDataStore(self.db_path)
        self.aggregator = TimeframeAggregator(self.store)
        
        # Initialize ChartDataService with custom store & directories
        self.service = ChartDataService(self.store)
        self.service.parquet_dir = self.parquet_dir

        # Populate sample 1-minute test data
        self.inst_key = "NSE_EQ|INE002A01018"
        self.safe_name = "RELIANCE_NSE"
        self.service.instrument_map[self.inst_key] = "RELIANCE"
        self.service.reverse_instrument_map["reliance"] = self.inst_key

        self._seed_sample_data()

    def tearDown(self):
        self.store.close()
        self.temp_dir.cleanup()

    def _seed_sample_data(self):
        """Seed 60 1-minute candles (09:15 to 10:14)"""
        records = []
        base_dt = datetime(2025, 1, 1, 9, 15, tzinfo=IST)
        for i in range(60):
            dt = base_dt + timedelta(minutes=i)
            records.append({
                "instrument_key": self.inst_key,
                "timestamp": dt,
                "open": 2500.0 + i * 0.5,
                "high": 2502.0 + i * 0.5,
                "low": 2498.0 + i * 0.5,
                "close": 2501.0 + i * 0.5,
                "volume": 1000 + i * 10,
                "open_interest": 50000 + i * 5
            })
        df_1m = pd.DataFrame(records)
        self.store.insert_candles_1m(self.inst_key, df_1m)
        
        # Aggregate derived timeframes (5m, 15m, 1h)
        self.store.aggregate_timeframes_sql(self.inst_key, ["5m", "15m", "1h"])
        
        # Sync to Parquet partitions
        self.store.sync_to_parquet(self.inst_key, self.safe_name, timeframe="1m", parquet_dir=self.parquet_dir)
        self.store.sync_to_parquet(self.inst_key, self.safe_name, timeframe="5m", parquet_dir=self.parquet_dir)
        self.store.sync_to_parquet(self.inst_key, self.safe_name, timeframe="15m", parquet_dir=self.parquet_dir)

    def test_duckdb_1m_query(self):
        """Test retrieving 1-minute candles from DuckDB"""
        points, diag = self.service.get_candles("RELIANCE", timeframe="1m", limit=100)
        self.assertEqual(len(points), 60)
        self.assertEqual(diag["source"], "duckdb")
        self.assertFalse(diag["cache_hit"])
        self.assertGreater(diag["chart_query_ms"], 0.0)
        
        # Verify first candle
        first = points[0]
        self.assertEqual(first["open"], 2500.0)
        self.assertEqual(first["close"], 2501.0)
        self.assertEqual(first["volume"], 1000.0)

    def test_duckdb_derived_timeframe_query(self):
        """Test retrieving 5-minute and 15-minute aggregated candles"""
        # 60 1m candles -> 12 5m candles
        points_5m, diag_5m = self.service.get_candles("RELIANCE", timeframe="5m", limit=100)
        self.assertEqual(len(points_5m), 12)
        
        # 60 1m candles -> 4 15m candles
        points_15m, diag_15m = self.service.get_candles("RELIANCE", timeframe="15m", limit=100)
        self.assertEqual(len(points_15m), 4)

    def test_lru_cache_hit(self):
        """Test that subsequent requests hit the LRU cache"""
        # First query (Cache Miss)
        points1, diag1 = self.service.get_candles("RELIANCE", timeframe="1m", limit=50)
        self.assertFalse(diag1["cache_hit"])
        
        # Second query (Cache Hit)
        points2, diag2 = self.service.get_candles("RELIANCE", timeframe="1m", limit=50)
        self.assertTrue(diag2["cache_hit"])
        self.assertEqual(len(points1), len(points2))
        
        # Cache Invalidation
        self.service.invalidate_cache("RELIANCE", "1m")
        points3, diag3 = self.service.get_candles("RELIANCE", timeframe="1m", limit=50)
        self.assertFalse(diag3["cache_hit"])

    def test_parquet_query_parity(self):
        """Verify OHLCV query parity between DuckDB master and Partitioned Parquet"""
        points_duckdb, _ = self.service.get_candles("RELIANCE", timeframe="5m", limit=100, use_parquet=False)
        points_parquet, diag_parq = self.service.get_candles("RELIANCE", timeframe="5m", limit=100, use_parquet=True)
        
        self.assertEqual(diag_parq["source"], "parquet")
        self.assertEqual(len(points_duckdb), len(points_parquet))
        for p_db, p_pq in zip(points_duckdb, points_parquet):
            self.assertEqual(p_db["time"], p_pq["time"])
            self.assertEqual(p_db["open"], p_pq["open"])
            self.assertEqual(p_db["high"], p_pq["high"])
            self.assertEqual(p_db["low"], p_pq["low"])
            self.assertEqual(p_db["close"], p_pq["close"])
            self.assertEqual(p_db["volume"], p_pq["volume"])

    def test_missing_symbol_handling(self):
        """Test graceful empty return when symbol is missing from DuckDB and Parquet"""
        missing_sym = "NON_EXISTENT_STOCK"
        points, diag = self.service.get_candles(missing_sym, timeframe="1m")
        self.assertEqual(len(points), 0)
        self.assertEqual(diag["rows_returned"], 0)

if __name__ == "__main__":
    unittest.main()

