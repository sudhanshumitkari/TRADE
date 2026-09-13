# chart\chartHistorical.py
import sys
import json
import os
import re
from datetime import datetime, timezone, timedelta
from pathlib import Path
from typing import Optional, List, Dict, Any

# Prevent QtWebEngine GPU disk cache access denied error on Windows
os.environ.setdefault("QTWEBENGINE_CHROMIUM_FLAGS", "--disable-gpu-shader-disk-cache --disable-gpu-program-cache")

import pandas as pd
from PyQt5.QtCore import Qt, QUrl, QTimer, pyqtSignal, QSize, QThread
from PyQt5.QtWidgets import (QApplication, QMainWindow, QVBoxLayout, QHBoxLayout, 
                             QWidget, QComboBox, QPushButton, QLabel, QSplitter,
                             QListWidget, QListWidgetItem, QProgressBar, QMessageBox,
                             QStatusBar, QFrame, QSpacerItem, QSizePolicy, QTextEdit)
from PyQt5.QtWebEngineWidgets import QWebEngineView

# Ensure project root is on sys.path
base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if base_dir not in sys.path:
    sys.path.insert(0, base_dir)

from chart.chart_data_service import ChartDataService


# =============================================================================
# ASYNCHRONOUS CHART DATA LOADER THREAD
# =============================================================================

class ChartDataLoaderThread(QThread):
    """
    Dedicated Non-Blocking Worker Thread for Chart Data Ingestion.
    Ensures zero UI freezing during heavy DuckDB or Parquet queries.
    """
    data_ready = pyqtSignal(list, dict, str, str)  # points, diagnostics, symbol, timeframe
    error_occurred = pyqtSignal(str, str, str)     # error_msg, symbol, timeframe

    def __init__(
        self,
        service: ChartDataService,
        instrument: str,
        timeframe: str,
        limit: Optional[int] = 5000,
        parent=None
    ):
        super().__init__(parent)
        self.service = service
        self.instrument = instrument
        self.timeframe = timeframe
        self.limit = limit
        self.is_aborted = False

    def abort(self):
        self.is_aborted = True

    def run(self):
        try:
            points, diag = self.service.get_candles(
                instrument=self.instrument,
                timeframe=self.timeframe,
                limit=self.limit
            )
            if not self.is_aborted:
                self.data_ready.emit(points, diag, self.instrument, self.timeframe)
        except Exception as e:
            if not self.is_aborted:
                self.error_occurred.emit(str(e), self.instrument, self.timeframe)


# =============================================================================
# MAIN HISTORICAL CHART WIDGET
# =============================================================================

