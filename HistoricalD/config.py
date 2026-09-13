"""
Configuration manager for Historical Data Engine.
Loads settings from config/historical_config.json and environment variables from config/.env.
"""

import os
import json
from dataclasses import dataclass, field
from typing import List, Dict, Any
from dotenv import load_dotenv

@dataclass
class HistoricalConfig:
    base_unit: str = "minutes"
    base_interval: int = 1
    default_start_date: str = "2022-01-01"
    timezone: str = "Asia/Kolkata"
    timeframes: List[str] = field(default_factory=lambda: ["5m", "10m", "15m", "30m", "1h", "1D", "1mo"])
    chunk_months: int = 1

@dataclass
class WorkersConfig:
    num_workers: int = 10
    max_workers: int = 16
    queue_timeout_seconds: float = 2.0

@dataclass
class RateLimitConfig:
    requests_per_second: float = 25.0
    requests_per_minute: float = 1200.0
    requests_per_30_minutes: float = 36000.0
    cooldown_on_429_seconds: float = 3.0

@dataclass
class RetryConfig:
    max_attempts: int = 5
    initial_delay_ms: int = 500
    max_delay_ms: int = 30000
    backoff_multiplier: float = 2.0
    jitter_factor: float = 0.25

@dataclass
class StorageConfig:
    data_dir: str = r"D:\DATA"
    db_filename: str = "market_data.duckdb"
    parquet_dir_name: str = "parquet"
    sync_csv: bool = False
    sync_parquet: bool = True
    batch_size: int = 2000

@dataclass
class ValidationConfig:
    strict_ohlc: bool = True
    filter_zero_volume: bool = False

class AppConfig:
    def __init__(self, base_dir: str = None):
        if base_dir is None:
            # Trade root directory
            self.base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        else:
            self.base_dir = os.path.abspath(base_dir)

        self.config_dir = os.path.join(self.base_dir, "config")
        self.data_dir = os.getenv("DATA_DIR", r"D:\DATA")
        os.makedirs(self.data_dir, exist_ok=True)
        self.ohlcv_dir = os.path.join(self.data_dir, "OHLCV")
        self.parquet_dir = os.path.join(self.data_dir, "parquet")
        os.makedirs(self.ohlcv_dir, exist_ok=True)
        os.makedirs(self.parquet_dir, exist_ok=True)
        self.instruments_file = os.path.join(self.base_dir, "INSTRUMENTS", "INSTRUMENTS.csv")
        self.env_path = os.path.join(self.config_dir, ".env")
        self.json_config_path = os.path.join(self.config_dir, "historical_config.json")

        self.historical = HistoricalConfig()
        self.workers = WorkersConfig()
        self.rate_limit = RateLimitConfig()
        self.retry = RetryConfig()
        self.storage = StorageConfig()
        self.validation = ValidationConfig()

        self._load_env()
        self._load_json_config()

    def _load_env(self):
        if os.path.exists(self.env_path):
            load_dotenv(self.env_path, override=True)
        self.access_token = (
            os.getenv("ACCESS_TOKEN", "") or
            os.getenv("UPSTOX_ACCESS_TOKEN", "") or
            os.getenv("UPSTOX_TOKEN", "")
        ).strip().strip('"\'')
        if self.access_token.startswith("Bearer "):
            self.access_token = self.access_token[7:].strip()

    def _load_json_config(self):
        if os.path.exists(self.json_config_path):
            try:
                with open(self.json_config_path, "r", encoding="utf-8") as f:
                    data = json.load(f)

                if "historical" in data:
                    h = data["historical"]
                    self.historical = HistoricalConfig(
                        base_unit=h.get("base_unit", self.historical.base_unit),
                        base_interval=h.get("base_interval", self.historical.base_interval),
                        default_start_date=h.get("default_start_date", self.historical.default_start_date),
                        timezone=h.get("timezone", self.historical.timezone),
                        timeframes=h.get("timeframes", self.historical.timeframes),
                        chunk_months=h.get("chunk_months", self.historical.chunk_months)
                    )

                if "workers" in data:
                    w = data["workers"]
                    self.workers = WorkersConfig(
                        num_workers=w.get("num_workers", self.workers.num_workers),
                        max_workers=w.get("max_workers", self.workers.max_workers),
                        queue_timeout_seconds=w.get("queue_timeout_seconds", self.workers.queue_timeout_seconds)
                    )

                if "rate_limit" in data:
                    r = data["rate_limit"]
                    self.rate_limit = RateLimitConfig(
                        requests_per_second=float(r.get("requests_per_second", self.rate_limit.requests_per_second)),
                        requests_per_minute=float(r.get("requests_per_minute", self.rate_limit.requests_per_minute)),
                        requests_per_30_minutes=float(r.get("requests_per_30_minutes", self.rate_limit.requests_per_30_minutes)),
                        cooldown_on_429_seconds=float(r.get("cooldown_on_429_seconds", self.rate_limit.cooldown_on_429_seconds))
                    )

                if "retry" in data:
                    rt = data["retry"]
                    self.retry = RetryConfig(
                        max_attempts=int(rt.get("max_attempts", self.retry.max_attempts)),
                        initial_delay_ms=int(rt.get("initial_delay_ms", self.retry.initial_delay_ms)),
                        max_delay_ms=int(rt.get("max_delay_ms", self.retry.max_delay_ms)),
                        backoff_multiplier=float(rt.get("backoff_multiplier", self.retry.backoff_multiplier)),
                        jitter_factor=float(rt.get("jitter_factor", self.retry.jitter_factor))
                    )

                if "storage" in data:
                    s = data["storage"]
                    custom_data_dir = s.get("data_dir", self.storage.data_dir)
                    if custom_data_dir:
                        self.data_dir = os.path.abspath(custom_data_dir)
                        self.ohlcv_dir = os.path.join(self.data_dir, "OHLCV")
                        self.parquet_dir = os.path.join(self.data_dir, "parquet")
                        os.makedirs(self.data_dir, exist_ok=True)
                        os.makedirs(self.ohlcv_dir, exist_ok=True)
                        os.makedirs(self.parquet_dir, exist_ok=True)
                    self.storage = StorageConfig(
                        data_dir=self.data_dir,
                        db_filename=s.get("db_filename", self.storage.db_filename),
                        sync_csv=bool(s.get("sync_csv", self.storage.sync_csv)),
                        sync_parquet=bool(s.get("sync_parquet", self.storage.sync_parquet)),
                        batch_size=int(s.get("batch_size", self.storage.batch_size))
                    )

                if "validation" in data:
                    v = data["validation"]
                    self.validation = ValidationConfig(
                        strict_ohlc=bool(v.get("strict_ohlc", self.validation.strict_ohlc)),
                        filter_zero_volume=bool(v.get("filter_zero_volume", self.validation.filter_zero_volume))
                    )
            except Exception as e:
                print(f"[WARN] Error reading config file {self.json_config_path}: {e}")

    @property
    def db_path(self) -> str:
        return os.path.join(self.data_dir, self.storage.db_filename)

