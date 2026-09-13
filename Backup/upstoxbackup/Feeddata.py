# APPLICATION/Feeddata.py

import sys
from datetime import datetime
from PyQt5.QtWidgets import (QApplication, QMainWindow, QWidget, QVBoxLayout, 
                             QHBoxLayout, QTableWidget, QTableWidgetItem, 
                             QLabel, QHeaderView, QSplitter, QTabWidget,
                             QPushButton, QTextEdit, QGroupBox, QGridLayout,
                             QComboBox, QScrollArea, QFrame, QMessageBox)
from PyQt5.QtCore import Qt, QTimer
from PyQt5.QtGui import QFont, QColor, QBrush, QPalette

# Import the API module
import os
sys.path.append(os.path.dirname(os.path.dirname(__file__)))
from upstox.fetch import UpstoxMarketFeed, get_instruments_config

# Get instruments config from API module
INSTRUMENTS_CONFIG = get_instruments_config()


class MarketDepthWidget(QWidget):
    """Custom widget for displaying full 30-level market depth"""
    def __init__(self, title="Market Depth"):
        super().__init__()
        self.title = title
        self.init_ui()
        self.is_data_available = False
    
    def init_ui(self):
        layout = QVBoxLayout()
        
        # Title
        title_label = QLabel(self.title)
        title_label.setFont(QFont("Arial", 12, QFont.Bold))
        title_label.setStyleSheet("color: #e8e8e8; padding: 5px; background-color: #1a1a1a;")
        layout.addWidget(title_label)
        
        # Create scroll area for depth data
        scroll_area = QScrollArea()
        scroll_area.setWidgetResizable(True)
        scroll_area.setStyleSheet("background-color: #1a1a1a; border: none;")
        scroll_widget = QWidget()
        scroll_widget.setStyleSheet("background-color: #1a1a1a;")
        scroll_layout = QHBoxLayout(scroll_widget)
        
        # Bid side table (Buyers)
        self.bid_table = QTableWidget()
        self.bid_table.setColumnCount(4)
        self.bid_table.setHorizontalHeaderLabels(["Bid Qty", "Bid Price", "Orders", "Cumulative"])
        self.bid_table.setMaximumWidth(400)
        
        # Ask side table (Sellers)
        self.ask_table = QTableWidget()
        self.ask_table.setColumnCount(4)
        self.ask_table.setHorizontalHeaderLabels(["Cumulative", "Orders", "Ask Price", "Ask Qty"])
        self.ask_table.setMaximumWidth(400)
        
        # Center spread info
        spread_layout = QVBoxLayout()
        self.spread_label = QLabel("Spread: --")
        self.spread_label.setFont(QFont("Arial", 14, QFont.Bold))
        self.spread_label.setAlignment(Qt.AlignCenter)
        self.spread_label.setStyleSheet("color: #f39c12; padding: 10px; background-color: #1a1a1a;")
        
        self.ltp_label = QLabel("LTP: --")
        self.ltp_label.setFont(QFont("Arial", 16, QFont.Bold))
        self.ltp_label.setAlignment(Qt.AlignCenter)
        self.ltp_label.setStyleSheet("color: #2ecc71; padding: 10px; background-color: #1a1a1a;")
        
        self.volume_label = QLabel("Volume: --")
        self.volume_label.setAlignment(Qt.AlignCenter)
        self.volume_label.setStyleSheet("color: #bdc3c7; background-color: #1a1a1a;")
        
        spread_layout.addWidget(self.ltp_label)
        spread_layout.addWidget(self.spread_label)
        spread_layout.addWidget(self.volume_label)
        spread_layout.addStretch()
        
        scroll_layout.addWidget(self.bid_table)
        scroll_layout.addLayout(spread_layout)
        scroll_layout.addWidget(self.ask_table)
        
        scroll_area.setWidget(scroll_widget)
        layout.addWidget(scroll_area)
        
        self.setLayout(layout)
        
        # Initialize with empty data
        self.clear_depth()
    
    def clear_depth(self):
        """Clear all depth data and show empty state"""
        # Clear bid table
        self.bid_table.setRowCount(30)
        for i in range(30):
            for col in range(4):
                empty_item = QTableWidgetItem("--")
                empty_item.setForeground(QBrush(QColor("#666666")))
                empty_item.setTextAlignment(Qt.AlignCenter)
                self.bid_table.setItem(i, col, empty_item)
        
        # Clear ask table
        self.ask_table.setRowCount(30)
        for i in range(30):
            for col in range(4):
                empty_item = QTableWidgetItem("--")
                empty_item.setForeground(QBrush(QColor("#666666")))
                empty_item.setTextAlignment(Qt.AlignCenter)
                self.ask_table.setItem(i, col, empty_item)
        
        # Reset labels
        self.ltp_label.setText("LTP: --")
        self.ltp_label.setStyleSheet("color: #2ecc71; padding: 10px; font-size: 16px; font-weight: bold; background-color: #1a1a1a;")
        self.spread_label.setText("Spread: --")
        self.volume_label.setText("Volume: --")
        
        self.style_tables()
        self.is_data_available = False
    
    def update_depth(self, market_data):
        """Update market depth with all 30 levels"""
        if not market_data:
            self.clear_depth()
            return
        
        # Debug print to see what data we're receiving
        print(f"Market data keys: {market_data.keys() if isinstance(market_data, dict) else type(market_data)}")
            
        market_level = market_data.get("marketLevel", {})
        bid_ask = market_level.get("bidAskQuote", [])
        ltpc = market_data.get("ltpc", {})
        
        # Check if we have valid data
        if not bid_ask and not ltpc:
            self.clear_depth()
            return
        
        # Update LTP
        ltp = ltpc.get("ltp", 0) if isinstance(ltpc, dict) else 0
        cp = ltpc.get("cp", 0) if isinstance(ltpc, dict) else 0
        change = ltp - cp if cp else 0
        change_pct = (change / cp * 100) if cp else 0
        
        if ltp > 0:
            self.ltp_label.setText(f"LTP: ₹{ltp:.2f}")
            if change >= 0:
                self.ltp_label.setStyleSheet(f"color: #2ecc71; padding: 10px; font-size: 16px; font-weight: bold; background-color: #1a1a1a;")
            else:
                self.ltp_label.setStyleSheet(f"color: #e74c3c; padding: 10px; font-size: 16px; font-weight: bold; background-color: #1a1a1a;")
        else:
            self.ltp_label.setText("LTP: --")
        
        # Update volume
        vtt = market_data.get("vtt", "0")
        if vtt and vtt != "0":
            self.volume_label.setText(f"Volume: {vtt}")
        else:
            self.volume_label.setText("Volume: --")
        
        # Set rows for all 30 levels
        self.bid_table.setRowCount(30)
        self.ask_table.setRowCount(30)
        
        # Style tables
        self.style_tables()
        
        best_bid_price = 0
        best_ask_price = 0
        cumulative_bid_qty = 0
        cumulative_ask_qty = 0
        
        # Process all available levels (up to 30)
        if bid_ask and len(bid_ask) > 0:
            self.is_data_available = True
            for i in range(min(30, len(bid_ask))):
                quote = bid_ask[i]
                
                # Bid side
                bid_qty = quote.get("bidQ", "0")
                bid_price = float(quote.get("bidP", 0))
                
                if i == 0:
                    best_bid_price = bid_price
                
                if str(bid_qty).isdigit():
                    cumulative_bid_qty += int(bid_qty)
                
                # Create bid items with proper formatting
                bid_qty_item = QTableWidgetItem(f"{bid_qty}" if bid_qty != "0" else "--")
                bid_price_item = QTableWidgetItem(f"₹{bid_price:.2f}" if bid_price > 0 else "--")
                orders_item = QTableWidgetItem("--")
                cum_item = QTableWidgetItem(f"{cumulative_bid_qty}" if cumulative_bid_qty > 0 else "--")
                
                # Center align
                bid_qty_item.setTextAlignment(Qt.AlignCenter)
                bid_price_item.setTextAlignment(Qt.AlignCenter)
                orders_item.setTextAlignment(Qt.AlignCenter)
                cum_item.setTextAlignment(Qt.AlignCenter)
                
                self.bid_table.setItem(i, 0, bid_qty_item)
                self.bid_table.setItem(i, 1, bid_price_item)
                self.bid_table.setItem(i, 2, orders_item)
                self.bid_table.setItem(i, 3, cum_item)
                
                # Color code bid items
                for col in range(4):
                    if self.bid_table.item(i, col):
                        self.bid_table.item(i, col).setBackground(QColor("#0d2b1a"))
                
                # Ask side
                ask_qty = quote.get("askQ", "0")
                ask_price = float(quote.get("askP", 0))
                
                if i == 0:
                    best_ask_price = ask_price
                
                if str(ask_qty).isdigit():
                    cumulative_ask_qty += int(ask_qty)
                
                # Create ask items with proper formatting
                cum_ask_item = QTableWidgetItem(f"{cumulative_ask_qty}" if cumulative_ask_qty > 0 else "--")
                orders_ask_item = QTableWidgetItem("--")
                ask_price_item = QTableWidgetItem(f"₹{ask_price:.2f}" if ask_price > 0 else "--")
                ask_qty_item = QTableWidgetItem(f"{ask_qty}" if ask_qty != "0" else "--")
                
                cum_ask_item.setTextAlignment(Qt.AlignCenter)
                orders_ask_item.setTextAlignment(Qt.AlignCenter)
                ask_price_item.setTextAlignment(Qt.AlignCenter)
                ask_qty_item.setTextAlignment(Qt.AlignCenter)
                
                self.ask_table.setItem(i, 0, cum_ask_item)
                self.ask_table.setItem(i, 1, orders_ask_item)
                self.ask_table.setItem(i, 2, ask_price_item)
                self.ask_table.setItem(i, 3, ask_qty_item)
                
                # Color code ask items
                for col in range(4):
                    if self.ask_table.item(i, col):
                        self.ask_table.item(i, col).setBackground(QColor("#2b0d0d"))
        else:
            self.is_data_available = False
        
        # Fill remaining rows with empty data if less than 30 levels
        for i in range(len(bid_ask) if bid_ask else 0, 30):
            for col in range(4):
                empty_item = QTableWidgetItem("--")
                empty_item.setForeground(QBrush(QColor("#666666")))
                empty_item.setTextAlignment(Qt.AlignCenter)
                self.bid_table.setItem(i, col, empty_item)
                
                empty_item2 = QTableWidgetItem("--")
                empty_item2.setForeground(QBrush(QColor("#666666")))
                empty_item2.setTextAlignment(Qt.AlignCenter)
                self.ask_table.setItem(i, col, empty_item2)
        
        # Update spread
        if best_bid_price and best_ask_price and best_bid_price > 0 and best_ask_price > 0:
            spread = best_ask_price - best_bid_price
            spread_pct = (spread / best_ask_price * 100) if best_ask_price else 0
            self.spread_label.setText(f"Spread: ₹{spread:.2f} ({spread_pct:.2f}%)")
        else:
            self.spread_label.setText("Spread: --")
    
    def style_tables(self):
        """Apply styling to depth tables"""
        # Style bid table headers
        self.bid_table.horizontalHeader().setStyleSheet("""
            QHeaderView::section {
                background-color: #27ae60;
                color: white;
                font-weight: bold;
                padding: 5px;
                border: none;
            }
        """)
        
        # Style ask table headers
        self.ask_table.horizontalHeader().setStyleSheet("""
            QHeaderView::section {
                background-color: #e74c3c;
                color: white;
                font-weight: bold;
                padding: 5px;
                border: none;
            }
        """)
        
        for table in [self.bid_table, self.ask_table]:
            table.setAlternatingRowColors(True)
            table.verticalHeader().setVisible(False)
            table.setEditTriggers(QTableWidget.NoEditTriggers)
            table.setSelectionBehavior(QTableWidget.SelectRows)
            table.setShowGrid(True)
            table.setGridStyle(Qt.SolidLine)
            table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
            table.setStyleSheet("""
                QTableWidget {
                    background-color: #1a1a1a;
                    color: #e8e8e8;
                    gridline-color: #2c2c2c;
                }
                QTableWidget::item {
                    background-color: #1a1a1a;
                    color: #e8e8e8;
                }
                QTableWidget::item:selected {
                    background-color: #2c3e50;
                }
            """)


