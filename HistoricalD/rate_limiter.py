"""
Centralized Multi-Tier Rate Limiter.
Ensures compliance with Upstox API throughput restrictions across all concurrent worker threads.
Supports per-second, per-minute, and 30-minute sliding windows with adaptive 429 backoff cooldown.
"""

import time
import threading
from collections import deque
from typing import Optional, Any

class CentralRateLimiter:
    """
    Thread-safe multi-tier rate limiter shared across all worker threads.
    """
    _instance = None
    _instance_lock = threading.Lock()

    def __init__(
        self,
        requests_per_second: float = 25.0,
        requests_per_minute: float = 450.0,
        requests_per_30_minutes: float = 1800.0,
        cooldown_on_429_seconds: float = 5.0
    ):
        self.rps = requests_per_second
        self.rpm = requests_per_minute
        self.rp30m = requests_per_30_minutes
        self.cooldown_429 = cooldown_on_429_seconds

        self._lock = threading.Lock()
        self._cond = threading.Condition(self._lock)

        # Sliding window timestamps (seconds since epoch)
        self._second_window = deque()
        self._minute_window = deque()
        self._thirty_min_window = deque()

        # Cooldown state
        self._pause_until = 0.0
        self._consecutive_429s = 0

    @classmethod
    def get_instance(cls, **kwargs) -> 'CentralRateLimiter':
        with cls._instance_lock:
            if cls._instance is None:
                cls._instance = cls(**kwargs)
            return cls._instance

    def acquire(self, timeout: Optional[float] = None, stop_event: Optional[Any] = None) -> bool:
        """
        Blocks until a request token is available within all sliding windows and no cooldown is active.
        Returns True if acquired, False if timed out or stopped.
        """
        start_time = time.time()
        with self._cond:
            while True:
                if stop_event and stop_event.is_set():
                    return False

                now = time.time()

                # Check if timed out
                if timeout is not None and (now - start_time) >= timeout:
                    return False

                # Check active 429 cooldown pause
                if now < self._pause_until:
                    sleep_time = self._pause_until - now
                    if timeout is not None:
                        sleep_time = min(sleep_time, timeout - (now - start_time))
                    sleep_step = min(max(0.01, sleep_time), 0.2)
                    self._cond.wait(timeout=sleep_step)
                    continue

                # Evict expired timestamps from sliding windows
                one_sec_ago = now - 1.0
                while self._second_window and self._second_window[0] <= one_sec_ago:
                    self._second_window.popleft()

                one_min_ago = now - 60.0
                while self._minute_window and self._minute_window[0] <= one_min_ago:
                    self._minute_window.popleft()

                thirty_min_ago = now - 1800.0
                while self._thirty_min_window and self._thirty_min_window[0] <= thirty_min_ago:
                    self._thirty_min_window.popleft()

                # Check limits
                wait_time = 0.0

                if len(self._second_window) >= self.rps:
                    wait_time = max(wait_time, 1.0 - (now - self._second_window[0]) + 0.005)

                if len(self._minute_window) >= self.rpm:
                    wait_time = max(wait_time, 60.0 - (now - self._minute_window[0]) + 0.01)

                if len(self._thirty_min_window) >= self.rp30m:
                    wait_time = max(wait_time, 1800.0 - (now - self._thirty_min_window[0]) + 0.1)

                if wait_time <= 0:
                    # Token acquired! Record timestamp
                    self._second_window.append(now)
                    self._minute_window.append(now)
                    self._thirty_min_window.append(now)
                    return True
                else:
                    if timeout is not None and (now - start_time + wait_time) > timeout:
                        # Will exceed timeout
                        return False
                    wait_step = min(max(0.01, wait_time), 0.2)
                    self._cond.wait(timeout=wait_step)

    def wake_all(self):
        """Wake up all waiting threads immediately"""
        with self._cond:
            self._cond.notify_all()

    def notify_429(self, retry_after: Optional[float] = None):
        """
        Triggered when any worker hits an HTTP 429 response.
        Applies a global throttle across all workers.
        """
        with self._cond:
            self._consecutive_429s += 1
            now = time.time()
            cooldown = retry_after if (retry_after and retry_after > 0) else (self.cooldown_429 * self._consecutive_429s)
            self._pause_until = max(self._pause_until, now + cooldown)
            # Clear 1-second window to prevent burst right after unpause
            self._second_window.clear()
            self._cond.notify_all()

    def notify_success(self):
        """Reset consecutive 429 counter on successful response"""
        with self._cond:
            if self._consecutive_429s > 0:
                self._consecutive_429s = 0

    def update_limits(self, rps: Optional[float] = None, rpm: Optional[float] = None, rp30m: Optional[float] = None):
        """Dynamically update rate limits"""
        with self._cond:
            if rps is not None:
                self.rps = float(rps)
            if rpm is not None:
                self.rpm = float(rpm)
            if rp30m is not None:
                self.rp30m = float(rp30m)
            self._cond.notify_all()

