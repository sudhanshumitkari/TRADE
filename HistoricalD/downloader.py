"""
High-Performance Decoupled Multi-Stage Producer-Consumer Parallel Downloader Engine.
Orchestrates:
1. HTTP Download Workers (Fast I/O & Centralized Rate Limiter)
2. Dedicated Batch DB Writer (Atomic DuckDB 1-Minute Persistence)
3. Dedicated Aggregation Worker (DuckDB SQL Native Multi-Timeframe Upsert with Dirty Range Coalescing)
4. Dedicated Asynchronous CSV / Parquet Sync Worker
5. End-to-End Per-Job Stage Timing & Worker State Telemetry
"""

import time
import os
import queue
import threading
from datetime import datetime, timezone, timedelta
from dataclasses import dataclass, field
from typing import List, Dict, Optional, Callable, Any, Tuple
from dateutil.relativedelta import relativedelta
import pandas as pd

from HistoricalD.config import AppConfig
from HistoricalD.storage import MarketDataStore
from HistoricalD.rate_limiter import CentralRateLimiter
from HistoricalD.api_client import UpstoxApiClient
from HistoricalD.validator import CandleValidator
from HistoricalD.aggregator import TimeframeAggregator
from HistoricalD.checkpoint import CheckpointManager, JobStatus
from HistoricalD.metrics import EngineMetrics, WorkerState, JobStageTimings

IST = timezone(timedelta(hours=5, minutes=30))

@dataclass
class DownloadJob:
    job_id: str
    instrument_key: str
    instrument_name: str
    safe_name: str
    from_date: str
    to_date: str
    attempt: int = 0
    status: JobStatus = JobStatus.PENDING
    candles_count: int = 0
    error_message: str = ""
    created_time: float = field(default_factory=time.perf_counter)

@dataclass
class WriteTask:
    job: DownloadJob
    df_validated: pd.DataFrame
    saved_count: int
    queue_wait_ms: float
    rate_limit_wait_ms: float
    http_ms: float
    parse_ms: float
    validation_ms: float
    enqueued_time: float = field(default_factory=time.perf_counter)

@dataclass
class AggTask:
    job: DownloadJob
    min_ts: datetime
    max_ts: datetime
    write_task: WriteTask
    db_write_ms: float
    write_queue_wait_ms: float
    enqueued_time: float = field(default_factory=time.perf_counter)

@dataclass
class ParquetSyncTask:
    job: DownloadJob
    min_ts: datetime
    max_ts: datetime
    agg_task: AggTask
    aggregation_ms: float
    aggregation_queue_wait_ms: float
    enqueued_time: float = field(default_factory=time.perf_counter)

