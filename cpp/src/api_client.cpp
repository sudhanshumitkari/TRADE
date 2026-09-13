#include "../include/api_client.hpp"
#include <chrono>
#include <thread>
#include <random>
#include <sstream>
#include <iostream>

#if defined(_WIN32)
#ifndef WIN32_LEAN_AND_MEAN
#define WIN32_LEAN_AND_MEAN
#endif
#ifndef NOMINMAX
#define NOMINMAX
#endif
#include <windows.h>
#include <winhttp.h>
#pragma comment(lib, "winhttp.lib")
#endif

namespace trade {

struct UpstoxApiClient::Impl {
#if defined(_WIN32)
    HINTERNET hSession{nullptr};
    HINTERNET hConnect{nullptr};

    Impl() {
        // Initialize WinHTTP Session with Keep-Alive connection pooling enabled
        hSession = WinHttpOpen(
            L"Upstox-Historical-Engine/2.0",
            WINHTTP_ACCESS_TYPE_DEFAULT_PROXY,
            WINHTTP_NO_PROXY_NAME,
            WINHTTP_NO_PROXY_BYPASS,
            0
        );

        if (hSession) {
            // Enable HTTP/2 and modern TLS protocols
            DWORD protocols = WINHTTP_FLAG_SECURE_PROTOCOL_TLS1_2 | WINHTTP_FLAG_SECURE_PROTOCOL_TLS1_3;
            WinHttpSetOption(hSession, WINHTTP_OPTION_SECURE_PROTOCOLS, &protocols, sizeof(protocols));

            // Set timeouts: resolve=10s, connect=10s, send=15s, receive=30s
            WinHttpSetTimeouts(hSession, 10000, 10000, 15000, 30000);

            // Connect to api.upstox.com
            hConnect = WinHttpConnect(
                hSession,
                L"api.upstox.com",
                INTERNET_DEFAULT_HTTPS_PORT,
                0
            );
        }
    }

