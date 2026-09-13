#pragma once

#include <string>
#include <vector>
#include <cstdint>
#include <chrono>
#include <optional>

namespace trade {

enum class JobStatus {
    PENDING,
    RUNNING,
    SUCCESS,
    FAILED,
    RETRYING
};

inline std::string to_string(JobStatus status) {
    switch (status) {
        case JobStatus::PENDING: return "PENDING";
        case JobStatus::RUNNING: return "RUNNING";
        case JobStatus::SUCCESS: return "SUCCESS";
        case JobStatus::FAILED: return "FAILED";
        case JobStatus::RETRYING: return "RETRYING";
    }
    return "UNKNOWN";
}

struct Candle {
    std::string instrument_key;
    int64_t timestamp_epoch_sec = 0; // UTC Epoch seconds
    std::string timestamp_iso;       // ISO8601 string in Asia/Kolkata
    double open = 0.0;
    double high = 0.0;
    double low = 0.0;
    double close = 0.0;
    int64_t volume = 0;
    int64_t open_interest = 0;
};

struct DownloadJob {
    std::string job_id;
    std::string instrument_key;
    std::string instrument_name;
    std::string safe_name;
    std::string from_date; // YYYY-MM-DD
    std::string to_date;   // YYYY-MM-DD
    int attempt = 0;
    JobStatus status = JobStatus::PENDING;
    size_t candles_downloaded = 0;
    std::string error_message;
};

struct RateLimitConfig {
    double requests_per_second = 25.0;
    double requests_per_minute = 450.0;
    double requests_per_30_minutes = 1800.0;
    double cooldown_on_429_seconds = 5.0;
};

struct RetryConfig {
    int max_attempts = 5;
    int initial_delay_ms = 500;
    int max_delay_ms = 30000;
    double backoff_multiplier = 2.0;
    double jitter_factor = 0.25;
};

struct StorageConfig {
    std::string duckdb_path = "data/market_data.duckdb";
    std::string parquet_dir = "data/parquet";
    std::string ohlcv_dir = "data/OHLCV";
    bool sync_csv = true;
    bool sync_parquet = true;
};

struct HistoricalConfig {
    std::string base_unit = "minutes";
    int base_interval = 1;
    std::string default_start_date = "2022-01-01";
    std::string timezone = "Asia/Kolkata";
    std::vector<std::string> timeframes = {"5m", "10m", "15m", "30m", "1h", "1D", "1mo"};
    int chunk_months = 1;
};

struct EngineConfig {
    std::string access_token;
    int num_workers = 6;
    RateLimitConfig rate_limit;
    RetryConfig retry;
    StorageConfig storage;
    HistoricalConfig historical;
};

struct TelemetryStats {
    double total_duration_sec = 0.0;
    int total_requests = 0;
    int successful_requests = 0;
    int failed_requests = 0;
    int count_429 = 0;
    int retry_count = 0;
    size_t total_candles_downloaded = 0;
    double candles_per_sec = 0.0;
    double requests_per_sec = 0.0;
    double avg_latency_ms = 0.0;
    double p50_latency_ms = 0.0;
    double p95_latency_ms = 0.0;
    double p99_latency_ms = 0.0;
    double db_write_time_sec = 0.0;
    double aggregation_time_sec = 0.0;
    double parquet_time_sec = 0.0;
    int active_workers = 0;
    int completed_jobs = 0;
    int total_jobs = 0;
    int success_jobs = 0;
    int failed_jobs = 0;
    std::string current_instrument;
    std::string current_range;
};

} // namespace trade