class ChartWidget(QWidget):
    """
    High-Performance Historical Chart Widget for Financial OHLCV Data.
    Features:
    - Ultra-Fast DuckDB & Partitioned Parquet Data Loading via ChartDataService
    - Completely Asynchronous Non-Blocking Query Threading
    - In-Memory LRU Query Caching & Telemetry Tracking
    - Instant WebEngine Handshake without Artificial Latency
    - Multi-Timeframe Support (1m, 3m, 5m, 10m, 15m, 30m, 1h, 1d, 1w, 1mo)
    - Full interactive TradingView Lightweight Charts with hover OHLC bar & volume
    """
    
    data_loaded = pyqtSignal(bool)
    
    def __init__(self, parent=None):
        super().__init__(parent)
        self.data_service = ChartDataService.get_instance()
        self.loader_thread: Optional[ChartDataLoaderThread] = None
        
        self.current_timeframe = "1m"
        self.current_instrument = None
        self.current_instrument_key = None
        self.candle_limit = 5000
        self.web = None
        self.chart_ready = False
        self.pending_instrument = None
        self.available_instruments = []
        
        # Supported timeframes
        self.supported_timeframes = ["1m", "3m", "5m", "10m", "15m", "30m", "1h", "1d", "1w", "1mo"]
        
        self.init_ui()
        self.load_available_instruments()
        
    def init_ui(self):
        """Initialize the chart UI layout and controls"""
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        
        main_splitter = QSplitter(Qt.Horizontal)
        main_splitter.setHandleWidth(1)
        main_splitter.setStyleSheet("""
            QSplitter::handle {
                background-color: #2A2A3A;
                width: 1px;
            }
        """)
        
        chart_container_widget = QWidget()
        chart_container_layout = QVBoxLayout(chart_container_widget)
        chart_container_layout.setContentsMargins(0, 0, 0, 0)
        chart_container_layout.setSpacing(0)
        
        # --- Top Toolbar ---
        toolbar = QFrame()
        toolbar.setFrameShape(QFrame.NoFrame)
        toolbar.setFixedHeight(56)
        toolbar.setStyleSheet("""
            QFrame {
                background-color: #000000;
                border: none;
                border-bottom: 1px solid #1e222d;
            }
        """)
        toolbar_layout = QHBoxLayout(toolbar)
        toolbar_layout.setContentsMargins(14, 8, 14, 8)
        toolbar_layout.setSpacing(12)
        
        # 1. Timeframe Selector
        tf_section = QWidget()
        tf_section.setStyleSheet("QWidget { border: none; }")
        tf_layout = QHBoxLayout(tf_section)
        tf_layout.setContentsMargins(0, 0, 0, 0)
        tf_layout.setSpacing(8)
        
        self.timeframe_label = QLabel("⏱️ Timeframe:")
        self.timeframe_label.setStyleSheet("color: #ffffff; font-weight: bold; font-size: 14px; border: none;")
        
        self.timeframe_combo = QComboBox()
        self.timeframe_combo.setFixedWidth(100)
        self.timeframe_combo.setFixedHeight(36)
        self.timeframe_combo.setStyleSheet(self._combo_style())
        self.timeframe_combo.addItems(self.supported_timeframes)
        self.timeframe_combo.setCurrentText(self.current_timeframe)
        self.timeframe_combo.currentTextChanged.connect(self.on_timeframe_changed)
        
        tf_layout.addWidget(self.timeframe_label)
        tf_layout.addWidget(self.timeframe_combo)
        
        # Separator 1
        sep1 = self._create_separator()
        
        # 2. Candle Limit Selector
        limit_section = QWidget()
        limit_section.setStyleSheet("QWidget { border: none; }")
        limit_layout = QHBoxLayout(limit_section)
        limit_layout.setContentsMargins(0, 0, 0, 0)
        limit_layout.setSpacing(8)
        
        limit_label = QLabel("📊 Bars:")
        limit_label.setStyleSheet("color: #ffffff; font-weight: bold; font-size: 14px; border: none;")
        
        self.limit_combo = QComboBox()
        self.limit_combo.setFixedWidth(100)
        self.limit_combo.setFixedHeight(36)
        self.limit_combo.setStyleSheet(self._combo_style())
        self.limit_combo.addItems(["1000", "3000", "5000", "10000", "All"])
        self.limit_combo.setCurrentText("5000")
        self.limit_combo.currentTextChanged.connect(self._on_candle_limit_changed)
        
        limit_layout.addWidget(limit_label)
        limit_layout.addWidget(self.limit_combo)
        
        # Separator 2
        sep2 = self._create_separator()
        
        # 3. Action Buttons
        btn_section = QWidget()
        btn_section.setStyleSheet("QWidget { border: none; }")
        btn_layout = QHBoxLayout(btn_section)
        btn_layout.setContentsMargins(0, 0, 0, 0)
        btn_layout.setSpacing(8)
        
        self.refresh_btn = QPushButton("🔄 Refresh")
        self.refresh_btn.setFixedHeight(36)
        self.refresh_btn.setStyleSheet(self._button_style(primary=True))
        self.refresh_btn.clicked.connect(self.refresh_chart)
        
        self.fit_btn = QPushButton("⛶ Fit View")
        self.fit_btn.setFixedHeight(36)
        self.fit_btn.setStyleSheet(self._button_style(primary=False))
        self.fit_btn.clicked.connect(self.fit_content)
        
        btn_layout.addWidget(self.refresh_btn)
        btn_layout.addWidget(self.fit_btn)
        
        # Assemble toolbar
        toolbar_layout.addWidget(tf_section)
        toolbar_layout.addWidget(sep1)
        toolbar_layout.addWidget(limit_section)
        toolbar_layout.addWidget(sep2)
        toolbar_layout.addWidget(btn_section)
        toolbar_layout.addStretch()
        
        # Status Bar / Metrics Indicator
        self.status_container = QWidget()
        self.status_container.setStyleSheet("QWidget { border: none; }")
        status_layout = QHBoxLayout(self.status_container)
        status_layout.setContentsMargins(0, 0, 0, 0)
        status_layout.setSpacing(8)
        
        self.status_indicator = QLabel()
        self.status_indicator.setFixedSize(8, 8)
        self.status_indicator.setStyleSheet("background-color: #00D4AA; border-radius: 4px; border: none;")
        
        self.status_label = QLabel("DuckDB Master Storage Ready")
        self.status_label.setStyleSheet("color: #787b86; font-size: 13px; font-weight: 500; border: none;")
        
        status_layout.addWidget(self.status_indicator)
        status_layout.addWidget(self.status_label)
        toolbar_layout.addWidget(self.status_container)
        
        chart_container_layout.addWidget(toolbar)
        
        # --- WebEngine View for TradingView Charts ---
        self.web = QWebEngineView()
        self.web.setStyleSheet("background-color: #000000; border: none;")
        self.web.page().setBackgroundColor(Qt.black)
        self.web.loadFinished.connect(self.on_page_loaded)
        self.load_chart()
        
        chart_container_layout.addWidget(self.web)
        main_splitter.addWidget(chart_container_widget)
        layout.addWidget(main_splitter)
        
    def _create_separator(self):
        sep = QFrame()
        sep.setFrameShape(QFrame.VLine)
        sep.setFrameShadow(QFrame.Sunken)
        sep.setStyleSheet("background-color: #1e222d; max-width: 1px; margin: 6px 4px;")
        return sep

    def _button_style(self, primary=False):
        if primary:
            return """
                QPushButton {
                    background-color: #2962ff;
                    color: #ffffff;
                    border: none;
                    border-radius: 4px;
                    padding: 0 16px;
                    font-size: 13px;
                    font-weight: bold;
                }
                QPushButton:hover { background-color: #1e53e5; }
                QPushButton:pressed { background-color: #1848cc; }
                QPushButton:disabled { background-color: #1c202a; color: #50535e; }
            """
        return """
            QPushButton {
                background-color: #1e222d;
                color: #d1d4dc;
                border: 1px solid #2a2e39;
                border-radius: 4px;
                padding: 0 14px;
                font-size: 13px;
                font-weight: 500;
            }
            QPushButton:hover { background-color: #2a2e39; color: #ffffff; }
            QPushButton:pressed { background-color: #131722; }
            QPushButton:disabled { background-color: #131722; color: #50535e; border-color: #1e222d; }
        """

    def _combo_style(self):
        return """
            QComboBox {
                background-color: #1e222d;
                color: #ffffff;
                border: 1px solid #2a2e39;
                border-radius: 4px;
                padding: 4px 10px;
                font-size: 13px;
                font-weight: bold;
            }
            QComboBox:hover {
                border-color: #2962ff;
            }
            QComboBox::drop-down {
                border: none;
                width: 24px;
            }
            QComboBox::down-arrow {
                image: none;
                border-left: 5px solid transparent;
                border-right: 5px solid transparent;
                border-top: 6px solid #ffffff;
                margin-right: 8px;
            }
            QComboBox QAbstractItemView {
                background-color: #000000;
                color: #ffffff;
                border: 1px solid #2a2e39;
                selection-background-color: #2962ff;
                font-size: 13px;
            }
        """

    def load_available_instruments(self):
        """Scan and populate available instruments using ChartDataService"""
        try:
            self.available_instruments = self.data_service.get_available_instruments()
            if self.available_instruments:
                if not self.current_instrument or self.current_instrument not in self.available_instruments:
                    self.current_instrument = self.available_instruments[0]
                self.update_status(f"DuckDB: {len(self.available_instruments)} symbols indexed")
            else:
                self.update_status("No symbols found in DuckDB Master", error=False)
        except Exception as e:
            self.update_status(f"Error loading instruments: {str(e)}", error=True)

    def on_page_loaded(self, ok):
        """Fast handshake when WebEngine finishes page loading"""
        if ok:
            self._check_chart_ready_fast(attempts=0)
        else:
            QTimer.singleShot(500, self.load_chart)
            
    def _check_chart_ready_fast(self, attempts=0):
        if not self.web:
            return
            
        def handle_check(is_ready):
            if is_ready is True:
                self.chart_ready = True
                self._on_chart_initialized()
            elif attempts < 20:
                QTimer.singleShot(50, lambda: self._check_chart_ready_fast(attempts + 1))
            else:
                self.chart_ready = True
                self._on_chart_initialized()
                
        self.web.page().runJavaScript("typeof window.chartReady !== 'undefined' && window.chartReady === true;", handle_check)
        
    def _on_chart_initialized(self):
        """Triggered immediately when chart bridge is ready"""
        target = self.pending_instrument or self.current_instrument
        if target:
            self.load_instrument_data()
        elif self.available_instruments:
            self.current_instrument = self.available_instruments[0]
            self.load_instrument_data()

    def set_instrument(self, instrument_name, instrument_key=None):
        """
        External API to set active instrument (called from parent tabs/widgets).
        Immediately queries DuckDB / Parquet and updates chart.
        """
        if not instrument_name:
            return
            
        clean_name = str(instrument_name).replace("📈", "").replace("📊", "").replace("💰", "").strip()
        self.current_instrument = clean_name
        self.current_instrument_key = instrument_key
        
        if self.chart_ready:
            self.load_instrument_data()
        else:
            self.pending_instrument = clean_name
            self.update_status(f"Selected: {clean_name}")

    def on_timeframe_changed(self, timeframe):
        """User changed the timeframe selector"""
        if timeframe and timeframe != self.current_timeframe:
            self.current_timeframe = timeframe
            self.load_instrument_data()

    def _on_candle_limit_changed(self, limit_text):
        """User changed maximum candle display count"""
        if limit_text == "All":
            self.candle_limit = None
        else:
            try:
                self.candle_limit = int(limit_text)
            except ValueError:
                self.candle_limit = 5000
        self.load_instrument_data()

    def refresh_chart(self):
        """Force reload data and redraw chart"""
        if self.current_instrument:
            self.data_service.invalidate_cache(self.current_instrument, self.current_timeframe)
        self.load_instrument_data()

    def fit_content(self):
        """Fit all candles in viewport"""
        if self.chart_ready and self.web:
            self.web.page().runJavaScript("if (typeof fitContent === 'function') fitContent();")

    def update_status(self, message, error=False):
        """Update UI status label and color indicator"""
        self.status_label.setText(message)
        color = "#FF4757" if error else "#00D4AA"
        self.status_indicator.setStyleSheet(f"background-color: {color}; border-radius: 4px; border: none;")

    # =========================================================================
    # HIGH-SPEED ASYNCHRONOUS DATA INGESTION PIPELINE
    # =========================================================================

    def load_instrument_data(self):
        """Asynchronously load OHLCV data from DuckDB / Parquet via ChartDataService"""
        if not self.current_instrument:
            return
            
        self.update_status(f"Querying DuckDB: {self.current_instrument} ({self.current_timeframe})...")
        self.refresh_btn.setEnabled(False)

        # Abort previous loader thread if running
        if self.loader_thread and self.loader_thread.isRunning():
            self.loader_thread.abort()
            self.loader_thread.wait(200)

        # Spawn asynchronous worker thread
        self.loader_thread = ChartDataLoaderThread(
            service=self.data_service,
            instrument=self.current_instrument,
            timeframe=self.current_timeframe,
            limit=self.candle_limit,
            parent=self
        )
        self.loader_thread.data_ready.connect(self._on_chart_data_ready)
        self.loader_thread.error_occurred.connect(self._on_chart_data_error)
        self.loader_thread.start()

    def _on_chart_data_ready(self, chart_points: List[Dict[str, Any]], diagnostics: Dict[str, Any], symbol: str, tf: str):
        """Slot invoked on Qt Main Thread when query finishes"""
        self.refresh_btn.setEnabled(True)
        if symbol != self.current_instrument or tf != self.current_timeframe:
            return  # Stale response from fast switching

        if chart_points:
            self.update_chart_data(chart_points)
            src = diagnostics.get("source", "duckdb").upper()
            latency = diagnostics.get("chart_query_ms", 0.0)
            hit_str = " (Cached)" if diagnostics.get("cache_hit") else f" ({src} {latency}ms)"
            self.update_status(f"✅ {self.current_instrument} ({self.current_timeframe}): {len(chart_points):,} bars{hit_str}")
            self.data_loaded.emit(True)
        else:
            self.update_status(f"No OHLCV candles found for {self.current_instrument} ({self.current_timeframe})", error=True)
            self._send_empty_chart()
            self.data_loaded.emit(False)

    def _on_chart_data_error(self, error_msg: str, symbol: str, tf: str):
        """Slot invoked on query error"""
        self.refresh_btn.setEnabled(True)
        self.update_status(f"Error querying {symbol}: {error_msg}", error=True)
        self._send_empty_chart()
        self.data_loaded.emit(False)

    def update_chart_data(self, chart_data):
        """Push JSON data to WebEngine chart"""
        if not self.chart_ready or not self.web:
            return
            
        data_json = json.dumps(chart_data)
        symbol_label = self.current_instrument or "Chart"
        tf_label = self.current_timeframe
        
        js_code = f"""
        if (typeof window.loadChartData === 'function') {{
            window.loadChartData({data_json}, '{symbol_label}', '{tf_label}');
        }}
        """
        self.web.page().runJavaScript(js_code)

    def _send_empty_chart(self):
        """Notify chart of empty data state"""
        if self.chart_ready and self.web:
            symbol_label = (self.current_instrument or "No Instrument").replace("'", "\\'")
            tf_label = self.current_timeframe or "1m"
            msg = f"No historical OHLCV data available for {symbol_label} ({tf_label}).".replace("'", "\\'")
            js_code = f"""
            if (typeof window.showNoData === 'function') {{
                window.showNoData('{symbol_label}', '{tf_label}', '{msg}');
            }} else if (typeof window.loadChartData === 'function') {{
                window.loadChartData([], '{symbol_label}', '{tf_label}');
            }}
            """
            self.web.page().runJavaScript(js_code)

    def load_chart(self):
        """Construct and load the TradingView React + TypeScript bundle"""
        html_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "web_chart", "dist", "index.html")
        if os.path.exists(html_path):
            with open(html_path, "r", encoding="utf-8") as f:
                html = f.read()
            if self.web:
                self.web.setHtml(html, QUrl("about:blank"))
        else:
            print(f"Chart bundle not found at {html_path}")

    def on_tab_activated(self):
        """Ensure WebEngine view is shown, resized, and refreshed when tab becomes active"""
        if self.web:
            self.web.show()
            self.web.raise_()
            self.web.update()
            self.web.page().runJavaScript(
                "window.dispatchEvent(new Event('resize')); if (typeof window.resizeChart === 'function') window.resizeChart();"
            )
        if self.current_instrument and hasattr(self, 'load_instrument_data'):
            QTimer.singleShot(60, self.load_instrument_data)

    def showEvent(self, event):
        super().showEvent(event)
        self.on_tab_activated()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if self.web:
            self.web.page().runJavaScript(
                "window.dispatchEvent(new Event('resize')); if (typeof window.resizeChart === 'function') window.resizeChart();"
            )


