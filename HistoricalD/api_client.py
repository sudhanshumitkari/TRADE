"""
High-Performance Upstox API Client.
Features HTTP connection pooling, keep-alive, centralized rate limiting,
exponential backoff with jitter, retry handling, and latency instrumentation.
"""

import time
import random
from typing import List, Dict, Any, Optional, Tuple
import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

from HistoricalD.rate_limiter import CentralRateLimiter

class UpstoxApiClient:
    """
    Thread-safe, connection-pooled Upstox API v3 Client.
    """
    def __init__(
        self,
        access_token: str,
        rate_limiter: Optional[CentralRateLimiter] = None,
        max_retries: int = 5,
        initial_delay_ms: int = 500,
        max_delay_ms: int = 30000,
        backoff_multiplier: float = 2.0,
        jitter_factor: float = 0.25,
        pool_connections: int = 32,
        pool_maxsize: int = 32,
        timeout: float = 30.0
    ):
        self.access_token = access_token.strip().replace("Bearer ", "") if access_token else ""
        self.rate_limiter = rate_limiter or CentralRateLimiter.get_instance()
        self.max_retries = max_retries
        self.initial_delay_ms = initial_delay_ms
        self.max_delay_ms = max_delay_ms
        self.backoff_multiplier = backoff_multiplier
        self.jitter_factor = jitter_factor
        self.timeout = timeout

        # Session with HTTPAdapter for connection pooling and keep-alive
        self.session = requests.Session()
        adapter = HTTPAdapter(
            pool_connections=pool_connections,
            pool_maxsize=pool_maxsize,
            max_retries=0  # We handle application-level smart retries with jitter
        )
        self.session.mount("https://", adapter)
        self.session.mount("http://", adapter)

        self.headers = {
            "Accept": "application/json",
            "Accept-Encoding": "gzip, deflate",
            "Connection": "keep-alive",
            "Authorization": f"Bearer {self.access_token}" if self.access_token else ""
        }

    def set_access_token(self, access_token: str):
        """Update authorization token dynamically"""
        self.access_token = access_token.strip().replace("Bearer ", "") if access_token else ""
        self.headers["Authorization"] = f"Bearer {self.access_token}" if self.access_token else ""

    def build_url(self, instrument_key: str, from_date: str, to_date: str, unit: str = "minutes", interval: str = "1") -> str:
        """
        Generate official Upstox v3 historical candle endpoint URL.
        Format: /v3/historical-candle/{instrument_key}/{unit}/{interval}/{to_date}/{from_date}
        """
        return f"https://api.upstox.com/v3/historical-candle/{instrument_key}/{unit}/{interval}/{to_date}/{from_date}"

    def fetch_1m_candles(
        self,
        instrument_key: str,
        from_date: str,
        to_date: str,
        stop_event: Optional[Any] = None
    ) -> Tuple[bool, List[List[Any]], Optional[str], float]:
        """
        Fetch 1-minute historical candles from Upstox for a specific date range.
        
        Returns:
            (success: bool, candles: list, error_message: str, latency_ms: float)
        """
        url = self.build_url(instrument_key, from_date, to_date, unit="minutes", interval="1")
        attempt = 0
        current_delay = self.initial_delay_ms / 1000.0

        while attempt < self.max_retries:
            if stop_event and stop_event.is_set():
                return False, [], "Operation stopped by user", 0.0

            attempt += 1

            # Acquire rate limit token
            if not self.rate_limiter.acquire(timeout=60.0, stop_event=stop_event):
                if stop_event and stop_event.is_set():
                    return False, [], "Operation stopped by user", 0.0
                return False, [], "Rate limit acquire timeout", 0.0

            if stop_event and stop_event.is_set():
                return False, [], "Operation stopped by user", 0.0

            req_start = time.perf_counter()
            try:
                response = self.session.get(url, headers=self.headers, timeout=self.timeout)
                latency_ms = (time.perf_counter() - req_start) * 1000.0

                # Case 1: HTTP 200 OK
                if response.status_code == 200:
                    try:
                        data = response.json()
                    except Exception as e:
                        return False, [], f"JSON decode error: {e}", latency_ms

                    if data.get("status") == "success":
                        self.rate_limiter.notify_success()
                        candles = data.get("data", {}).get("candles", [])
                        return True, candles, None, latency_ms
                    else:
                        err_msg = data.get("message") or str(data)
                        return False, [], f"API error: {err_msg}", latency_ms

                # Case 2: HTTP 429 Too Many Requests
                elif response.status_code == 429:
                    retry_after_hdr = response.headers.get("Retry-After")
                    retry_after = float(retry_after_hdr) if retry_after_hdr else None
                    self.rate_limiter.notify_429(retry_after)

                    if attempt >= self.max_retries:
                        return False, [], f"HTTP 429 Rate Limit Exceeded after {attempt} attempts", latency_ms

                    # Exponential backoff + jitter
                    jitter = random.uniform(-self.jitter_factor, self.jitter_factor) * current_delay
                    sleep_time = max(0.2, current_delay + jitter)
                    if stop_event and stop_event.wait(sleep_time):
                        return False, [], "Operation stopped by user", 0.0
                    elif not stop_event:
                        time.sleep(sleep_time)
                    current_delay = min(self.max_delay_ms / 1000.0, current_delay * self.backoff_multiplier)
                    continue

                # Case 3: HTTP 5xx Server Error or Transient Gateway Errors (500, 502, 503, 504)
                elif response.status_code in (500, 502, 503, 504):
                    if attempt >= self.max_retries:
                        return False, [], f"HTTP {response.status_code} Server Error after {attempt} attempts", latency_ms

                    jitter = random.uniform(-self.jitter_factor, self.jitter_factor) * current_delay
                    sleep_time = max(0.2, current_delay + jitter)
                    if stop_event and stop_event.wait(sleep_time):
                        return False, [], "Operation stopped by user", 0.0
                    elif not stop_event:
                        time.sleep(sleep_time)
                    current_delay = min(self.max_delay_ms / 1000.0, current_delay * self.backoff_multiplier)
                    continue

                # Case 4: Non-retryable Client Errors (400, 401, 403, 404)
                elif 400 <= response.status_code < 500:
                    try:
                        err_data = response.json()
                        err_msg = err_data.get("message") or response.text
                    except:
                        err_msg = response.text
                    return False, [], f"HTTP {response.status_code} Permanent Error: {err_msg}", latency_ms

                else:
                    return False, [], f"Unexpected HTTP status {response.status_code}", latency_ms

            except (requests.Timeout, requests.ConnectionError) as e:
                latency_ms = (time.perf_counter() - req_start) * 1000.0
                if attempt >= self.max_retries:
                    return False, [], f"Network error after {attempt} attempts: {e}", latency_ms

                jitter = random.uniform(-self.jitter_factor, self.jitter_factor) * current_delay
                time.sleep(max(0.2, current_delay + jitter))
                current_delay = min(self.max_delay_ms / 1000.0, current_delay * self.backoff_multiplier)
                continue

            except Exception as e:
                latency_ms = (time.perf_counter() - req_start) * 1000.0
                return False, [], f"Unhandled request exception: {e}", latency_ms

        return False, [], f"Failed to fetch candles after {self.max_retries} attempts", 0.0

    def close(self):
        """Close connection pool"""
        if self.session:
            self.session.close()

