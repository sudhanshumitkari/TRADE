# INSTRUMENTS/extract_instrument.py
"""
Extract High-Volume Instruments for Trading & Feed Processing.
Filters stocks based on volume conditions and exports to INSTRUMENTS.csv.
"""

import os
import sys
import pandas as pd
from typing import Optional

def extract_instruments(
    input_file: Optional[str] = None,
    output_file: Optional[str] = None,
    min_volume: Optional[int] = None,
    max_stocks: Optional[int] = None
) -> str:
    """
    Extract and format high-volume instruments into INSTRUMENTS.csv.
    Applies volume condition filtering, sorts descending by volume, and ensures valid equities.
    """
    script_dir = os.path.dirname(os.path.abspath(__file__))
    base_dir = os.path.dirname(script_dir)
    
    if input_file is None:
        input_file = os.path.join(script_dir, "High_Volume_Stocks.csv")
    if output_file is None:
        output_file = os.path.join(script_dir, "INSTRUMENTS.csv")
        
    env_volume = os.getenv("VALIDATE_VOLUME", "") or os.getenv("MIN_VOLUME", "")
    if min_volume is None and env_volume:
        try:
            min_volume = int(env_volume)
        except ValueError:
            min_volume = None

    df = None
    
    # Priority 1: Read from High_Volume_Stocks.csv if it exists and has content
    if os.path.exists(input_file):
        try:
            temp_df = pd.read_csv(input_file)
            if not temp_df.empty and "instrument_key" in temp_df.columns:
                df = temp_df
                print(f"[EXTRACT] Loaded {len(df)} records from {input_file}")
        except Exception as e:
            print(f"[WARN] Error reading {input_file}: {e}")

    # Priority 2: Fallback to NSE_EQ_Stocks.csv
    if df is None or df.empty:
        nse_csv = os.path.join(script_dir, "NSE_EQ_Stocks.csv")
        if not os.path.exists(nse_csv):
            # Try to build from config/NSE.json
            json_file = os.path.join(base_dir, "config", "NSE.json")
            if os.path.exists(json_file):
                import json
                try:
                    with open(json_file, "r", encoding="utf-8") as jf:
                        raw_data = json.load(jf)
                    nse_eq_list = [item for item in raw_data if item.get("segment") == "NSE_EQ"]
                    df = pd.DataFrame(nse_eq_list)
                    df.to_csv(nse_csv, index=False)
                    print(f"[EXTRACT] Generated {nse_csv} from {json_file}")
                except Exception as e:
                    print(f"[ERROR] Failed reading {json_file}: {e}")
        else:
            try:
                df = pd.read_csv(nse_csv)
            except Exception as e:
                print(f"[ERROR] Error reading {nse_csv}: {e}")

    if df is None or df.empty:
        raise FileNotFoundError(f"No source instrument files found in {script_dir}")

    # Clean & filter genuine equities / ETFs (ISIN starting with INE or INF)
    if "isin" in df.columns:
        df = df[df["isin"].astype(str).str.startswith(("INE", "INF"))].copy()

    # Check if volume data is present; if not, attempt to enrich from DuckDB if available
    if "volume" not in df.columns or df["volume"].fillna(0).sum() == 0:
        duckdb_path = os.path.join(os.getenv("DATA_DIR", r"D:\DATA"), "market_data.duckdb")
        if os.path.exists(duckdb_path):
            try:
                import duckdb
                conn = duckdb.connect(duckdb_path, read_only=True)
                vol_df = conn.execute("""
                    SELECT instrument_key, sum(volume) as db_volume, max(close) as last_close
                    FROM candles_1m
                    GROUP BY instrument_key
                """).df()
                conn.close()
                if not vol_df.empty:
                    df = df.merge(vol_df, on="instrument_key", how="left")
                    df["volume"] = df["db_volume"].fillna(0)
                    if "close_price" not in df.columns:
                        df["close_price"] = df["last_close"].fillna(0)
            except Exception as e:
                print(f"[INFO] Could not enrich volume from DuckDB: {e}")

    # Apply volume condition if volume column exists
    if "volume" in df.columns:
        # Convert volume to numeric
        df["volume"] = pd.to_numeric(df["volume"], errors="coerce").fillna(0)
        
        if min_volume is not None and min_volume > 0:
            filtered_df = df[df["volume"] >= min_volume].copy()
            if not filtered_df.empty:
                print(f"[VOLUME FILTER] Kept {len(filtered_df)} stocks with volume >= {min_volume:,}")
                df = filtered_df
            else:
                print(f"[VOLUME FILTER] No stocks met volume >= {min_volume:,}. Keeping top volume stocks.")

        # Sort by volume descending so highest volume stocks are first
        df = df.sort_values(by="volume", ascending=False)
    
    # Apply maximum stocks limit if specified
    if max_stocks and max_stocks > 0:
        df = df.head(max_stocks)

    # Ensure required columns exist
    for col in ["instrument_key", "trading_symbol", "exchange"]:
        if col not in df.columns:
            if col == "exchange":
                df["exchange"] = "NSE"
            elif col == "trading_symbol" and "name" in df.columns:
                df["trading_symbol"] = df["name"]
            elif col == "instrument_key" and "isin" in df.columns:
                df["instrument_key"] = "NSE_EQ|" + df["isin"].astype(str)

    # Save High_Volume_Stocks.csv if it didn't exist
    if not os.path.exists(input_file) or input_file.endswith("High_Volume_Stocks.csv"):
        try:
            df.to_csv(input_file, index=False)
        except Exception:
            pass

    # Create the required single-line format:
    # "instrument_key: trading_symbol (exchange)"
    formatted_data = df.apply(
        lambda row: f"{str(row['instrument_key']).strip()}: {str(row['trading_symbol']).strip()} ({str(row['exchange']).strip()})",
        axis=1
    )

    # Save to INSTRUMENTS.csv (single column, no header, no index)
    formatted_data.to_csv(output_file, index=False, header=False, encoding="utf-8")
    
    print(f"[SUCCESS] Successfully created '{output_file}' with {len(formatted_data)} high-volume instruments")
    return output_file

if __name__ == "__main__":
    extract_instruments()