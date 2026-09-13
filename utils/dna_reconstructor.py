# =============================================================================
# utils/dna_reconstructor.py  —  FORENSIC ALPHA EVOLUTION ENGINE
# Deconstructs today's winners to adapt tomorrow's filters.
# =============================================================================

import os, sys, json
import pandas as pd
import numpy as np
from datetime import datetime

# Add root to path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))
import config as cfg
from utils.data_reader import read_ohlcv
from utils.structured_logger import get_logger

logger = get_logger("DNA_Reconstructor")

def reconstruct_winner_dna():
    """
    Scans the universe, identifies today's biggest winners, 
    and extracts their technical 'DNA' to update the brain.
    """
    logger.info("Starting Forensic DNA Reconstruction of today's market...")
    
    # 1. Get the list of all symbols
    base_dir = cfg.BASE_DIR
    symbols = [d for d in os.listdir(base_dir) if os.path.isdir(os.path.join(base_dir, d))]
    
    winners = []
    
    # 2. Scan for Winners (Up > 4% on High Volume) - TOTAL UNIVERSE SCAN
    for sym in symbols:
        try:
            df = read_ohlcv(sym, '1D', tail_rows=2)
            if df is None or len(df) < 2: continue
            
            last_row = df.iloc[-1]
            prev_row = df.iloc[-2]
            
            ret = (last_row['close'] - prev_row['close']) / prev_row['close']
            vol_ratio = last_row['volume'] / (df['volume'].mean() + 1e-9)
            
            # THE WINNER DEFINITION (Alpha Leaders Only)
            if ret >= 0.04 and vol_ratio >= 2.0:
                # Extract DNA - Using 'rsi_14' to match your data files
                dna = {
                    "symbol": sym,
                    "ret": round(ret * 100, 2),
                    "vol_ratio": round(vol_ratio, 2),
                    "rsi": last_row.get('rsi_14', last_row.get('rsi', 60)), 
                    "ema_dist": last_row['close'] / last_row.get('ema20', last_row['close']),
                    "atr_pct": (last_row['high'] - last_row['low']) / last_row['close']
                }
                winners.append(dna)
        except Exception:
            continue

    if not winners:
        logger.warning("No winners found today matching the DNA criteria.")
        return
    
    # 3. Sort by performance and take top 10
    winners = sorted(winners, key=lambda x: x['ret'], reverse=True)[:10]
    
    # 4. Aggregate Winning DNA (The 'Ideal' setup for tomorrow)
    avg_rsi = np.mean([w['rsi'] for w in winners])
    avg_vol = np.mean([w['vol_ratio'] for w in winners])
    avg_atr = np.mean([w['atr_pct'] for w in winners])
    
    winner_dna = {
        "timestamp": datetime.now().isoformat(),
        "market_regime": os.environ.get('MARKET_DIR', 'BULL'),
        "avg_rsi": round(float(avg_rsi), 2),
        "avg_vol_ratio": round(float(avg_vol), 2),
        "avg_atr_pct": round(float(avg_atr), 2),
        "winner_symbols": [w['symbol'] for w in winners]
    }
    
    # 5. Save to Brain
    dna_path = os.path.join(cfg.PROJECT_ROOT, "brain", "winner_dna.json")
    with open(dna_path, 'w') as f:
        json.dump(winner_dna, f, indent=4)
        
    logger.info(f"Successfully reconstructed DNA from {len(winners)} winners.")
    logger.info(f"Target RSI for tomorrow: {winner_dna['avg_rsi']}")
    return winner_dna

if __name__ == "__main__":
    reconstruct_winner_dna()