class ChartWindow(QMainWindow):
    """Standalone launcher window for Historical Charts"""
    def __init__(self):
        super().__init__()
        self.setWindowTitle("📈 Financial Trading Chart - Historical Data (DuckDB / Parquet)")
        self.resize(1400, 850)
        self.setMinimumSize(1000, 600)
        
        self.setStyleSheet("""
            QMainWindow { background-color: #0a0a0f; }
            QStatusBar {
                background-color: #1A1A24;
                color: #A0A0B0;
                border-top: 1px solid #2A2A3A;
                padding: 4px 8px;
            }
        """)
        
        central_widget = QWidget()
        self.setCentralWidget(central_widget)
        
        main_layout = QVBoxLayout(central_widget)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(0)
        
        self.statusBar = QStatusBar()
        self.setStatusBar(self.statusBar)
        self.statusBar.showMessage("✅ Historical Chart Engine Ready (DuckDB/Parquet Native)")
        
        self.chart_widget = ChartWidget()
        main_layout.addWidget(self.chart_widget)
        
        self.chart_widget.data_loaded.connect(self.on_data_loaded)
        
    def on_data_loaded(self, success):
        if success:
            self.statusBar.showMessage("✅ Chart data loaded successfully from DuckDB", 3000)
        else:
            self.statusBar.showMessage("❌ Failed to load chart data", 3000)


if __name__ == "__main__":
    QApplication.setAttribute(Qt.AA_EnableHighDpiScaling, True)
    QApplication.setAttribute(Qt.AA_UseHighDpiPixmaps, True)
    
    app = QApplication(sys.argv)
    app.setStyle('Fusion')
    
    window = ChartWindow()
    window.show()
    sys.exit(app.exec_())
