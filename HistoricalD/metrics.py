"""
Metrics and Telemetry Collector for Historical Market Data Operations.
Tracks throughput, API request latencies (P50/P95/P99), 429 occurrences,
database persistence times, aggregation wall time vs accumulated worker time,
detailed per-stage job latencies, and structured performance reports.
"""

import time
import threading
from dataclasses import dataclass, field
from typing import List, Dict, Any, Optional
from enum import Enum
import numpy as np

class WorkerState(str, Enum):
    IDLE = "IDLE"
    WAITING_FOR_JOB = "WAITING_FOR_JOB"
    WAITING_FOR_RATE_LIMIT = "WAITING_FOR_RATE_LIMIT"
    HTTP_REQUEST = "HTTP_REQUEST"
    PARSING = "PARSING"
    VALIDATING = "VALIDATING"
    WAITING_FOR_DB = "WAITING_FOR_DB"
    WRITING_DB = "WRITING_DB"
    WAITING_FOR_AGGREGATION = "WAITING_FOR_AGGREGATION"
    AGGREGATING = "AGGREGATING"
    CSV_SYNC = "CSV_SYNC"
    ERROR = "ERROR"

@dataclass
class JobStageTimings:
    job_id: str
    instrument_name: str
    from_date: str
    to_date: str
    queue_wait_ms: float = 0.0
    rate_limit_wait_ms: float = 0.0
    http_ms: float = 0.0
    parse_ms: float = 0.0
    validation_ms: float = 0.0
    write_queue_wait_ms: float = 0.0
    db_write_ms: float = 0.0
    aggregation_queue_wait_ms: float = 0.0
    aggregation_ms: float = 0.0
    csv_sync_ms: float = 0.0
    total_job_ms: float = 0.0

class WallTimeTracker:
    """Tracks non-overlapping wall-clock active time for an asynchronous pipeline stage"""
    def __init__(self):
        self._lock = threading.Lock()
        self._active_count = 0
        self._current_start = None
        self.total_wall_time_sec = 0.0

    def start_activity(self):
        with self._lock:
            if self._active_count == 0:
                self._current_start = time.perf_counter()
            self._active_count += 1

    def end_activity(self):
        with self._lock:
            self._active_count = max(0, self._active_count - 1)
            if self._active_count == 0 and self._current_start is not None:
                self.total_wall_time_sec += time.perf_counter() - self._current_start
                self._current_start = None

    def get_wall_time(self) -> float:
        with self._lock:
            active_extra = (time.perf_counter() - self._current_start) if (self._active_count > 0 and self._current_start is not None) else 0.0
            return self.total_wall_time_sec + active_extra

