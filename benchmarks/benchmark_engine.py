"""
Benchmark Suite: Old Full-CSV Load/Rewrite vs New Incremental DuckDB Engine.
Measures:
- Latest Timestamp Lookup Time
- Storage & Ingestion Time
- Timeframe Aggregation Duration
- Peak Memory / Total Processing Time
"""

import os
import sys
import time
import tempfile
import tracemalloc
from datetime import datetime, timezone, timedelta
import pandas as pd
import numpy as np

# Ensure project root is on sys.path
base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if base_dir not in sys.path:
    sys.path.insert(0, base_dir)

from HistoricalD.storage import MarketDataStore
from HistoricalD.aggregator import TimeframeAggregator

IST = timezone(timedelta(hours=5, minutes=30))

def generate_mock_1m_dataset(num_days: int = 180) -> pd.DataFrame:
    """Generates realistic 1-minute historical candlestick dataset (e.g. 180 trading days ~ 67,500 candles)"""
    start_dt = datetime(2025, 1, 1, 9, 15, tzinfo=IST)
    records = []
    current_price = 1500.0

    candles_per_day = 375 # 09:15 to 15:30 is 375 minutes
    total_candles = num_days * candles_per_day

    cur_time = start_dt
    day_count = 0
    minute_in_day = 0

    for _ in range(total_candles):
        # Generate candle
        ret = np.random.normal(0.0001, 0.002)
        open_p = current_price
        close_p = open_p * (1 + ret)
        high_p = max(open_p, close_p) * (1 + abs(np.random.normal(0, 0.001)))
        low_p = min(open_p, close_p) * (1 - abs(np.random.normal(0, 0.001)))
        vol = int(np.random.exponential(5000) + 100)
        oi = 150000 + int(np.random.normal(0, 500))

        records.append({
            "timestamp": cur_time,
            "open": round(open_p, 2),
            "high": round(high_p, 2),
            "low": round(low_p, 2),
            "close": round(close_p, 2),
            "volume": vol,
            "open_interest": oi
        })
        current_price = close_p
        minute_in_day += 1

        if minute_in_day >= 375:
            # Advance to next day 09:15
            day_count += 1
            cur_time = (cur_time + timedelta(days=1)).replace(hour=9, minute=15)
            minute_in_day = 0
        else:
            cur_time += timedelta(minutes=1)

    return pd.DataFrame(records)

