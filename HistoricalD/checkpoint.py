"""
Checkpoint and Crash Recovery Manager for Historical Downloads.
Maintains chunk-level state machines (PENDING, RUNNING, SUCCESS, FAILED, RETRYING)
and persists progress into DuckDB metadata to ensure resume-on-restart capabilities.
"""

from enum import Enum
from datetime import datetime, timezone, timedelta
from typing import List, Dict, Optional, Any, Tuple
from HistoricalD.storage import MarketDataStore

IST = timezone(timedelta(hours=5, minutes=30))

class JobStatus(str, Enum):
    PENDING = "PENDING"
    RUNNING = "RUNNING"
    SUCCESS = "SUCCESS"
    FAILED = "FAILED"
    RETRYING = "RETRYING"

class CheckpointManager:
    """
    Manages persistent state of chunk downloads for fault-tolerant execution.
    """
    def __init__(self, store: Optional[MarketDataStore] = None):
        self.store = store or MarketDataStore.get_instance()

    def record_chunk_start(self, instrument_key: str, from_date: str, to_date: str):
        """Mark chunk as RUNNING"""
        self.store.save_checkpoint(
            instrument_key=instrument_key,
            from_date=from_date,
            to_date=to_date,
            status=JobStatus.RUNNING.value,
            candle_count=0
        )

    def record_chunk_success(self, instrument_key: str, from_date: str, to_date: str, candle_count: int):
        """Mark chunk as SUCCESS with total candles received"""
        self.store.save_checkpoint(
            instrument_key=instrument_key,
            from_date=from_date,
            to_date=to_date,
            status=JobStatus.SUCCESS.value,
            candle_count=candle_count,
            error_message=""
        )

    def record_chunk_failure(self, instrument_key: str, from_date: str, to_date: str, error_message: str):
        """Mark chunk as FAILED with error context"""
        self.store.save_checkpoint(
            instrument_key=instrument_key,
            from_date=from_date,
            to_date=to_date,
            status=JobStatus.FAILED.value,
            candle_count=0,
            error_message=error_message
        )

    def record_chunk_retrying(self, instrument_key: str, from_date: str, to_date: str, error_message: str):
        """Mark chunk as RETRYING"""
        self.store.save_checkpoint(
            instrument_key=instrument_key,
            from_date=from_date,
            to_date=to_date,
            status=JobStatus.RETRYING.value,
            candle_count=0,
            error_message=error_message
        )

    def is_chunk_completed(self, instrument_key: str, from_date: str, to_date: str) -> bool:
        """Check if chunk has already been successfully fetched"""
        cp = self.store.get_checkpoint(instrument_key, from_date, to_date)
        if cp and cp.get("status") == JobStatus.SUCCESS.value:
            return True
        return False

    def get_resumable_chunks(self, instrument_key: Optional[str] = None) -> List[Dict[str, Any]]:
        """Find any incomplete/failed chunks that require resumption"""
        return self.store.get_incomplete_checkpoints(instrument_key)

    def reconcile_stale_checkpoints(self) -> int:
        """Reset stale RUNNING checkpoints from interrupted sessions back to PENDING"""
        return self.store.reconcile_stale_checkpoints()

    def get_all_completed_chunks_set(self) -> set:
        """Fast batch retrieval of all completed chunks"""
        return self.store.get_all_completed_chunks_set()