    ~Impl() {
        if (hConnect) WinHttpCloseHandle(hConnect);
        if (hSession) WinHttpCloseHandle(hSession);
    }
#endif
};

UpstoxApiClient::UpstoxApiClient(
    const std::string& access_token,
    std::shared_ptr<CentralRateLimiter> rate_limiter,
    const RetryConfig& retry_config
) : access_token_(access_token),
    rate_limiter_(rate_limiter),
    retry_config_(retry_config),
    pImpl_(std::make_unique<Impl>()) {}

UpstoxApiClient::~UpstoxApiClient() = default;

std::string UpstoxApiClient::build_url_path(
    const std::string& instrument_key,
    const std::string& from_date,
    const std::string& to_date,
    const std::string& unit,
    int interval
) const {
    std::ostringstream ss;
    ss << "/v3/historical-candle/"
       << instrument_key << "/"
       << unit << "/"
       << interval << "/"
       << to_date << "/"
       << from_date;
    return ss.str();
}

std::tuple<bool, std::string, std::string, double> UpstoxApiClient::fetch_candles_raw(
    const std::string& instrument_key,
    const std::string& from_date,
    const std::string& to_date,
    const std::atomic<bool>* stop_flag
) {
    std::string path = build_url_path(instrument_key, from_date, to_date, "minutes", 1);
    int attempt = 0;
    double current_delay_sec = retry_config_.initial_delay_ms / 1000.0;
    std::mt19937 rng(std::random_device{}());

    while (attempt < retry_config_.max_attempts) {
        if (stop_flag && stop_flag->load()) {
            return {false, "", "Operation cancelled by user", 0.0};
        }

        attempt++;

        // Rate limiter token
        if (rate_limiter_) {
            if (!rate_limiter_->acquire(std::chrono::seconds(60))) {
                if (stop_flag && stop_flag->load()) {
                    return {false, "", "Cancelled during rate limit wait", 0.0};
                }
            }
        }

#if defined(_WIN32)
        if (!pImpl_->hConnect) {
            return {false, "", "Failed to initialize WinHTTP connection handle", 0.0};
        }

        std::wstring wpath(path.begin(), path.end());
        auto req_start = std::chrono::steady_clock::now();

        HINTERNET hRequest = WinHttpOpenRequest(
            pImpl_->hConnect,
            L"GET",
            wpath.c_str(),
            nullptr,
            WINHTTP_NO_REFERER,
            WINHTTP_DEFAULT_ACCEPT_TYPES,
            WINHTTP_FLAG_SECURE
        );

        if (!hRequest) {
            return {false, "", "WinHttpOpenRequest failed", 0.0};
        }

        // Build headers
        std::wstring headers = L"Accept: application/json\r\n";
        if (!access_token_.empty()) {
            std::string auth_str = "Authorization: Bearer " + access_token_ + "\r\n";
            headers += std::wstring(auth_str.begin(), auth_str.end());
        }

        BOOL bResults = WinHttpSendRequest(
            hRequest,
            headers.c_str(),
            static_cast<DWORD>(headers.length()),
            nullptr,
            0,
            0,
            0
        );

        if (bResults) {
            bResults = WinHttpReceiveResponse(hRequest, nullptr);
        }

        auto req_end = std::chrono::steady_clock::now();
        double latency_ms = std::chrono::duration<double, std::milli>(req_end - req_start).count();

        if (bResults) {
            DWORD statusCode = 0;
            DWORD size = sizeof(statusCode);
            WinHttpQueryHeaders(
                hRequest,
                WINHTTP_QUERY_STATUS_CODE | WINHTTP_QUERY_FLAG_NUMBER,
                WINHTTP_HEADER_NAME_BY_INDEX,
                &statusCode,
                &size,
                WINHTTP_NO_HEADER_INDEX
            );

            // Read response payload
            std::string response_buffer;
            DWORD bytesAvailable = 0;
            while (WinHttpQueryDataAvailable(hRequest, &bytesAvailable) && bytesAvailable > 0) {
                std::vector<char> temp(bytesAvailable + 1, 0);
                DWORD bytesRead = 0;
                if (WinHttpReadData(hRequest, temp.data(), bytesAvailable, &bytesRead)) {
                    response_buffer.append(temp.data(), bytesRead);
                }
            }

            WinHttpCloseHandle(hRequest);

            if (statusCode == 200) {
                if (rate_limiter_) rate_limiter_->notify_success();
                return {true, response_buffer, "", latency_ms};
            } else if (statusCode == 429) {
                if (rate_limiter_) rate_limiter_->notify_429();
                if (attempt >= retry_config_.max_attempts) {
                    return {false, "", "HTTP 429 Rate limit exceeded", latency_ms};
                }
                std::uniform_real_distribution<double> dist(-retry_config_.jitter_factor, retry_config_.jitter_factor);
                double jitter = dist(rng) * current_delay_sec;
                std::this_thread::sleep_for(std::chrono::milliseconds(static_cast<int64_t>(std::max(0.2, current_delay_sec + jitter) * 1000)));
                current_delay_sec = std::min(retry_config_.max_delay_ms / 1000.0, current_delay_sec * retry_config_.backoff_multiplier);
                continue;
            } else if (statusCode >= 500 && statusCode <= 504) {
                if (attempt >= retry_config_.max_attempts) {
                    return {false, "", "HTTP " + std::to_string(statusCode) + " Server error", latency_ms};
                }
                std::this_thread::sleep_for(std::chrono::milliseconds(static_cast<int64_t>(current_delay_sec * 1000)));
                current_delay_sec = std::min(retry_config_.max_delay_ms / 1000.0, current_delay_sec * retry_config_.backoff_multiplier);
                continue;
            } else {
                return {false, "", "HTTP " + std::to_string(statusCode) + " Permanent error: " + response_buffer, latency_ms};
            }
        } else {
            WinHttpCloseHandle(hRequest);
            if (attempt >= retry_config_.max_attempts) {
                return {false, "", "WinHTTP request failed with error code: " + std::to_string(GetLastError()), latency_ms};
            }
            std::this_thread::sleep_for(std::chrono::milliseconds(static_cast<int64_t>(current_delay_sec * 1000)));
            current_delay_sec = std::min(retry_config_.max_delay_ms / 1000.0, current_delay_sec * retry_config_.backoff_multiplier);
            continue;
        }
#else
        return {false, "", "Non-Windows platform not supported in this build", 0.0};
#endif
    }

    return {false, "", "Failed after maximum retries", 0.0};
}

} // namespace trade
