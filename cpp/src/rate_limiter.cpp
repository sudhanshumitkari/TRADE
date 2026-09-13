#include "../include/rate_limiter.hpp"
#include <thread>
#include <algorithm>

namespace trade {

CentralRateLimiter::CentralRateLimiter(const RateLimitConfig& config)
    : rps_(config.requests_per_second),
      rpm_(config.requests_per_minute),
      rp30m_(config.requests_per_30_minutes),
      cooldown_429_base_(config.cooldown_on_429_seconds) {}

bool CentralRateLimiter::acquire(std::optional<std::chrono::milliseconds> timeout) {
    auto start_time = std::chrono::steady_clock::now();
    std::unique_lock<std::mutex> lock(mtx_);

    while (true) {
        auto now = std::chrono::steady_clock::now();

        if (timeout && (now - start_time) >= *timeout) {
            return false;
        }

        // Check if under 429 cooldown
        if (now < pause_until_) {
            auto sleep_dur = pause_until_ - now;
            if (timeout) {
                sleep_dur = std::min(sleep_dur, *timeout - (now - start_time));
            }
            cv_.wait_for(lock, std::max(std::chrono::milliseconds(10), std::chrono::duration_cast<std::chrono::milliseconds>(sleep_dur)));
            continue;
        }

        // Evict expired timestamps from sliding windows
        auto one_sec_ago = now - std::chrono::seconds(1);
        while (!second_window_.empty() && second_window_.front() <= one_sec_ago) {
            second_window_.pop_front();
        }

        auto one_min_ago = now - std::chrono::minutes(1);
        while (!minute_window_.empty() && minute_window_.front() <= one_min_ago) {
            minute_window_.pop_front();
        }

        auto thirty_min_ago = now - std::chrono::minutes(30);
        while (!thirty_min_window_.empty() && thirty_min_window_.front() <= thirty_min_ago) {
            thirty_min_window_.pop_front();
        }

        // Check if limits exceeded
        std::chrono::milliseconds wait_time(0);

        if (second_window_.size() >= static_cast<size_t>(rps_)) {
            auto time_to_free = std::chrono::duration_cast<std::chrono::milliseconds>(
                second_window_.front() + std::chrono::seconds(1) - now + std::chrono::milliseconds(5)
            );
            wait_time = std::max(wait_time, time_to_free);
        }

        if (minute_window_.size() >= static_cast<size_t>(rpm_)) {
            auto time_to_free = std::chrono::duration_cast<std::chrono::milliseconds>(
                minute_window_.front() + std::chrono::minutes(1) - now + std::chrono::milliseconds(10)
            );
            wait_time = std::max(wait_time, time_to_free);
        }

        if (thirty_min_window_.size() >= static_cast<size_t>(rp30m_)) {
            auto time_to_free = std::chrono::duration_cast<std::chrono::milliseconds>(
                thirty_min_window_.front() + std::chrono::minutes(30) - now + std::chrono::milliseconds(100)
            );
            wait_time = std::max(wait_time, time_to_free);
        }

        if (wait_time <= std::chrono::milliseconds(0)) {
            // Acquired token!
            second_window_.push_back(now);
            minute_window_.push_back(now);
            thirty_min_window_.push_back(now);
            return true;
        } else {
            if (timeout && (now - start_time + wait_time) > *timeout) {
                return false;
            }
            cv_.wait_for(lock, std::max(std::chrono::milliseconds(10), wait_time));
        }
    }
}

void CentralRateLimiter::notify_429(std::optional<double> retry_after_seconds) {
    std::lock_guard<std::mutex> lock(mtx_);
    consecutive_429s_++;
    auto now = std::chrono::steady_clock::now();
    double cooldown_sec = retry_after_seconds.value_or(cooldown_429_base_ * consecutive_429s_);
    auto cooldown_dur = std::chrono::milliseconds(static_cast<int64_t>(cooldown_sec * 1000.0));
    pause_until_ = std::max(pause_until_, now + cooldown_dur);
    second_window_.clear();
    cv_.notify_all();
}

void CentralRateLimiter::notify_success() {
    std::lock_guard<std::mutex> lock(mtx_);
    if (consecutive_429s_ > 0) {
        consecutive_429s_ = 0;
    }
}

void CentralRateLimiter::update_config(const RateLimitConfig& config) {
    std::lock_guard<std::mutex> lock(mtx_);
    rps_ = config.requests_per_second;
    rpm_ = config.requests_per_minute;
    rp30m_ = config.requests_per_30_minutes;
    cooldown_429_base_ = config.cooldown_on_429_seconds;
    cv_.notify_all();
}

} // namespace trade

