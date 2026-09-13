# chart\chartlive.py
import sys
import json
import os
import re
from datetime import datetime, timezone, timedelta
from pathlib import Path

# Prevent QtWebEngine GPU disk cache access denied error on Windows
os.environ.setdefault("QTWEBENGINE_CHROMIUM_FLAGS", "--disable-gpu-shader-disk-cache --disable-gpu-program-cache")

import pandas as pd
from PyQt5.QtCore import Qt, QUrl, QTimer, pyqtSignal, QSize, QThread, QMutex, QWaitCondition
from PyQt5.QtWidgets import (QApplication, QMainWindow, QVBoxLayout, QHBoxLayout, 
                             QWidget, QComboBox, QPushButton, QLabel, QSplitter,
                             QListWidget, QListWidgetItem, QProgressBar, QMessageBox,
                             QStatusBar, QFrame, QSpacerItem, QSizePolicy, QTextEdit,
                             QCheckBox)
from PyQt5.QtWebEngineWidgets import QWebEngineView

# Add parent directory to path to import upstox modules
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
from upstox.fetch import UpstoxMarketFeed, get_instruments_config, reload_instruments_config
from upstox.live_duckdb_store import LiveDuckDBStore
from chart.chart_data_service import ChartDataService

class LiveDataThread(QThread):
    """Thread for handling live WebSocket data (uses shared UpstoxMarketFeed)"""
    data_updated = pyqtSignal(dict)  # Signal when new data arrives
    connection_status = pyqtSignal(str, str)  # Signal for connection status changes
    raw_message = pyqtSignal(str)  # Raw WebSocket message
    
    def __init__(self, market_feed=None):
        super().__init__()
        self.market_feed = market_feed or UpstoxMarketFeed.get_instance()
        self.is_running = False
        self.mutex = QMutex()
        
    def run(self):
        """Run the WebSocket listener in this thread"""
        self.is_running = True
        
        try:
            # Connect signals
            self.market_feed.signals.feed_update.connect(self.on_feed_update)
            self.market_feed.signals.connection_status.connect(self.connection_status.emit)
            self.market_feed.signals.raw_message.connect(self.raw_message.emit)
            
            # Start feed only if not already connected
            if not self.market_feed.is_connected:
                self.market_feed.start()
            
            # Keep the thread running
            while self.is_running:
                self.msleep(100)
        except Exception as e:
            print(f"LiveDataThread error: {e}")
            self.connection_status.emit("error", str(e))
        finally:
            self.stop()
    
    def on_feed_update(self, feed_data):
        """Handle incoming feed data"""
        try:
            if self.is_running:
                self.data_updated.emit(feed_data)
        except RuntimeError:
            pass
    
    def stop(self):
        """Stop the listener thread"""
        self.is_running = False


