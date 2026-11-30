# TRADE — NSE Pro Screener & Live Charting Platform

**TRADE** is an NSE stock market screening, live data streaming, historical data aggregation, and interactive charting desktop application built with Python (PyQt5), React/TypeScript (TradingView Lightweight Charts), DuckDB, and C++.

## Overview

- **Desktop Application (`APPLICATION/`)**: PyQt5-based GUI (`mainui.py`) featuring live feed monitoring, historical data updates, instrument management, news, logs, secondary sidebar, and Elliott Wave / ML UI modules.
- **Interactive Web Chart (`chart/web_chart/`)**: React + TypeScript + Vite frontend powered by `lightweight-charts`, including automated Elliott Wave pattern detection, Fibonacci ratio calculations, and visual wave rendering.
- **Market Data & Storage (`upstox/`, `HistoricalD/`)**: Upstox data fetching, live DuckDB tick/candle storage, and historical timeframe aggregation.
- **Native Performance (`cpp/`)**: C++ components and Python bindings (`wave_engine`) for high-speed wave analysis and UI helpers.
- **Configuration (`config/`)**: JSON configuration files (`historical_config.json`, `NSE.json`) and local-only `.env` credentials (excluded from version control via `.gitignore`).
