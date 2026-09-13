#pragma once

#include <string>
#include <vector>
#include <memory>
#include <atomic>
#include "types.hpp"
#include "rate_limiter.hpp"

namespace trade {

class UpstoxApiClient {
public:
    UpstoxApiClient(
        const std::string& access_token,
        std::shared_ptr<CentralRateLimiter> rate_limiter,
        const RetryConfig& retry_config = RetryConfig{}
    );
    ~UpstoxApiClient();

    std::string build_url_path(
        const std::string& instrument_key,
        const std::string& from_date,
        const std::string& to_date,
        const std::string& unit = "minutes",
        int interval = 1
    ) const;

    // Executes HTTP request with connection reuse, centralized rate limiting, and exponential backoff
    // Returns (success, response_body_json, error_message, latency_ms)
    std::tuple<bool, std::string, std::string, double> fetch_candles_raw(
        const std::string& instrument_key,
        const std::string& from_date,
        const std::string& to_date,
        const std::atomic<bool>* stop_flag = nullptr
    );

private:
    std::string access_token_;
    std::shared_ptr<CentralRateLimiter> rate_limiter_;
    RetryConfig retry_config_;

    struct Impl;
    std::unique_ptr<Impl> pImpl_;
};

} // namespace trade

