"""
utils/core_utils.py
Fast helpers used by Stage 1 and other modules.
detect_market_regime_fast is an alias to the full detector
that accepts an optional pre-loaded Nifty DataFrame for speed.
"""
import sys, os
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))
from utils.indicators import detect_market_regime as _full_detect
from utils.structured_logger import get_logger

logger = get_logger(__name__)


def detect_market_regime_fast(nifty_df=None) -> dict:
    """
    Fast market regime detection.
    If nifty_df is provided, skips the disk read inside detect_market_regime.
    """
    return _full_detect(nifty_df=nifty_df)


if __name__ == "__main__":
    # Standalone test
    print(detect_market_regime_fast())