class ChartWidget(QWidget):
    """Enhanced Chart widget for displaying financial data with instrument selection and live updates"""
    
    data_loaded = pyqtSignal(bool)
    
    def __init__(self, parent=None, market_feed=None):
        super().__init__(parent)
        self.chart_data = {}
        self.current_timeframe = "1m"  # Default timeframe
        self.current_instrument = None
        self.current_instrument_key = None
        self.web = None
        self.chart_ready = False
        self.available_instruments = []
        self.ohlc_data = {}  # Store latest OHLC data
        self.live_mode = True  # Live mode enabled by default
        self.last_update_time = None
        self.update_timer = None  # Timer for periodic chart updates
        self.market_feed = market_feed
        self.live_data_thread = None  # Thread for live data
        self.feed_data_cache = {}
        self.candle_limit = 5000
        
        # Path to LIVED data directory
        data_dir = os.getenv("DATA_DIR", r"D:\DATA")
        self.data_directory = os.path.join(data_dir, "LIVED")
        os.makedirs(self.data_directory, exist_ok=True)
        self.duckdb_store = LiveDuckDBStore.get_instance()
        self.data_service = ChartDataService.get_instance()
        
        # Current candle tracking for live updates
        self.current_candle = None
        self.current_candle_start_time = None
        self.last_ltp = None
        
        # Timeframe mapping to seconds
        self.timeframe_seconds = {
            "1m": 60,
            "3m": 180,
            "5m": 300,
            "10m": 600,
            "15m": 900,
            "30m": 1800,
            "1h": 3600,
            "1d": 86400
        }
        
        self.timeframe_rules = {
            "1m": "1min",
            "3m": "3min",
            "5m": "5min",
            "10m": "10min",
            "15m": "15min",
            "30m": "30min",
            "1h": "1h",
            "1d": "1D"
        }
        
        self.timeframes = {
            "1m": "1m",
            "3m": "3m",
            "5m": "5m", 
            "10m": "10m",
            "15m": "15m",
            "30m": "30m",
            "1h": "1h",
            "1d": "1d"
        }
        
        self.init_ui()
        self.init_live_data()
        
    def init_ui(self):
        """Initialize the chart widget UI with perfect alignment and OHLC panel"""
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        
        # Create main horizontal splitter for chart and OHLC panel
        main_splitter = QSplitter(Qt.Horizontal)
        main_splitter.setHandleWidth(1)
        main_splitter.setStyleSheet("""
            QSplitter::handle {
                background-color: #2A2A3A;
                width: 1px;
            }
        """)
        
        # Left side - Chart container
        chart_container_widget = QWidget()
        chart_container_layout = QVBoxLayout(chart_container_widget)
        chart_container_layout.setContentsMargins(0, 0, 0, 0)
        chart_container_layout.setSpacing(0)
        
        # Create top toolbar for controls with proper styling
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
        toolbar_layout.setContentsMargins(16, 8, 16, 8)
        toolbar_layout.setSpacing(14)
        
        # Timeframe selection section
        timeframe_section = QWidget()
        timeframe_section.setStyleSheet("QWidget { border: none; }")
        timeframe_layout = QHBoxLayout(timeframe_section)
        timeframe_layout.setContentsMargins(0, 0, 0, 0)
        timeframe_layout.setSpacing(8)
        
        self.timeframe_label = QLabel("⏱️ Timeframe:")
        self.timeframe_label.setStyleSheet("""
            QLabel {
                color: #ffffff;
                font-weight: bold;
                font-size: 14px;
                padding: 0px;
                border: none;
            }
        """)
        
        self.timeframe_combo = QComboBox()
        self.timeframe_combo.setFixedWidth(100)
        self.timeframe_combo.setFixedHeight(36)
        self.timeframe_combo.setStyleSheet("""
            QComboBox {
                background-color: #000000;
                color: #ffffff;
                border: 1px solid #2a2e39;
                border-radius: 5px;
                padding: 5px 10px;
                font-size: 13px;
                font-weight: bold;
            }
            QComboBox:hover {
                border-color: #2962ff;
                background-color: #0c0d10;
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
        """)
        self.timeframe_combo.addItems(["1m", "5m", "10m", "15m", "1h", "1d"])
        self.timeframe_combo.setCurrentText("1m")  # Set default to 1 minute
        self.timeframe_combo.currentTextChanged.connect(self.on_timeframe_changed)
        
        timeframe_layout.addWidget(self.timeframe_label)
        timeframe_layout.addWidget(self.timeframe_combo)
        
        # Separator
        separator2 = QFrame()
        separator2.setFrameShape(QFrame.VLine)
        separator2.setFixedWidth(1)
        separator2.setFixedHeight(28)
        separator2.setStyleSheet("background-color: #1e222d; border: none;")
        
        # Button section
        button_section = QWidget()
        button_section.setStyleSheet("QWidget { border: none; }")
        button_layout = QHBoxLayout(button_section)
        button_layout.setContentsMargins(0, 0, 0, 0)
        button_layout.setSpacing(12)
        
        self.refresh_btn = QPushButton("🔄 Refresh")
        self.refresh_btn.setMinimumWidth(110)
        self.refresh_btn.setFixedHeight(36)
        self.refresh_btn.setStyleSheet("""
            QPushButton {
                background-color: #2962ff;
                color: white;
                border: none;
                border-radius: 5px;
                padding: 6px 16px;
                font-weight: bold;
                font-size: 13px;
            }
            QPushButton:hover {
                background-color: #4477ff;
            }
            QPushButton:pressed {
                background-color: #1a4cdb;
            }
            QPushButton:disabled {
                background-color: #2A2A3A;
                color: #666;
            }
        """)
        self.refresh_btn.clicked.connect(self.refresh_chart)
        
        # Live mode toggle
        self.live_mode_checkbox = QCheckBox("🔴 Live Mode")
        self.live_mode_checkbox.setChecked(True)
        self.live_mode_checkbox.setStyleSheet("""
            QCheckBox {
                color: #ffffff;
                font-size: 13px;
                font-weight: bold;
                spacing: 8px;
            }
            QCheckBox::indicator {
                width: 18px;
                height: 18px;
                border-radius: 9px;
                border: 2px solid #2962ff;
                background-color: #000000;
            }
            QCheckBox::indicator:checked {
                background-color: #089981;
                border-color: #089981;
            }
        """)
        self.live_mode_checkbox.toggled.connect(self.on_live_mode_toggled)
        
        button_layout.addWidget(self.refresh_btn)
        button_layout.addWidget(self.live_mode_checkbox)
        
        # Spacer to push status label to the right
        spacer = QSpacerItem(40, 20, QSizePolicy.Expanding, QSizePolicy.Minimum)
        
        # Status section
        status_section = QWidget()
        status_section.setStyleSheet("QWidget { border: none; }")
        status_layout = QHBoxLayout(status_section)
        status_layout.setContentsMargins(0, 0, 0, 0)
        status_layout.setSpacing(10)
        
        # Status indicator
        self.status_indicator = QLabel()
        self.status_indicator.setFixedSize(10, 10)
        self.status_indicator.setStyleSheet("""
            QLabel {
                background-color: #00D4AA;
                border-radius: 5px;
                border: none;
            }
        """)
        
        self.status_label = QLabel("✅ Ready")
        self.status_label.setStyleSheet("""
            QLabel {
                color: #848e9c;
                font-size: 13px;
                font-weight: bold;
                padding: 0px;
                border: none;
            }
        """)
        
        # Connection status label
        self.connection_label = QLabel("🔌 Disconnected")
        self.connection_label.setStyleSheet("""
            QLabel {
                color: #FF4757;
                font-size: 12px;
                font-weight: bold;
                padding: 3px 10px;
                background-color: #0c0d10;
                border: 1px solid #2a2e39;
                border-radius: 4px;
            }
        """)
        
        status_layout.addWidget(self.status_indicator)
        status_layout.addWidget(self.status_label)
        status_layout.addWidget(self.connection_label)
        
        # Assemble toolbar
        toolbar_layout.addWidget(timeframe_section)
        toolbar_layout.addWidget(separator2)
        toolbar_layout.addWidget(button_section)
        toolbar_layout.addItem(spacer)
        toolbar_layout.addWidget(status_section)
        
        # Chart display container
        chart_frame = QFrame()
        chart_frame.setFrameShape(QFrame.NoFrame)
        chart_frame.setStyleSheet("""
            QFrame {
                background-color: #000000;
                border: none;
            }
        """)
        chart_layout = QVBoxLayout(chart_frame)
        chart_layout.setContentsMargins(0, 0, 0, 0)
        chart_layout.setSpacing(0)
        
        # Web view for chart
        self.web = QWebEngineView()
        self.web.setMinimumSize(400, 300)
        
        chart_layout.addWidget(self.web)
        self.web.titleChanged.connect(self._on_chart_title_changed)
        
        chart_container_layout.addWidget(toolbar)
        chart_container_layout.addWidget(chart_frame)
        
        # Right side - OHLC Panel
        self.ohlc_panel = QFrame()
        self.ohlc_panel.setFixedWidth(320)
        self.ohlc_panel.setStyleSheet("""
            QFrame {
                background-color: #1A1A24;
                border: none;
                border-left: 1px solid #2A2A3A;
            }
        """)
        
        ohlc_layout = QVBoxLayout(self.ohlc_panel)
        ohlc_layout.setContentsMargins(12, 12, 12, 12)
        ohlc_layout.setSpacing(12)
        
        # OHLC Header
        header_label = QLabel("📈 LATEST OHLC DATA")
        header_label.setStyleSheet("""
            QLabel {
                color: #E8E8EC;
                font-weight: bold;
                font-size: 14px;
                padding: 8px;
                background-color: #0a0a0f;
                border-radius: 6px;
                border: 1px solid #2A2A3A;
            }
        """)
        header_label.setAlignment(Qt.AlignCenter)
        ohlc_layout.addWidget(header_label)
        
        # Instrument info
        self.instrument_info_label = QLabel("No instrument selected")
        self.instrument_info_label.setStyleSheet("""
            QLabel {
                color: #A0A0B0;
                font-size: 12px;
                padding: 5px;
                font-weight: normal;
            }
        """)
        self.instrument_info_label.setAlignment(Qt.AlignCenter)
        self.instrument_info_label.setWordWrap(True)
        ohlc_layout.addWidget(self.instrument_info_label)
        
        # OHLC Values Display
        self.ohlc_display = QFrame()
        self.ohlc_display.setStyleSheet("""
            QFrame {
                background-color: #0a0a0f;
                border-radius: 8px;
                border: 1px solid #2A2A3A;
            }
        """)
        ohlc_display_layout = QVBoxLayout(self.ohlc_display)
        ohlc_display_layout.setContentsMargins(15, 15, 15, 15)
        ohlc_display_layout.setSpacing(12)
        
        # OHLC Grid
        grid_layout = QVBoxLayout()
        grid_layout.setSpacing(8)
        
        # Open
        open_widget = self._create_ohlc_row("🟢 OPEN", "#4A90D9")
        self.open_value_label = self._get_value_label_from_widget(open_widget)
        grid_layout.addWidget(open_widget)
        
        # High
        high_widget = self._create_ohlc_row("🔴 HIGH", "#FF4757")
        self.high_value_label = self._get_value_label_from_widget(high_widget)
        grid_layout.addWidget(high_widget)
        
        # Low
        low_widget = self._create_ohlc_row("🔵 LOW", "#00D4AA")
        self.low_value_label = self._get_value_label_from_widget(low_widget)
        grid_layout.addWidget(low_widget)
        
        # Close
        close_widget = self._create_ohlc_row("🟡 CLOSE", "#FFD700")
        self.close_value_label = self._get_value_label_from_widget(close_widget)
        grid_layout.addWidget(close_widget)
        
        # Volume
        volume_widget = self._create_ohlc_row("📊 VOLUME", "#A0A0B0")
        self.volume_value_label = self._get_value_label_from_widget(volume_widget)
        grid_layout.addWidget(volume_widget)
        
        # LTP
        ltp_widget = self._create_ohlc_row("💰 LTP", "#E8E8EC")
        self.ltp_value_label = self._get_value_label_from_widget(ltp_widget)
        grid_layout.addWidget(ltp_widget)
        
        # Change
        change_widget = self._create_ohlc_row("📈 CHANGE", "#FFD700")
        self.change_value_label = self._get_value_label_from_widget(change_widget)
        grid_layout.addWidget(change_widget)
        
        ohlc_display_layout.addLayout(grid_layout)
        
        # Timestamp
        self.timestamp_label = QLabel("Last Updated: --")
        self.timestamp_label.setStyleSheet("""
            QLabel {
                color: #666;
                font-size: 10px;
                padding: 5px;
                font-family: monospace;
            }
        """)
        self.timestamp_label.setAlignment(Qt.AlignCenter)
        ohlc_display_layout.addWidget(self.timestamp_label)
        
        ohlc_layout.addWidget(self.ohlc_display)
        
        # Separator
        sep = QFrame()
        sep.setFrameShape(QFrame.HLine)
        sep.setFixedHeight(1)
        sep.setStyleSheet("background-color: #2A2A3A; border: none;")
        ohlc_layout.addWidget(sep)
        
        # Data source info
        data_source_label = QLabel("📡 Live Data: WebSocket Connected")
        data_source_label.setStyleSheet("""
            QLabel {
                color: #00D4AA;
                font-size: 10px;
                padding: 5px;
            }
        """)
        data_source_label.setAlignment(Qt.AlignCenter)
        ohlc_layout.addWidget(data_source_label)
        
        ohlc_layout.addStretch()
        
        # The live chart uses the entire available width. The OHLC information
        # remains available in the chart UI itself, so do not attach the legacy
        # right-hand OHLC panel to the splitter.
        main_splitter.addWidget(chart_container_widget)
        main_splitter.setSizes([1400])
        
        # Add to main layout
        layout.addWidget(main_splitter)
        
        # Load chart HTML
        self.load_chart()
        self.web.loadFinished.connect(self.on_page_loaded)
        
        # Setup update timer for chart refresh (every 1 second for smoother updates)
        self.update_timer = QTimer()
        self.update_timer.timeout.connect(self.update_chart_from_live_data)
        self.update_timer.start(1000)  # Update chart every 1 second
        
    def _create_ohlc_row(self, label_text, color):
        """Create an OHLC row widget"""
        row_widget = QWidget()
        row_layout = QHBoxLayout(row_widget)
        row_layout.setContentsMargins(0, 5, 0, 5)
        row_layout.setSpacing(10)
        
        label = QLabel(label_text)
        label.setStyleSheet(f"""
            QLabel {{
                color: {color};
                font-weight: bold;
                font-size: 13px;
                min-width: 70px;
            }}
        """)
        
        value_label = QLabel("--")
        value_label.setStyleSheet(f"""
            QLabel {{
                color: {color};
                font-size: 14px;
                font-weight: bold;
                font-family: monospace;
            }}
        """)
        value_label.setAlignment(Qt.AlignRight)
        
        row_layout.addWidget(label)
        row_layout.addWidget(value_label, 1)
        
        # Store reference to value label
        row_widget.value_label = value_label
        
        return row_widget
    
    def _get_value_label_from_widget(self, widget):
        """Extract the value label from an OHLC row widget"""
        return widget.value_label
    
    def init_live_data(self):
        """Initialize live data connection without duplicating Upstox WebSocket"""
        try:
            if self.market_feed is not None:
                # Use provided market feed
                self.market_feed.signals.feed_update.connect(self.on_live_data_received)
                self.market_feed.signals.connection_status.connect(self.on_connection_status)
                if getattr(self.market_feed, 'is_connected', False):
                    self.on_connection_status("connected", "Connected")
                else:
                    self.update_status("Market feed initialized")
            else:
                # Standalone mode: use singleton UpstoxMarketFeed
                self.market_feed = UpstoxMarketFeed.get_instance()
                self.market_feed.signals.feed_update.connect(self.on_live_data_received)
                self.market_feed.signals.connection_status.connect(self.on_connection_status)
                if not getattr(self.market_feed, 'is_connected', False):
                    self.market_feed.start()
                self.update_status("Live data connected to shared market feed")
        except Exception as e:
            self.update_status(f"Failed to connect live data: {str(e)}", error=True)
    
    def on_connection_status(self, status, message):
        """Handle connection status changes"""
        if status == "connected":
            self.connection_label.setText("🟢 Connected")
            self.connection_label.setStyleSheet("""
                QLabel {
                    color: #00D4AA;
                    font-size: 11px;
                    padding: 2px 8px;
                    background-color: #1A1A24;
                    border-radius: 10px;
                }
            """)
            self.update_status("Live data connected")
        else:
            self.connection_label.setText("🔴 Disconnected")
            self.connection_label.setStyleSheet("""
                QLabel {
                    color: #FF4757;
                    font-size: 11px;
                    padding: 2px 8px;
                    background-color: #1A1A24;
                    border-radius: 10px;
                }
            """)
            self.update_status(f"Disconnected: {message}", error=True)
    
    def get_candle_start_time(self, current_time, timeframe_seconds):
        """Calculate the start time of the current candle based on timeframe"""
        # Convert to timestamp if needed
        if isinstance(current_time, datetime):
            timestamp = current_time.timestamp()
        else:
            timestamp = current_time
        
        # Calculate candle start time
        candle_start = int(timestamp - (timestamp % timeframe_seconds))
        return candle_start
    
    def _normalize_instrument_name(self, name):
        """Standardize symbol name across formats like 'EIEL (NSE)', 'EIEL_NSE_EQ', 'NSE_EQ_INE0LLY01014'"""
        if not name:
            return ""
        s = str(name).replace("📈", "").replace("📊", "").replace("💰", "").strip()
        # Remove exchange in parentheses e.g. (NSE), (BSE)
        s = re.sub(r'\s*\((NSE|BSE|MCX|NFO|CDS)\)\s*', '', s, flags=re.IGNORECASE)
        # Remove exchange suffix e.g. _NSE_EQ, _NSE, _BSE_EQ, _BSE, _MCX_FO
        s = re.sub(r'_(NSE_EQ|NSE|BSE_EQ|BSE|MCX_FO|MCX|NFO|CDS)$', '', s, flags=re.IGNORECASE)
        # Remove pipe segments like NSE_EQ|
        if "|" in s:
            s = s.split("|")[-1]
        return re.sub(r'[^a-zA-Z0-9]', '', s).lower()

    def _resolve_instrument_location(self, instrument_name):
        """
        Locates the directory and CSV files in the LIVED folder for the given instrument:
        Handles 'RELIANCE (NSE)', 'RELIANCE', 'RELIANCE_NSE_EQ', 'NSE_EQ_INE002A01018', etc.
        """
        if not self.data_directory or not os.path.exists(self.data_directory):
            return None, []
            
        target_norms = set()
        if instrument_name:
            target_norms.add(self._normalize_instrument_name(instrument_name))
        if hasattr(self, 'current_instrument_key') and self.current_instrument_key:
            target_norms.add(self._normalize_instrument_name(self.current_instrument_key))
            target_norms.add(re.sub(r'[^a-zA-Z0-9]', '', self.current_instrument_key).lower())
            
        target_norms.discard("")
        if not target_norms:
            return None, []
            
        try:
            subdirs = [d for d in os.listdir(self.data_directory) if os.path.isdir(os.path.join(self.data_directory, d))]
        except Exception as e:
            print(f"Error listing LIVED directory: {e}")
            return None, []
            
        # 1. Exact normalized match with subdirectories in data/LIVED
        matched_dirs = []
        for item in subdirs:
            item_path = os.path.join(self.data_directory, item)
            norm_item = self._normalize_instrument_name(item)
            if norm_item in target_norms:
                matched_dirs.append(item_path)
                
        # 2. Substring match if no exact match found
        if not matched_dirs:
            for item in subdirs:
                item_path = os.path.join(self.data_directory, item)
                norm_item = self._normalize_instrument_name(item)
                for t in target_norms:
                    if t and (t == norm_item or t in norm_item or norm_item in t):
                        matched_dirs.append(item_path)
                        break
                        
        # 3. Check fallback folders (e.g. fallback_NSE_EQ_...)
        if not matched_dirs:
            for item in subdirs:
                if item.startswith("fallback_"):
                    item_path = os.path.join(self.data_directory, item)
                    norm_item = re.sub(r'[^a-zA-Z0-9]', '', item).lower()
                    for t in target_norms:
                        if t and (t in norm_item or norm_item in t):
                            matched_dirs.append(item_path)
                            break

        if not matched_dirs:
            return None, []

        # Collect all CSV files from matched directories
        all_csv_files = []
        for d in matched_dirs:
            files = [os.path.join(d, f) for f in os.listdir(d) if f.endswith('.csv')]
            all_csv_files.extend(files)
            
        all_csv_files.sort()
        return matched_dirs[0], all_csv_files

    def load_instrument_data(self):
        """Load live OHLCV data from LIVED folder with dynamic multi-timeframe resampling"""
        if not self.current_instrument or not self.data_directory:
            return
            
        self.update_status(f"Loading {self.current_instrument} ({self.current_timeframe}) data...")
        self.refresh_btn.setEnabled(False)
        
        QTimer.singleShot(0, self._execute_data_load)

    def _execute_data_load(self):
        """Execute loading historical candles and merging live ticks/candles to update chart"""
        try:
            # 1. Load historical candles from ChartDataService (DuckDB master / Parquet store)
            historical_points = []
            try:
                if not hasattr(self, 'data_service') or not self.data_service:
                    self.data_service = ChartDataService.get_instance()

                inst_query = getattr(self, 'current_instrument_key', None) or self.current_instrument
                pts, diag = self.data_service.get_candles(
                    instrument=inst_query,
                    timeframe=self.current_timeframe,
                    limit=self.candle_limit
                )
                if pts:
                    historical_points = pts
            except Exception as hist_err:
                print(f"[LiveChart] Notice: historical data query returned: {hist_err}")
                historical_points = []

            # 2. Query live candles from DuckDB live store or LIVED CSV fallback
            live_df = None
            if hasattr(self, 'duckdb_store') and self.duckdb_store:
                inst_key = getattr(self, 'current_instrument_key', None) or self.current_instrument
                try:
                    live_df = self.duckdb_store.query_live_candles(
                        instrument_key=inst_key,
                        timeframe=self.current_timeframe,
                        limit=self.candle_limit
                    )
                except Exception as db_err:
                    live_df = None

            # Fallback to LIVED CSV files if DuckDB live store is empty
            if live_df is None or live_df.empty:
                instrument_dir, csv_files = self._resolve_instrument_location(self.current_instrument)
                if csv_files or instrument_dir:
                    live_df = self._load_or_resample_lived_data(csv_files, self.current_timeframe)

            live_points = self.prepare_chart_data(live_df) if (live_df is not None and not live_df.empty) else []

            # 3. Merge Historical + Live Candles (Live candles take precedence and append seamlessly)
            merged_map = {}
            for pt in historical_points:
                merged_map[int(pt['time'])] = pt

            for pt in live_points:
                merged_map[int(pt['time'])] = pt

            chart_data = sorted(merged_map.values(), key=lambda x: x['time'])
            if self.candle_limit and len(chart_data) > self.candle_limit:
                chart_data = chart_data[-self.candle_limit:]

            if not chart_data:
                self.update_status(f"No historical or live data found for '{self.current_instrument}' (Waiting for live ticks)", error=False)
                self._send_empty_chart()
                self.data_loaded.emit(False)
                return

            self.update_chart_data(chart_data)

            # Summary status indicator
            hist_count = len(historical_points)
            live_count = len(live_points)
            parts = []
            if hist_count > 0:
                parts.append(f"{hist_count:,} hist")
            if live_count > 0:
                parts.append(f"{live_count:,} live")
            breakdown = f" ({' + '.join(parts)})" if parts else ""
            self.update_status(f"✅ {self.current_instrument} ({self.current_timeframe}): {len(chart_data):,} candles{breakdown}")

            # Update current candle tracker with the latest candle from data
            last_point = chart_data[-1]
            self.current_candle = {
                'time': last_point['time'],
                'open': float(last_point['open']),
                'high': float(last_point['high']),
                'low': float(last_point['low']),
                'close': float(last_point['close']),
                'volume': float(last_point.get('volume', 0))
            }
            self.current_candle_start_time = last_point['time']

            # Update OHLC display panel from latest candle
            self.open_value_label.setText(f"₹ {self.current_candle['open']:,.2f}")
            self.high_value_label.setText(f"₹ {self.current_candle['high']:,.2f}")
            self.low_value_label.setText(f"₹ {self.current_candle['low']:,.2f}")
            self.close_value_label.setText(f"₹ {self.current_candle['close']:,.2f}")
            self.volume_value_label.setText(f"{int(self.current_candle['volume']):,}")
            self.ltp_value_label.setText(f"₹ {self.current_candle['close']:,.2f}")

            if self.current_candle['open'] > 0:
                change_pct = ((self.current_candle['close'] - self.current_candle['open']) / self.current_candle['open']) * 100
                change_color = "#00D4AA" if change_pct >= 0 else "#FF4757"
                change_sign = "+" if change_pct >= 0 else ""
                self.change_value_label.setText(f"{change_sign}{change_pct:.2f}%")
                self.change_value_label.setStyleSheet(f"color: {change_color}; font-size: 14px; font-weight: bold; font-family: monospace;")

            self.data_loaded.emit(True)

        except Exception as e:
            self.update_status(f"Error loading data for {self.current_instrument}: {str(e)}", error=True)
            self._send_empty_chart()
            self.data_loaded.emit(False)
        finally:
            self.refresh_btn.setEnabled(True)

    def _load_or_resample_lived_data(self, available_files, timeframe):
        """
        Loads CSV files from LIVED folder, combines them chronologically,
        deduplicates snapshots, and resamples to the requested timeframe.
        """
        if not available_files:
            return None
            
        dfs = []
        for file_path in available_files:
            try:
                df_single = pd.read_csv(file_path)
                if not df_single.empty:
                    dfs.append(df_single)
            except Exception as e:
                print(f"Error reading {file_path}: {e}")
                
        if not dfs:
            return None
            
        df = pd.concat(dfs, ignore_index=True)
        if df.empty:
            return None
            
        # Rename standard column variants if necessary
        col_map = {
            'Date': 'timestamp', 'date': 'timestamp', 'Timestamp': 'timestamp',
            'datetime': 'timestamp', 'Open': 'open', 'High': 'high', 'Low': 'low',
            'Close': 'close', 'Volume': 'volume', 'Vol': 'volume'
        }
        df = df.rename(columns={k: v for k, v in col_map.items() if k in df.columns})
        
        # Filter by interval if present
        if 'interval' in df.columns:
            if timeframe == "1d":
                df_daily = df[df['interval'] == '1d'].copy()
                if not df_daily.empty:
                    df = df_daily
                else:
                    df = df[df['interval'] == 'I1'].copy()
            else:
                df_i1 = df[df['interval'] == 'I1'].copy()
                if not df_i1.empty:
                    df = df_i1
                    
        # Parse timestamp
        if 'timestamp' in df.columns:
            # Check if timestamp is numeric millisecond epoch (e.g. > 10^11)
            first_val = df['timestamp'].dropna().iloc[0] if not df['timestamp'].dropna().empty else None
            try:
                if isinstance(first_val, (int, float)) or (isinstance(first_val, str) and first_val.isdigit()):
                    num_val = float(first_val)
                    if num_val > 10**11:
                        df['dt'] = pd.to_datetime(df['timestamp'], unit='ms', utc=True)
                    elif num_val > 10**8:
                        df['dt'] = pd.to_datetime(df['timestamp'], unit='s', utc=True)
                    else:
                        df['dt'] = pd.to_datetime(df['timestamp'], utc=True)
                else:
                    df['dt'] = pd.to_datetime(df['timestamp'], utc=True)
            except Exception:
                df['dt'] = pd.to_datetime(df['timestamp'], errors='coerce', utc=True)
        elif 'received_at' in df.columns:
            df['dt'] = pd.to_datetime(df['received_at'], errors='coerce', utc=True)
        else:
            return None
            
        df = df.dropna(subset=['dt'])
        if df.empty:
            return None
            
        # Deduplicate multiple tick snapshots for the same minute candle (keep latest)
        df = df.sort_values('dt').drop_duplicates(subset=['dt'], keep='last')
        
        for col in ['open', 'high', 'low', 'close']:
            if col in df.columns:
                df[col] = pd.to_numeric(df[col], errors='coerce')
        if 'volume' in df.columns:
            df['volume'] = pd.to_numeric(df['volume'], errors='coerce').fillna(0)
            
        df = df.dropna(subset=['open', 'high', 'low', 'close'])
        if df.empty:
            return None
            
        if timeframe == "1m":
            return df
            
        rule = self.timeframe_rules.get(timeframe)
        if not rule:
            return df
            
        df_resample = df.copy()
        df_resample.set_index('dt', inplace=True)
        
        agg_dict = {
            'open': 'first',
            'high': 'max',
            'low': 'min',
            'close': 'last',
            'volume': 'sum'
        }
        if 'oi' in df_resample.columns:
            agg_dict['oi'] = 'last'
            
        agg_dict = {k: v for k, v in agg_dict.items() if k in df_resample.columns}
        
        resampled_df = df_resample.resample(rule).agg(agg_dict).dropna(subset=['open', 'high', 'low', 'close'])
        resampled_df.reset_index(inplace=True)
        return resampled_df

    def prepare_chart_data(self, df):
        """
        Converts DataFrame into strictly-ordered, clean unix timestamp OHLCV list for Lightweight Charts.
        Ensures strict ascending order and no duplicates.
        """
        try:
            if df.empty:
                return []
                
            df_work = df.copy()
            
            # Identify datetime column
            if 'dt' in df_work.columns:
                ts = pd.to_datetime(df_work['dt'])
            elif 'timestamp' in df_work.columns:
                ts = pd.to_datetime(df_work['timestamp'])
            elif 'received_at' in df_work.columns:
                ts = pd.to_datetime(df_work['received_at'])
            else:
                return []
                
            if hasattr(ts, 'dt'):
                if hasattr(ts.dt, 'tz') and ts.dt.tz is not None:
                    utc_ts = ts.dt.tz_convert('UTC')
                else:
                    utc_ts = ts.dt.tz_localize('UTC')
            else:
                utc_ts = ts
                
            epoch = pd.Timestamp('1970-01-01', tz='UTC')
            df_work['time'] = (utc_ts - epoch).dt.total_seconds().astype('int64')
            
            for col in ['open', 'high', 'low', 'close']:
                df_work[col] = pd.to_numeric(df_work[col], errors='coerce')
                
            if 'volume' in df_work.columns:
                df_work['volume'] = pd.to_numeric(df_work[col], errors='coerce').fillna(0)
            else:
                df_work['volume'] = 0
                
            df_work = df_work.dropna(subset=['time', 'open', 'high', 'low', 'close'])
            df_work = df_work.drop_duplicates(subset=['time'])
            df_work = df_work.sort_values('time')
            
            if self.candle_limit and len(df_work) > self.candle_limit:
                df_work = df_work.iloc[-self.candle_limit:]
                
            chart_data = []
            for _, row in df_work.iterrows():
                chart_data.append({
                    'time': int(row['time']),
                    'open': float(round(row['open'], 2)),
                    'high': float(round(row['high'], 2)),
                    'low': float(round(row['low'], 2)),
                    'close': float(round(row['close'], 2)),
                    'volume': float(row['volume'])
                })
                
            return chart_data
            
        except Exception as e:
            print(f"Error in prepare_chart_data: {e}")
            return []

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
            msg = f"Waiting for live market data for {symbol_label} ({tf_label})...".replace("'", "\\'")
            js_code = f"""
            if (typeof window.showNoData === 'function') {{
                window.showNoData('{symbol_label}', '{tf_label}', '{msg}');
            }} else if (typeof window.loadChartData === 'function') {{
                window.loadChartData([], '{symbol_label}', '{tf_label}');
            }}
            """
            self.web.page().runJavaScript(js_code)

    def on_live_data_received(self, feed_data):
        """Handle incoming live data from WebSocket with real-time chart and OHLC updates"""
        if not self.live_mode:
            return
            
        try:
            # Process each instrument's data
            instruments_config = get_instruments_config()
            for instrument_key, data in feed_data.items():
                instrument_name = instruments_config.get(instrument_key, instrument_key)
                
                # Check if tick belongs to currently selected instrument
                matches = False
                if self.current_instrument:
                    if (instrument_name == self.current_instrument or
                        instrument_key == self.current_instrument or
                        self._normalize_instrument_name(instrument_name) == self._normalize_instrument_name(self.current_instrument) or
                        self._normalize_instrument_name(instrument_key) == self._normalize_instrument_name(self.current_instrument)):
                        matches = True
                    elif hasattr(self, 'current_instrument_key') and self.current_instrument_key:
                        if (instrument_key == self.current_instrument_key or
                            self._normalize_instrument_name(instrument_key) == self._normalize_instrument_name(self.current_instrument_key)):
                            matches = True
                            
                if matches:
                    market_data = data.get("data", {})
                    self._update_ohlc_from_live_data(market_data)
                    self._update_current_candle(market_data)
                    
            self.feed_data_cache = feed_data
            
        except Exception as e:
            print(f"Error processing live data: {e}")
    
    def _update_current_candle(self, market_data):
        """Update the current candle based on live tick data in real time"""
        try:
            ltpc = market_data.get("ltpc", {})
            ltp = ltpc.get("ltp")
            if ltp is None:
                return
            ltp = float(ltp)
            
            volume = market_data.get("volume", 0)
            if volume:
                volume = float(volume)
            else:
                volume = 0.0
                
            # Current UTC epoch seconds
            current_timestamp = datetime.now(timezone.utc).timestamp()
            timeframe_seconds = self.timeframe_seconds.get(self.current_timeframe, 60)
            candle_start_time = int(current_timestamp - (current_timestamp % timeframe_seconds))
            
            # Check if we need to create a new candle or update existing
            if (self.current_candle is None or 
                candle_start_time > self.current_candle.get('time', 0)):
                
                # Finalize and send the previous candle if it exists
                if self.current_candle is not None:
                    self.send_candle_to_chart(self.current_candle)
                
                # Start new candle
                self.current_candle = {
                    'time': candle_start_time,
                    'open': ltp,
                    'high': ltp,
                    'low': ltp,
                    'close': ltp,
                    'volume': volume
                }
                self.current_candle_start_time = candle_start_time
                self.send_candle_to_chart(self.current_candle)
            else:
                # Update existing candle
                if ltp > self.current_candle['high']:
                    self.current_candle['high'] = ltp
                if ltp < self.current_candle['low']:
                    self.current_candle['low'] = ltp
                self.current_candle['close'] = ltp
                if volume:
                    self.current_candle['volume'] += volume
                    
                # Send real-time candle update to chart
                if self.chart_ready and self.web:
                    chart_point = {
                        'time': self.current_candle['time'],
                        'open': float(round(self.current_candle['open'], 2)),
                        'high': float(round(self.current_candle['high'], 2)),
                        'low': float(round(self.current_candle['low'], 2)),
                        'close': float(round(self.current_candle['close'], 2)),
                        'volume': float(self.current_candle['volume'])
                    }
                    data_json = json.dumps(chart_point)
                    js_code = f"if (typeof window.updateCurrentCandle === 'function') window.updateCurrentCandle({data_json});"
                    self.web.page().runJavaScript(js_code)
            
            # Update OHLC display panel values
            if self.current_candle:
                self.open_value_label.setText(f"₹ {self.current_candle['open']:,.2f}")
                self.high_value_label.setText(f"₹ {self.current_candle['high']:,.2f}")
                self.low_value_label.setText(f"₹ {self.current_candle['low']:,.2f}")
                self.close_value_label.setText(f"₹ {self.current_candle['close']:,.2f}")
                self.volume_value_label.setText(f"{int(self.current_candle['volume']):,}")
                self.ltp_value_label.setText(f"₹ {ltp:,.2f}")
                
                if self.current_candle['open'] > 0:
                    change_pct = ((ltp - self.current_candle['open']) / self.current_candle['open']) * 100
                    change_color = "#00D4AA" if change_pct >= 0 else "#FF4757"
                    change_sign = "+" if change_pct >= 0 else ""
                    self.change_value_label.setText(f"{change_sign}{change_pct:.2f}%")
                    self.change_value_label.setStyleSheet(f"color: {change_color}; font-size: 14px; font-weight: bold; font-family: monospace;")
            
            self.timestamp_label.setText(f"Last Updated: {datetime.now().strftime('%H:%M:%S')}")
            
        except Exception as e:
            print(f"Error updating current candle: {e}")
    
    def send_candle_to_chart(self, candle):
        """Send a completed candle to the chart"""
        if not self.chart_ready or not self.web or not candle:
            return
            
        try:
            chart_point = {
                'time': int(candle['time']),
                'open': float(round(candle['open'], 2)),
                'high': float(round(candle['high'], 2)),
                'low': float(round(candle['low'], 2)),
                'close': float(round(candle['close'], 2)),
                'volume': float(candle.get('volume', 0))
            }
            
            data_json = json.dumps(chart_point)
            js_code = f"""
            if (typeof window.addDataPoint === 'function') {{
                window.addDataPoint({data_json});
            }} else if (typeof addDataPoint === 'function') {{
                addDataPoint({data_json});
            }}
            """
            self.web.page().runJavaScript(js_code)
        except Exception as e:
            print(f"Error sending candle to chart: {e}")
    
    def update_chart_from_live_data(self):
        """Update the chart with the current candle (real-time periodic updates)"""
        if not self.live_mode or not self.chart_ready or not self.web:
            return
        
        # Send current candle update to chart for real-time visualization
        if self.current_candle is not None:
            try:
                chart_point = {
                    'time': int(self.current_candle['time']),
                    'open': float(round(self.current_candle['open'], 2)),
                    'high': float(round(self.current_candle['high'], 2)),
                    'low': float(round(self.current_candle['low'], 2)),
                    'close': float(round(self.current_candle['close'], 2)),
                    'volume': float(self.current_candle.get('volume', 0))
                }
                data_json = json.dumps(chart_point)
                js_code = f"if (typeof window.updateCurrentCandle === 'function') window.updateCurrentCandle({data_json});"
                self.web.page().runJavaScript(js_code)
            except Exception as e:
                print(f"Error updating chart from live data: {e}")
    
    def _update_ohlc_from_live_data(self, market_data):
        """Update OHLC panel from live WebSocket data"""
        try:
            # Get OHLC data from marketOHLC
            market_ohlc = market_data.get("marketOHLC", {})
            ohlc_list = market_ohlc.get("ohlc", [])
            
            if ohlc_list:
                latest_ohlc = ohlc_list[0] if ohlc_list else {}
                
                open_price = latest_ohlc.get("open")
                high_price = latest_ohlc.get("high")
                low_price = latest_ohlc.get("low")
                close_price = latest_ohlc.get("close")
                volume = latest_ohlc.get("vol")
                
                ltpc = market_data.get("ltpc", {})
                ltp = ltpc.get("ltp")
                cp = ltpc.get("cp")  # Change percentage
                
                if open_price is not None:
                    self.open_value_label.setText(f"₹ {float(open_price):,.2f}")
                if high_price is not None:
                    self.high_value_label.setText(f"₹ {float(high_price):,.2f}")
                if low_price is not None:
                    self.low_value_label.setText(f"₹ {float(low_price):,.2f}")
                if close_price is not None:
                    self.close_value_label.setText(f"₹ {float(close_price):,.2f}")
                if volume is not None:
                    self.volume_value_label.setText(f"{int(volume):,}")
                if ltp is not None:
                    self.ltp_value_label.setText(f"₹ {float(ltp):,.2f}")
                if cp is not None:
                    change_color = "#00D4AA" if float(cp) >= 0 else "#FF4757"
                    change_sign = "+" if float(cp) >= 0 else ""
                    self.change_value_label.setText(f"{change_sign}{float(cp):.2f}%")
                    self.change_value_label.setStyleSheet(f"""
                        QLabel {{
                            color: {change_color};
                            font-size: 14px;
                            font-weight: bold;
                            font-family: monospace;
                        }}
                    """)
                
        except Exception as e:
            print(f"Error updating OHLC from live data: {e}")
    
    def update_status(self, message, error=False):
        """Update status label with indicator"""
        self.status_label.setText(message)
        if error:
            self.status_indicator.setStyleSheet("""
                QLabel {
                    background-color: #FF4757;
                    border-radius: 4px;
                    border: none;
                }
            """)
        else:
            self.status_indicator.setStyleSheet("""
                QLabel {
                    background-color: #00D4AA;
                    border-radius: 4px;
                    border: none;
                }
            """)
        
        # Reset to ready after 3 seconds for non-error messages
        if not error:
            QTimer.singleShot(3000, lambda: self.status_indicator.setStyleSheet("""
                QLabel {
                    background-color: #4A90D9;
                    border-radius: 4px;
                    border: none;
                }
            """))
    
    def load_available_instruments(self):
        """Load available instruments from instruments config"""
        self.available_instruments = []
        
        # Load from instruments config
        instruments_config = get_instruments_config()
        
        if instruments_config:
            for instrument_key, instrument_name in instruments_config.items():
                self.available_instruments.append(instrument_name)
            
            self.update_status(f"Loaded {len(instruments_config)} instruments from config")
            
            # Auto-select first instrument if none selected yet
            if not self.current_instrument and self.available_instruments:
                first_key = list(instruments_config.keys())[0] if instruments_config else None
                self.set_instrument(self.available_instruments[0], first_key)
        else:
            self.update_status("No instruments found", error=True)
    
    def on_page_loaded(self, ok):
        """Called when the HTML page finishes loading"""
        if ok:
            QTimer.singleShot(50, self.check_chart_ready)
        else:
            QTimer.singleShot(500, lambda: self.load_chart())
    
    def check_chart_ready(self):
        """Check if the chart JavaScript is fully initialized"""
        if not self.web:
            return
        
        js_code = "typeof window.chartReady !== 'undefined' && window.chartReady === true;"
        
        def handle_ready_check(result):
            if result is True:
                self.chart_ready = True
                if self.current_instrument:
                    self.update_status(f"Chart ready - loading {self.current_instrument}")
                    self.load_instrument_data()
                else:
                    self.update_status("Chart ready, loading instruments...")
                    self.load_available_instruments()
            else:
                QTimer.singleShot(100, self.check_chart_ready)
        
        self.web.page().runJavaScript(js_code, handle_ready_check)
    
    def set_instrument(self, instrument_name, instrument_key=None):
        """Set active instrument from external selector and load data from LIVED folder"""
        if not instrument_name:
            return
        
        clean_name = str(instrument_name).replace("📈 ", "").replace("📊 ", "").strip()
        
        # Reset chart data and state before loading new instrument
        self.current_candle = None
        self.current_candle_start_time = None
        self.feed_data_cache = {}
        self.ohlc_data = {}
        
        # Clear OHLC panel values
        self.clear_ohlc_display()
        
        self.current_instrument = clean_name
        self.current_instrument_key = instrument_key
        self.instrument_info_label.setText(f"🏢 {self.current_instrument}")
        
        # Load OHLCV data from LIVED folder
        if self.chart_ready and self.web:
            self.load_instrument_data()
        else:
            self.update_status(f"Selected: {self.current_instrument} (Loading chart engine...)")
    
    def on_instrument_changed(self, value):
        """Handle instrument selection change for compatibility"""
        if isinstance(value, int):
            if 0 <= value < len(self.available_instruments):
                self.set_instrument(self.available_instruments[value])
        elif isinstance(value, str):
            self.set_instrument(value)
    
    def clear_ohlc_display(self):
        """Reset all OHLC display values to default"""
        self.open_value_label.setText("--")
        self.high_value_label.setText("--")
        self.low_value_label.setText("--")
        self.close_value_label.setText("--")
        self.volume_value_label.setText("--")
        self.ltp_value_label.setText("--")
        self.change_value_label.setText("--")
        self.timestamp_label.setText("Last Updated: --")
        self.instrument_info_label.setText(f"🏢 {self.current_instrument or 'Loading...'}")
        self.change_value_label.setStyleSheet("""
            QLabel {
                color: #FFD700;
                font-size: 14px;
                font-weight: bold;
                font-family: monospace;
            }
        """)
    
    def reset_chart(self):
        """Reset chart data via JavaScript - Clears all candles from display"""
        if not self.web or not self.chart_ready:
            return
        
        js_code = """
        (function() {
            if (typeof window.resetChart === 'function') {
                window.resetChart();
            } else if (typeof resetChart === 'function') {
                resetChart();
            }
            return true;
        })()
        """
        self.web.page().runJavaScript(js_code)
    
    def on_timeframe_changed(self, timeframe):
        """Handle timeframe change - reload and resample from LIVED folder"""
        if timeframe == self.current_timeframe:
            return
        
        self.current_timeframe = timeframe
        
        # Reset current candle state
        self.current_candle = None
        self.current_candle_start_time = None
        
        # Reload and resample data for new timeframe
        if self.current_instrument:
            self.load_instrument_data()
        else:
            self.update_status(f"Switched to {timeframe} timeframe...")

    def _on_chart_title_changed(self, title):
        """Receive a timeframe selected from the embedded chart toolbar."""
        prefix = "chart-timeframe:"
        if not title.startswith(prefix):
            return

        timeframe = title[len(prefix):]
        if timeframe in self.timeframe_seconds:
            self.timeframe_combo.setCurrentText(timeframe)
    
    def on_live_mode_toggled(self, checked):
        """Handle live mode toggle"""
        self.live_mode = checked
        if checked:
            self.update_status("Live mode enabled - receiving real-time data")
            if self.web and self.chart_ready:
                self.web.page().runJavaScript("updateLiveIndicator(true);")
        else:
            self.update_status("Live mode disabled - static LIVED data only")
            if self.web and self.chart_ready:
                self.web.page().runJavaScript("updateLiveIndicator(false);")
    
    def refresh_chart(self):
        """Refresh the current chart from LIVED folder"""
        if self.current_instrument:
            self.load_instrument_data()
        else:
            self.update_status("No instrument selected to refresh", error=True)
    
    def load_chart(self):
        """Load React + TypeScript TradingView Chart application"""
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

    def closeEvent(self, event):
        """Handle cleanup when widget is closed"""
        if self.update_timer:
            self.update_timer.stop()
        if self.live_data_thread:
            self.live_data_thread.stop()
            self.live_data_thread.wait(3000)
        event.accept()


