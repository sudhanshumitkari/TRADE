#include "../include/validator.hpp"
#include <sstream>
#include <iomanip>
#include <ctime>
#include <algorithm>
#include <map>

namespace trade {

bool CandleValidator::is_valid_candle(const Candle& c, bool strict) {
    if (c.timestamp_epoch_sec <= 0) return false;
    if (c.open <= 0.0 || c.high <= 0.0 || c.low <= 0.0 || c.close <= 0.0) return false;
    if (c.volume < 0 || c.open_interest < 0) return false;
    if (strict) {
        if (c.high < c.low) return false;
        if (c.high < c.open || c.high < c.close) return false;
        if (c.low > c.open || c.low > c.close) return false;
    }
    return true;
}

int64_t CandleValidator::parse_iso_timestamp(const std::string& iso_str) {
    // Example: "2025-01-01T09:15:00+05:30" or "2025-01-01 09:15:00"
    if (iso_str.size() < 19) return 0;

    std::tm tm = {};
    std::istringstream ss(iso_str.substr(0, 19));
    char sep1, sep2, sep3, sep4, sep5;
    if (ss >> tm.tm_year >> sep1 >> tm.tm_mon >> sep2 >> tm.tm_mday >> sep3
           >> tm.tm_hour >> sep4 >> tm.tm_min >> sep5 >> tm.tm_sec) {
        tm.tm_year -= 1900;
        tm.tm_mon -= 1;
        tm.tm_isdst = -1;

#if defined(_WIN32)
        time_t local_sec = _mkgmtime(&tm);
#else
        time_t local_sec = timegm(&tm);
#endif
        // If it was in Asia/Kolkata (+05:30), subtract 19800 seconds to get UTC epoch
        if (iso_str.find("+05:30") != std::string::npos || iso_str.find("+0530") != std::string::npos) {
            return static_cast<int64_t>(local_sec) - 19800;
        }
        // Default treat parsed datetime as IST
        return static_cast<int64_t>(local_sec) - 19800;
    }
    return 0;
}

std::string CandleValidator::format_iso_timestamp(int64_t epoch_sec) {
    // Convert to IST (+05:30)
    int64_t ist_sec = epoch_sec + 19800;
    std::time_t t = static_cast<std::time_t>(ist_sec);
    std::tm tm = {};
#if defined(_WIN32)
    gmtime_s(&tm, &t);
#else
    gmtime_r(&t, &tm);
#endif
    char buf[64];
    std::strftime(buf, sizeof(buf), "%Y-%m-%dT%H:%M:%S+05:30", &tm);
    return std::string(buf);
}

std::tuple<std::vector<Candle>, size_t, size_t> CandleValidator::validate_and_parse_json(
    const std::string& instrument_key,
    const std::string& json_response_body,
    bool strict_ohlc
) {
    std::vector<Candle> valid_candles;
    size_t initial_count = 0;
    size_t dropped_count = 0;

    // Simple, robust streaming JSON extractor for [ [ "ts", open, high, low, close, vol, oi ], ... ]
    // Avoids heavy dependency on third-party json if parsing standardized Upstox candle arrays
    size_t candles_pos = json_response_body.find("\"candles\":");
    if (candles_pos == std::string::npos) {
        return {valid_candles, 0, 0};
    }

    size_t start_arr = json_response_body.find('[', candles_pos);
    if (start_arr == std::string::npos) {
        return {valid_candles, 0, 0};
    }

    // Parse array of candle arrays
    size_t pos = start_arr + 1;
    std::map<int64_t, Candle> unique_by_ts;

    while (pos < json_response_body.size()) {
        size_t candle_start = json_response_body.find('[', pos);
        if (candle_start == std::string::npos) break;

        size_t candle_end = json_response_body.find(']', candle_start);
        if (candle_end == std::string::npos) break;

        std::string candle_str = json_response_body.substr(candle_start + 1, candle_end - candle_start - 1);
        pos = candle_end + 1;

        if (candle_str.empty()) continue;
        initial_count++;

        // Parse comma-separated fields: "2025-01-01T09:15:00+05:30", 100.5, 102.0, 99.0, 101.5, 5000, 120000
        std::istringstream c_ss(candle_str);
        std::string token;
        std::vector<std::string> tokens;
        while (std::getline(c_ss, token, ',')) {
            // Trim whitespace and quotes
            size_t first = token.find_first_not_of(" \t\r\n\"'");
            size_t last = token.find_last_not_of(" \t\r\n\"'");
            if (first != std::string::npos && last != std::string::npos) {
                tokens.push_back(token.substr(first, last - first + 1));
            }
        }

        if (tokens.size() >= 5) {
            Candle c;
            c.instrument_key = instrument_key;
            c.timestamp_iso = tokens[0];
            c.timestamp_epoch_sec = parse_iso_timestamp(tokens[0]);

            try {
                c.open = std::stod(tokens[1]);
                c.high = std::stod(tokens[2]);
                c.low = std::stod(tokens[3]);
                c.close = std::stod(tokens[4]);
                c.volume = tokens.size() > 5 ? std::stoll(tokens[5]) : 0;
                c.open_interest = tokens.size() > 6 ? std::stoll(tokens[6]) : 0;

                if (is_valid_candle(c, strict_ohlc)) {
                    unique_by_ts[c.timestamp_epoch_sec] = c;
                } else {
                    dropped_count++;
                }
            } catch (...) {
                dropped_count++;
            }
        } else {
            dropped_count++;
        }
    }

    valid_candles.reserve(unique_by_ts.size());
    for (auto& [ts, c] : unique_by_ts) {
        valid_candles.push_back(std::move(c));
    }

    return {valid_candles, valid_candles.size(), dropped_count + (initial_count - unique_by_ts.size())};
}

} // namespace trade

