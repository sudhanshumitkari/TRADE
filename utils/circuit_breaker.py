import time
import threading
import logging
from functools import wraps

logger = logging.getLogger(__name__)

class CircuitOpen(Exception):
    pass

class CircuitBreaker:
    """
    World-Class Dual-Mode Circuit Breaker:
      1. Trading Mode: Tracks daily PnL and consecutive losses with thread-safety.
      2. Failure Mode: Tracks flaky function calls with auto-reset timeout.
    """

    def __init__(self, capital: float = None,
                 max_daily_loss_pct: float = 0.02,
                 max_consecutive_losses: int = 3,
                 fail_max: int = 5,
                 reset_timeout: int = 60):
        # Generic-failure-mode fields
        self.fail_max = fail_max
        self.reset_timeout = reset_timeout
        self._fail_count = 0
        self._opened_at = None
        self._lock = threading.Lock()

        # Trading-mode fields
        self.capital = float(capital) if capital is not None else None
        self.max_daily_loss_pct = max_daily_loss_pct
        self.max_consec_losses = max_consecutive_losses
        self.daily_pnl = 0.0
        self.consecutive_losses = 0
        self.tripped = False

    # ------------------ generic failure-mode ------------------
    def _is_open(self):
        if self._opened_at is None:
            return False
        if (time.time() - self._opened_at) > self.reset_timeout:
            # auto-reset
            self._opened_at = None
            self._fail_count = 0
            return False
        return True

    def call(self, func, *args, **kwargs):
        with self._lock:
            if self._is_open():
                raise CircuitOpen('circuit open')
        try:
            result = func(*args, **kwargs)
        except Exception:
            with self._lock:
                self._fail_count += 1
                if self._fail_count >= self.fail_max:
                    self._opened_at = time.time()
            raise
        else:
            # success resets failures
            with self._lock:
                self._fail_count = 0
            return result

    def __call__(self, func):
        @wraps(func)
        def _wrapped(*args, **kwargs):
            return self.call(func, *args, **kwargs)
        return _wrapped

    # ------------------ trading-mode helpers ------------------
    def record_trade(self, pnl: float):
        """Record PnL for a trade and evaluate breaker conditions (Thread-Safe)."""
        if self.capital is None:
            return
        with self._lock:
            self.daily_pnl += pnl
            if pnl < 0:
                self.consecutive_losses += 1
            else:
                self.consecutive_losses = 0
            self._evaluate()

    def _evaluate(self):
        """Internal risk evaluation — MUST BE CALLED WITHIN LOCK."""
        if self.capital is None:
            return
        dd_pct = abs(self.daily_pnl) / max(1.0, self.capital)
        if self.daily_pnl < 0 and dd_pct >= self.max_daily_loss_pct:
            self.tripped = True
            logger.critical(f"[CB] TRIPPED — daily loss {dd_pct:.1%} >= {self.max_daily_loss_pct:.1%}")
        if self.consecutive_losses >= self.max_consec_losses:
            self.tripped = True
            logger.critical(f"[CB] TRIPPED — {self.consecutive_losses} consecutive losses")

    def check(self) -> bool:
        """Returns True if safe to proceed (not tripped)."""
        if self.capital is None:
            # generic failure-mode check: closed if too many recent failures
            return not self._is_open()
        with self._lock:
            return not self.tripped

    def reset_daily(self):
        """Reset daily counters at start of day (tripped flag cleared)."""
        with self._lock:
            self.daily_pnl = 0.0
            self.tripped = False
            self.consecutive_losses = 0
