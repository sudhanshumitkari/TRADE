# TRADE — NSE Pro Screener & Interactive Charting Platform

A desktop trading analytics, market screening, and live charting platform for NSE instruments, combining a **PyQt5** desktop interface, a **React + TypeScript** interactive chart powered by **TradingView Lightweight Charts**, **DuckDB** live data storage, and **C++** native extensions.

## Features

- **PyQt5 Desktop UI (`APPLICATION/`)**:
  - `mainui.py` — NSE Pro Screener v3 main window
  - `Feeddata.py` — Live market feed handling
  - `historicalupdation.py` — Historical data updater
  - `instrument_ui.py` — Instrument browser and selector
  - `ew_ml_ui.py` — Elliott Wave & ML interface
  - `secondary_sidebar.py` / `SecondarySidebar.cpp` — Secondary sidebar panel
  - `NEWSUI.py` & `log_ui.py` — News and application log viewers
- **Interactive Web Chart (`chart/`)**:
  - Python chart services (`chart.py`, `chartlive.py`, `chartHistorical.py`, `chart_data_service.py`)
  - React + TypeScript + Vite UI (`chart/web_chart/`) using `lightweight-charts`
  - Built-in Elliott Wave analyzer (`chart/web_chart/src/elliott/`) for impulse/corrective wave detection, Fibonacci ratios, pattern scoring, and chart overlays
- **Market Data & Storage (`upstox/`, `HistoricalD/`)**:
  - Upstox API data fetching (`upstox/fetch.py`)
  - Live DuckDB store (`upstox/live_duckdb_store.py`)
  - Historical data aggregation (`HistoricalD/aggregator.py`)
- **Utilities & Tests (`utils/`, `tests/`)**:
  - Application logging (`utils/app_logger.py`) and analytics modules
  - Unit tests for chart data service, historical engine, and DuckDB store

## Project Structure

```text
TRADE/
├── APPLICATION/          # PyQt5 desktop UI and native wave_engine bindings
├── chart/                # Python chart services & React/Vite web_chart UI
├── config/               # Config JSONs (local .env is git-ignored)
├── cpp/                  # C++ source and build files
├── HistoricalD/          # Historical data aggregation
├── INSTRUMENTS/          # Instrument definitions/data
├── tests/                # Python unit tests
├── upstox/               # Upstox fetcher & live DuckDB store
├── utils/                # Logging and helper utilities
├── DESCRIPTION.md        # Project description
├── README.md             # Project documentation
└── .gitignore            # Excludes .env, logs, caches, and build artifacts
```

## Setup

### 1. Environment Variables
Create `config/.env` locally with your API credentials and configuration keys.  
> **Note:** `.env` files are excluded from Git via `.gitignore` so secrets are never pushed to GitHub.

### 2. Python Dependencies & Desktop App
Run the PyQt5 application from the repository root:
```bash
python APPLICATION/mainui.py
```

### 3. Web Chart UI (`chart/web_chart/`)
To develop or rebuild the React/TypeScript chart frontend:
```bash
cd chart/web_chart
npm install
npm run build
```

### 4. Running Tests
```bash
pytest tests/
```