class MarketFeedUI(QMainWindow):
    def __init__(self):
        super().__init__()
        self.feed_data = {}
        self.selected_instrument = None
        self.is_connected = False
        
        # Create API feed handler
        self.api_feed = UpstoxMarketFeed()
        self.signals = self.api_feed.signals
        
        self.init_ui()
        self.connect_signals()
        self.start_websocket()
    
    def init_ui(self):
        """Initialize the user interface"""
        self.setWindowTitle("Upstox Advanced Market Feed Viewer")
        self.setGeometry(50, 50, 1600, 900)
        
        # Set MT5 dark theme style
        self.setStyleSheet("""
            QMainWindow {
                background-color: #0a0a0a;
            }
            QWidget {
                background-color: #0a0a0a;
                color: #e8e8e8;
            }
            QGroupBox {
                font-weight: bold;
                border: 1px solid #2c2c2c;
                border-radius: 5px;
                margin-top: 10px;
                padding-top: 10px;
                background-color: #1a1a1a;
                color: #e8e8e8;
            }
            QGroupBox::title {
                subcontrol-origin: margin;
                left: 10px;
                padding: 0 5px 0 5px;
                color: #e8e8e8;
            }
            QLabel {
                color: #e8e8e8;
                background-color: transparent;
            }
            QPushButton {
                background-color: #2c2c2c;
                color: #e8e8e8;
                border: 1px solid #3c3c3c;
                border-radius: 4px;
                padding: 8px 16px;
                font-weight: bold;
            }
            QPushButton:hover {
                background-color: #3c3c3c;
                border-color: #4c4c4c;
            }
            QPushButton:pressed {
                background-color: #1c1c1c;
            }
            QComboBox {
                padding: 8px;
                border: 1px solid #3c3c3c;
                border-radius: 4px;
                background-color: #1a1a1a;
                color: #e8e8e8;
            }
            QComboBox:hover {
                border-color: #4c4c4c;
            }
            QComboBox::drop-down {
                border: none;
            }
            QComboBox::down-arrow {
                image: none;
                border: none;
            }
            QComboBox QAbstractItemView {
                background-color: #1a1a1a;
                color: #e8e8e8;
                selection-background-color: #2c3e50;
            }
            QTabWidget::pane {
                border: 1px solid #2c2c2c;
                background-color: #0a0a0a;
            }
            QTabBar::tab {
                background-color: #1a1a1a;
                color: #e8e8e8;
                padding: 10px;
                margin-right: 2px;
                border: 1px solid #2c2c2c;
                border-bottom: none;
            }
            QTabBar::tab:selected {
                background-color: #2c3e50;
                color: white;
                border-bottom: 2px solid #3498db;
            }
            QTabBar::tab:hover:!selected {
                background-color: #2c2c2c;
            }
            QScrollArea {
                background-color: #0a0a0a;
                border: none;
            }
            QScrollBar:vertical {
                background-color: #1a1a1a;
                width: 12px;
                border: none;
            }
            QScrollBar::handle:vertical {
                background-color: #3c3c3c;
                border-radius: 6px;
                min-height: 20px;
            }
            QScrollBar::handle:vertical:hover {
                background-color: #4c4c4c;
            }
            QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
                border: none;
                background: none;
            }
        """)
        
        # Central widget
        central_widget = QWidget()
        self.setCentralWidget(central_widget)
        
        # Main layout
        main_layout = QVBoxLayout(central_widget)
        
        # Header section
        header_widget = self.create_header()
        main_layout.addWidget(header_widget)
        
        # Instrument selector
        selector_widget = self.create_instrument_selector()
        main_layout.addWidget(selector_widget)
        
        # Create tab widget for different views
        self.tab_widget = QTabWidget()
        
        # Tab 1: Market Depth View (Full 30 levels)
        self.depth_tab = self.create_depth_tab()
        self.tab_widget.addTab(self.depth_tab, "Market Depth (30 Levels)")
        
        # Tab 2: Instrument Overview
        self.overview_tab = self.create_overview_tab()
        self.tab_widget.addTab(self.overview_tab, "Market Overview")
        
        # Tab 3: Detailed View
        self.detail_tab = self.create_detail_tab()
        self.tab_widget.addTab(self.detail_tab, "Detailed View")
        
        # Tab 4: Raw Data
        self.raw_data_tab = self.create_raw_data_tab()
        self.tab_widget.addTab(self.raw_data_tab, "Raw Data")
        
        main_layout.addWidget(self.tab_widget)
        
        # Status bar
        self.statusBar().showMessage("Initializing...")
        self.statusBar().setStyleSheet("QStatusBar { background-color: #1a1a1a; color: #e8e8e8; }")
        
        # Update timer
        self.update_timer = QTimer()
        self.update_timer.timeout.connect(self.periodic_update)
        self.update_timer.start(500)  # Update every 500ms
    
    def create_header(self):
        """Create header widget with controls"""
        widget = QWidget()
        layout = QHBoxLayout(widget)
        
        # Connection status
        self.status_label = QLabel("Status: Connecting...")
        self.status_label.setFont(QFont("Arial", 12, QFont.Bold))
        layout.addWidget(self.status_label)
        
        # Last update timestamp
        self.timestamp_label = QLabel("Last Update: --")
        self.timestamp_label.setFont(QFont("Arial", 11))
        layout.addWidget(self.timestamp_label)
        
        layout.addStretch()
        
        # Instrument count
        self.instrument_count_label = QLabel("Instruments: 0")
        self.instrument_count_label.setFont(QFont("Arial", 11))
        layout.addWidget(self.instrument_count_label)
        
        # Connection controls
        self.connect_btn = QPushButton("Disconnect")
        self.connect_btn.setStyleSheet("""
            QPushButton {
                background-color: #c0392b;
                color: white;
                padding: 8px 16px;
                border: none;
                border-radius: 4px;
                font-weight: bold;
            }
            QPushButton:hover {
                background-color: #e74c3c;
            }
        """)
        self.connect_btn.clicked.connect(self.toggle_connection)
        layout.addWidget(self.connect_btn)
        
        return widget
    
    def create_instrument_selector(self):
        """Create instrument selection widget"""
        widget = QWidget()
        layout = QHBoxLayout(widget)
        
        layout.addWidget(QLabel("Select Instrument:"))
        
        # Instrument dropdown
        self.instrument_combo = QComboBox()
        self.instrument_combo.setMinimumWidth(300)
        self.instrument_combo.currentTextChanged.connect(self.on_instrument_changed)
        layout.addWidget(self.instrument_combo)
        
        layout.addStretch()
        
        # Refresh button
        refresh_btn = QPushButton("Refresh All")
        refresh_btn.clicked.connect(self.refresh_all_data)
        layout.addWidget(refresh_btn)
        
        return widget
    
    def create_depth_tab(self):
        """Create market depth tab with full 30 levels"""
        widget = QWidget()
        layout = QVBoxLayout(widget)
        
        # Market depth widget for full 30 levels
        self.market_depth_widget = MarketDepthWidget("Complete Market Depth (30 Levels)")
        layout.addWidget(self.market_depth_widget)
        
        return widget
    
    def create_overview_tab(self):
        """Create the overview tab with instrument summary"""
        widget = QWidget()
        layout = QVBoxLayout(widget)
        
        # Instrument summary table
        self.overview_table = QTableWidget()
        self.overview_table.setColumnCount(10)
        self.overview_table.setHorizontalHeaderLabels([
            "Instrument", "LTP", "Change %", "Volume", "OI", 
            "Best Bid", "Best Ask", "Spread", "ATP", "IV"
        ])
        
        # Style the table
        self.overview_table.setAlternatingRowColors(True)
        self.overview_table.setSelectionBehavior(QTableWidget.SelectRows)
        self.overview_table.setSelectionMode(QTableWidget.SingleSelection)
        self.overview_table.itemSelectionChanged.connect(self.on_overview_selection)
        self.style_overview_table()
        
        layout.addWidget(self.overview_table)
        
        return widget
    
    def create_detail_tab(self):
        """Create the detailed view tab"""
        widget = QWidget()
        layout = QVBoxLayout(widget)
        
        # Create scroll area for details
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll_widget = QWidget()
        scroll_layout = QVBoxLayout(scroll_widget)
        
        # OHLC panel
        self.ohlc_group = self.create_ohlc_panel()
        scroll_layout.addWidget(self.ohlc_group)
        
        # Options panel (for F&O instruments)
        self.options_group = self.create_options_panel()
        scroll_layout.addWidget(self.options_group)
        
        # Market statistics
        self.stats_group = self.create_stats_panel()
        scroll_layout.addWidget(self.stats_group)
        
        scroll_layout.addStretch()
        scroll.setWidget(scroll_widget)
        layout.addWidget(scroll)
        
        return widget
    
    def create_ohlc_panel(self):
        """Create OHLC data panel"""
        group = QGroupBox("OHLC Data")
        layout = QGridLayout()
        
        self.ohlc_labels = {}
        labels_data = [
            ("Open", "₹--"), ("High", "₹--"), 
            ("Low", "₹--"), ("Close", "₹--"),
            ("Prev Close", "₹--"), ("Volume", "--"),
            ("Change", "--"), ("Change %", "--")
        ]
        
        for i, (label, value) in enumerate(labels_data):
            lbl = QLabel(f"{label}: {value}")
            lbl.setFont(QFont("Arial", 11))
            layout.addWidget(lbl, i // 2, i % 2 * 2, 1, 2)
            self.ohlc_labels[label.lower().replace(" ", "_")] = lbl
        
        group.setLayout(layout)
        return group
    
    def create_options_panel(self):
        """Create options data panel"""
        group = QGroupBox("Options Greeks (F&O)")
        layout = QGridLayout()
        
        self.greek_labels = {}
        greeks = ["Delta", "Gamma", "Theta", "Vega", "Rho", "IV"]
        
        for i, greek in enumerate(greeks):
            lbl = QLabel(f"{greek}: --")
            lbl.setFont(QFont("Arial", 11))
            layout.addWidget(lbl, i // 3, i % 3)
            self.greek_labels[greek] = lbl
        
        group.setLayout(layout)
        return group
    
    def create_stats_panel(self):
        """Create market statistics panel"""
        group = QGroupBox("Market Statistics")
        layout = QGridLayout()
        
        self.stats_labels = {}
        stats = [
            ("Total Buy Qty", "--"), ("Total Sell Qty", "--"),
            ("ATP", "--"), ("VWAP", "--"),
            ("Open Interest", "--"), ("Market Lot", "--")
        ]
        
        for i, (label, value) in enumerate(stats):
            lbl = QLabel(f"{label}: {value}")
            lbl.setFont(QFont("Arial", 11))
            layout.addWidget(lbl, i // 2, i % 2 * 2, 1, 2)
            self.stats_labels[label.lower().replace(" ", "_")] = lbl
        
        group.setLayout(layout)
        return group
    
    def create_raw_data_tab(self):
        """Create the raw data display tab"""
        widget = QWidget()
        layout = QVBoxLayout(widget)
        
        # Controls
        controls = QHBoxLayout()
        clear_btn = QPushButton("Clear Log")
        clear_btn.clicked.connect(lambda: self.raw_text.clear())
        controls.addWidget(clear_btn)
        
        auto_scroll_check = QPushButton("Auto-scroll: ON")
        auto_scroll_check.setCheckable(True)
        auto_scroll_check.setChecked(True)
        controls.addWidget(auto_scroll_check)
        
        controls.addStretch()
        layout.addLayout(controls)
        
        # Raw data text area
        self.raw_text = QTextEdit()
        self.raw_text.setReadOnly(True)
        self.raw_text.setFont(QFont("Courier New", 10))
        self.raw_text.setStyleSheet("""
            QTextEdit {
                background-color: #0a0a0a;
                color: #2ecc71;
                border: 1px solid #2c2c2c;
                border-radius: 4px;
            }
        """)
        layout.addWidget(self.raw_text)
        
        return widget
    
    def style_overview_table(self):
        """Style the overview table"""
        self.overview_table.horizontalHeader().setStretchLastSection(True)
        self.overview_table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.overview_table.setStyleSheet("""
            QTableWidget {
                border: 1px solid #2c2c2c;
                border-radius: 4px;
                background-color: #1a1a1a;
                color: #e8e8e8;
                gridline-color: #2c2c2c;
            }
            QHeaderView::section {
                background-color: #2c3e50;
                color: white;
                font-weight: bold;
                padding: 8px;
                border: none;
            }
            QTableWidget::item {
                padding: 5px;
                background-color: #1a1a1a;
                color: #e8e8e8;
            }
            QTableWidget::item:selected {
                background-color: #2c3e50;
            }
            QTableWidget::item:alternate {
                background-color: #222222;
            }
        """)
    
    def connect_signals(self):
        """Connect UI update signals from API feed"""
        self.signals.feed_update.connect(self.process_feed_update)
        self.signals.connection_status.connect(self.update_connection_status)
        self.signals.raw_message.connect(self.append_raw_message)
        self.signals.error_message.connect(self.show_error)
    
    def start_websocket(self):
        """Start WebSocket connection using API feed"""
        self.api_feed.start()
    
    def process_feed_update(self, feed_data):
        """Process feed updates from API signal"""
        print(f"Processing feed update with {len(feed_data)} instruments")
        
        # Update local feed data
        self.feed_data = feed_data
        
        # Update instrument combo if needed
        current_instruments = list(self.feed_data.keys())
        combo_items = [self.instrument_combo.itemText(i) 
                      for i in range(self.instrument_combo.count())]
        
        for instrument_key in current_instruments:
            friendly_name = INSTRUMENTS_CONFIG.get(instrument_key, instrument_key)
            if friendly_name not in combo_items:
                self.instrument_combo.addItem(friendly_name, instrument_key)
        
        # Update instrument count
        self.instrument_count_label.setText(f"Instruments: {len(feed_data)}")
        
        # Update overview table
        self.update_overview_table(feed_data)
        
        # Update depth view for selected instrument
        if self.selected_instrument and self.selected_instrument in feed_data:
            self.update_depth_view(self.selected_instrument)
        elif feed_data and not self.selected_instrument:
            # Auto-select first instrument
            first_key = list(feed_data.keys())[0]
            self.update_depth_view(first_key)
            self.selected_instrument = first_key
            # Update combo box selection
            friendly_name = INSTRUMENTS_CONFIG.get(first_key, first_key)
            index = self.instrument_combo.findText(friendly_name)
            if index >= 0:
                self.instrument_combo.setCurrentIndex(index)
        
        # Update detailed view for selected instrument
        if self.selected_instrument and self.selected_instrument in feed_data:
            self.update_detail_view(self.selected_instrument, 
                                   feed_data[self.selected_instrument])
        
        # Update timestamp
        if feed_data:
            for key, data in feed_data.items():
                if data.get("timestamp"):
                    try:
                        ts = int(data["timestamp"]) / 1000
                        dt = datetime.fromtimestamp(ts)
                        self.timestamp_label.setText(f"Last Update: {dt.strftime('%H:%M:%S.%f')[:-3]}")
                        break
                    except:
                        pass
    
    def update_depth_view(self, instrument_key):
        """Update the depth view with 30 levels"""
        if instrument_key in self.feed_data:
            market_data = self.feed_data[instrument_key]["data"]
            print(f"Updating depth view for {instrument_key}")
            self.market_depth_widget.update_depth(market_data)
        else:
            self.market_depth_widget.clear_depth()
    
    def update_overview_table(self, feed_data):
        """Update the overview table with latest data"""
        if not feed_data:
            self.overview_table.setRowCount(0)
            self.overview_table.setRowCount(1)
            for col in range(10):
                no_data_item = QTableWidgetItem("No data available")
                no_data_item.setTextAlignment(Qt.AlignCenter)
                self.overview_table.setItem(0, col, no_data_item)
            return
            
        self.overview_table.setRowCount(len(feed_data))
        
        for row, (instrument, data) in enumerate(feed_data.items()):
            market_data = data["data"]
            
            # Debug print
            print(f"Overview table - {instrument} keys: {market_data.keys() if isinstance(market_data, dict) else 'not dict'}")
            
            ltpc = market_data.get("ltpc", {})
            if not isinstance(ltpc, dict):
                ltpc = {}
            
            # Friendly instrument name
            friendly_name = INSTRUMENTS_CONFIG.get(instrument, instrument)
            
            # LTP
            ltp = ltpc.get("ltp", 0)
            cp = ltpc.get("cp", 0)
            change = ltp - cp if cp else 0
            change_pct = (change / cp * 100) if cp else 0
            
            # Volume
            vtt = market_data.get("vtt", "0")
            
            # OI
            oi = market_data.get("oi", 0)
            
            # Best bid/ask
            market_level = market_data.get("marketLevel", {})
            if not isinstance(market_level, dict):
                market_level = {}
            bid_ask = market_level.get("bidAskQuote", [])
            if not isinstance(bid_ask, list):
                bid_ask = []
            
            best_bid = float(bid_ask[0].get("bidP", 0)) if bid_ask and len(bid_ask) > 0 else 0
            best_ask = float(bid_ask[0].get("askP", 0)) if bid_ask and len(bid_ask) > 0 else 0
            spread = best_ask - best_bid if best_ask and best_bid else 0
            
            # ATP and IV
            atp = market_data.get("atp", 0)
            iv = market_data.get("iv", 0)
            
            # Set items with proper empty handling
            self.overview_table.setItem(row, 0, QTableWidgetItem(friendly_name))
            
            ltp_text = f"₹{ltp:.2f}" if ltp > 0 else "--"
            ltp_item = QTableWidgetItem(ltp_text)
            if ltp > 0:
                ltp_item.setFont(QFont("Arial", 10, QFont.Bold))
            else:
                ltp_item.setForeground(QBrush(QColor("#666666")))
            self.overview_table.setItem(row, 1, ltp_item)
            
            if cp > 0 and ltp > 0:
                change_text = f"{change_pct:+.2f}%"
                change_item = QTableWidgetItem(change_text)
                change_color = QColor("#2ecc71") if change >= 0 else QColor("#e74c3c")
                change_item.setForeground(QBrush(change_color))
                change_item.setBackground(QBrush(change_color.lighter(180)))
            else:
                change_item = QTableWidgetItem("--")
                change_item.setForeground(QBrush(QColor("#666666")))
            self.overview_table.setItem(row, 2, change_item)
            
            volume_text = f"{int(vtt):,}" if str(vtt).isdigit() and int(vtt) > 0 else "--"
            self.overview_table.setItem(row, 3, QTableWidgetItem(volume_text))
            
            oi_text = f"{oi:,}" if oi > 0 else "--"
            self.overview_table.setItem(row, 4, QTableWidgetItem(oi_text))
            
            bid_text = f"₹{best_bid:.2f}" if best_bid > 0 else "--"
            ask_text = f"₹{best_ask:.2f}" if best_ask > 0 else "--"
            spread_text = f"₹{spread:.2f}" if spread > 0 else "--"
            atp_text = f"₹{atp:.2f}" if atp > 0 else "--"
            iv_text = f"{iv:.4f}" if iv > 0 else "--"
            
            self.overview_table.setItem(row, 5, QTableWidgetItem(bid_text))
            self.overview_table.setItem(row, 6, QTableWidgetItem(ask_text))
            self.overview_table.setItem(row, 7, QTableWidgetItem(spread_text))
            self.overview_table.setItem(row, 8, QTableWidgetItem(atp_text))
            self.overview_table.setItem(row, 9, QTableWidgetItem(iv_text))
    
    def update_detail_view(self, instrument, data):
        """Update detailed view for selected instrument"""
        market_data = data["data"]
        
        print(f"Updating detail view for {instrument}")
        
        # Reset to empty state if no data
        if not market_data or not isinstance(market_data, dict):
            for key in self.ohlc_labels:
                self.ohlc_labels[key].setText(f"{key.replace('_', ' ').title()}: --")
            for greek in self.greek_labels:
                self.greek_labels[greek].setText(f"{greek}: --")
            for key in self.stats_labels:
                self.stats_labels[key].setText(f"{key.replace('_', ' ').title()}: --")
            return
        
        # Update OHLC
        ohlc_data = market_data.get("marketOHLC", {})
        if not isinstance(ohlc_data, dict):
            ohlc_data = {}
        ohlc_list = ohlc_data.get("ohlc", [])
        if not isinstance(ohlc_list, list):
            ohlc_list = []
        
        if ohlc_list and len(ohlc_list) > 0:
            for ohlc in ohlc_list:
                if isinstance(ohlc, dict) and ohlc.get("interval") == "1d":
                    open_price = ohlc.get("open", 0)
                    high_price = ohlc.get("high", 0)
                    low_price = ohlc.get("low", 0)
                    close_price = ohlc.get("close", 0)
                    volume = ohlc.get("vol", "0")
                    prev_close = market_data.get("ltpc", {}).get("cp", 0) if isinstance(market_data.get("ltpc", {}), dict) else 0
                    
                    change = close_price - prev_close
                    change_pct = (change / prev_close * 100) if prev_close else 0
                    
                    self.ohlc_labels["open"].setText(f"Open: ₹{open_price:.2f}" if open_price > 0 else "Open: --")
                    self.ohlc_labels["high"].setText(f"High: ₹{high_price:.2f}" if high_price > 0 else "High: --")
                    self.ohlc_labels["low"].setText(f"Low: ₹{low_price:.2f}" if low_price > 0 else "Low: --")
                    self.ohlc_labels["close"].setText(f"Close: ₹{close_price:.2f}" if close_price > 0 else "Close: --")
                    self.ohlc_labels["prev_close"].setText(f"Prev Close: ₹{prev_close:.2f}" if prev_close > 0 else "Prev Close: --")
                    self.ohlc_labels["volume"].setText(f"Volume: {int(volume):,}" if str(volume).isdigit() and int(volume) > 0 else "Volume: --")
                    self.ohlc_labels["change"].setText(f"Change: ₹{change:+.2f}" if change != 0 else "Change: --")
                    self.ohlc_labels["change_%"].setText(f"Change %: {change_pct:+.2f}%" if change_pct != 0 else "Change %: --")
                    break
        else:
            for key in self.ohlc_labels:
                self.ohlc_labels[key].setText(f"{key.replace('_', ' ').title()}: --")
        
        # Update options greeks if available
        greeks = market_data.get("optionGreeks", {})
        if not isinstance(greeks, dict):
            greeks = {}
        
        if greeks and any(greeks.values()):
            for greek in ["Delta", "Gamma", "Theta", "Vega", "Rho"]:
                value = greeks.get(greek.lower(), 0)
                self.greek_labels[greek].setText(f"{greek}: {value:.4f}" if value != 0 else f"{greek}: --")
            
            iv = market_data.get("iv", 0)
            self.greek_labels["IV"].setText(f"IV: {iv:.4f}" if iv > 0 else "IV: --")
        else:
            for greek in self.greek_labels:
                self.greek_labels[greek].setText(f"{greek}: --")
        
        # Update market statistics
        tbq = market_data.get('tbq', 0)
        tsq = market_data.get('tsq', 0)
        atp = market_data.get('atp', 0)
        oi = market_data.get('oi', 0)
        
        self.stats_labels["total_buy_qty"].setText(f"Total Buy Qty: {tbq:,}" if tbq > 0 else "Total Buy Qty: --")
        self.stats_labels["total_sell_qty"].setText(f"Total Sell Qty: {tsq:,}" if tsq > 0 else "Total Sell Qty: --")
        self.stats_labels["atp"].setText(f"ATP: ₹{atp:.2f}" if atp > 0 else "ATP: --")
        self.stats_labels["vwap"].setText(f"VWAP: ₹{atp:.2f}" if atp > 0 else "VWAP: --")
        self.stats_labels["open_interest"].setText(f"Open Interest: {oi:,}" if oi > 0 else "Open Interest: --")
        self.stats_labels["market_lot"].setText("Market Lot: --")
    
    def update_connection_status(self, status, message):
        """Update connection status display"""
        self.is_connected = (status == "connected")
        self.status_label.setText(f"Status: {message}")
        
        if status == "connected":
            self.connect_btn.setText("Disconnect")
            self.connect_btn.setStyleSheet("""
                QPushButton {
                    background-color: #c0392b;
                    color: white;
                    padding: 8px 16px;
                    border: none;
                    border-radius: 4px;
                    font-weight: bold;
                }
                QPushButton:hover {
                    background-color: #e74c3c;
                }
            """)
        else:
            self.connect_btn.setText("Connect")
            self.connect_btn.setStyleSheet("""
                QPushButton {
                    background-color: #27ae60;
                    color: white;
                    padding: 8px 16px;
                    border: none;
                    border-radius: 4px;
                    font-weight: bold;
                }
                QPushButton:hover {
                    background-color: #2ecc71;
                }
            """)
    
    def append_raw_message(self, message):
        """Append raw message to text area"""
        timestamp = datetime.now().strftime("%H:%M:%S.%f")[:-3]
        formatted_message = f"[{timestamp}]\n{message}\n{'='*80}\n"
        
        self.raw_text.append(formatted_message)
        
        # Limit text to prevent memory issues
        if self.raw_text.document().blockCount() > 500:
            cursor = self.raw_text.textCursor()
            cursor.movePosition(cursor.Start)
            cursor.movePosition(cursor.Down, cursor.KeepAnchor, 200)
            cursor.removeSelectedText()
    
    def on_instrument_changed(self, friendly_name):
        """Handle instrument selection change"""
        if not friendly_name:
            return
        # Find the instrument key from friendly name
        for key, name in INSTRUMENTS_CONFIG.items():
            if name == friendly_name:
                self.selected_instrument = key
                self.update_depth_view(key)
                if key in self.feed_data:
                    self.update_detail_view(key, self.feed_data[key])
                break
    
    def on_overview_selection(self):
        """Handle selection in overview table"""
        selected_items = self.overview_table.selectedItems()
        if selected_items:
            row = selected_items[0].row()
            instrument_name = self.overview_table.item(row, 0).text()
            
            # Find and select in combo box
            index = self.instrument_combo.findText(instrument_name)
            if index >= 0:
                self.instrument_combo.setCurrentIndex(index)
    
    def toggle_connection(self):
        """Toggle WebSocket connection"""
        if self.is_connected:
            self.api_feed.stop()
            self.update_connection_status("disconnected", "Disconnected by user")
        else:
            self.start_websocket()
    
    def refresh_all_data(self):
        """Refresh all displayed data"""
        if self.feed_data:
            self.process_feed_update(self.feed_data)
            self.statusBar().showMessage("Data refreshed", 3000)
    
    def periodic_update(self):
        """Periodic UI update"""
        # Update timestamp if no new data
        if not self.feed_data:
            self.timestamp_label.setText("Waiting for data...")
    
    def show_error(self, error_message):
        """Show error message box"""
        QMessageBox.critical(self, "Error", error_message)
    
    def closeEvent(self, event):
        """Handle window close event"""
        reply = QMessageBox.question(
            self, 'Confirm Exit',
            'Are you sure you want to exit?',
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No
        )
        
        if reply == QMessageBox.Yes:
            if self.api_feed:
                self.api_feed.stop()
            event.accept()
        else:
            event.ignore()


def main():
    app = QApplication(sys.argv)
    app.setStyle('Fusion')
    
    # Set application-wide font
    font = QFont("Segoe UI", 9)
    app.setFont(font)
    
    window = MarketFeedUI()
    window.show()
    
    sys.exit(app.exec_())


if __name__ == "__main__":
    main()