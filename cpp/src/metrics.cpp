#include "../include/metrics.hpp"
#include <sstream>
#include <iomanip>

namespace trade {

MetricsTracker::MetricsTracker() {
    start();
}

void MetricsTracker::start() {
    std::lock_guard<std::mutex> lock(mtx_);
    start_time_ = std::chrono::steady_clock::now();
    is_stopped_ = false;
}

void MetricsTracker::stop() {
    std::lock_guard<std::mutex> lock(mtx_);
    end_time_ = std::chrono::steady_clock::now();
    is_stopped_ = true;
}

void MetricsTracker::record_request(bool success, double latency_ms, bool is_429, bool is_retry) {
    std::lock_guard<std::mutex> lock(mtx_);
    total_requests_++;
    if (success) {
        successful_requests_++;
    } else {
        failed_requests_++;
    }

    if (is_429) count_429_++;
    if (is_retry) retry_count_++;
    if (latency_ms > 0) latencies_ms_.push_back(latency_ms);
}

void MetricsTracker::record_candles_downloaded(size_t count) {
    std::lock_guard<std::mutex> lock(mtx_);
    total_candles_downloaded_ += count;
}

void MetricsTracker::record_db_write_time(double sec) {
    std::lock_guard<std::mutex> lock(mtx_);
    db_write_time_sec_ += sec;
}

void MetricsTracker::record_aggregation_time(double sec) {
    std::lock_guard<std::mutex> lock(mtx_);
    aggregation_time_sec_ += sec;
}

void MetricsTracker::record_parquet_time(double sec) {
    std::lock_guard<std::mutex> lock(mtx_);
    parquet_time_sec_ += sec;
}

TelemetryStats MetricsTracker::get_telemetry_snapshot() const {
    std::lock_guard<std::mutex> lock(mtx_);
    TelemetryStats s;

    auto now = is_stopped_ ? end_time_ : std::chrono::steady_clock::now();
    s.total_duration_sec = std::chrono::duration<double>(now - start_time_).count();

    s.total_requests = total_requests_;
    s.successful_requests = successful_requests_;
    s.failed_requests = failed_requests_;
    s.count_429 = count_429_;
    s.retry_count = retry_count_;
    s.total_candles_downloaded = total_candles_downloaded_;

    if (s.total_duration_sec > 0) {
        s.candles_per_sec = static_cast<double>(total_candles_downloaded_) / s.total_duration_sec;
        s.requests_per_sec = static_cast<double>(total_requests_) / s.total_duration_sec;
    }

    s.db_write_time_sec = db_write_time_sec_;
    s.aggregation_time_sec = aggregation_time_sec_;
    s.parquet_time_sec = parquet_time_sec_;

    if (!latencies_ms_.empty()) {
        std::vector<double> sorted = latencies_ms_;
        std::sort(sorted.begin(), sorted.end());

        double sum = std::accumulate(sorted.begin(), sorted.end(), 0.0);
        s.avg_latency_ms = sum / sorted.size();

        size_t idx50 = static_cast<size_t>(sorted.size() * 0.50);
        size_t idx95 = static_cast<size_t>(sorted.size() * 0.95);
        size_t idx99 = static_cast<size_t>(sorted.size() * 0.99);

        s.p50_latency_ms = sorted[std::min(idx50, sorted.size() - 1)];
        s.p95_latency_ms = sorted[std::min(idx95, sorted.size() - 1)];
        s.p99_latency_ms = sorted[std::min(idx99, sorted.size() - 1)];
    }

    return s;
}

std::string MetricsTracker::format_summary() const {
    auto s = get_telemetry_snapshot();
    std::ostringstream ss;
    ss << "=================================================================\n"
       << "             C++ HISTORICAL ENGINE PERFORMANCE SUMMARY           \n"
       << "=================================================================\n"
       << " Total Duration            : " << std::fixed << std::setprecision(2) << s.total_duration_sec << " seconds\n"
       << " Total 1-min Candles Saved : " << s.total_candles_downloaded << "\n"
       << " Throughput (Candles/sec)  : " << std::fixed << std::setprecision(1) << s.candles_per_sec << " candles/sec\n"
       << " API Requests Total        : " << s.total_requests << " (" << std::setprecision(2) << s.requests_per_sec << " req/sec)\n"
       << " API Success / Failed      : " << s.successful_requests << " / " << s.failed_requests << "\n"
       << " Rate Limit 429 Count      : " << s.count_429 << "\n"
       << " Total Retries Triggered   : " << s.retry_count << "\n"
       << "-----------------------------------------------------------------\n"
       << " Latency - Average         : " << std::fixed << std::setprecision(1) << s.avg_latency_ms << " ms\n"
       << " Latency - P50 (Median)    : " << s.p50_latency_ms << " ms\n"
       << " Latency - P95             : " << s.p95_latency_ms << " ms\n"
       << " Latency - P99             : " << s.p99_latency_ms << " ms\n"
       << "-----------------------------------------------------------------\n"
       << " Database Write Time       : " << std::setprecision(3) << s.db_write_time_sec << " seconds\n"
       << " Multi-TF Aggregation Time : " << s.aggregation_time_sec << " seconds\n"
       << " Parquet Partition Time    : " << s.parquet_time_sec << " seconds\n"
       << "=================================================================";
    return ss.str();
}

} // namespace trade

