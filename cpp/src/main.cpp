#include "../include/engine.hpp"
#include <iostream>
#include <vector>

int main(int argc, char* argv[]) {
    std::cout << "=================================================================\n";
    std::cout << "   C++20/23 UPSTOX HISTORICAL MARKET DATA UPDATER ENGINE (DUCKDB)\n";
    std::cout << "=================================================================\n";

    trade::EngineConfig config;
    config.num_workers = 6;
    config.rate_limit.requests_per_second = 25.0;
    config.rate_limit.requests_per_minute = 450.0;

    std::vector<std::pair<std::string, std::string>> sample_instruments = {
        {"NSE_EQ|INE002A01018", "RELIANCE"},
        {"NSE_EQ|INE040A01034", "HDFC_BANK"},
        {"NSE_EQ|INE009A01021", "INFOSYS"},
        {"NSE_EQ|INE062A01020", "SBIN"}
    };

    trade::HistoricalEngine engine(config);
    auto stats = engine.run(sample_instruments, 4, "2025-01-01", "2025-02-01");

    std::cout << "\nC++ Execution Complete. Total Duration: " << stats.total_duration_sec << "s\n";
    return 0;
}

