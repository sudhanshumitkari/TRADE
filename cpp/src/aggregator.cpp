#include "../include/aggregator.hpp"
#include "../include/validator.hpp"
#include <algorithm>
#include <ctime>

namespace trade {

int TimeframeAggregator::get_timeframe_minutes(const std::string& tf) {
    if (tf == "5m") return 5;
    if (tf == "10m") return 10;
    if (tf == "15m") return 15;
    if (tf == "30m") return 30;
    if (tf == "1h") return 60;
    if (tf == "1D") return 1440;
    if (tf == "1mo") return 43200;
    return 5;
}

int64_t TimeframeAggregator::get_bucket_start_epoch(int64_t timestamp_epoch, const std::string& tf) {
    int64_t ist_epoch = timestamp_epoch + 19800; // Shift to IST
    std::time_t t = static_cast<std::time_t>(ist_epoch);
    std::tm tm = {};
#if defined(_WIN32)
    gmtime_s(&tm, &t);
#else
    gmtime_r(&t, &tm);
#endif

    if (tf == "1mo") {
        tm.tm_mday = 1;
        tm.tm_hour = 0;
        tm.tm_min = 0;
        tm.tm_sec = 0;
    } else if (tf == "1D") {
        tm.tm_hour = 0;
        tm.tm_min = 0;
        tm.tm_sec = 0;
    } else if (tf == "1h") {
        tm.tm_min = 0;
        tm.tm_sec = 0;
    } else {
        int mins = get_timeframe_minutes(tf);
        tm.tm_min = (tm.tm_min / mins) * mins;
        tm.tm_sec = 0;
    }

#if defined(_WIN32)
    time_t bucket_local = _mkgmtime(&tm);
#else
    time_t bucket_local = timegm(&tm);
#endif
    return static_cast<int64_t>(bucket_local) - 19800;
}

int64_t TimeframeAggregator::compute_earliest_affected_bucket(int64_t min_new_epoch, const std::string& tf) {
    return get_bucket_start_epoch(min_new_epoch, tf);
}

std::vector<Candle> TimeframeAggregator::resample_1m_candles(
    const std::vector<Candle>& candles_1m,
    const std::string& target_timeframe
) {
    std::vector<Candle> derived_candles;
    if (candles_1m.empty()) return derived_candles;

    // Group candles by bucket
    std::map<int64_t, std::vector<const Candle*>> bucket_groups;
    for (const auto& c : candles_1m) {
        int64_t bucket_ts = get_bucket_start_epoch(c.timestamp_epoch_sec, target_timeframe);
        bucket_groups[bucket_ts].push_back(&c);
    }

    derived_candles.reserve(bucket_groups.size());

    for (const auto& [bucket_epoch, bucket_candles] : bucket_groups) {
        if (bucket_candles.empty()) continue;

        Candle agg;
        agg.instrument_key = bucket_candles.front()->instrument_key;
        agg.timestamp_epoch_sec = bucket_epoch;
        agg.timestamp_iso = CandleValidator::format_iso_timestamp(bucket_epoch);

        // Aggregation Rules:
        // OPEN: first candle's open
        agg.open = bucket_candles.front()->open;

        // HIGH: max high across all 1m candles in bucket
        // LOW: min low across all 1m candles in bucket
        agg.high = bucket_candles.front()->high;
        agg.low = bucket_candles.front()->low;
        agg.volume = 0;

        for (const auto* c : bucket_candles) {
            agg.high = std::max(agg.high, c->high);
            agg.low = std::min(agg.low, c->low);
            agg.volume += c->volume;
        }

        // CLOSE: last candle's close
        agg.close = bucket_candles.back()->close;

        // OPEN_INTEREST: last candle's open_interest
        agg.open_interest = bucket_candles.back()->open_interest;

        derived_candles.push_back(std::move(agg));
    }

    return derived_candles;
}

} // namespace trade

