#pragma once

#include <vector>
#include <string>
#include <tuple>
#include <span>
#include "types.hpp"

namespace trade {

class CandleValidator {
public:
    // Parses and validates raw Upstox JSON candle arrays: [timestamp_str, open, high, low, close, volume, oi]
    static std::tuple<std::vector<Candle>, size_t, size_t> validate_and_parse_json(
        const std::string& instrument_key,
        const std::string& json_response_body,
        bool strict_ohlc = true
    );

    static bool is_valid_candle(const Candle& c, bool strict = true);
    static int64_t parse_iso_timestamp(const std::string& iso_str);
    static std::string format_iso_timestamp(int64_t epoch_sec);
};

} // namespace trade

