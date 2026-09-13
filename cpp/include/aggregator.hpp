#pragma once

#include <vector>
#include <string>
#include <map>
#include <cstdint>
#include "types.hpp"

namespace trade {

class TimeframeAggregator {
public:
    static int get_timeframe_minutes(const std::string& tf);
    static int64_t get_bucket_start_epoch(int64_t timestamp_epoch, const std::string& tf);

    // Resamples 1-minute candle vector directly into derived timeframe candles
    static std::vector<Candle> resample_1m_candles(
        const std::vector<Candle>& candles_1m,
        const std::string& target_timeframe
    );

    // Computes affected bucket start epoch
    static int64_t compute_earliest_affected_bucket(int64_t min_new_epoch, const std::string& tf);
};

} // namespace trade

