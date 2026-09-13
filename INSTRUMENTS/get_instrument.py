# INSTRUMENTS\get_instrument.py

import json
import csv
import os


path = os.path.dirname(os.path.dirname(__file__))
file_path = os.path.join(path, "config", "NSE.json")

# Input JSON file
json_file = file_path

new_stored_path = os.path.join(path,"INSTRUMENTS", "NSE_EQ_Stocks.csv")
# Output CSV file
csv_file = new_stored_path

# Load JSON data
with open(json_file, "r", encoding="utf-8") as f:
    data = json.load(f)

# Required fields
fields = [
    "name",
    "segment",
    "exchange",
    "isin",
    "instrument_key",
    "exchange_token",
    "trading_symbol"
]

# Filter only NSE_EQ records
nse_eq = [item for item in data if item.get("segment") == "NSE_EQ"]

# Write CSV
with open(csv_file, "w", newline="", encoding="utf-8") as f:
    writer = csv.DictWriter(f, fieldnames=fields)
    writer.writeheader()

    for item in nse_eq:
        writer.writerow({
            "name": item.get("name", ""),
            "segment": item.get("segment", ""),
            "exchange": item.get("exchange", ""),
            "isin": item.get("isin", ""),
            "instrument_key": item.get("instrument_key", ""),
            "exchange_token": item.get("exchange_token", ""),
            "trading_symbol": item.get("trading_symbol", "")
        })

print(f"Done! Saved {len(nse_eq)} NSE_EQ records to '{csv_file}'.")