class HistoricalDownloadEngine:
    """
    Decoupled Asynchronous Historical Data Engine.
    Separates HTTP downloads from DuckDB persistence, multi-timeframe SQL aggregation, and CSV synchronization.
    """
    def __init__(
        self,
        config: Optional[AppConfig] = None,
        log_callback: Optional[Callable[[str, str], None]] = None,
        progress_callback: Optional[Callable[[int, int, Dict[str, Any]], None]] = None,
        instrument_progress_callback: Optional[Callable[[str, int], None]] = None
    ):
        self.config = config or AppConfig()
        self.log_callback = log_callback
        self.progress_callback = progress_callback
        self.instrument_progress_callback = instrument_progress_callback

        self.store = MarketDataStore.get_instance(self.config.db_path)
        self.rate_limiter = CentralRateLimiter.get_instance(
            requests_per_second=self.config.rate_limit.requests_per_second,
            requests_per_minute=self.config.rate_limit.requests_per_minute,
            requests_per_30_minutes=self.config.rate_limit.requests_per_30_minutes,
            cooldown_on_429_seconds=self.config.rate_limit.cooldown_on_429_seconds
        )
        self.api_client = UpstoxApiClient(
            access_token=self.config.access_token,
            rate_limiter=self.rate_limiter,
            max_retries=self.config.retry.max_attempts,
            initial_delay_ms=self.config.retry.initial_delay_ms,
            max_delay_ms=self.config.retry.max_delay_ms,
            backoff_multiplier=self.config.retry.backoff_multiplier,
            jitter_factor=self.config.retry.jitter_factor,
            pool_connections=self.config.workers.max_workers * 2,
            pool_maxsize=self.config.workers.max_workers * 2
        )
        self.aggregator = TimeframeAggregator(self.store)
        self.checkpoint_mgr = CheckpointManager(self.store)
        self.metrics = EngineMetrics()

        # Decoupled Pipeline Queues
        self.job_queue: queue.Queue = queue.Queue()
        self.write_queue: queue.Queue = queue.Queue(maxsize=100)
        self.agg_queue: queue.Queue = queue.Queue(maxsize=200)
        self.parquet_sync_queue: queue.Queue = queue.Queue(maxsize=200)

        self.stop_event = threading.Event()
        self.http_workers: List[threading.Thread] = []
        self.db_writer_thread: Optional[threading.Thread] = None
        self.agg_worker_thread: Optional[threading.Thread] = None
        self.parquet_sync_thread: Optional[threading.Thread] = None

        self.total_jobs = 0
        self.completed_jobs = 0
        self.success_jobs = 0
        self.failed_jobs = 0
        self.active_workers_count = 0
        self._stats_lock = threading.Lock()

        # Per-instrument job tracking
        self.instrument_job_totals: Dict[str, int] = {}
        self.instrument_job_completed: Dict[str, int] = {}

    def log(self, message: str, level: str = "INFO"):
        if self.log_callback:
            self.log_callback(message, level)
        else:
            print(f"[{datetime.now().strftime('%H:%M:%S')}] [{level}] {message}")

    def _drain_queue(self, q: queue.Queue):
        try:
            while not q.empty():
                try:
                    q.get_nowait()
                    q.task_done()
                except (queue.Empty, ValueError):
                    break
        except Exception:
            pass

    def _drain_all_queues(self):
        self._drain_queue(self.job_queue)
        self._drain_queue(self.write_queue)
        self._drain_queue(self.agg_queue)
        self._drain_queue(self.parquet_sync_queue)

    def stop(self):
        """Signal all pipeline stages to stop cleanly"""
        self.stop_event.set()
        if hasattr(self, 'rate_limiter') and self.rate_limiter:
            try:
                self.rate_limiter.wake_all()
            except Exception:
                pass
        self._drain_all_queues()
        self.log("Stopping historical download engine pipeline...", "WARNING")

    def is_running(self) -> bool:
        return not self.stop_event.is_set()

    def build_jobs_for_instruments(
        self,
        instruments: List[Dict[str, str]],
        default_start_date: Optional[datetime] = None,
        end_date: Optional[datetime] = None
    ) -> List[DownloadJob]:
        """
        Calculates missing periods for all instruments and creates chunked DownloadJobs.
        """
        if default_start_date is None:
            default_start_date = datetime.strptime(
                self.config.historical.default_start_date, "%Y-%m-%d"
            ).replace(tzinfo=IST)
        elif default_start_date.tzinfo is None:
            default_start_date = default_start_date.replace(tzinfo=IST)

        if end_date is None:
            end_date = datetime.now(IST)
        elif end_date.tzinfo is None:
            end_date = end_date.replace(tzinfo=IST)

        all_jobs: List[DownloadJob] = []
        job_seq = 0

        # FAST BATCH FETCH: 2 SQL queries instead of 46,000+ sequential queries
        full_stats = self.store.get_all_instruments_full_stats()
        completed_chunks = self.checkpoint_mgr.get_all_completed_chunks_set()

        up_to_date_count = 0
        chunk_months = self.config.historical.chunk_months or 1

        for inst in instruments:
            key = inst["key"]
            name = inst["name"]
            safe_name = name.replace('(', '').replace(')', '').replace(' ', '_').replace('&', 'and')

            # Fast indexed lookup for latest candle from full_stats batch query
            stat = full_stats.get(key)
            latest_ts = stat.get('latest_ts') if stat else None

            if latest_ts:
                current_start = latest_ts + timedelta(minutes=1)
                self.log(f"[{name}] Latest candle in store: {latest_ts.strftime('%Y-%m-%d %H:%M')}", "INFO")
            else:
                current_start = default_start_date

            if current_start >= end_date:
                self.log(f"[{name}] Already up-to-date! ({current_start.strftime('%Y-%m-%d')})", "SUCCESS")
                up_to_date_count += 1
                self.instrument_job_totals[name] = 0
                self.instrument_job_completed[name] = 0
                continue

            # Split missing date range into chunks
            inst_chunk_start = current_start
            inst_job_count = 0

            while inst_chunk_start < end_date:
                chunk_end = inst_chunk_start + relativedelta(months=chunk_months)
                if chunk_end > end_date:
                    chunk_end = end_date

                from_str = inst_chunk_start.strftime("%Y-%m-%d")
                to_str = chunk_end.strftime("%Y-%m-%d")

                # O(1) in-memory hash set check
                if (key, from_str, to_str) not in completed_chunks:
                    job_seq += 1
                    job = DownloadJob(
                        job_id=f"job_{job_seq}_{key}_{from_str}",
                        instrument_key=key,
                        instrument_name=name,
                        safe_name=safe_name,
                        from_date=from_str,
                        to_date=to_str
                    )
                    all_jobs.append(job)
                    inst_job_count += 1

                inst_chunk_start = chunk_end

            self.instrument_job_totals[name] = inst_job_count
            self.instrument_job_completed[name] = 0

        self.log(
            f"Smart resume plan: {len(all_jobs)} chunk jobs created across {len(instruments)} instruments "
            f"({up_to_date_count} already fully up-to-date).",
            "INFO"
        )
        return all_jobs

    # =========================================================================
    # STAGE 1: HTTP DOWNLOAD WORKER (NON-BLOCKING I/O & VALIDATION)
    # =========================================================================

    def _http_worker_loop(self, worker_id: int):
        w_name = f"HTTP-Worker-{worker_id}"
        with self._stats_lock:
            self.active_workers_count += 1

        self.metrics.set_worker_state(w_name, WorkerState.WAITING_FOR_JOB)

        while not self.stop_event.is_set():
            try:
                job: DownloadJob = self.job_queue.get(timeout=self.config.workers.queue_timeout_seconds)
            except queue.Empty:
                break

            if self.stop_event.is_set():
                try:
                    self.job_queue.task_done()
                except ValueError:
                    pass
                break

            queue_wait_ms = (time.perf_counter() - job.created_time) * 1000.0
            job.status = JobStatus.RUNNING
            self.checkpoint_mgr.record_chunk_start(job.instrument_key, job.from_date, job.to_date)

            # 1. Fetch data from Upstox API
            self.metrics.set_worker_state(w_name, WorkerState.HTTP_REQUEST)
            t_http_start = time.perf_counter()

            success, raw_candles, err_msg, latency_ms = self.api_client.fetch_1m_candles(
                instrument_key=job.instrument_key,
                from_date=job.from_date,
                to_date=job.to_date,
                stop_event=self.stop_event
            )
            http_ms = (time.perf_counter() - t_http_start) * 1000.0

            if self.stop_event.is_set():
                try:
                    self.job_queue.task_done()
                except ValueError:
                    pass
                break

            is_429 = "429" in (err_msg or "")
            self.metrics.record_request(success=success, latency_ms=latency_ms, is_429=is_429)

            if success:
                # 2. Parse & Validate data
                self.metrics.set_worker_state(w_name, WorkerState.VALIDATING)
                t_val_start = time.perf_counter()

                df_validated, valid_count, dropped_count = CandleValidator.raw_candles_to_dataframe(
                    raw_candles=raw_candles,
                    instrument_key=job.instrument_key,
                    strict_ohlc=self.config.validation.strict_ohlc
                )
                val_ms = (time.perf_counter() - t_val_start) * 1000.0
                job.candles_count = valid_count

                if not df_validated.empty and not self.stop_event.is_set():
                    # Enqueue to DB Write Queue (Non-blocking: continue to next job immediately)
                    write_task = WriteTask(
                        job=job,
                        df_validated=df_validated,
                        saved_count=valid_count,
                        queue_wait_ms=queue_wait_ms,
                        rate_limit_wait_ms=0.0,
                        http_ms=http_ms,
                        parse_ms=0.0,
                        validation_ms=val_ms
                    )
                    self.write_queue.put(write_task)
                else:
                    # 0 candles returned (market holiday/closed)
                    job.status = JobStatus.SUCCESS
                    self.checkpoint_mgr.record_chunk_success(job.instrument_key, job.from_date, job.to_date, 0)
                    self._on_job_completed(job, success=True)
                    self.log(f"[{job.instrument_name}] {job.from_date} -> {job.to_date}: 0 candles returned (holiday/closed)", "INFO")

            else:
                job.status = JobStatus.FAILED
                job.error_message = err_msg or "Unknown error"
                self.checkpoint_mgr.record_chunk_failure(job.instrument_key, job.from_date, job.to_date, job.error_message)
                self.log(f"[{job.instrument_name}] {job.from_date} -> {job.to_date} FAILED: {job.error_message}", "ERROR")
                self._on_job_completed(job, success=False)

            try:
                self.job_queue.task_done()
            except ValueError:
                pass
            self.metrics.set_worker_state(w_name, WorkerState.WAITING_FOR_JOB)

        self.metrics.set_worker_state(w_name, WorkerState.IDLE)
        with self._stats_lock:
            self.active_workers_count -= 1

    # =========================================================================
    # STAGE 2: DEDICATED BATCH DATABASE WRITER THREAD
    # =========================================================================

    def _db_writer_loop(self):
        w_name = "DB-Writer"
        self.metrics.set_worker_state(w_name, WorkerState.WAITING_FOR_DB)

        while not self.stop_event.is_set():
            try:
                task: WriteTask = self.write_queue.get(timeout=0.2)
            except queue.Empty:
                continue

            if self.stop_event.is_set():
                try:
                    self.write_queue.task_done()
                except ValueError:
                    pass
                break

            self.metrics.set_worker_state(w_name, WorkerState.WRITING_DB)
            write_queue_wait_ms = (time.perf_counter() - task.enqueued_time) * 1000.0

            # Atomic DuckDB Master 1m Ingestion
            t_write_start = time.perf_counter()
            self.metrics.db_wall_tracker.start_activity()

            try:
                saved_count = self.store.insert_candles_1m(task.job.instrument_key, task.df_validated, update_metadata=False)
                db_write_ms = (time.perf_counter() - t_write_start) * 1000.0
                self.metrics.record_db_write_time(db_write_ms / 1000.0)
                self.metrics.record_candles(saved_count)

                # Update checkpoint
                self.checkpoint_mgr.record_chunk_success(
                    task.job.instrument_key, task.job.from_date, task.job.to_date, saved_count
                )

                min_ts = task.df_validated["timestamp"].min()
                max_ts = task.df_validated["timestamp"].max()

                # Enqueue affected dirty range to Aggregation Queue
                if not self.stop_event.is_set():
                    agg_task = AggTask(
                        job=task.job,
                        min_ts=min_ts,
                        max_ts=max_ts,
                        write_task=task,
                        db_write_ms=db_write_ms,
                        write_queue_wait_ms=write_queue_wait_ms
                    )
                    self.agg_queue.put(agg_task)

            except Exception as e:
                self.log(f"DB Write Error for {task.job.instrument_name}: {e}", "ERROR")
                task.job.status = JobStatus.FAILED
                self._on_job_completed(task.job, success=False)
            finally:
                self.metrics.db_wall_tracker.end_activity()
                try:
                    self.write_queue.task_done()
                except ValueError:
                    pass
                self.metrics.set_worker_state(w_name, WorkerState.WAITING_FOR_DB)

        self.metrics.set_worker_state(w_name, WorkerState.IDLE)

    # =========================================================================
    # STAGE 3: DEDICATED MULTI-TIMEFRAME AGGREGATION WORKER THREAD
    # =========================================================================

    def _agg_worker_loop(self):
        w_name = "Agg-Worker"
        self.metrics.set_worker_state(w_name, WorkerState.WAITING_FOR_AGGREGATION)

        while not self.stop_event.is_set():
            try:
                task: AggTask = self.agg_queue.get(timeout=0.2)
            except queue.Empty:
                continue

            if self.stop_event.is_set():
                try:
                    self.agg_queue.task_done()
                except ValueError:
                    pass
                break

            self.metrics.set_worker_state(w_name, WorkerState.AGGREGATING)
            agg_queue_wait_ms = (time.perf_counter() - task.enqueued_time) * 1000.0

            # Batch coalescing: collect any additional queued tasks for the same instrument
            coalesced_min = task.min_ts
            coalesced_max = task.max_ts
            coalesced_tasks = [task]

            while not self.agg_queue.empty() and not self.stop_event.is_set():
                try:
                    next_task: AggTask = self.agg_queue.get_nowait()
                    if next_task.job.instrument_key == task.job.instrument_key:
                        coalesced_min = min(coalesced_min, next_task.min_ts)
                        coalesced_max = max(coalesced_max, next_task.max_ts)
                        coalesced_tasks.append(next_task)
                    else:
                        # Put back task for different instrument without duplicate task_done
                        self.agg_queue.put(next_task)
                        break
                except queue.Empty:
                    break

            # Execute High-Speed DuckDB SQL Multi-Timeframe Aggregation (5m, 10m, 15m, 30m, 1h, 1D, 1mo)
            t_agg_start = time.perf_counter()
            self.metrics.agg_wall_tracker.start_activity()

            try:
                self.aggregator.aggregate_incremental(
                    instrument_key=task.job.instrument_key,
                    new_start_time=coalesced_min,
                    new_end_time=coalesced_max,
                    timeframes=self.config.historical.timeframes
                )
                agg_ms = (time.perf_counter() - t_agg_start) * 1000.0
                self.metrics.record_aggregation_time(agg_ms / 1000.0)

                # Process all coalesced tasks
                for c_task in coalesced_tasks:
                    c_task.job.status = JobStatus.SUCCESS
                    self.log(
                        f"[{c_task.job.instrument_name}] {c_task.job.from_date} -> {c_task.job.to_date}: "
                        f"{c_task.job.candles_count} candles saved ({c_task.write_task.http_ms:.0f}ms HTTP, {agg_ms:.1f}ms SQL Agg)",
                        "SUCCESS"
                    )

                    # Enqueue to Parquet sync if enabled
                    if self.config.storage.sync_parquet and not self.stop_event.is_set():
                        parquet_task = ParquetSyncTask(
                            job=c_task.job,
                            min_ts=c_task.min_ts,
                            max_ts=c_task.max_ts,
                            agg_task=c_task,
                            aggregation_ms=agg_ms / len(coalesced_tasks),
                            aggregation_queue_wait_ms=agg_queue_wait_ms
                        )
                        self.parquet_sync_queue.put(parquet_task)
                    else:
                        # Record stage timings and finish job
                        self._finalize_job_timings(c_task, agg_ms / len(coalesced_tasks), agg_queue_wait_ms, 0.0)
                        self._on_job_completed(c_task.job, success=True)

            except Exception as e:
                self.log(f"Aggregation Error for {task.job.instrument_name}: {e}", "ERROR")
                for c_task in coalesced_tasks:
                    self._on_job_completed(c_task.job, success=False)
            finally:
                self.metrics.agg_wall_tracker.end_activity()
                for _ in coalesced_tasks:
                    try:
                        self.agg_queue.task_done()
                    except ValueError:
                        pass
                self.metrics.set_worker_state(w_name, WorkerState.WAITING_FOR_AGGREGATION)

        self.metrics.set_worker_state(w_name, WorkerState.IDLE)

    # =========================================================================
    # STAGE 4: DEDICATED ASYNCHRONOUS PARQUET SYNC THREAD
    # =========================================================================

    def _parquet_sync_loop(self):
        w_name = "Parquet-Sync"
        self.metrics.set_worker_state(w_name, WorkerState.WAITING_FOR_JOB)

        while not self.stop_event.is_set():
            try:
                task: ParquetSyncTask = self.parquet_sync_queue.get(timeout=0.2)
            except queue.Empty:
                continue

            if self.stop_event.is_set():
                try:
                    self.parquet_sync_queue.task_done()
                except ValueError:
                    pass
                break

            self.metrics.set_worker_state(w_name, WorkerState.CSV_SYNC)
            t_pq_start = time.perf_counter()
            self.metrics.csv_wall_tracker.start_activity()

            try:
                # Incremental Parquet synchronization if enabled
                if self.config.storage.sync_parquet:
                    self.store.sync_to_parquet(
                        instrument_key=task.job.instrument_key,
                        safe_name=task.job.safe_name,
                        timeframe="1m",
                        parquet_dir=self.config.parquet_dir,
                        start_time=task.min_ts,
                        end_time=task.max_ts
                    )
                    for tf in self.config.historical.timeframes:
                        self.store.sync_to_parquet(
                            instrument_key=task.job.instrument_key,
                            safe_name=task.job.safe_name,
                            timeframe=tf,
                            parquet_dir=self.config.parquet_dir,
                            start_time=task.min_ts,
                            end_time=task.max_ts
                        )

                pq_ms = (time.perf_counter() - t_pq_start) * 1000.0
                self.metrics.record_csv_sync_time(pq_ms / 1000.0)

                # Finalize job timings and progress
                self._finalize_job_timings(task.agg_task, task.aggregation_ms, task.aggregation_queue_wait_ms, pq_ms)
                self._on_job_completed(task.job, success=True)

            except Exception as e:
                self.log(f"Parquet Sync Error for {task.job.instrument_name}: {e}", "WARNING")
                self._on_job_completed(task.job, success=True)
            finally:
                self.metrics.csv_wall_tracker.end_activity()
                try:
                    self.parquet_sync_queue.task_done()
                except ValueError:
                    pass
                self.metrics.set_worker_state(w_name, WorkerState.WAITING_FOR_JOB)

        self.metrics.set_worker_state(w_name, WorkerState.IDLE)

    def _finalize_job_timings(self, agg_task: AggTask, agg_ms: float, agg_q_wait_ms: float, csv_ms: float):
        wt = agg_task.write_task
        total_ms = (time.perf_counter() - agg_task.job.created_time) * 1000.0

        timing = JobStageTimings(
            job_id=agg_task.job.job_id,
            instrument_name=agg_task.job.instrument_name,
            from_date=agg_task.job.from_date,
            to_date=agg_task.job.to_date,
            queue_wait_ms=wt.queue_wait_ms,
            rate_limit_wait_ms=wt.rate_limit_wait_ms,
            http_ms=wt.http_ms,
            parse_ms=wt.parse_ms,
            validation_ms=wt.validation_ms,
            write_queue_wait_ms=agg_task.write_queue_wait_ms,
            db_write_ms=agg_task.db_write_ms,
            aggregation_queue_wait_ms=agg_q_wait_ms,
            aggregation_ms=agg_ms,
            csv_sync_ms=csv_ms,
            total_job_ms=total_ms
        )
        self.metrics.record_job_timing(timing)

    def _on_job_completed(self, job: DownloadJob, success: bool):
        with self._stats_lock:
            self.completed_jobs += 1
            if success:
                self.success_jobs += 1
            else:
                self.failed_jobs += 1

            inst_done = self.instrument_job_completed.get(job.instrument_name, 0) + 1
            self.instrument_job_completed[job.instrument_name] = inst_done
            inst_total = self.instrument_job_totals.get(job.instrument_name, 1)
            inst_pct = int((inst_done / max(1, inst_total)) * 100)

        if self.instrument_progress_callback:
            self.instrument_progress_callback(job.instrument_name, min(100, inst_pct))

        if self.progress_callback:
            summary = self.metrics.get_summary()
            summary["active_workers"] = self.active_workers_count
            summary["success_jobs"] = self.success_jobs
            summary["failed_jobs"] = self.failed_jobs
            summary["current_instrument"] = job.instrument_name
            summary["current_range"] = f"{job.from_date} -> {job.to_date}"
            self.progress_callback(self.completed_jobs, self.total_jobs, summary)

    def _drain_all_queues(self):
        """Helper to drain all pipeline queues when stopping"""
        for q in [self.job_queue, self.write_queue, self.agg_queue, self.parquet_sync_queue]:
            while not q.empty():
                try:
                    q.get_nowait()
                    q.task_done()
                except Exception:
                    pass

    # =========================================================================
    # PIPELINE EXECUTION ENTRYPOINT
    # =========================================================================

    def run(
        self,
        instruments: List[Dict[str, str]],
        num_workers: Optional[int] = None,
        default_start_date: Optional[datetime] = None,
        end_date: Optional[datetime] = None
    ) -> Dict[str, Any]:
        """
        Executes asynchronous pipelined download for all given instruments.
        """
        self.stop_event.clear()
        self.total_jobs = 0
        self.completed_jobs = 0
        self.success_jobs = 0
        self.failed_jobs = 0
        self.metrics = EngineMetrics()

        workers_count = num_workers or self.config.workers.num_workers

        # Auto-reconcile stale checkpoints from interrupted runs
        try:
            self.checkpoint_mgr.reconcile_stale_checkpoints()
        except Exception:
            pass

        self.log(f"Generating download jobs for {len(instruments)} instruments...", "INFO")
        jobs = self.build_jobs_for_instruments(instruments, default_start_date, end_date)
        self.total_jobs = len(jobs)

        if not jobs:
            self.log("All instruments are already completely up-to-date!", "SUCCESS")
            for inst in instruments:
                safe_name = inst["name"].replace('(', '').replace(')', '').replace(' ', '_').replace('&', 'and')
                self.store.update_metadata(inst["key"], inst["name"], safe_name)
            return self.metrics.get_summary()

        self.log(f"Queued {len(jobs)} download jobs across {workers_count} HTTP workers (Decoupled Pipeline).", "INFO")

        # Fill download job queue
        for job in jobs:
            self.job_queue.put(job)

        # Launch background pipeline workers
        self.db_writer_thread = threading.Thread(target=self._db_writer_loop, name="DBWriter", daemon=True)
        self.db_writer_thread.start()

        self.agg_worker_thread = threading.Thread(target=self._agg_worker_loop, name="AggWorker", daemon=True)
        self.agg_worker_thread.start()

        self.parquet_sync_thread = threading.Thread(target=self._parquet_sync_loop, name="ParquetSync", daemon=True)
        self.parquet_sync_thread.start()

        # Launch HTTP download worker pool
        self.http_workers = []
        for i in range(workers_count):
            t = threading.Thread(target=self._http_worker_loop, args=(i + 1,), name=f"HTTPWorker-{i+1}", daemon=True)
            t.start()
            self.http_workers.append(t)

        # Wait for all HTTP workers to finish or until stopped
        while any(t.is_alive() for t in self.http_workers):
            if self.stop_event.is_set():
                break
            time.sleep(0.1)

        # If stop was requested, wake rate limiter and drain queues immediately
        if self.stop_event.is_set():
            if hasattr(self, 'rate_limiter') and self.rate_limiter:
                try:
                    self.rate_limiter.wake_all()
                except Exception:
                    pass
            self._drain_all_queues()
        else:
            # Wait for all downstream queues to empty with periodic check for stop_event
            while not self.stop_event.is_set() and (not self.write_queue.empty() or not self.agg_queue.empty() or not self.parquet_sync_queue.empty()):
                time.sleep(0.1)

        # Ensure all workers terminate cleanly
        self.stop_event.set()
        if hasattr(self, 'rate_limiter') and self.rate_limiter:
            try:
                self.rate_limiter.wake_all()
            except Exception:
                pass
        self._drain_all_queues()

        for t in self.http_workers:
            if t.is_alive():
                t.join(timeout=0.5)

        if self.db_writer_thread and self.db_writer_thread.is_alive():
            self.db_writer_thread.join(timeout=1.0)
        if self.agg_worker_thread and self.agg_worker_thread.is_alive():
            self.agg_worker_thread.join(timeout=1.0)
        if self.parquet_sync_thread and self.parquet_sync_thread.is_alive():
            self.parquet_sync_thread.join(timeout=1.0)

        self._drain_all_queues()

        self.metrics.end_time = time.perf_counter()
        if self.completed_jobs < self.total_jobs:
            self.log("Historical download engine stopped.", "WARNING")
        else:
            self.log("All download jobs & pipeline stages completed.", "SUCCESS")
        self.log(self.metrics.format_summary_report(), "INFO")

        # Final metadata sync for all instruments
        if not self.stop_event.is_set() or self.completed_jobs > 0:
            for inst in instruments:
                safe_name = inst["name"].replace('(', '').replace(')', '').replace(' ', '_').replace('&', 'and')
                self.store.update_metadata(inst["key"], inst["name"], safe_name)

        return self.metrics.get_summary()

