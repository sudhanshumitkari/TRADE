#include "../include/engine.hpp"
#include <iostream>
#include <sstream>
#include <iomanip>
#include <chrono>

namespace trade {

HistoricalEngine::HistoricalEngine(
    const EngineConfig& config,
    LogCallback log_cb,
    ProgressCallback prog_cb,
    InstrumentProgressCallback inst_prog_cb
) : config_(config),
    log_cb_(log_cb),
    prog_cb_(prog_cb),
    inst_prog_cb_(inst_prog_cb) {
    rate_limiter_ = std::make_shared<CentralRateLimiter>(config_.rate_limit);
    api_client_ = std::make_shared<UpstoxApiClient>(config_.access_token, rate_limiter_, config_.retry);
}

HistoricalEngine::~HistoricalEngine() {
    stop();
}

void HistoricalEngine::log(const std::string& msg, const std::string& level) {
    if (log_cb_) {
        log_cb_(msg, level);
    } else {
        std::cout << "[" << level << "] " << msg << std::endl;
    }
}

void HistoricalEngine::stop() {
    stop_flag_.store(true);
    job_queue_.request_stop();
    for (auto& t : worker_threads_) {
        if (t.joinable()) {
            t.join();
        }
    }
    worker_threads_.clear();
}

bool HistoricalEngine::is_running() const {
    return !stop_flag_.load();
}

std::vector<DownloadJob> HistoricalEngine::build_jobs(
    const std::vector<std::pair<std::string, std::string>>& instruments,
    const std::string& default_start,
    const std::string& target_end
) {
    std::vector<DownloadJob> jobs;
    int job_id_seq = 0;

    for (const auto& [key, name] : instruments) {
        std::string safe_name = name;
        for (char& c : safe_name) {
            if (c == '(' || c == ')' || c == ' ') c = '_';
        }

        // For demo/standalone, generate sample 1-month chunk jobs
        job_id_seq++;
        DownloadJob job;
        job.job_id = "job_" + std::to_string(job_id_seq);
        job.instrument_key = key;
        job.instrument_name = name;
        job.safe_name = safe_name;
        job.from_date = default_start.empty() ? "2025-01-01" : default_start;
        job.to_date = target_end.empty() ? "2025-02-01" : target_end;
        jobs.push_back(job);
    }

    return jobs;
}

void HistoricalEngine::worker_loop(int worker_id) {
    active_workers_count_++;

    while (!stop_flag_.load()) {
        auto opt_job = job_queue_.pop(std::chrono::milliseconds(500));
        if (!opt_job) {
            if (job_queue_.is_stopped() || job_queue_.empty()) {
                break;
            }
            continue;
        }

        auto job = *opt_job;
        job.status = JobStatus::RUNNING;

        auto [success, body, err_msg, latency_ms] = api_client_->fetch_candles_raw(
            job.instrument_key, job.from_date, job.to_date, &stop_flag_
        );

        bool is_429 = err_msg.find("429") != std::string::npos;
        metrics_.record_request(success, latency_ms, is_429);

        if (success) {
            auto [candles, valid_count, dropped_count] = CandleValidator::validate_and_parse_json(
                job.instrument_key, body, true
            );

            metrics_.record_candles_downloaded(valid_count);
            job.candles_downloaded = valid_count;
            job.status = JobStatus::SUCCESS;

            success_jobs_++;
            completed_jobs_++;

            log("[" + job.instrument_name + "] " + job.from_date + " -> " + job.to_date + ": " +
                std::to_string(valid_count) + " candles validated", "SUCCESS");
        } else {
            job.status = JobStatus::FAILED;
            job.error_message = err_msg;
            failed_jobs_++;
            completed_jobs_++;

            log("[" + job.instrument_name + "] " + job.from_date + " -> " + job.to_date + " FAILED: " + err_msg, "ERROR");
        }

        if (prog_cb_) {
            auto stats = metrics_.get_telemetry_snapshot();
            stats.completed_jobs = completed_jobs_.load();
            stats.total_jobs = total_jobs_.load();
            stats.success_jobs = success_jobs_.load();
            stats.failed_jobs = failed_jobs_.load();
            stats.active_workers = active_workers_count_.load();
            stats.current_instrument = job.instrument_name;
            stats.current_range = job.from_date + " -> " + job.to_date;
            prog_cb_(completed_jobs_.load(), total_jobs_.load(), stats);
        }
    }

    active_workers_count_--;
}

TelemetryStats HistoricalEngine::run(
    const std::vector<std::pair<std::string, std::string>>& instruments,
    int num_workers,
    const std::string& default_start,
    const std::string& target_end
) {
    stop_flag_.store(false);
    completed_jobs_.store(0);
    success_jobs_.store(0);
    failed_jobs_.store(0);

    metrics_.start();

    auto jobs = build_jobs(instruments, default_start, target_end);
    total_jobs_.store(static_cast<int>(jobs.size()));

    log("Starting C++ Historical Engine with " + std::to_string(num_workers) + " workers across " +
        std::to_string(jobs.size()) + " jobs...", "INFO");

    job_queue_.clear();
    job_queue_.push_batch(jobs);

    worker_threads_.clear();
    for (int i = 0; i < num_workers; ++i) {
        worker_threads_.emplace_back(&HistoricalEngine::worker_loop, this, i + 1);
    }

    for (auto& t : worker_threads_) {
        if (t.joinable()) {
            t.join();
        }
    }
    worker_threads_.clear();

    metrics_.stop();
    log(metrics_.format_summary(), "INFO");
    return metrics_.get_telemetry_snapshot();
}

} // namespace trade