class ChartWindow(QMainWindow):
    """Main chart window with enhanced features"""
    def __init__(self):
        super().__init__()
        self.setWindowTitle("📈 Financial Trading Chart - Live OHLC Data")
        self.resize(1400, 800)
        
        # Set window icon and style
        self.setStyleSheet("""
            QMainWindow {
                background-color: #0a0a0f;
            }
        """)
        
        # Create central widget
        central_widget = QWidget()
        self.setCentralWidget(central_widget)
        
        # Create main layout
        main_layout = QVBoxLayout(central_widget)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(0)
        
        # Create status bar with better styling
        self.statusBar = QStatusBar()
        self.statusBar.setStyleSheet("""
            QStatusBar {
                background-color: #1A1A24;
                color: #A0A0B0;
                border-top: 1px solid #2A2A3A;
                padding: 4px 8px;
            }
            QStatusBar::item {
                border: none;
            }
        """)
        self.setStatusBar(self.statusBar)
        self.statusBar.showMessage("✅ Application ready - Live WebSocket Data Active")
        
        # Create chart widget
        self.chart_widget = ChartWidget()
        main_layout.addWidget(self.chart_widget)
        
        # Connect signals
        self.chart_widget.data_loaded.connect(self.on_data_loaded)
        
    def on_data_loaded(self, success):
        """Handle data loaded signal"""
        if success:
            self.statusBar.showMessage("✅ Chart updated successfully - Live data streaming", 3000)
        else:
            self.statusBar.showMessage("❌ Failed to load chart data", 3000)


