#pragma once

#include <string>
#include <vector>
#include <mutex>
#include <chrono>
#include <algorithm>
#include <numeric>
#include "types.hpp"

namespace trade {

class CheckpointManager {
public:
    virtual ~CheckpointManager() = default;

    virtual void record_chunk_start(const std::string& key, const std::string& from_date, const std::string& to_date) = 0;
    virtual void record_chunk_success(const std::string& key, const std::string& from_date, const std::string& to_date, size_t count) = 0;
    virtual void record_chunk_failure(const std::string& key, const std::string& from_date, const std::string& to_date, const std::string& error) = 0;
    virtual bool is_chunk_completed(const std::string& key, const std::string& from_date, const std::string& to_date) = 0;
};

class MetricsTracker {
public:
    MetricsTracker();

    void start();
    void stop();

    void record_request(bool success, double latency_ms, bool is_429 = false, bool is_retry = false);
    void record_candles_downloaded(size_t count);
    void record_db_write_time(double sec);
    void record_aggregation_time(double sec);
    void record_parquet_time(double sec);

    TelemetryStats get_telemetry_snapshot() const;
    std::string format_summary() const;

private:
    mutable std::mutex mtx_;
    std::chrono::steady_clock::time_point start_time_;
    std::chrono::steady_clock::time_point end_time_;
    bool is_stopped_{false};

    int total_requests_{0};
    int successful_requests_{0};
    int failed_requests_{0};
    int count_429_{0};
    int retry_count_{0};

    std::vector<double> latencies_ms_;
    size_t total_candles_downloaded_{0};
    double db_write_time_sec_{0.0};
    double aggregation_time_sec_{0.0};
    double parquet_time_sec_{0.0};
};

} // namespace trade