class EngineMetrics:
    """
    Thread-safe performance, stage latency, and telemetry tracker.
    """
    def __init__(self):
        self._lock = threading.Lock()
        self.start_time = time.perf_counter()
        self.end_time = None

        self.total_requests = 0
        self.successful_requests = 0
        self.failed_requests = 0
        self.count_429 = 0
        self.retry_count = 0

        self.latencies_ms: List[float] = []
        self.total_candles_downloaded = 0

        # Worker Accumulated Times (sum across all threads)
        self.db_write_worker_time_sec = 0.0
        self.aggregation_worker_time_sec = 0.0
        self.csv_sync_worker_time_sec = 0.0

        # Wall-clock Activity Trackers
        self.db_wall_tracker = WallTimeTracker()
        self.agg_wall_tracker = WallTimeTracker()
        self.csv_wall_tracker = WallTimeTracker()

        # Per-Job Stage Timing Records
        self.job_timings: List[JobStageTimings] = []

        # Worker States {worker_id: WorkerState}
        self.worker_states: Dict[str, WorkerState] = {}

    def set_worker_state(self, worker_id: str, state: WorkerState):
        with self._lock:
            self.worker_states[worker_id] = state

    def get_worker_states_summary(self) -> Dict[str, int]:
        with self._lock:
            counts = {}
            for s in self.worker_states.values():
                counts[s.value] = counts.get(s.value, 0) + 1
            return counts

    def record_request(self, success: bool, latency_ms: float, is_429: bool = False, is_retry: bool = False):
        with self._lock:
            self.total_requests += 1
            if success:
                self.successful_requests += 1
            else:
                self.failed_requests += 1

            if is_429:
                self.count_429 += 1

            if is_retry:
                self.retry_count += 1

            if latency_ms > 0:
                self.latencies_ms.append(latency_ms)

    def record_candles(self, count: int):
        with self._lock:
            self.total_candles_downloaded += count

    def record_db_write_time(self, duration_sec: float):
        with self._lock:
            self.db_write_worker_time_sec += duration_sec

    def record_aggregation_time(self, duration_sec: float):
        with self._lock:
            self.aggregation_worker_time_sec += duration_sec

    def record_csv_sync_time(self, duration_sec: float):
        with self._lock:
            self.csv_sync_worker_time_sec += duration_sec

    def record_job_timing(self, timing: JobStageTimings):
        with self._lock:
            self.job_timings.append(timing)

    @staticmethod
    def _calc_stats(values: List[float]) -> Dict[str, float]:
        if not values:
            return {"avg": 0.0, "p50": 0.0, "p95": 0.0, "p99": 0.0, "min": 0.0, "max": 0.0}
        arr = np.array(values)
        return {
            "avg": float(np.mean(arr)),
            "p50": float(np.percentile(arr, 50)),
            "p95": float(np.percentile(arr, 95)),
            "p99": float(np.percentile(arr, 99)),
            "min": float(np.min(arr)),
            "max": float(np.max(arr))
        }

    def get_summary(self) -> Dict[str, Any]:
        with self._lock:
            total_duration = (self.end_time or time.perf_counter()) - self.start_time
            lats = np.array(self.latencies_ms) if self.latencies_ms else np.array([0.0])

            avg_latency = float(np.mean(lats)) if len(lats) > 0 else 0.0
            p50 = float(np.percentile(lats, 50)) if len(lats) > 0 else 0.0
            p95 = float(np.percentile(lats, 95)) if len(lats) > 0 else 0.0
            p99 = float(np.percentile(lats, 99)) if len(lats) > 0 else 0.0

            candles_per_sec = (self.total_candles_downloaded / total_duration) if total_duration > 0 else 0.0
            req_per_sec = (self.total_requests / total_duration) if total_duration > 0 else 0.0

            agg_wall = self.agg_wall_tracker.get_wall_time()
            db_wall = self.db_wall_tracker.get_wall_time()
            csv_wall = self.csv_wall_tracker.get_wall_time()

            # Stage timings breakdown
            stage_stats = {
                "queue_wait_ms": self._calc_stats([t.queue_wait_ms for t in self.job_timings]),
                "rate_limit_wait_ms": self._calc_stats([t.rate_limit_wait_ms for t in self.job_timings]),
                "http_ms": self._calc_stats([t.http_ms for t in self.job_timings]),
                "parse_ms": self._calc_stats([t.parse_ms for t in self.job_timings]),
                "validation_ms": self._calc_stats([t.validation_ms for t in self.job_timings]),
                "write_queue_wait_ms": self._calc_stats([t.write_queue_wait_ms for t in self.job_timings]),
                "db_write_ms": self._calc_stats([t.db_write_ms for t in self.job_timings]),
                "aggregation_queue_wait_ms": self._calc_stats([t.aggregation_queue_wait_ms for t in self.job_timings]),
                "aggregation_ms": self._calc_stats([t.aggregation_ms for t in self.job_timings]),
                "csv_sync_ms": self._calc_stats([t.csv_sync_ms for t in self.job_timings]),
                "total_job_ms": self._calc_stats([t.total_job_ms for t in self.job_timings]),
            }

            return {
                "total_duration_sec": total_duration,
                "total_requests": self.total_requests,
                "successful_requests": self.successful_requests,
                "failed_requests": self.failed_requests,
                "count_429": self.count_429,
                "retry_count": self.retry_count,
                "total_candles_downloaded": self.total_candles_downloaded,
                "candles_per_sec": candles_per_sec,
                "requests_per_sec": req_per_sec,
                "avg_latency_ms": avg_latency,
                "p50_latency_ms": p50,
                "p95_latency_ms": p95,
                "p99_latency_ms": p99,
                # Wall Times
                "db_write_wall_time_sec": db_wall,
                "aggregation_wall_time_sec": agg_wall,
                "csv_sync_wall_time_sec": csv_wall,
                # Accumulated Worker Times
                "db_write_worker_time_sec": self.db_write_worker_time_sec,
                "aggregation_worker_time_sec": self.aggregation_worker_time_sec,
                "csv_sync_worker_time_sec": self.csv_sync_worker_time_sec,
                # Legacy compatibility keys
                "db_write_time_sec": db_wall,
                "aggregation_time_sec": agg_wall,
                "stage_stats": stage_stats,
                "worker_states": {s: self.worker_states[s].value for s in self.worker_states}
            }

    def format_summary_report(self) -> str:
        s = self.get_summary()
        stages = s.get("stage_stats", {})

        report = [
            "=" * 70,
            "               HISTORICAL ENGINE PERFORMANCE SUMMARY             ",
            "=" * 70,
            f" Total Duration                 : {s['total_duration_sec']:.2f} seconds",
            f" Total 1-min Candles Saved      : {s['total_candles_downloaded']:,}",
            f" Throughput (Candles/sec)       : {s['candles_per_sec']:.1f} candles/sec",
            f" API Requests Total             : {s['total_requests']:,} ({s['requests_per_sec']:.2f} req/sec)",
            f" API Success / Failed           : {s['successful_requests']:,} / {s['failed_requests']:,}",
            f" Rate Limit 429 Count           : {s['count_429']}",
            f" Total Retries Triggered        : {s['retry_count']}",
            "-" * 70,
            f" API Latency - Average          : {s['avg_latency_ms']:.1f} ms",
            f" API Latency - P50 (Median)     : {s['p50_latency_ms']:.1f} ms",
            f" API Latency - P95              : {s['p95_latency_ms']:.1f} ms",
            f" API Latency - P99              : {s['p99_latency_ms']:.1f} ms",
            "-" * 70,
            " PIPELINE STAGE DURATIONS (WALL vs WORKER ACCUMULATED):",
            f"  - DB Ingestion Wall Time      : {s['db_write_wall_time_sec']:.3f} s (Worker: {s['db_write_worker_time_sec']:.3f} s)",
            f"  - Multi-TF Aggregation Wall   : {s['aggregation_wall_time_sec']:.3f} s (Worker: {s['aggregation_worker_time_sec']:.3f} s)",
            f"  - CSV Async Sync Wall Time    : {s['csv_sync_wall_time_sec']:.3f} s (Worker: {s['csv_sync_worker_time_sec']:.3f} s)",
            "-" * 70,
            " PER-JOB STAGE LATENCIES (P50 / P95 / Average):",
        ]

        for stage_name, label in [
            ("http_ms", "HTTP Request"),
            ("validation_ms", "Validation"),
            ("write_queue_wait_ms", "Write Queue Wait"),
            ("db_write_ms", "DB Batch Write"),
            ("aggregation_queue_wait_ms", "Agg Queue Wait"),
            ("aggregation_ms", "SQL Aggregation"),
            ("csv_sync_ms", "CSV Sync"),
            ("total_job_ms", "Total End-to-End")
        ]:
            st = stages.get(stage_name, {})
            p50 = st.get("p50", 0.0)
            p95 = st.get("p95", 0.0)
            avg = st.get("avg", 0.0)
            report.append(f"  * {label:<24}: P50: {p50:>7.1f} ms | P95: {p95:>7.1f} ms | Avg: {avg:>7.1f} ms")

        report.append("=" * 70)
        return "\n".join(report)

