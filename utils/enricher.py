
import os
import json
import pandas as pd
import config as cfg
from utils.structured_logger import get_logger

logger = get_logger("Enricher")

def enrich_with_fundamentals(df):
    """Adds Name, P/E, Market Cap, etc. from fundamentals JSON."""
    if df is None or len(df) == 0:
        return df
    
    df = df.copy()
    enriched_data = []
    
    for symbol in df['symbol']:
        info = {}
        # Try D:\DATA or project-specific path
        data_dir = os.getenv("DATA_DIR", r"D:\DATA")
        json_path = os.path.join(data_dir, "fundamentals", symbol, f"{symbol}_info.json")
        if not os.path.exists(json_path) and hasattr(cfg, 'PROJECT_ROOT'):
            json_path = os.path.join(cfg.PROJECT_ROOT, "data", "fundamentals", symbol, f"{symbol}_info.json")
        
        if os.path.exists(json_path):
            try:
                with open(json_path, 'r', encoding='utf-8') as f:
                    data = json.load(f)
                    if isinstance(data, list) and len(data) > 0:
                        data = data[0]
                    
                    info['Name'] = data.get('longName', symbol)
                    info['P/E Ratio'] = round(data.get('trailingPE', 0), 2)
                    mcap = data.get('marketCap', 0)
                    info['Market Cap (Cr.)'] = round(mcap / 1e7, 2) if mcap else 0
                    info['Day Price Change'] = round(data.get('regularMarketChange', 0), 2)
                    info['Change %'] = round(data.get('regularMarketChangePercent', 0), 2)
                    info['Volume (Avg)'] = data.get('averageVolume', 0)
            except Exception as e:
                logger.warning(f"Failed to enrich {symbol}: {e}")
        
        if not info:
            info = {
                'Name': symbol,
                'P/E Ratio': 0,
                'Market Cap (Cr.)': 0,
                'Day Price Change': 0,
                'Change %': 0,
                'Volume (Avg)': 0
            }
        enriched_data.append(info)
    
    enrich_df = pd.DataFrame(enriched_data)
    # Join with original df
    for col in enrich_df.columns:
        df[col] = enrich_df[col].values
        
    return df
