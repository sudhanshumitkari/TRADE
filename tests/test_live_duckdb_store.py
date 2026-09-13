"""
Unit Tests for LiveDuckDBStore (Live Chart Data & 30-Level Market Depth with 2-Day Retention).
"""

import os
import sys
import tempfile
import unittest
from datetime import datetime, timezone, timedelta, date
import pandas as pd
import json

# Ensure project root is on sys.path
base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if base_dir not in sys.path:
    sys.path.insert(0, base_dir)

from upstox.live_duckdb_store import LiveDuckDBStore, IST


class TestLiveDuckDBStore(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.db_path = os.path.join(self.temp_dir.name, "test_live_market_data.duckdb")
        self.store = LiveDuckDBStore(self.db_path)
        self.inst_key = "NSE_EQ|INE002A01018"
        self.symbol = "RELIANCE"

    def tearDown(self):
        self.store.close()
        self.temp_dir.cleanup()

    def test_live_chart_data_insert_and_query(self):
        """Test inserting live chart data points and querying them back"""
        now = datetime.now(IST)
        data_points = []
        for i in range(10):
            ts = now - timedelta(minutes=10 - i)
            data_points.append({
                "timestamp": ts,
                "interval": "I1",
                "open": 2500.0 + i,
                "high": 2505.0 + i,
                "low": 2495.0 + i,
                "close": 2502.0 + i,
                "volume": 1000 + i * 50,
                "ltp": 2502.0 + i,
                "ltq": 10,
                "cp": 2490.0,
                "oi": 50000,
                "atp": 2501.0,
                "vtt": 10000,
                "iv": 18.5,
                "best_bid": 2501.5,
                "best_ask": 2502.5,
                "bid_qty": 500,
                "ask_qty": 600,
                "received_at": ts
            })

        inserted = self.store.insert_live_chart_data(self.inst_key, self.symbol, data_points)
        self.assertEqual(inserted, 10)

        # Query back 1m candles
        df_1m = self.store.query_live_candles(self.inst_key, timeframe="1m")
        self.assertEqual(len(df_1m), 10)
        self.assertEqual(df_1m.iloc[0]["open"], 2500.0)
        self.assertEqual(df_1m.iloc[-1]["close"], 2511.0)

    def test_market_depth_insert_and_query(self):
        """Test inserting full 30-level market depth snapshots and retrieving latest"""
        now = datetime.now(IST)
        bids = [{"price": 2500.0 - i * 0.5, "quantity": 100 * (i + 1), "orders": i + 1} for i in range(30)]
        asks = [{"price": 2501.0 + i * 0.5, "quantity": 120 * (i + 1), "orders": i + 1} for i in range(30)]

        depth_record = {
            "timestamp": now,
            "ltp": 2500.5,
            "ltq": 25,
            "cp": 2490.0,
            "vtt": 150000,
            "oi": 80000,
            "atp": 2498.5,
            "iv": 17.2,
            "best_bid": 2500.0,
            "best_ask": 2501.0,
            "spread": 1.0,
            "spread_pct": 0.04,
            "total_buy_qty": sum(b["quantity"] for b in bids),
            "total_sell_qty": sum(a["quantity"] for a in asks),
            "bids": bids,
            "asks": asks
        }

        success = self.store.insert_market_depth(self.inst_key, self.symbol, depth_record)
        self.assertTrue(success)

        latest_depth = self.store.get_latest_market_depth(self.inst_key)
        self.assertIsNotNone(latest_depth)
        self.assertEqual(latest_depth["ltp"], 2500.5)
        self.assertEqual(latest_depth["spread"], 1.0)
        self.assertEqual(len(latest_depth["bids"]), 30)
        self.assertEqual(len(latest_depth["asks"]), 30)
        self.assertEqual(latest_depth["bids"][0]["price"], 2500.0)
        self.assertEqual(latest_depth["asks"][0]["price"], 2501.0)

    def test_automatic_retention_purge_intraday_only(self):
        """
        Verify that data is strictly retained ONLY for Today (intraday only),
        and any data from yesterday (T-1) or older is automatically deleted.
        """
        today = datetime.now(IST).replace(hour=10, minute=0, second=0, microsecond=0)
        yesterday = today - timedelta(days=1)
        two_days_ago = today - timedelta(days=2)
        five_days_ago = today - timedelta(days=5)

        # Seed candles for today, yesterday, 2 days ago, and 5 days ago
        for dt_label, dt in [("today", today), ("yesterday", yesterday), ("2_days_ago", two_days_ago), ("5_days_ago", five_days_ago)]:
            data_points = [{
                "timestamp": dt + timedelta(minutes=m),
                "interval": "I1",
                "open": 2500.0,
                "high": 2505.0,
                "low": 2495.0,
                "close": 2502.0,
                "volume": 1000,
                "ltp": 2502.0,
                "received_at": dt + timedelta(minutes=m)
            } for m in range(5)]
            self.store.insert_live_chart_data(self.inst_key, self.symbol, data_points)

            # Insert corresponding market depth
            self.store.insert_market_depth(self.inst_key, self.symbol, {
                "timestamp": dt,
                "ltp": 2500.0,
                "best_bid": 2499.0,
                "best_ask": 2501.0,
                "bids": [{"price": 2499.0, "quantity": 100, "orders": 1}],
                "asks": [{"price": 2501.0, "quantity": 100, "orders": 1}]
            })

        # Before purge: verify 20 chart rows (4 days * 5) and 4 depth rows exist
        stats_before = self.store.get_database_stats()
        self.assertEqual(stats_before["total_live_chart_rows"], 20)
        self.assertEqual(stats_before["total_market_depth_rows"], 4)

        # Run purge with reference to today
        purge_res = self.store.purge_old_data(today.date())
        # Yesterday (5) + 2 days ago (5) + 5 days ago (5) = 15 rows deleted
        self.assertEqual(purge_res["deleted_chart_rows"], 15)
        # 3 depth rows deleted
        self.assertEqual(purge_res["deleted_depth_rows"], 3)

        # After purge: verify ONLY today remains (5 chart rows, 1 depth row)
        stats_after = self.store.get_database_stats()
        self.assertEqual(stats_after["total_live_chart_rows"], 5)
        self.assertEqual(stats_after["total_market_depth_rows"], 1)
        
        retained_dates = set(stats_after["chart_dates_present"])
        self.assertEqual(retained_dates, {today.date().isoformat()})

    def test_batch_insert_multi_instrument_chart_data(self):
        """Test high-performance batch insertion across multiple instruments"""
        now = datetime.now(IST)
        multi_data = {
            "NSE_EQ|INE002A01018": ("RELIANCE", [
                {"timestamp": now, "interval": "I1", "open": 2500.0, "high": 2510.0, "low": 2495.0, "close": 2505.0, "volume": 500}
            ]),
            "NSE_EQ|INE040A01034": ("HDFCBANK", [
                {"timestamp": now, "interval": "I1", "open": 1600.0, "high": 1605.0, "low": 1595.0, "close": 1602.0, "volume": 300}
            ]),
            "NSE_EQ|INE009A01021": ("INFY", [
                {"timestamp": now, "interval": "I1", "open": 1800.0, "high": 1810.0, "low": 1795.0, "close": 1808.0, "volume": 450}
            ])
        }

        total_inserted = self.store.batch_insert_multi_instrument_chart_data(multi_data)
        self.assertEqual(total_inserted, 3)

        # Query back INFY
        df_infy = self.store.query_live_candles("NSE_EQ|INE009A01021", timeframe="1m")
        self.assertEqual(len(df_infy), 1)
        self.assertEqual(df_infy.iloc[0]["close"], 1808.0)

    def test_sql_timeframe_resampling(self):
        """Test DuckDB-side time_bucket resampling for live candles"""
        base_time = datetime.now(IST).replace(hour=9, minute=15, second=0, microsecond=0)
        data_points = []
        for i in range(15):  # 15 minutes of 1m candles (09:15 to 09:29)
            dt = base_time + timedelta(minutes=i)
            data_points.append({
                "timestamp": dt,
                "interval": "I1",
                "open": 2500.0 + i,
                "high": 2502.0 + i,
                "low": 2498.0 + i,
                "close": 2501.0 + i,
                "volume": 100,
                "ltp": 2501.0 + i,
                "received_at": dt
            })

        self.store.insert_live_chart_data(self.inst_key, self.symbol, data_points)

        # Query 5m resampled candles: 15 1m candles -> 3 5m candles
        df_5m = self.store.query_live_candles(self.inst_key, timeframe="5m")
        self.assertEqual(len(df_5m), 3)
        self.assertEqual(df_5m.iloc[0]["volume"], 500)


if __name__ == "__main__":
    unittest.main()

