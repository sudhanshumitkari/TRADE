import os, sys
import pandas as pd
import datetime

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
import config as cfg
from utils.data_reader import read_ohlcv_cached as read_ohlcv

def extract_top_winners(min_pct_gain=0.02, max_results=20):
    """
    Scans the market to find stocks that went up by > min_pct_gain yesterday.
    Saves the top 'max_results' to data/todays_top_20_winners.csv.
    """
    stocks_dir = cfg.BASE_DIR
    if not os.path.exists(stocks_dir):
        print(f"[ERROR] Directory does not exist: {stocks_dir}")
        return []

    print(f"[INFO] Scanning {stocks_dir} for top daily winners (> {min_pct_gain*100}% gain)...")
    syms = sorted(d for d in os.listdir(stocks_dir) if os.path.isdir(os.path.join(stocks_dir, d)))
    
    winners = []
    
    # We use a simple loop because we only need the last 2 rows of 1D data
    for sym in syms:
        try:
            # Fetch just the last 5 days to be safe and fast
            df = read_ohlcv(sym, '1D', tail_rows=5)
            if df is None or len(df) < 2:
                continue
            
            close_today = df['close'].iloc[-1]
            close_yest  = df['close'].iloc[-2]
            
            # Ensure volume was decent to avoid penny stock anomalies
            vol_today = df['volume'].iloc[-1]
            if vol_today < 50000 or close_today < 10:
                continue
                
            pct_change = (close_today - close_yest) / close_yest
            
            if pct_change >= min_pct_gain:
                winners.append({
                    'symbol': sym,
                    'ret_1d': pct_change,
                    'close': close_today,
                    'volume': vol_today
                })
        except Exception:
            continue
            
    # Sort by percentage change descending
    winners_df = pd.DataFrame(winners)
    if len(winners_df) > 0:
        winners_df = winners_df.sort_values(by='ret_1d', ascending=False).head(max_results)
        
        # Save to CSV
        out_dir = os.getenv("DATA_DIR", r"D:\DATA")
        os.makedirs(out_dir, exist_ok=True)
        out_path = os.path.join(out_dir, 'todays_top_20_winners.csv')
        winners_df.to_csv(out_path, index=False)
        
        print(f"[SUCCESS] Found {len(winners_df)} winners > {min_pct_gain*100}%. Saved to {out_path}")
        print(winners_df[['symbol', 'ret_1d', 'close']].to_string(index=False))
        return winners_df['symbol'].tolist()
    else:
        print(f"[WARN] No stocks found with > {min_pct_gain*100}% gain today.")
        return []

if __name__ == "__main__":
    extract_top_winners()