def run_benchmark():
    print("=" * 70)
    print("      BENCHMARK: OLD FULL-CSV REWRITE vs NEW INCREMENTAL ENGINE   ")
    print("=" * 70)

    # 1. Prepare existing dataset (67,500 1-min candles ~ 6 months)
    print("Generating baseline historical dataset (67,500 1-min candles)...")
    base_df = generate_mock_1m_dataset(num_days=180)
    
    # 2. Prepare new incoming batch (1 day = 375 new 1-min candles)
    print("Generating new incremental update batch (375 candles)...")
    new_df = generate_mock_1m_dataset(num_days=1)
    # Adjust timestamps to be contiguous
    last_ts = base_df["timestamp"].iloc[-1]
    new_df["timestamp"] = [last_ts + timedelta(minutes=i+1) for i in range(len(new_df))]

    with tempfile.TemporaryDirectory() as tmpdir:
        csv_path = os.path.join(tmpdir, "TEST_1m.csv")
        base_df.to_csv(csv_path, index=False)

        # ---------------------------------------------------------------------
        # BENCHMARK 1: OLD IMPLEMENTATION (Full CSV load, concat, sort, rewrite, full agg)
        # ---------------------------------------------------------------------
        print("\n[1/2] Running OLD Implementation (Full CSV Load & Rewrite)...")
        tracemalloc.start()
        t0 = time.perf_counter()

        # Step A: Load entire CSV to find latest timestamp
        t_lookup_start = time.perf_counter()
        existing_df = pd.read_csv(csv_path)
        existing_df["timestamp"] = pd.to_datetime(existing_df["timestamp"])
        old_latest_ts = existing_df["timestamp"].max()
        t_old_lookup = (time.perf_counter() - t_lookup_start) * 1000.0

        # Step B: Concat, deduplicate, sort, rewrite entire CSV
        t_save_start = time.perf_counter()
        final_df = pd.concat([existing_df, new_df], ignore_index=True)
        final_df.drop_duplicates(subset=["timestamp"], inplace=True)
        final_df.sort_values("timestamp", inplace=True)
        final_df.to_csv(csv_path, index=False)
        t_old_save = (time.perf_counter() - t_save_start) * 1000.0

        # Step C: Re-resample entire dataset from beginning for 5m, 10m, 15m, 1h, 1mo
        t_agg_start = time.perf_counter()
        df_resample = final_df.copy()
        df_resample.set_index("timestamp", inplace=True)
        timeframes = {"5m": "5min", "10m": "10min", "15m": "15min", "1h": "1h", "1mo": "MS"}
        for tf_name, tf_rule in timeframes.items():
            res = df_resample.resample(tf_rule).agg({
                "open": "first", "high": "max", "low": "min", "close": "last", "volume": "sum", "open_interest": "last"
            }).dropna()
            tf_csv = os.path.join(tmpdir, f"TEST_{tf_name}.csv")
            res.to_csv(tf_csv)
        t_old_agg = (time.perf_counter() - t_agg_start) * 1000.0

        t_old_total = (time.perf_counter() - t0) * 1000.0
        old_current_mem, old_peak_mem = tracemalloc.get_traced_memory()
        tracemalloc.stop()

        # ---------------------------------------------------------------------
        # BENCHMARK 2: NEW INCREMENTAL DUCKDB ENGINE
        # ---------------------------------------------------------------------
        print("[2/2] Running NEW Implementation (DuckDB + Incremental Agg)...")
        db_path = os.path.join(tmpdir, "benchmark.duckdb")
        store = MarketDataStore(db_path)
        inst_key = "NSE_EQ|BENCH"

        # Pre-seed DuckDB with base dataset
        store.insert_candles_1m(inst_key, base_df)
        aggregator = TimeframeAggregator(store)
        aggregator.aggregate_all(inst_key, timeframes=["5m", "10m", "15m", "1h", "1mo"])

        tracemalloc.start()
        t1 = time.perf_counter()

        # Step A: O(1) Indexed Latest Timestamp Lookup
        t_new_lookup_start = time.perf_counter()
        new_latest_ts = store.get_latest_timestamp(inst_key, "1m")
        t_new_lookup = (time.perf_counter() - t_new_lookup_start) * 1000.0

        # Step B: Batch upsert ONLY new candles
        t_new_save_start = time.perf_counter()
        store.insert_candles_1m(inst_key, new_df)
        t_new_save = (time.perf_counter() - t_new_save_start) * 1000.0

        # Step C: Incremental Aggregation (ONLY affected buckets)
        t_new_agg_start = time.perf_counter()
        min_ts = new_df["timestamp"].min()
        max_ts = new_df["timestamp"].max()
        aggregator.aggregate_incremental(
            instrument_key=inst_key,
            new_start_time=min_ts,
            new_end_time=max_ts,
            timeframes=["5m", "10m", "15m", "1h", "1mo"]
        )
        t_new_agg = (time.perf_counter() - t_new_agg_start) * 1000.0
        t_new_total = (time.perf_counter() - t1) * 1000.0
        new_current_mem, new_peak_mem = tracemalloc.get_traced_memory()
        tracemalloc.stop()
        store.close()

        # ---------------------------------------------------------------------
        # BENCHMARK 3: CHART DATA ACQUISITION PATHS (5,000 Candles Load)
        # ---------------------------------------------------------------------
        print("\n[3/3] Running Chart Loading Path Benchmarks...")
        from chart.chart_data_service import ChartDataService

        # Pre-seed Parquet partition for benchmark
        store2 = MarketDataStore(db_path)
        store2.sync_to_parquet(inst_key, "BENCH_NSE", timeframe="5m", parquet_dir=os.path.join(tmpdir, "parquet"))

        service = ChartDataService(store2)
        service.parquet_dir = os.path.join(tmpdir, "parquet")
        service.instrument_map[inst_key] = "BENCH"
        service.reverse_instrument_map["bench"] = inst_key

        # Path A: Old Chart Loading (Read entire CSV + parse + format)
        t_chart_old_start = time.perf_counter()
        raw_csv_df = pd.read_csv(csv_path)
        raw_csv_df["timestamp"] = pd.to_datetime(raw_csv_df["timestamp"])
        raw_csv_df.set_index("timestamp", inplace=True)
        res_5m = raw_csv_df.resample("5min").agg({"open":"first","high":"max","low":"min","close":"last","volume":"sum"}).dropna().iloc[-5000:]
        old_chart_points = [{"time": int(ts.timestamp()), "open": r["open"], "high": r["high"], "low": r["low"], "close": r["close"], "volume": r["volume"]} for ts, r in res_5m.iterrows()]
        t_chart_old = (time.perf_counter() - t_chart_old_start) * 1000.0

        # Path B: New Chart Loading via ChartDataService (DuckDB Native)
        t_chart_duckdb_start = time.perf_counter()
        points_ddb, diag_ddb = service.get_candles("BENCH", timeframe="5m", limit=5000, use_parquet=False)
        t_chart_duckdb = (time.perf_counter() - t_chart_duckdb_start) * 1000.0

        # Path C: New Chart Loading via ChartDataService (Parquet Columnar)
        service.invalidate_cache("BENCH", "5m")
        t_chart_parq_start = time.perf_counter()
        points_parq, diag_parq = service.get_candles("BENCH", timeframe="5m", limit=5000, use_parquet=True)
        t_chart_parq = (time.perf_counter() - t_chart_parq_start) * 1000.0

        store2.close()

        # ---------------------------------------------------------------------
        # RESULTS REPORT
        # ---------------------------------------------------------------------
        print("\n" + "=" * 75)
        print("                         BENCHMARK RESULTS                        ")
        print("=" * 75)
        print(f"{'Pipeline Operation':<32} | {'OLD Engine (ms)':<16} | {'NEW Engine (ms)':<16} | {'Speedup':<10}")
        print("-" * 75)
        print(f"{'Latest Timestamp Lookup':<32} | {t_old_lookup:>14.2f} ms | {t_new_lookup:>14.2f} ms | {t_old_lookup / max(0.001, t_new_lookup):>8.1f}x")
        print(f"{'Ingestion & Persistence':<32} | {t_old_save:>14.2f} ms | {t_new_save:>14.2f} ms | {t_old_save / max(0.001, t_new_save):>8.1f}x")
        print(f"{'Multi-TF Aggregation':<32} | {t_old_agg:>14.2f} ms | {t_new_agg:>14.2f} ms | {t_old_agg / max(0.001, t_new_agg):>8.1f}x")
        print("-" * 75)
        print(f"{'TOTAL UPDATE DURATION':<32} | {t_old_total:>14.2f} ms | {t_new_total:>14.2f} ms | {t_old_total / max(0.001, t_new_total):>8.1f}x")
        print(f"{'Peak Memory Allocated':<32} | {old_peak_mem / (1024*1024):>13.2f} MB | {new_peak_mem / (1024*1024):>13.2f} MB | {old_peak_mem / max(1, new_peak_mem):>8.1f}x less RAM")
        print("=" * 75)
        print("\n" + "=" * 75)
        print("                   HISTORICAL CHART QUERY BENCHMARK                       ")
        print("=" * 75)
        print(f"{'Chart Loading Method':<36} | {'Query & Format (ms)':<20} | {'Speedup':<10}")
        print("-" * 75)
        print(f"{'OLD: Full CSV Read + Pandas Resample':<36} | {t_chart_old:>18.2f} ms | {'Baseline':>10}")
        print(f"{'NEW: DuckDB -> ChartDataService':<36} | {t_chart_duckdb:>18.2f} ms | {t_chart_old / max(0.001, t_chart_duckdb):>8.1f}x")
        print(f"{'NEW: Parquet -> ChartDataService':<36} | {t_chart_parq:>18.2f} ms | {t_chart_old / max(0.001, t_chart_parq):>8.1f}x")
        print("=" * 75)

if __name__ == "__main__":
    run_benchmark()

