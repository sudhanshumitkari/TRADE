#include "../include/job_queue.hpp"

namespace trade {

void ThreadSafeJobQueue::push(DownloadJob job) {
    {
        std::lock_guard<std::mutex> lock(mtx_);
        queue_.push(std::move(job));
    }
    cv_.notify_one();
}

void ThreadSafeJobQueue::push_batch(const std::vector<DownloadJob>& jobs) {
    {
        std::lock_guard<std::mutex> lock(mtx_);
        for (const auto& job : jobs) {
            queue_.push(job);
        }
    }
    cv_.notify_all();
}

std::optional<DownloadJob> ThreadSafeJobQueue::pop(std::chrono::milliseconds timeout) {
    std::unique_lock<std::mutex> lock(mtx_);
    if (!cv_.wait_for(lock, timeout, [this]() { return !queue_.empty() || stop_requested_.load(); })) {
        return std::nullopt;
    }

    if (stop_requested_.load() && queue_.empty()) {
        return std::nullopt;
    }

    if (!queue_.empty()) {
        auto job = std::move(queue_.front());
        queue_.pop();
        return job;
    }

    return std::nullopt;
}

size_t ThreadSafeJobQueue::size() const {
    std::lock_guard<std::mutex> lock(mtx_);
    return queue_.size();
}

bool ThreadSafeJobQueue::empty() const {
    std::lock_guard<std::mutex> lock(mtx_);
    return queue_.empty();
}

void ThreadSafeJobQueue::clear() {
    std::lock_guard<std::mutex> lock(mtx_);
    std::queue<DownloadJob> empty_q;
    std::swap(queue_, empty_q);
}

void ThreadSafeJobQueue::request_stop() {
    stop_requested_.store(true);
    cv_.notify_all();
}

bool ThreadSafeJobQueue::is_stopped() const {
    return stop_requested_.load();
}

} // namespace trade

