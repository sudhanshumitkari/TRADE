#pragma once

#include <string>
#include <vector>
#include <memory>
#include <thread>
#include <functional>
#include <atomic>
#include "types.hpp"
#include "rate_limiter.hpp"
#include "job_queue.hpp"
#include "validator.hpp"
#include "aggregator.hpp"
#include "metrics.hpp"
#include "api_client.hpp"

namespace trade {

class HistoricalEngine {
public:
    using LogCallback = std::function<void(const std::string& msg, const std::string& level)>;
    using ProgressCallback = std::function<void(int completed_jobs, int total_jobs, const TelemetryStats& stats)>;
    using InstrumentProgressCallback = std::function<void(const std::string& name, int pct)>;

    explicit HistoricalEngine(
        const EngineConfig& config = EngineConfig{},
        LogCallback log_cb = nullptr,
        ProgressCallback prog_cb = nullptr,
        InstrumentProgressCallback inst_prog_cb = nullptr
    );
    ~HistoricalEngine();

    void stop();
    bool is_running() const;

    TelemetryStats run(
        const std::vector<std::pair<std::string, std::string>>& instruments, // (key, name)
        int num_workers = 6,
        const std::string& default_start = "2022-01-01",
        const std::string& target_end = ""
    );

    std::vector<DownloadJob> build_jobs(
        const std::vector<std::pair<std::string, std::string>>& instruments,
        const std::string& default_start,
        const std::string& target_end
    );

private:
    void worker_loop(int worker_id);
    void log(const std::string& msg, const std::string& level = "INFO");

    EngineConfig config_;
    LogCallback log_cb_;
    ProgressCallback prog_cb_;
    InstrumentProgressCallback inst_prog_cb_;

    std::shared_ptr<CentralRateLimiter> rate_limiter_;
    std::shared_ptr<UpstoxApiClient> api_client_;
    ThreadSafeJobQueue job_queue_;
    MetricsTracker metrics_;

    std::atomic<bool> stop_flag_{false};
    std::atomic<int> active_workers_count_{0};
    std::vector<std::thread> worker_threads_;

    std::atomic<int> total_jobs_{0};
    std::atomic<int> completed_jobs_{0};
    std::atomic<int> success_jobs_{0};
    std::atomic<int> failed_jobs_{0};
};

} // namespace trade