if __name__ == "__main__":
    QApplication.setAttribute(Qt.AA_EnableHighDpiScaling, True)
    QApplication.setAttribute(Qt.AA_UseHighDpiPixmaps, True)
    
    app = QApplication(sys.argv)
    app.setStyle('Fusion')
    
    # Set application wide style
    app.setStyleSheet("""
        QMainWindow {
            background-color: #0a0a0f;
        }
        QComboBox {
            background-color: #1A1A24;
            color: #E8E8EC;
            border: 1px solid #2A2A3A;
            border-radius: 4px;
            padding: 4px 8px;
            min-width: 90px;
        }
        QComboBox:hover {
            border-color: #4A90D9;
        }
        QComboBox::drop-down {
            border: none;
        }
        QComboBox::down-arrow {
            image: none;
            border-left: 4px solid transparent;
            border-right: 4px solid transparent;
            border-top: 5px solid #E8E8EC;
            margin-right: 5px;
        }
        QPushButton {
            background-color: #4A90D9;
            color: white;
            border: none;
            border-radius: 4px;
            padding: 4px 14px;
            font-weight: bold;
        }
        QPushButton:hover {
            background-color: #5BA0E9;
        }
        QPushButton:pressed {
            background-color: #3A80C9;
        }
        QPushButton:disabled {
            background-color: #2A2A3A;
            color: #666;
        }
        QLabel {
            color: #E8E8EC;
        }
        QStatusBar {
            background-color: #1A1A24;
            color: #A0A0B0;
        }
        QFrame {
            border: none;
        }
        QSplitter::handle {
            background-color: #2A2A3A;
        }
        QCheckBox {
            color: #E8E8EC;
        }
    """)
    
    window = ChartWindow()
    window.show()
    sys.exit(app.exec_())
