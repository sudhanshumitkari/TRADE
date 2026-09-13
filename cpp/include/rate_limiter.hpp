#pragma once

#include <mutex>
#include <condition_variable>
#include <deque>
#include <chrono>
#include <optional>
#include "types.hpp"

namespace trade {

class CentralRateLimiter {
public:
    explicit CentralRateLimiter(const RateLimitConfig& config = RateLimitConfig{});

    bool acquire(std::optional<std::chrono::milliseconds> timeout = std::nullopt);
    void notify_429(std::optional<double> retry_after_seconds = std::nullopt);
    void notify_success();
    void update_config(const RateLimitConfig& config);

private:
    std::mutex mtx_;
    std::condition_variable cv_;

    double rps_;
    double rpm_;
    double rp30m_;
    double cooldown_429_base_;

    std::deque<std::chrono::steady_clock::time_point> second_window_;
    std::deque<std::chrono::steady_clock::time_point> minute_window_;
    std::deque<std::chrono::steady_clock::time_point> thirty_min_window_;

    std::chrono::steady_clock::time_point pause_until_{};
    int consecutive_429s_{0};
};

} // namespace trade

