#pragma once

#include <queue>
#include <mutex>
#include <condition_variable>
#include <optional>
#include <chrono>
#include <atomic>
#include "types.hpp"

namespace trade {

class ThreadSafeJobQueue {
public:
    ThreadSafeJobQueue() = default;

    void push(DownloadJob job);
    void push_batch(const std::vector<DownloadJob>& jobs);
    std::optional<DownloadJob> pop(std::chrono::milliseconds timeout = std::chrono::milliseconds(500));
    
    size_t size() const;
    bool empty() const;
    void clear();
    void request_stop();
    bool is_stopped() const;

private:
    mutable std::mutex mtx_;
    std::condition_variable cv_;
    std::queue<DownloadJob> queue_;
    std::atomic<bool> stop_requested_{false};
};

} // namespace trade

