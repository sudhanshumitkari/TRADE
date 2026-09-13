# APPLICATION/Feeddata.py
import sys
import os
import json
import re
from datetime import datetime

# Fix sys.path so imports work from any cwd or folder
ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)

# Prevent QtWebEngine GPU disk cache access denied error on Windows & enable OpenGL contexts sharing
os.environ.setdefault("QTWEBENGINE_CHROMIUM_FLAGS", "--disable-gpu-shader-disk-cache --disable-gpu-program-cache")

from PyQt5.QtCore import Qt, QTimer, QThread, pyqtSignal, QCoreApplication, QFileSystemWatcher
QCoreApplication.setAttribute(Qt.AA_ShareOpenGLContexts, True)
try:
    from PyQt5 import QtWebEngineWidgets
except ImportError:
    pass

from PyQt5.QtWidgets import (QApplication, QMainWindow, QWidget, QVBoxLayout, 
                             QHBoxLayout, QTableWidget, QTableWidgetItem, 
                             QLabel, QHeaderView, QSplitter, QTabWidget,
                             QPushButton, QTextEdit, QGroupBox, QGridLayout,
                             QComboBox, QScrollArea, QFrame, QMessageBox,
                             QProgressBar, QLineEdit, QFileDialog, QCheckBox,
                             QListWidget, QListWidgetItem, QDialog, QDialogButtonBox,
                             QCompleter)
from PyQt5.QtGui import QFont, QColor, QBrush, QPalette, QTextCursor

# Initialize Centralized Logging System (creates Log/ folder and captures stdout/stderr)
from utils.app_logger import setup_logging, get_logger
app_logger = setup_logging("FeedDataUI")

from upstox.fetch import (
    UpstoxMarketFeed, 
    get_instruments_config, 
    get_selected_instruments,
    select_instruments,
    load_instruments_from_csv,
    reload_instruments_config,
    INSTRUMENTS_CONFIG,
    SELECTED_INSTRUMENTS,
    BATCH_SIZE,
    MAX_INSTRUMENTS_PER_BATCH
)

# Import Log Viewer UI
from APPLICATION.log_ui import LogViewerWidget

# Add chart directory to path
sys.path.append(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'chart'))

# Import the Secondary Left Sidebar UI
from APPLICATION.secondary_sidebar import SecondaryLeftSidebar

# Import DataFetcherThread for News & Symbols data fetching
from APPLICATION.NEWSUI import DataFetcherThread

# Get instruments config from API module
INSTRUMENTS_CONFIG = get_instruments_config()

# ==========================================
# UNIFIED DARK THEME STYLESHEET
# ==========================================
UNIFIED_STYLESHEET = """
    /* Main Window */
    QMainWindow, QWidget {
        background-color: #0a0a0a;
        color: #e8e8e8;
    }
    
    /* Group Boxes */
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
    
    /* Labels */
    QLabel {
        color: #e8e8e8;
        background-color: transparent;
    }
    
    /* Buttons */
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
    QPushButton:disabled {
        background-color: #1a1a1a;
        color: #666666;
    }
    
    /* Combo Boxes */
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
    
    /* Check Boxes */
    QCheckBox {
        color: #e8e8e8;
        spacing: 8px;
    }
    QCheckBox::indicator {
        width: 16px;
        height: 16px;
        background-color: #1a1a1a;
        border: 1px solid #3c3c3c;
        border-radius: 3px;
    }
    QCheckBox::indicator:checked {
        background-color: #3498db;
        border-color: #3498db;
    }
    QCheckBox::indicator:hover {
        border-color: #4c4c4c;
    }
    
    /* List Widget */
    QListWidget {
        background-color: #1a1a1a;
        color: #e8e8e8;
        border: 1px solid #2c2c2c;
        border-radius: 4px;
        padding: 5px;
    }
    QListWidget::item {
        padding: 5px;
        border-bottom: 1px solid #2c2c2c;
    }
    QListWidget::item:selected {
        background-color: #2c3e50;
    }
    QListWidget::item:hover {
        background-color: #2a2a2a;
    }
    
    /* Tab Widget */
    QTabWidget::pane {
        border: 1px solid #2c2c2c;
        background-color: #0a0a0a;
        top: -1px;
    }
    QTabBar::tab {
        background-color: #1a1a1a;
        color: #d0d0d0;
        min-height: 32px;
        padding: 6px 18px;
        margin-right: 3px;
        border: 1px solid #2c2c2c;
        border-bottom: 2px solid #1a1a1a;
        border-top-left-radius: 4px;
        border-top-right-radius: 4px;
        font-weight: bold;
        font-size: 13px;
    }
    QTabBar::tab:selected {
        background-color: #2c3e50;
        color: #ffffff;
        border: 1px solid #3498db;
        border-bottom: 2px solid #3498db;
    }
    QTabBar::tab:hover:!selected {
        background-color: #252525;
        color: #ffffff;
    }
    
    /* Scroll Areas */
    QScrollArea {
        background-color: #0a0a0a;
        border: none;
    }
    
    /* Scroll Bars */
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
    
    /* Tables */
    QTableWidget {
        background-color: #1a1a1a;
        alternate-background-color: #222222;
        gridline-color: #2c2c2c;
        border: 1px solid #2c2c2c;
        border-radius: 4px;
        color: #e8e8e8;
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
    
    /* Progress Bar */
    QProgressBar {
        border: 1px solid #2c2c2c;
        border-radius: 3px;
        text-align: center;
        background-color: #1a1a1a;
        color: #e8e8e8;
    }
    QProgressBar::chunk {
        background-color: #3498db;
        border-radius: 3px;
    }
    
    /* Line Edit */
    QLineEdit {
        padding: 8px;
        border: 1px solid #3c3c3c;
        border-radius: 4px;
        background-color: #1a1a1a;
        color: #e8e8e8;
    }
    QLineEdit:focus {
        border-color: #3498db;
    }
    
    /* Text Edit */
    QTextEdit {
        background-color: #1a1a1a;
        color: #e8e8e8;
        border: 1px solid #2c2c2c;
        border-radius: 4px;
    }
    
    /* Status Bar */
    QStatusBar {
        background-color: #1a1a1a;
        color: #e8e8e8;
    }
    
    /* Menu Bar */
    QMenuBar {
        background-color: #1a1a1a;
        color: #e8e8e8;
    }
    QMenuBar::item:selected {
        background-color: #2c3e50;
    }
    QMenu {
        background-color: #1a1a1a;
        color: #e8e8e8;
        border: 1px solid #2c2c2c;
    }
    QMenu::item:selected {
        background-color: #2c3e50;
    }
"""


class InstrumentSelectionDialog(QDialog):
    """Dialog for selecting instruments with a limit of 50"""
    
    def __init__(self, parent=None):
        super().__init__(parent)
        self.selected_instruments = []
        self.all_instruments = get_instruments_config()
        self.setWindowTitle("Select Instruments (Up to 50)")
        self.setGeometry(100, 100, 800, 600)
        self.setStyleSheet(UNIFIED_STYLESHEET)
        self.init_ui()
    
    def init_ui(self):
        layout = QVBoxLayout(self)
        
        # Header with info
        header_layout = QHBoxLayout()
        info_label = QLabel(f"Select up to 50 instruments from {len(self.all_instruments)} available")
        info_label.setFont(QFont("Arial", 11, QFont.Bold))
        header_layout.addWidget(info_label)
        
        self.selection_count_label = QLabel("Selected: 0/50")
        self.selection_count_label.setFont(QFont("Arial", 11))
        header_layout.addWidget(self.selection_count_label)
        header_layout.addStretch()
        layout.addLayout(header_layout)
        
        # Limitation note
        note_label = QLabel("⚠️ Note: Only first 50 instruments can be selected (Maximum 50 selection limit).")
        note_label.setStyleSheet("color: #f39c12; font-size: 11px; font-weight: bold; margin-bottom: 2px;")
        layout.addWidget(note_label)
        # Search box
        search_layout = QHBoxLayout()
        search_label = QLabel("Search:")
        self.search_input = QLineEdit()
        self.search_input.setPlaceholderText("Type to filter instruments...")
        self.search_timer = QTimer(self)
        self.search_timer.setSingleShot(True)
        self.search_timer.setInterval(180)
        self.search_timer.timeout.connect(lambda: self.populate_available_list(self.search_input.text()))
        self.search_input.textChanged.connect(lambda: self.search_timer.start())
        search_layout.addWidget(search_label)
        search_layout.addWidget(self.search_input)
        layout.addLayout(search_layout)
        
        # Buttons for selection
        btn_layout = QHBoxLayout()
        self.select_all_btn = QPushButton("Select All (Max 50)")
        self.select_all_btn.clicked.connect(self.select_all)
        btn_layout.addWidget(self.select_all_btn)
        
        self.clear_all_btn = QPushButton("Clear All")
        self.clear_all_btn.clicked.connect(self.clear_all)
        btn_layout.addWidget(self.clear_all_btn)
        
        self.select_random_btn = QPushButton("Select Random 50")
        self.select_random_btn.clicked.connect(self.select_random)
        btn_layout.addWidget(self.select_random_btn)
        
        btn_layout.addStretch()
        layout.addLayout(btn_layout)
        
        # Create split view for available and selected
        splitter = QSplitter(Qt.Horizontal)
        
        # Available instruments list
        available_widget = QWidget()
        available_layout = QVBoxLayout(available_widget)
        available_layout.addWidget(QLabel("Available Instruments:"))
        self.available_list = QListWidget()
        self.available_list.setSelectionMode(QListWidget.MultiSelection)
        self.available_list.itemDoubleClicked.connect(self.add_selected)
        available_layout.addWidget(self.available_list)
        splitter.addWidget(available_widget)
        
        # Selected instruments list
        selected_widget = QWidget()
        selected_layout = QVBoxLayout(selected_widget)
        selected_layout.addWidget(QLabel("Selected Instruments:"))
        self.selected_list = QListWidget()
        self.selected_list.setSelectionMode(QListWidget.SingleSelection)
        self.selected_list.itemDoubleClicked.connect(self.remove_selected)
        selected_layout.addWidget(self.selected_list)
        
        # Move buttons
        move_layout = QHBoxLayout()
        add_btn = QPushButton("Add Selected →")
        add_btn.clicked.connect(self.add_selected)
        move_layout.addWidget(add_btn)
        
        remove_btn = QPushButton("← Remove Selected")
        remove_btn.clicked.connect(self.remove_selected)
        move_layout.addWidget(remove_btn)
        selected_layout.addLayout(move_layout)
        
        splitter.addWidget(selected_widget)
        splitter.setSizes([400, 400])
        layout.addWidget(splitter)
        
        # Dialog buttons
        button_box = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        button_box.accepted.connect(self.accept)
        button_box.rejected.connect(self.reject)
        layout.addWidget(button_box)
        
        # Populate available list
        self.populate_available_list()
        
        # Load current selections if any
        self.load_current_selections()
    
    def populate_available_list(self, filter_text=""):
        """Populate the available instruments list with optional filter"""
        self.available_list.setUpdatesEnabled(False)
        self.available_list.clear()
        
        # Get currently selected keys
        selected_keys = set()
        for i in range(self.selected_list.count()):
            item = self.selected_list.item(i)
            if item and hasattr(item, 'data'):
                selected_keys.add(item.data(Qt.UserRole))
        
        filter_lower = filter_text.strip().lower() if filter_text else ""
        
        for key, name in sorted(self.all_instruments.items()):
            # Skip if already selected
            if key in selected_keys:
                continue
            
            # Apply filter
            if filter_lower:
                if filter_lower not in key.lower() and filter_lower not in name.lower():
                    continue
            
            item = QListWidgetItem(f"{name} ({key})")
            item.setData(Qt.UserRole, key)
            self.available_list.addItem(item)
        self.available_list.setUpdatesEnabled(True)
    
    def load_current_selections(self):
        """Load currently selected instruments from the global config"""
        current_selected = get_selected_instruments()
        self.selected_list.clear()
        
        for key, name in current_selected.items():
            if key in self.all_instruments:
                item = QListWidgetItem(f"{name} ({key})")
                item.setData(Qt.UserRole, key)
                self.selected_list.addItem(item)
        
        self.update_selection_count()
        self.populate_available_list(self.search_input.text())
    
    def filter_instruments(self, text):
        """Filter the available instruments list"""
        self.search_timer.start()
    
    def add_selected(self):
        """Add selected items from available to selected list"""
        selected_items = self.available_list.selectedItems()
        
        if self.selected_list.count() + len(selected_items) > 50:
            QMessageBox.warning(self, "Limit Reached", 
                               f"Cannot select more than 50 instruments. "
                               f"Currently selected: {self.selected_list.count()}")
            return
        
        for item in selected_items:
            key = item.data(Qt.UserRole)
            
            # Check if already selected
            duplicate = False
            for i in range(self.selected_list.count()):
                existing = self.selected_list.item(i)
                if existing.data(Qt.UserRole) == key:
                    duplicate = True
                    break
            
            if not duplicate:
                new_item = QListWidgetItem(item.text())
                new_item.setData(Qt.UserRole, key)
                self.selected_list.addItem(new_item)
        
        self.update_selection_count()
        self.populate_available_list(self.search_input.text())
    
    def remove_selected(self):
        """Remove selected items from the selected list"""
        selected_items = self.selected_list.selectedItems()
        for item in selected_items:
            self.selected_list.takeItem(self.selected_list.row(item))
        
        self.update_selection_count()
        self.populate_available_list(self.search_input.text())
    
    def select_all(self):
        """Select up to 50 instruments"""
        remaining = 50 - self.selected_list.count()
        if remaining <= 0:
            QMessageBox.information(self, "Limit Reached", "Already selected 50 instruments.")
            return
        
        # Get all available keys
        available_keys = []
        for i in range(self.available_list.count()):
            item = self.available_list.item(i)
            available_keys.append(item.data(Qt.UserRole))
        
        # Add up to remaining
        count = 0
        for key in available_keys:
            if count >= remaining:
                break
            
            # Check if already selected
            duplicate = False
            for i in range(self.selected_list.count()):
                existing = self.selected_list.item(i)
                if existing.data(Qt.UserRole) == key:
                    duplicate = True
                    break
            
            if not duplicate:
                name = self.all_instruments.get(key, key)
                new_item = QListWidgetItem(f"{name} ({key})")
                new_item.setData(Qt.UserRole, key)
                self.selected_list.addItem(new_item)
                count += 1
        
        self.update_selection_count()
        self.populate_available_list(self.search_input.text())
    
    def select_random(self):
        """Select random 50 instruments"""
        import random
        
        # Get all available keys
        available_keys = []
        for i in range(self.available_list.count()):
            item = self.available_list.item(i)
            available_keys.append(item.data(Qt.UserRole))
        
        # Get currently selected keys
        selected_keys = set()
        for i in range(self.selected_list.count()):
            item = self.selected_list.item(i)
            selected_keys.add(item.data(Qt.UserRole))
        
        # Filter out already selected
        available_keys = [k for k in available_keys if k not in selected_keys]
        
        # Randomly select up to 50
        to_select = min(50 - len(selected_keys), len(available_keys))
        selected_random = random.sample(available_keys, to_select) if to_select > 0 else []
        
        for key in selected_random:
            name = self.all_instruments.get(key, key)
            new_item = QListWidgetItem(f"{name} ({key})")
            new_item.setData(Qt.UserRole, key)
            self.selected_list.addItem(new_item)
        
        self.update_selection_count()
        self.populate_available_list(self.search_input.text())
    
    def clear_all(self):
        """Clear all selected instruments"""
        self.selected_list.clear()
        self.update_selection_count()
        self.populate_available_list(self.search_input.text())
    
    def update_selection_count(self):
        """Update the selection count label"""
        count = self.selected_list.count()
        self.selection_count_label.setText(f"Selected: {count}/50")
        
        if count >= 50:
            self.selection_count_label.setStyleSheet("color: #e74c3c; font-weight: bold;")
        else:
            self.selection_count_label.setStyleSheet("color: #e8e8e8;")
    
    def get_selected_keys(self):
        """Get the list of selected instrument keys"""
        keys = []
        for i in range(self.selected_list.count()):
            item = self.selected_list.item(i)
            keys.append(item.data(Qt.UserRole))
        return keys


class InstrumentsUIEmbeddedWidget(QWidget):
    """Wrapper widget to embed Instruments Automation UI with unified theme"""
    instruments_updated = pyqtSignal()

    def __init__(self, parent=None):
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        
        from APPLICATION.instrument_ui import InstrumentsUI
        
        self.instruments_window = InstrumentsUI()
        self.instruments_window.menuBar().setVisible(False)
        self.instruments_window.setStyleSheet(UNIFIED_STYLESHEET)
        
        # Connect instruments updated signal from embedded InstrumentsUI
        self.instruments_window.instruments_updated.connect(self.instruments_updated)
        
        central = self.instruments_window.centralWidget()
        if central:
            central.setParent(self)
            layout.addWidget(central)
        
        self.instruments_window.central = central


class CustomNewsUI(QMainWindow):
    """Custom NewsUI with unified dark theme"""
    def __init__(self):
        super().__init__()
        self.current_data = {}
        self.fetcher_thread = None
        self.all_symbols = []
        self.init_ui()
        
    def init_ui(self):
        """Initialize the user interface with unified theme"""
        self.setWindowTitle("Financial Data Manager - News & Symbols")
        self.setGeometry(100, 100, 1400, 800)
        self.setStyleSheet(UNIFIED_STYLESHEET)
        
        # Create central widget and main layout
        central_widget = QWidget()
        self.setCentralWidget(central_widget)
        main_layout = QVBoxLayout(central_widget)
        
        # Top control panel
        control_panel = self.create_control_panel()
        main_layout.addWidget(control_panel)
        
        # Progress bar
        self.progress_bar = QProgressBar()
        self.progress_bar.setVisible(False)
        main_layout.addWidget(self.progress_bar)
        
        self.status_label = QLabel("Ready")
        main_layout.addWidget(self.status_label)
        
        # Create tab widget for different data views
        self.tab_widget = QTabWidget()
        main_layout.addWidget(self.tab_widget)
        
        # Create tabs
        self.create_symbols_tab()
        self.create_commodity_tab()
        self.create_summary_tab()
        self.create_log_tab()
        
        # Load data on startup
        self.load_existing_data()
    
    def create_control_panel(self):
        """Create the control panel with buttons"""
        panel = QGroupBox("Control Panel")
        layout = QHBoxLayout()
        
        # Fetch Symbols Button
        self.fetch_symbols_btn = QPushButton("Fetch Symbol Lists")
        self.fetch_symbols_btn.clicked.connect(self.fetch_symbols)
        layout.addWidget(self.fetch_symbols_btn)
        
        # Fetch Commodity Prices Button
        self.fetch_commodity_btn = QPushButton("Fetch Commodity Prices")
        self.fetch_commodity_btn.clicked.connect(self.fetch_commodity_prices)
        layout.addWidget(self.fetch_commodity_btn)
        
        # Refresh Button
        self.refresh_btn = QPushButton("Refresh Data")
        self.refresh_btn.clicked.connect(self.load_existing_data)
        layout.addWidget(self.refresh_btn)
        
        # Export Button
        self.export_btn = QPushButton("Export Data")
        self.export_btn.clicked.connect(self.export_data)
        layout.addWidget(self.export_btn)
        
        layout.addStretch()
        
        panel.setLayout(layout)
        return panel
    
    def create_symbols_tab(self):
        """Create tab for displaying stock symbols"""
        widget = QWidget()
        layout = QVBoxLayout()
        
        # Search box
        search_layout = QHBoxLayout()
        search_layout.addWidget(QLabel("Search:"))
        self.symbol_search = QLineEdit()
        self.symbol_search.setPlaceholderText("Search by symbol or name...")
        self.symbol_search_timer = QTimer(self)
        self.symbol_search_timer.setSingleShot(True)
        self.symbol_search_timer.setInterval(200)
        self.symbol_search_timer.timeout.connect(self.filter_symbols)
        self.symbol_search.textChanged.connect(lambda: self.symbol_search_timer.start())
        search_layout.addWidget(self.symbol_search)
        
        # Symbol type selector
        self.symbol_type = QComboBox()
        self.symbol_type.addItems(["All", "Indian Stocks (NSE/BSE)", "International Stocks", "Commodities"])
        self.symbol_type.currentTextChanged.connect(self.filter_symbols)
        search_layout.addWidget(QLabel("Type:"))
        search_layout.addWidget(self.symbol_type)
        search_layout.addStretch()
        
        layout.addLayout(search_layout)
        
        # Table for symbols
        self.symbols_table = QTableWidget()
        self.symbols_table.setAlternatingRowColors(True)
        self.symbols_table.setSortingEnabled(True)
        self.symbols_table.setSelectionBehavior(QTableWidget.SelectRows)
        layout.addWidget(self.symbols_table)
        
        widget.setLayout(layout)
        self.tab_widget.addTab(widget, "Stock Symbols")
    
    def create_commodity_tab(self):
        """Create tab for displaying commodity prices"""
        widget = QWidget()
        layout = QVBoxLayout()
        
        # Commodity selector
        selector_layout = QHBoxLayout()
        selector_layout.addWidget(QLabel("Select Commodity:"))
        self.commodity_selector = QComboBox()
        self.commodity_selector.currentTextChanged.connect(self.display_commodity_data)
        selector_layout.addWidget(self.commodity_selector)
        selector_layout.addStretch()
        layout.addLayout(selector_layout)
        
        # Split view for commodity data
        splitter = QSplitter(Qt.Vertical)
        
        # Price table
        self.commodity_table = QTableWidget()
        splitter.addWidget(self.commodity_table)
        
        # Raw data view
        self.commodity_raw = QTextEdit()
        self.commodity_raw.setReadOnly(True)
        splitter.addWidget(self.commodity_raw)
        
        splitter.setSizes([400, 300])
        layout.addWidget(splitter)
        
        widget.setLayout(layout)
        self.tab_widget.addTab(widget, "Commodity Prices")
    
    def create_summary_tab(self):
        """Create tab for data summary"""
        widget = QWidget()
        layout = QVBoxLayout()
        
        # Summary text
        self.summary_text = QTextEdit()
        self.summary_text.setReadOnly(True)
        self.summary_text.setFont(QFont("Courier", 10))
        layout.addWidget(self.summary_text)
        
        widget.setLayout(layout)
        self.tab_widget.addTab(widget, "Summary")
    
    def create_log_tab(self):
        """Create tab for operation logs"""
        widget = QWidget()
        layout = QVBoxLayout()
        
        self.log_text = QTextEdit()
        self.log_text.setReadOnly(True)
        self.log_text.setFont(QFont("Courier", 9))
        layout.addWidget(self.log_text)
        
        clear_btn = QPushButton("Clear Log")
        clear_btn.clicked.connect(self.clear_log)
        layout.addWidget(clear_btn)
        
        widget.setLayout(layout)
        self.tab_widget.addTab(widget, "Log")
    
    def fetch_symbols(self):
        """Start fetching symbols in background thread"""
        if self.fetcher_thread and self.fetcher_thread.isRunning():
            QMessageBox.warning(self, "Warning", "Fetch operation already in progress!")
            return
        
        self.add_log("Starting symbol fetch operation...")
        self.progress_bar.setVisible(True)
        self.fetch_symbols_btn.setEnabled(False)
        self.fetch_commodity_btn.setEnabled(False)
        
        self.fetcher_thread = DataFetcherThread('symbols')
        self.fetcher_thread.progress_update.connect(self.update_progress)
        self.fetcher_thread.data_fetched.connect(self.on_data_fetched)
        self.fetcher_thread.error_occurred.connect(self.on_error)
        self.fetcher_thread.finished.connect(self.on_thread_finished)
        self.fetcher_thread.start()
    
    def fetch_commodity_prices(self):
        """Start fetching commodity prices in background thread"""
        if self.fetcher_thread and self.fetcher_thread.isRunning():
            QMessageBox.warning(self, "Warning", "Fetch operation already in progress!")
            return
        
        self.add_log("Starting commodity price fetch operation...")
        self.progress_bar.setVisible(True)
        self.fetch_symbols_btn.setEnabled(False)
        self.fetch_commodity_btn.setEnabled(False)
        
        self.fetcher_thread = DataFetcherThread('commodity_prices')
        self.fetcher_thread.progress_update.connect(self.update_progress)
        self.fetcher_thread.data_fetched.connect(self.on_data_fetched)
        self.fetcher_thread.error_occurred.connect(self.on_error)
        self.fetcher_thread.finished.connect(self.on_thread_finished)
        self.fetcher_thread.start()
    
    def load_existing_data(self):
        """Load existing data from local files"""
        self.add_log("Loading existing data from local files...")
        self.progress_bar.setVisible(True)
        
        if self.fetcher_thread and self.fetcher_thread.isRunning():
            self.fetcher_thread.terminate()
            
        self.fetcher_thread = DataFetcherThread('load_local')
        self.fetcher_thread.progress_update.connect(self.update_progress)
        self.fetcher_thread.data_fetched.connect(self.on_data_loaded)
        self.fetcher_thread.error_occurred.connect(self.on_error)
        self.fetcher_thread.finished.connect(self.on_thread_finished)
        self.fetcher_thread.start()
    
    def on_data_fetched(self, result):
        """Handle data fetch completion"""
        self.progress_bar.setVisible(False)
        
        self.add_log(f"Data fetch completed! Saved to: {result['folder']}")
        QMessageBox.information(self, "Success", f"Data successfully fetched and saved to:\n{result['folder']}")
        
        # Reload the data
        self.load_existing_data()
    
    def on_data_loaded(self, result):
        """Handle local data loading"""
        self.progress_bar.setVisible(False)
        self.current_data = result.get('data', {})
        
        self.add_log(f"Loaded {len(self.current_data)} data files from {result['folder']}")
        self.update_displays()
    
    def on_error(self, error_msg):
        """Handle errors cleanly without modal popups"""
        self.progress_bar.setVisible(False)
        self.add_log(f"ERROR: {error_msg}")
        app_logger.error(f"Financial Data Error: {error_msg}")
    
    def on_thread_finished(self):
        """Clean up after thread finishes"""
        self.fetch_symbols_btn.setEnabled(True)
        self.fetch_commodity_btn.setEnabled(True)
        self.fetcher_thread = None
    
    def update_progress(self, value, message):
        """Update progress bar and status"""
        self.progress_bar.setValue(value)
        self.status_label.setText(message)
        self.add_log(message)
    
    def update_displays(self):
        """Update all display tabs with loaded data"""
        self.display_symbols()
        self.display_commodities()
        self.display_summary()
    
    def display_symbols(self):
        """Display symbols in the symbols table"""
        symbols_data = []
        
        # Collect symbols from various sources
        if 'indian_stock_symbols' in self.current_data:
            for item in self.current_data['indian_stock_symbols']:
                symbols_data.append({
                    'symbol': item.get('trading_symbol', ''),
                    'name': item.get('name', ''),
                    'exchange': 'India',
                    'type': 'Indian Stock'
                })
        
        if 'stock_symbols' in self.current_data:
            stock_data = self.current_data['stock_symbols']
            if isinstance(stock_data, list):
                for item in stock_data[:500]:
                    symbols_data.append({
                        'symbol': item.get('trading_symbol', ''),
                        'name': item.get('name', ''),
                        'exchange': 'US',
                        'type': 'Stock'
                    })
        
        if 'commodity_symbols' in self.current_data:
            commodity_data = self.current_data['commodity_symbols']
            if isinstance(commodity_data, list):
                for item in commodity_data:
                    symbols_data.append({
                        'symbol': item.get('trading_symbol', ''),
                        'name': item.get('name', ''),
                        'exchange': 'Global',
                        'type': 'Commodity'
                    })
        
        self.all_symbols = symbols_data
        
        # Setup table
        self.symbols_table.setColumnCount(4)
        self.symbols_table.setHorizontalHeaderLabels(["Symbol", "Name", "Exchange", "Type"])
        self.symbols_table.horizontalHeader().setSectionResizeMode(1, QHeaderView.Stretch)
        
        self.filter_symbols()
        self.add_log(f"Loaded {len(symbols_data)} symbols")
    
    def filter_symbols(self):
        """Filter symbols based on search and type"""
        if not hasattr(self, 'all_symbols') or not self.all_symbols:
            self.symbols_table.setRowCount(0)
            return
        
        search_text = self.symbol_search.text().strip().lower()
        symbol_type = self.symbol_type.currentText()
        
        filtered = []
        for symbol in self.all_symbols:
            if symbol_type == "Indian Stocks (NSE/BSE)" and symbol['type'] != "Indian Stock":
                continue
            elif symbol_type == "International Stocks" and symbol['type'] != "Stock":
                continue
            elif symbol_type == "Commodities" and symbol['type'] != "Commodity":
                continue
            
            if search_text:
                if (search_text in symbol['symbol'].lower() or 
                    search_text in symbol['name'].lower()):
                    filtered.append(symbol)
            else:
                filtered.append(symbol)
        
        self.symbols_table.setUpdatesEnabled(False)
        self.symbols_table.setSortingEnabled(False)
        self.symbols_table.setRowCount(len(filtered))
        for row, symbol in enumerate(filtered):
            self.symbols_table.setItem(row, 0, QTableWidgetItem(symbol['symbol']))
            self.symbols_table.setItem(row, 1, QTableWidgetItem(symbol['name'][:100]))
            self.symbols_table.setItem(row, 2, QTableWidgetItem(symbol['exchange']))
            self.symbols_table.setItem(row, 3, QTableWidgetItem(symbol['type']))
        
        self.symbols_table.resizeColumnsToContents()
        self.symbols_table.setSortingEnabled(True)
        self.symbols_table.setUpdatesEnabled(True)
    
    def display_commodities(self):
        """Display commodity data in the commodity tab"""
        self.commodity_selector.clear()
        
        if 'commodity_prices' in self.current_data:
            commodities = list(self.current_data['commodity_prices'].keys())
            self.commodity_selector.addItems(sorted(commodities))
            self.add_log(f"Loaded {len(commodities)} commodities")
    
    def display_commodity_data(self):
        """Display data for selected commodity"""
        commodity = self.commodity_selector.currentText()
        if not commodity or 'commodity_prices' not in self.current_data:
            return
        
        data = self.current_data['commodity_prices'].get(commodity, [])
        
        if not data:
            self.commodity_table.setRowCount(0)
            self.commodity_raw.clear()
            return
        
        if isinstance(data, list) and len(data) > 0:
            first_item = data[0] if data else {}
            columns = list(first_item.keys())
            
            self.commodity_table.setColumnCount(len(columns))
            self.commodity_table.setHorizontalHeaderLabels(columns)
            
            self.commodity_table.setRowCount(min(len(data), 100))
            
            for row, item in enumerate(data[:100]):
                for col, key in enumerate(columns):
                    value = item.get(key, '')
                    self.commodity_table.setItem(row, col, QTableWidgetItem(str(value)))
            
            self.commodity_table.resizeColumnsToContents()
        
        self.commodity_raw.setText(json.dumps(data, indent=2, default=str))
    
    def display_summary(self):
        """Display summary of loaded data"""
        summary = []
        summary.append("=" * 60)
        summary.append("DATA SUMMARY")
        summary.append("=" * 60)
        summary.append(f"\nDate: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n")
        
        for key, value in self.current_data.items():
            if isinstance(value, dict):
                summary.append(f"• {key}: {len(value)} items")
            elif isinstance(value, list):
                summary.append(f"• {key}: {len(value)} items")
            else:
                summary.append(f"• {key}: {type(value).__name__}")
        
        if 'commodity_prices' in self.current_data:
            total_prices = sum(len(v) for v in self.current_data['commodity_prices'].values())
            summary.append(f"\nTotal commodity price records: {total_prices}")
        
        self.summary_text.setText("\n".join(summary))
    
    def export_data(self):
        """Export current data to JSON file"""
        if not self.current_data:
            QMessageBox.warning(self, "Warning", "No data to export!")
            return
        
        file_path, _ = QFileDialog.getSaveFileName(
            self, "Export Data", "", "JSON Files (*.json)"
        )
        
        if file_path:
            try:
                with open(file_path, 'w', encoding='utf-8') as f:
                    json.dump(self.current_data, f, indent=2, default=str)
                self.add_log(f"Data exported to: {file_path}")
                QMessageBox.information(self, "Success", f"Data exported to:\n{file_path}")
            except Exception as e:
                QMessageBox.critical(self, "Error", f"Export failed: {str(e)}")
    
    def add_log(self, message):
        """Add message to log tab"""
        timestamp = datetime.now().strftime("%H:%M:%S")
        self.log_text.append(f"[{timestamp}] {message}")
        self.log_text.moveCursor(QTextCursor.End)
    
    def clear_log(self):
        """Clear the log text"""
        self.log_text.clear()
        self.add_log("Log cleared")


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
        
        # Apply consistent styling
        self.style_tables()
        self.clear_depth()
    
    def clear_depth(self):
        """Clear all depth data and show empty state"""
        self.bid_table.setRowCount(30)
        for i in range(30):
            for col in range(4):
                empty_item = QTableWidgetItem("--")
                empty_item.setForeground(QBrush(QColor("#666666")))
                empty_item.setTextAlignment(Qt.AlignCenter)
                self.bid_table.setItem(i, col, empty_item)
        
        self.ask_table.setRowCount(30)
        for i in range(30):
            for col in range(4):
                empty_item = QTableWidgetItem("--")
                empty_item.setForeground(QBrush(QColor("#666666")))
                empty_item.setTextAlignment(Qt.AlignCenter)
                self.ask_table.setItem(i, col, empty_item)
        
        self.ltp_label.setText("LTP: --")
        self.ltp_label.setStyleSheet("color: #2ecc71; padding: 10px; font-size: 16px; font-weight: bold; background-color: #1a1a1a;")
        self.spread_label.setText("Spread: --")
        self.volume_label.setText("Volume: --")
        
        self.is_data_available = False
    
    def extract_depth_data(self, market_data):
        """Extract depth data from various possible structures"""
        bid_data = []
        ask_data = []
        
        market_level = market_data.get("marketLevel", {})
        if isinstance(market_level, dict):
            bid_ask = market_level.get("bidAskQuote", [])
            if isinstance(bid_ask, list) and len(bid_ask) > 0:
                for quote in bid_ask:
                    if isinstance(quote, dict):
                        bid_qty = quote.get("bidQ", "0")
                        bid_price = float(quote.get("bidP", 0))
                        ask_qty = quote.get("askQ", "0")
                        ask_price = float(quote.get("askP", 0))
                        bid_data.append((bid_price, bid_qty))
                        ask_data.append((ask_price, ask_qty))
                if bid_data:
                    return bid_data, ask_data
        
        depth = market_data.get("depth", {})
        if isinstance(depth, dict):
            bids = depth.get("bids", [])
            asks = depth.get("asks", [])
            if isinstance(bids, list) and len(bids) > 0:
                for bid in bids:
                    if isinstance(bid, (list, tuple)) and len(bid) >= 2:
                        bid_data.append((float(bid[0]), bid[1]))
                    elif isinstance(bid, dict):
                        bid_data.append((float(bid.get("price", 0)), bid.get("quantity", "0")))
            if isinstance(asks, list) and len(asks) > 0:
                for ask in asks:
                    if isinstance(ask, (list, tuple)) and len(ask) >= 2:
                        ask_data.append((float(ask[0]), ask[1]))
                    elif isinstance(ask, dict):
                        ask_data.append((float(ask.get("price", 0)), ask.get("quantity", "0")))
            if bid_data:
                return bid_data, ask_data
        
        bids = market_data.get("bids", [])
        asks = market_data.get("asks", [])
        if isinstance(bids, list) and len(bids) > 0:
            for bid in bids:
                if isinstance(bid, dict):
                    bid_data.append((float(bid.get("price", 0)), bid.get("quantity", "0")))
                elif isinstance(bid, (list, tuple)) and len(bid) >= 2:
                    bid_data.append((float(bid[0]), bid[1]))
            if bid_data:
                return bid_data, ask_data
        
        return bid_data, ask_data
    
    def update_depth(self, market_data):
        """Update market depth with all 30 levels"""
        if not market_data:
            self.clear_depth()
            return
        
        bid_data, ask_data = self.extract_depth_data(market_data)
        
        ltpc = market_data.get("ltpc", {})
        ltp = ltpc.get("ltp", 0) if isinstance(ltpc, dict) else 0
        cp = ltpc.get("cp", 0) if isinstance(ltpc, dict) else 0
        change = ltp - cp if cp else 0
        change_pct = (change / cp * 100) if cp else 0
        
        if ltp > 0:
            self.ltp_label.setText(f"LTP: ₹{ltp:.2f}")
            if change >= 0:
                self.ltp_label.setStyleSheet("color: #2ecc71; padding: 10px; font-size: 16px; font-weight: bold; background-color: #1a1a1a;")
            else:
                self.ltp_label.setStyleSheet("color: #e74c3c; padding: 10px; font-size: 16px; font-weight: bold; background-color: #1a1a1a;")
        else:
            self.ltp_label.setText("LTP: --")
        
        vtt = market_data.get("vtt", "0")
        if vtt and vtt != "0":
            self.volume_label.setText(f"Volume: {vtt}")
        else:
            self.volume_label.setText("Volume: --")
        
        self.bid_table.setRowCount(30)
        self.ask_table.setRowCount(30)
        
        best_bid_price = 0
        best_ask_price = 0
        cumulative_bid_qty = 0
        cumulative_ask_qty = 0
        
        if bid_data and len(bid_data) > 0:
            self.is_data_available = True
            sorted_bids = sorted(bid_data, key=lambda x: x[0], reverse=True)
            
            for i in range(min(30, len(sorted_bids))):
                bid_price, bid_qty = sorted_bids[i]
                
                if i == 0:
                    best_bid_price = bid_price
                
                if isinstance(bid_qty, str):
                    try:
                        bid_qty_val = int(float(bid_qty)) if bid_qty != "0" else 0
                    except:
                        bid_qty_val = 0
                else:
                    try:
                        bid_qty_val = int(bid_qty)
                    except:
                        bid_qty_val = 0
                
                if bid_qty_val > 0:
                    cumulative_bid_qty += bid_qty_val
                
                bid_qty_item = QTableWidgetItem(f"{bid_qty_val:,}" if bid_qty_val > 0 else "--")
                bid_price_item = QTableWidgetItem(f"₹{bid_price:.2f}" if bid_price > 0 else "--")
                orders_item = QTableWidgetItem("--")
                cum_item = QTableWidgetItem(f"{cumulative_bid_qty:,}" if cumulative_bid_qty > 0 else "--")
                
                bid_qty_item.setTextAlignment(Qt.AlignCenter)
                bid_price_item.setTextAlignment(Qt.AlignCenter)
                orders_item.setTextAlignment(Qt.AlignCenter)
                cum_item.setTextAlignment(Qt.AlignCenter)
                
                bid_qty_item.setBackground(QBrush(QColor("#0d2b1a")))
                bid_price_item.setBackground(QBrush(QColor("#0d2b1a")))
                orders_item.setBackground(QBrush(QColor("#0d2b1a")))
                cum_item.setBackground(QBrush(QColor("#0d2b1a")))
                
                self.bid_table.setItem(i, 0, bid_qty_item)
                self.bid_table.setItem(i, 1, bid_price_item)
                self.bid_table.setItem(i, 2, orders_item)
                self.bid_table.setItem(i, 3, cum_item)
        
        if ask_data and len(ask_data) > 0:
            self.is_data_available = True
            sorted_asks = sorted(ask_data, key=lambda x: x[0])
            
            for i in range(min(30, len(sorted_asks))):
                ask_price, ask_qty = sorted_asks[i]
                
                if i == 0:
                    best_ask_price = ask_price
                
                if isinstance(ask_qty, str):
                    try:
                        ask_qty_val = int(float(ask_qty)) if ask_qty != "0" else 0
                    except:
                        ask_qty_val = 0
                else:
                    try:
                        ask_qty_val = int(ask_qty)
                    except:
                        ask_qty_val = 0
                
                if ask_qty_val > 0:
                    cumulative_ask_qty += ask_qty_val
                
                cum_ask_item = QTableWidgetItem(f"{cumulative_ask_qty:,}" if cumulative_ask_qty > 0 else "--")
                orders_ask_item = QTableWidgetItem("--")
                ask_price_item = QTableWidgetItem(f"₹{ask_price:.2f}" if ask_price > 0 else "--")
                ask_qty_item = QTableWidgetItem(f"{ask_qty_val:,}" if ask_qty_val > 0 else "--")
                
                cum_ask_item.setTextAlignment(Qt.AlignCenter)
                orders_ask_item.setTextAlignment(Qt.AlignCenter)
                ask_price_item.setTextAlignment(Qt.AlignCenter)
                ask_qty_item.setTextAlignment(Qt.AlignCenter)
                
                cum_ask_item.setBackground(QBrush(QColor("#2b0d0d")))
                orders_ask_item.setBackground(QBrush(QColor("#2b0d0d")))
                ask_price_item.setBackground(QBrush(QColor("#2b0d0d")))
                ask_qty_item.setBackground(QBrush(QColor("#2b0d0d")))
                
                self.ask_table.setItem(i, 0, cum_ask_item)
                self.ask_table.setItem(i, 1, orders_ask_item)
                self.ask_table.setItem(i, 2, ask_price_item)
                self.ask_table.setItem(i, 3, ask_qty_item)
        
        if best_bid_price > 0 and best_ask_price > 0:
            spread = best_ask_price - best_bid_price
            spread_pct = (spread / best_ask_price * 100) if best_ask_price else 0
            self.spread_label.setText(f"Spread: ₹{spread:.2f} ({spread_pct:.2f}%)")
        else:
            self.spread_label.setText("Spread: --")
        
        if not bid_data and not ask_data:
            self.is_data_available = False
    
    def style_tables(self):
        """Apply styling to depth tables"""
        self.bid_table.horizontalHeader().setStyleSheet("""
            QHeaderView::section {
                background-color: #27ae60;
                color: white;
                font-weight: bold;
                padding: 5px;
                border: none;
            }
        """)
        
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


class ChartTabsWidget(QWidget):
    """Widget containing live and historical chart tabs"""
    def __init__(self, parent=None, market_feed=None):
        super().__init__(parent)
        self.market_feed = market_feed or (parent.api_feed if hasattr(parent, 'api_feed') else None)
        self.init_ui()
    
    def init_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(4, 6, 4, 4)
        layout.setSpacing(4)
        
        # Create tab widget for charts
        self.chart_tabs = QTabWidget()
        
        # Deferred import of chart modules
        from chart.chartlive import ChartWidget as LiveChartWidget
        from chart.chartHistorical import ChartWidget as HistoricalChartWidget
        
        # Create Live Chart Tab
        self.live_chart_tab = QWidget()
        live_layout = QVBoxLayout(self.live_chart_tab)
        live_layout.setContentsMargins(0, 0, 0, 0)
        live_layout.setSpacing(0)
        
        self.live_chart = LiveChartWidget(parent=self, market_feed=self.market_feed)
        live_layout.addWidget(self.live_chart)
        
        # Create Historical Chart Tab
        self.historical_chart_tab = QWidget()
        historical_layout = QVBoxLayout(self.historical_chart_tab)
        historical_layout.setContentsMargins(0, 0, 0, 0)
        historical_layout.setSpacing(0)
        
        self.historical_chart = HistoricalChartWidget()
        historical_layout.addWidget(self.historical_chart)
        
        # Add tabs to chart tab widget
        self.chart_tabs.addTab(self.live_chart_tab, "Live Chart")
        self.chart_tabs.addTab(self.historical_chart_tab, "Historical Chart")
        
        # Style the chart tabs to match the unified theme
        self.chart_tabs.setStyleSheet("""
            QTabWidget::pane {
                border: 1px solid #2c2c2c;
                background-color: #0a0a0a;
                top: -1px;
            }
            QTabBar::tab {
                background-color: #1a1a1a;
                color: #d0d0d0;
                min-height: 32px;
                min-width: 120px;
                padding: 6px 20px;
                margin-right: 4px;
                border: 1px solid #2c2c2c;
                border-bottom: 2px solid #1a1a1a;
                border-top-left-radius: 4px;
                border-top-right-radius: 4px;
                font-weight: bold;
                font-size: 13px;
            }
            QTabBar::tab:selected {
                background-color: #2c3e50;
                color: #ffffff;
                border: 1px solid #3498db;
                border-bottom: 2px solid #3498db;
            }
            QTabBar::tab:hover:!selected {
                background-color: #252525;
                color: #ffffff;
            }
        """)
        
        # Add chart tab widget to main layout
        layout.addWidget(self.chart_tabs)
        self.chart_tabs.currentChanged.connect(self._on_tab_changed)
    
    def _on_tab_changed(self, index):
        """When switching tabs, activate and refresh/load data for current instrument"""
        if index == 0 and hasattr(self, 'live_chart') and self.live_chart:
            self.live_chart.show()
            if hasattr(self.live_chart, 'on_tab_activated'):
                self.live_chart.on_tab_activated()
            elif self.live_chart.current_instrument and hasattr(self.live_chart, 'load_instrument_data'):
                self.live_chart.load_instrument_data()
        elif index == 1 and hasattr(self, 'historical_chart') and self.historical_chart:
            self.historical_chart.show()
            if hasattr(self.historical_chart, 'on_tab_activated'):
                self.historical_chart.on_tab_activated()
            elif self.historical_chart.current_instrument and hasattr(self.historical_chart, 'load_instrument_data'):
                self.historical_chart.load_instrument_data()

    def showEvent(self, event):
        super().showEvent(event)
        if hasattr(self, 'chart_tabs'):
            curr_idx = self.chart_tabs.currentIndex()
            self._on_tab_changed(curr_idx)
    
    def set_instrument(self, instrument_name, instrument_key=None):
        """Propagate instrument selection to both live and historical charts"""
        if hasattr(self, 'live_chart') and self.live_chart:
            self.live_chart.set_instrument(instrument_name, instrument_key)
        if hasattr(self, 'historical_chart') and self.historical_chart:
            self.historical_chart.set_instrument(instrument_name, instrument_key)
    
    def get_live_chart(self):
        """Return the live chart widget"""
        return self.live_chart
    
    def get_historical_chart(self):
        """Return the historical chart widget"""
        return self.historical_chart
    
    def reload_instruments(self):
        """Reload available instruments in live and historical charts"""
        if hasattr(self, 'live_chart') and self.live_chart and hasattr(self.live_chart, 'load_available_instruments'):
            self.live_chart.load_available_instruments()
        if hasattr(self, 'historical_chart') and self.historical_chart and hasattr(self.historical_chart, 'load_available_instruments'):
            self.historical_chart.load_available_instruments()


class NSEUIEmbeddedWidget(QWidget):
    """Wrapper widget to embed NSE UI as a child window with unified theme"""
    def __init__(self, parent=None):
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        
        try:
            from APPLICATION.nseui import MainWindow as NSEUIMainWindow
        except ImportError:
            from nseui import MainWindow as NSEUIMainWindow
            
        self.nse_window = NSEUIMainWindow()
        self.nse_window.menuBar().setVisible(False)
        self.nse_window.setStyleSheet(UNIFIED_STYLESHEET)
        
        central = self.nse_window.centralWidget()
        if central:
            central.setParent(self)
            layout.addWidget(central)
        
        self.nse_window.central = central


class NewsUIEmbeddedWidget(QWidget):
    """Wrapper widget to embed News/Financial Data Manager UI with unified theme"""
    def __init__(self, parent=None):
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        
        self.news_window = CustomNewsUI()
        self.news_window.menuBar().setVisible(False)
        
        central = self.news_window.centralWidget()
        if central:
            central.setParent(self)
            layout.addWidget(central)
        
        self.news_window.central = central


class InstrumentSelectionTab(QWidget):
    """Tab for selecting instruments with limit of 50 (High Performance Optimized)"""
    
    instrument_selected = pyqtSignal()
    
    def __init__(self, parent=None):
        super().__init__(parent)
        self.parent_window = parent
        self._is_populating = False
        self.all_instruments = get_instruments_config()
        selected = list(get_selected_instruments().keys())
        if not selected:
            selected = list(self.all_instruments.keys())[:50]
        else:
            selected = selected[:50]
        self.selected_instruments = set(selected)
        
        # Debounce timer for smooth typing without UI freeze
        self.search_timer = QTimer(self)
        self.search_timer.setSingleShot(True)
        self.search_timer.setInterval(180)
        self.search_timer.timeout.connect(self._on_search_timer_timeout)
        
        self.init_ui()
    
    def init_ui(self):
        layout = QVBoxLayout(self)
        
        # Header
        header_layout = QHBoxLayout()
        info_label = QLabel("Instrument Selection (Max 50)")
        info_label.setFont(QFont("Arial", 14, QFont.Bold))
        header_layout.addWidget(info_label)
        
        self.selection_count_label = QLabel(f"Selected: {len(self.selected_instruments)}/50")
        self.selection_count_label.setFont(QFont("Arial", 12))
        header_layout.addWidget(self.selection_count_label)
        header_layout.addStretch()
        layout.addLayout(header_layout)
        
        # Limitation note
        note_label = QLabel("⚠️ Note: Only first 50 instruments can be selected (Maximum 50 selection limit).")
        note_label.setStyleSheet("color: #f39c12; font-size: 11px; font-weight: bold; margin-bottom: 2px;")
        layout.addWidget(note_label)
        
        # Search
        search_layout = QHBoxLayout()
        search_layout.addWidget(QLabel("Search:"))
        self.search_input = QLineEdit()
        self.search_input.setPlaceholderText("Filter instruments by name or key...")
        self.search_input.setClearButtonEnabled(True)
        self.search_input.textChanged.connect(self.filter_instruments)
        search_layout.addWidget(self.search_input)
        layout.addLayout(search_layout)
        
        # Buttons
        btn_layout = QHBoxLayout()
        select_all_btn = QPushButton("Select Up to 50")
        select_all_btn.clicked.connect(self.select_up_to_50)
        btn_layout.addWidget(select_all_btn)
        
        clear_all_btn = QPushButton("Clear All")
        clear_all_btn.clicked.connect(self.clear_all_selected)
        btn_layout.addWidget(clear_all_btn)
        
        random_btn = QPushButton("Random 50")
        random_btn.clicked.connect(self.select_random_50)
        btn_layout.addWidget(random_btn)
        
        btn_layout.addStretch()
        
        apply_btn = QPushButton("Apply Selection")
        apply_btn.setStyleSheet("""
            QPushButton {
                background-color: #27ae60;
                color: white;
                font-weight: bold;
                padding: 10px 20px;
            }
            QPushButton:hover {
                background-color: #2ecc71;
            }
        """)
        apply_btn.clicked.connect(self.apply_selection)
        btn_layout.addWidget(apply_btn)
        layout.addLayout(btn_layout)
        
        # Instrument table
        self.instrument_table = QTableWidget()
        self.instrument_table.setColumnCount(3)
        self.instrument_table.setHorizontalHeaderLabels(["Select", "Instrument Key", "Name"])
        self.instrument_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeToContents)
        self.instrument_table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeToContents)
        self.instrument_table.horizontalHeader().setSectionResizeMode(2, QHeaderView.Stretch)
        self.instrument_table.setAlternatingRowColors(True)
        self.instrument_table.setSortingEnabled(True)
        self.instrument_table.itemChanged.connect(self.on_table_item_changed)
        layout.addWidget(self.instrument_table)
        
        # Status
        self.status_label = QLabel(f"Total instruments: {len(self.all_instruments)}")
        self.status_label.setAlignment(Qt.AlignRight)
        layout.addWidget(self.status_label)
        
        # Populate table
        self.populate_table()
    
    def _on_search_timer_timeout(self):
        """Execute debounced search filter"""
        self.populate_table(self.search_input.text())
    
    def filter_instruments(self, text):
        """Filter the instrument table with debounce to prevent typing lag"""
        self.search_timer.start()
    
    def populate_table(self, filter_text=None):
        """Populate the instrument table ultra-fast using native checkable QTableWidgetItems"""
        if filter_text is None:
            filter_text = self.search_input.text()
        
        filter_text = filter_text.strip()
        filter_lower = filter_text.lower() if filter_text else ""
        
        self._is_populating = True
        self.instrument_table.setUpdatesEnabled(False)
        self.instrument_table.blockSignals(True)
        self.instrument_table.setSortingEnabled(False)
        self.instrument_table.setRowCount(0)
        
        # Filter matching instruments
        matched_items = []
        for key, name in sorted(self.all_instruments.items()):
            if filter_lower:
                if filter_lower not in key.lower() and filter_lower not in name.lower():
                    continue
            matched_items.append((key, name))
        
        self.instrument_table.setRowCount(len(matched_items))
        
        for row, (key, name) in enumerate(matched_items):
            # Native checkable item (100x faster than setCellWidget)
            check_item = QTableWidgetItem()
            check_item.setFlags(Qt.ItemIsUserCheckable | Qt.ItemIsEnabled | Qt.ItemIsSelectable)
            check_item.setCheckState(Qt.Checked if key in self.selected_instruments else Qt.Unchecked)
            check_item.setData(Qt.UserRole, key)
            check_item.setTextAlignment(Qt.AlignCenter)
            self.instrument_table.setItem(row, 0, check_item)
            
            # Key item
            key_item = QTableWidgetItem(key)
            key_item.setToolTip(key)
            self.instrument_table.setItem(row, 1, key_item)
            
            # Name item
            name_item = QTableWidgetItem(name)
            name_item.setToolTip(name)
            self.instrument_table.setItem(row, 2, name_item)
        
        self.instrument_table.setSortingEnabled(True)
        self.instrument_table.blockSignals(False)
        self.instrument_table.setUpdatesEnabled(True)
        self._is_populating = False
        
        self.update_count_label()
        self.status_label.setText(f"Showing {len(matched_items)} instruments (Total: {len(self.all_instruments)})")
    
    def on_table_item_changed(self, item):
        """Handle native checkbox state changes efficiently"""
        if self._is_populating or item.column() != 0:
            return
        
        key = item.data(Qt.UserRole)
        if not key:
            return
        
        if item.checkState() == Qt.Checked:
            if len(self.selected_instruments) >= 50 and key not in self.selected_instruments:
                self.instrument_table.blockSignals(True)
                item.setCheckState(Qt.Unchecked)
                self.instrument_table.blockSignals(False)
                QMessageBox.warning(self, "Limit Reached", 
                                   f"Cannot select more than 50 instruments (Maximum 50 selection limit).\n"
                                   f"Currently selected: {len(self.selected_instruments)}")
                return
            self.selected_instruments.add(key)
        else:
            self.selected_instruments.discard(key)
        
        self.update_count_label()
    
    def select_up_to_50(self):
        """Select up to 50 instruments from the filtered list"""
        remaining = 50 - len(self.selected_instruments)
        if remaining <= 0:
            QMessageBox.information(self, "Limit Reached", "Already selected 50 instruments (Maximum 50 limit).")
            return
        
        self.instrument_table.blockSignals(True)
        count = 0
        for row in range(self.instrument_table.rowCount()):
            if count >= remaining:
                break
            
            item = self.instrument_table.item(row, 0)
            if item:
                key = item.data(Qt.UserRole)
                if key and key not in self.selected_instruments:
                    item.setCheckState(Qt.Checked)
                    self.selected_instruments.add(key)
                    count += 1
        
        self.instrument_table.blockSignals(False)
        self.update_count_label()
    
    def select_random_50(self):
        """Select random 50 instruments"""
        import random
        
        self.selected_instruments.clear()
        all_keys = list(self.all_instruments.keys())
        to_select = min(50, len(all_keys))
        selected = set(random.sample(all_keys, to_select) if to_select > 0 else [])
        self.selected_instruments = selected
        
        self.instrument_table.blockSignals(True)
        for row in range(self.instrument_table.rowCount()):
            item = self.instrument_table.item(row, 0)
            if item:
                key = item.data(Qt.UserRole)
                item.setCheckState(Qt.Checked if key in self.selected_instruments else Qt.Unchecked)
        self.instrument_table.blockSignals(False)
        
        self.update_count_label()
    
    def clear_all_selected(self):
        """Clear all selected instruments"""
        self.selected_instruments.clear()
        
        self.instrument_table.blockSignals(True)
        for row in range(self.instrument_table.rowCount()):
            item = self.instrument_table.item(row, 0)
            if item:
                item.setCheckState(Qt.Unchecked)
        self.instrument_table.blockSignals(False)
        
        self.update_count_label()
    
    def update_count_label(self):
        """Update the selection count label"""
        count = len(self.selected_instruments)
        self.selection_count_label.setText(f"Selected: {count}/50")
        
        if count >= 50:
            self.selection_count_label.setStyleSheet("color: #e74c3c; font-weight: bold;")
        else:
            self.selection_count_label.setStyleSheet("color: #e8e8e8;")
    
    def apply_selection(self):
        """Apply the selected instruments to the feed"""
        selected_keys = list(self.selected_instruments)
        
        if not selected_keys:
            QMessageBox.warning(self, "Warning", "No instruments selected. Please select at least one instrument.")
            return
        
        # Update the global selection
        from upstox.fetch import select_instruments
        select_instruments(selected_keys)
        
        # Update the feed if running
        if self.parent_window and hasattr(self.parent_window, 'api_feed'):
            try:
                self.parent_window.api_feed.update_selected_instruments(selected_keys)
                QMessageBox.information(self, "Success", 
                                       f"Successfully updated to {len(selected_keys)} instruments.\n"
                                       f"Data feed will now track these instruments.")
                self.instrument_selected.emit()
            except Exception as e:
                QMessageBox.critical(self, "Error", f"Failed to update feed: {str(e)}")
        else:
            QMessageBox.information(self, "Selection Updated", 
                                   f"Selected {len(selected_keys)} instruments.\n"
                                   f"Restart the feed to apply changes.")
    
    def get_selected_keys(self):
        """Get the list of selected instrument keys"""
        return list(self.selected_instruments)
    
    def reload_instruments(self):
        """Reload all instruments from updated configuration and refresh UI"""
        self.all_instruments = get_instruments_config()
        # Keep any existing selections that are still in all_instruments, or default to top 50
        current_selected = [k for k in self.selected_instruments if k in self.all_instruments]
        if not current_selected:
            current_selected = list(self.all_instruments.keys())[:50]
        self.selected_instruments = set(current_selected[:50])
        self.search_input.blockSignals(True)
        self.search_input.clear()
        self.search_input.blockSignals(False)
        self.populate_table()
        self.update_count_label()


class LazyTabContainer(QWidget):
    """Container that initializes and hosts heavy child tabs on demand or progressively in the background"""
    def __init__(self, creator_fn, parent=None):
        super().__init__(parent)
        self.creator_fn = creator_fn
        self.widget = None
        self.is_loaded = False
        
        self.layout = QVBoxLayout(self)
        self.layout.setContentsMargins(0, 0, 0, 0)
        
        self.placeholder = QFrame()
        self.placeholder.setStyleSheet("background-color: #0a0a0a;")
        ph_layout = QVBoxLayout(self.placeholder)
        ph_layout.setAlignment(Qt.AlignCenter)
        
        self.spinner_label = QLabel("⚡ Loading component...")
        self.spinner_label.setFont(QFont("Segoe UI", 12, QFont.Bold))
        self.spinner_label.setStyleSheet("color: #3498db; margin-bottom: 6px;")
        
        self.sub_label = QLabel("Initializing in background...")
        self.sub_label.setFont(QFont("Segoe UI", 10))
        self.sub_label.setStyleSheet("color: #7f8c8d;")
        
        ph_layout.addWidget(self.spinner_label)
        ph_layout.addWidget(self.sub_label)
        self.layout.addWidget(self.placeholder)

    def ensure_loaded(self):
        """Build the widget if not already loaded"""
        if not self.is_loaded:
            self.is_loaded = True
            try:
                self.widget = self.creator_fn()
                if self.widget:
                    if self.placeholder:
                        self.layout.removeWidget(self.placeholder)
                        self.placeholder.deleteLater()
                        self.placeholder = None
                    self.layout.addWidget(self.widget)
            except Exception as e:
                if self.placeholder:
                    self.spinner_label.setText("Component load failed")
                    self.spinner_label.setStyleSheet("color: #e74c3c;")
                    self.sub_label.setText(str(e))
        return self.widget


class MarketFeedUI(QMainWindow):
    def __init__(self):
        super().__init__()
        self.logger = get_logger("MarketFeedUI")
        self.feed_data = {}
        self.selected_instrument = None
        self.is_connected = False
        self.raw_message_counter = 0
        self.last_raw_update_time = 0
        
        self.api_feed = UpstoxMarketFeed.get_instance()
        self.signals = self.api_feed.signals
        
        # Build immediate foreground UI for instant window display
        self.init_ui()
        self.connect_signals()
        self.setup_instruments_watcher()
        
        # Launch background initializations asynchronously after UI is shown
        QTimer.singleShot(50, self.start_background_initialization)
    
    def setup_instruments_watcher(self):
        """Setup file watcher and debounce timer on INSTRUMENTS.csv for instant auto-reload"""
        self.csv_path = os.path.join(ROOT_DIR, "INSTRUMENTS", "INSTRUMENTS.csv")
        self.file_watcher = QFileSystemWatcher(self)
        if os.path.exists(self.csv_path):
            self.file_watcher.addPath(self.csv_path)
        self.file_watcher.fileChanged.connect(self._on_csv_file_changed)
        
        # Debounce timer for file modification events
        self._reload_timer = QTimer(self)
        self._reload_timer.setSingleShot(True)
        self._reload_timer.setInterval(400)
        self._reload_timer.timeout.connect(self.on_instruments_file_updated)

    def _on_csv_file_changed(self, path):
        """Handle CSV file change event from QFileSystemWatcher"""
        if self.csv_path not in self.file_watcher.files() and os.path.exists(self.csv_path):
            self.file_watcher.addPath(self.csv_path)
        self._reload_timer.start()
    
    def init_ui(self):
        """Initialize the user interface with unified theme for instant launch"""
        self.setWindowTitle("Upstox Advanced Market Feed Viewer")
        self.setGeometry(50, 50, 1600, 900)
        self.setStyleSheet(UNIFIED_STYLESHEET)
        
        central_widget = QWidget()
        self.setCentralWidget(central_widget)
        
        root_layout = QHBoxLayout(central_widget)
        root_layout.setContentsMargins(0, 0, 0, 0)
        root_layout.setSpacing(0)
        
        # Left side: High-visibility Secondary Left Sidebar
        self.secondary_sidebar = SecondaryLeftSidebar(self)
        self.secondary_sidebar.tool_clicked.connect(self.on_sidebar_tool_clicked)
        root_layout.addWidget(self.secondary_sidebar)
        
        # Right side: Main Content Area
        content_widget = QWidget()
        main_layout = QVBoxLayout(content_widget)
        main_layout.setContentsMargins(8, 8, 8, 8)
        main_layout.setSpacing(8)
        
        header_widget = self.create_header()
        main_layout.addWidget(header_widget)
        
        selector_widget = self.create_instrument_selector()
        main_layout.addWidget(selector_widget)
        
        self.tab_widget = QTabWidget()
        self.tab_widget.currentChanged.connect(self.on_main_tab_changed)
        
        # Fast primary tabs loaded immediately (< 10ms)
        self.depth_tab = self.create_depth_tab()
        self.tab_widget.addTab(self.depth_tab, "Market Depth (30 Levels)")
        
        self.overview_tab = self.create_overview_tab()
        self.tab_widget.addTab(self.overview_tab, "Market Overview")
        
        self.detail_tab = self.create_detail_tab()
        self.tab_widget.addTab(self.detail_tab, "Detailed View")
        
        self.raw_data_tab = self.create_raw_data_tab()
        self.tab_widget.addTab(self.raw_data_tab, "Raw Data")
        
        # Heavy sub-applications loaded asynchronously in background or on click
        self.update_data_container = LazyTabContainer(self.create_update_data_tab, self)
        self.tab_widget.addTab(self.update_data_container, "UPDATE DATA")
        
        self.nse_container = LazyTabContainer(self.create_nse_ui_tab, self)
        self.tab_widget.addTab(self.nse_container, "NSE Data Manager")
        
        self.news_container = LazyTabContainer(self.create_news_ui_tab, self)
        self.tab_widget.addTab(self.news_container, "Financial Data Manager")
        
        self.chart_container = LazyTabContainer(self.create_chart_tab, self)
        self.tab_widget.addTab(self.chart_container, "Charts")
        
        self.instruments_container = LazyTabContainer(self.create_instruments_tab, self)
        self.tab_widget.addTab(self.instruments_container, "Instruments Automation")
        
        self.instrument_selection_container = LazyTabContainer(self.create_instrument_selection_tab, self)
        self.tab_widget.addTab(self.instrument_selection_container, "Instrument Selection (50)")

        self.system_logs_container = LazyTabContainer(self.create_system_logs_tab, self)
        self.tab_widget.addTab(self.system_logs_container, "System Logs")
        
        main_layout.addWidget(self.tab_widget)
        root_layout.addWidget(content_widget, 1)
        
        self.statusBar().showMessage("Ready - Interface initialized", 3000)
        
        self.update_timer = QTimer()
        self.update_timer.timeout.connect(self.periodic_update)
        self.update_timer.start(1000)

    def on_main_tab_changed(self, index):
        """Ensure tab component is instantiated when user switches tabs"""
        widget = self.tab_widget.widget(index)
        if isinstance(widget, LazyTabContainer):
            widget.ensure_loaded()

        # When user switches to Charts tab, activate and resize the active chart
        if hasattr(self, 'chart_container') and widget == self.chart_container:
            if hasattr(self, 'chart_widget') and self.chart_widget:
                curr_inner_idx = self.chart_widget.chart_tabs.currentIndex()
                self.chart_widget._on_tab_changed(curr_inner_idx)

    def start_background_initialization(self):
        """Progressively initialize background tabs and services without blocking the UI"""
        self._bg_init_tasks = [
            ("System Logs", lambda: self.system_logs_container.ensure_loaded()),
            ("Instrument Selection", lambda: self.instrument_selection_container.ensure_loaded()),
            ("Charts", lambda: self.chart_container.ensure_loaded()),
            ("Financial Data", lambda: self.news_container.ensure_loaded()),
            ("NSE Manager", lambda: self.nse_container.ensure_loaded()),
            ("Update Data", lambda: self.update_data_container.ensure_loaded()),
            ("Instruments Automation", lambda: self.instruments_container.ensure_loaded()),
            ("WebSocket Feed", self.start_websocket),
        ]
        QTimer.singleShot(40, self._process_next_bg_task)

    def _process_next_bg_task(self):
        if hasattr(self, '_bg_init_tasks') and self._bg_init_tasks:
            name, task_fn = self._bg_init_tasks.pop(0)
            try:
                task_fn()
            except Exception as e:
                self.logger.error(f"Background task error ({name}): {e}")
            
            if self._bg_init_tasks:
                QTimer.singleShot(60, self._process_next_bg_task)
            else:
                self.statusBar().showMessage("Ready - All background components loaded", 3000)
    
    def create_header(self):
        """Create header widget with controls"""
        widget = QWidget()
        layout = QHBoxLayout(widget)
        
        self.status_label = QLabel("Status: Connecting...")
        self.status_label.setFont(QFont("Arial", 12, QFont.Bold))
        layout.addWidget(self.status_label)
        
        self.timestamp_label = QLabel("Last Update: --")
        self.timestamp_label.setFont(QFont("Arial", 11))
        layout.addWidget(self.timestamp_label)
        
        layout.addStretch()
        
        self.instrument_count_label = QLabel("Instruments: 0")
        self.instrument_count_label.setFont(QFont("Arial", 11))
        layout.addWidget(self.instrument_count_label)
        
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
        """Create instrument search and selection widget showing present stocks only"""
        widget = QWidget()
        layout = QHBoxLayout(widget)
        
        layout.addWidget(QLabel("Search Instrument:"))
        
        self.instrument_combo = QComboBox()
        self.instrument_combo.setEditable(True)
        self.instrument_combo.setInsertPolicy(QComboBox.NoInsert)
        self.instrument_combo.setMinimumWidth(350)
        
        # Configure placeholder text on the search bar
        line_edit = self.instrument_combo.lineEdit()
        if line_edit:
            line_edit.setPlaceholderText("Search present stocks...")
            line_edit.returnPressed.connect(self.on_search_entered)
        
        # Setup completer for search filtering among present stocks only
        completer = QCompleter(self.instrument_combo.model(), self)
        completer.setCaseSensitivity(Qt.CaseInsensitive)
        completer.setFilterMode(Qt.MatchContains)
        completer.setCompletionMode(QCompleter.PopupCompletion)
        completer.activated.connect(self.on_completer_activated)
        self.instrument_combo.setCompleter(completer)
        
        # Populate initially with present stocks only (up to 50)
        present = get_selected_instruments()
        if not present:
            present = {k: INSTRUMENTS_CONFIG[k] for k in list(INSTRUMENTS_CONFIG.keys())[:50] if k in INSTRUMENTS_CONFIG}
        for key, name in present.items():
            self.instrument_combo.addItem(name, key)
            
        if self.instrument_combo.count() > 0:
            self.instrument_combo.setCurrentIndex(0)
            self.selected_instrument = self.instrument_combo.itemData(0)
        
        self.instrument_combo.activated.connect(self.on_instrument_activated)
        layout.addWidget(self.instrument_combo)
        
        layout.addStretch()
        
        refresh_btn = QPushButton("Refresh All")
        refresh_btn.clicked.connect(self.refresh_all_data)
        layout.addWidget(refresh_btn)
        
        return widget
    
    def create_depth_tab(self):
        """Create market depth tab with full 30 levels"""
        widget = QWidget()
        layout = QVBoxLayout(widget)
        
        self.market_depth_widget = MarketDepthWidget("Complete Market Depth (30 Levels)")
        layout.addWidget(self.market_depth_widget)
        
        return widget
    
    def create_overview_tab(self):
        """Create the overview tab with instrument summary"""
        widget = QWidget()
        layout = QVBoxLayout(widget)
        
        self.overview_table = QTableWidget()
        self.overview_table.setColumnCount(10)
        self.overview_table.setHorizontalHeaderLabels([
            "Instrument", "LTP", "Change %", "Volume", "OI", 
            "Best Bid", "Best Ask", "Spread", "ATP", "IV"
        ])
        
        self.overview_table.setAlternatingRowColors(True)
        self.overview_table.setSelectionBehavior(QTableWidget.SelectRows)
        self.overview_table.setSelectionMode(QTableWidget.SingleSelection)
        self.overview_table.itemSelectionChanged.connect(self.on_overview_selection)
        
        layout.addWidget(self.overview_table)
        
        return widget
    
    def create_detail_tab(self):
        """Create the detailed view tab"""
        widget = QWidget()
        layout = QVBoxLayout(widget)
        
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll_widget = QWidget()
        scroll_layout = QVBoxLayout(scroll_widget)
        
        self.ohlc_group = self.create_ohlc_panel()
        scroll_layout.addWidget(self.ohlc_group)
        
        self.options_group = self.create_options_panel()
        scroll_layout.addWidget(self.options_group)
        
        self.stats_group = self.create_stats_panel()
        scroll_layout.addWidget(self.stats_group)
        
        scroll_layout.addStretch()
        scroll.setWidget(scroll_widget)
        layout.addWidget(scroll)
        
        return widget
    
    def create_update_data_tab(self):
        """Create the update data tab with historical data updation UI"""
        from APPLICATION.historicalupdation import HistoricalDataUpdater
        self.historical_updater = HistoricalDataUpdater(parent_window=self)
        self.historical_updater.menuBar().setVisible(False)
        self.historical_updater.setStyleSheet(UNIFIED_STYLESHEET)
        
        # Automatically disconnect live API and pause all other resources when historical updation starts
        self.historical_updater.updation_started.connect(self.on_historical_updation_started)
        self.historical_updater.updation_finished.connect(self.on_historical_updation_finished)
        
        return self.historical_updater.centralWidget()
    
    def create_nse_ui_tab(self):
        """Create the NSE Data Manager tab"""
        widget = QWidget()
        layout = QVBoxLayout(widget)
        layout.setContentsMargins(0, 0, 0, 0)
        
        self.nse_ui_wrapper = NSEUIEmbeddedWidget(self)
        layout.addWidget(self.nse_ui_wrapper)
        
        return widget
    
    def create_news_ui_tab(self):
        """Create the News/Financial Data Manager tab"""
        widget = QWidget()
        layout = QVBoxLayout(widget)
        layout.setContentsMargins(0, 0, 0, 0)
        
        self.news_ui_wrapper = NewsUIEmbeddedWidget(self)
        layout.addWidget(self.news_ui_wrapper)
        
        return widget
    
    def create_chart_tab(self):
        """Create the Charts tab with live and historical charts"""
        widget = QWidget()
        layout = QVBoxLayout(widget)
        layout.setContentsMargins(0, 0, 0, 0)
        
        self.chart_widget = ChartTabsWidget(self, market_feed=self.api_feed)
        
        # Initialize charts with currently selected instrument if available
        if hasattr(self, 'instrument_combo') and self.instrument_combo.count() > 0:
            current_name = self.instrument_combo.currentText()
            current_key = self.instrument_combo.currentData()
            self.chart_widget.set_instrument(current_name, current_key)
            
        layout.addWidget(self.chart_widget)
        
        return widget
    
    def create_instruments_tab(self):
        """Create the Instruments Automation tab"""
        widget = QWidget()
        layout = QVBoxLayout(widget)
        layout.setContentsMargins(0, 0, 0, 0)
        
        self.instruments_wrapper = InstrumentsUIEmbeddedWidget(self)
        self.instruments_wrapper.instruments_updated.connect(self.on_instruments_file_updated)
        layout.addWidget(self.instruments_wrapper)
        
        return widget
    
    def create_instrument_selection_tab(self):
        """Create the Instrument Selection tab with 50-instrument limit"""
        self.selection_tab = InstrumentSelectionTab(self)
        self.selection_tab.instrument_selected.connect(self.on_instruments_selected)
        return self.selection_tab
    
    def create_system_logs_tab(self):
        """Create the System Logs tab with full-featured live log viewer"""
        self.log_viewer = LogViewerWidget(self)
        return self.log_viewer
    
    def on_instruments_selected(self):
        """Handle instrument selection update - update search bar with present stocks only"""
        selected_keys = self.selection_tab.get_selected_keys()[:50]
        count = len(selected_keys)
        self.statusBar().showMessage(f"Updated to {count} instruments. Reconnecting feed...", 5000)
        
        # Update the search bar with present stocks only
        self.instrument_combo.blockSignals(True)
        self.instrument_combo.clear()
        for key in selected_keys:
            name = INSTRUMENTS_CONFIG.get(key, key)
            self.instrument_combo.addItem(name, key)
        
        # Refresh completer model for updated present stocks
        completer = QCompleter(self.instrument_combo.model(), self)
        completer.setCaseSensitivity(Qt.CaseInsensitive)
        completer.setFilterMode(Qt.MatchContains)
        completer.setCompletionMode(QCompleter.PopupCompletion)
        self.instrument_combo.setCompleter(completer)
        self.instrument_combo.blockSignals(False)
        
        if selected_keys:
            self.instrument_combo.setCurrentIndex(0)
            self.selected_instrument = selected_keys[0]
            first_name = INSTRUMENTS_CONFIG.get(selected_keys[0], selected_keys[0])
            self.update_depth_view(self.selected_instrument)
            if self.selected_instrument in self.feed_data:
                self.update_detail_view(self.selected_instrument, self.feed_data[self.selected_instrument])
            if hasattr(self, 'chart_widget') and self.chart_widget:
                self.chart_widget.set_instrument(first_name, self.selected_instrument)
        
        self.instrument_count_label.setText(f"Instruments: {count}")
    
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
        
        controls = QHBoxLayout()
        clear_btn = QPushButton("Clear Log")
        clear_btn.clicked.connect(lambda: self.raw_text.clear())
        controls.addWidget(clear_btn)
        
        auto_scroll_btn = QPushButton("Auto-scroll: ON")
        auto_scroll_btn.setCheckable(True)
        auto_scroll_btn.setChecked(True)
        self.auto_scroll_btn = auto_scroll_btn
        controls.addWidget(auto_scroll_btn)
        
        pause_btn = QPushButton("Pause Updates")
        pause_btn.setCheckable(True)
        pause_btn.setChecked(False)
        pause_btn.clicked.connect(self.toggle_raw_updates)
        self.pause_btn = pause_btn
        controls.addWidget(pause_btn)
        
        controls.addStretch()
        
        self.message_count_label = QLabel("Messages: 0")
        controls.addWidget(self.message_count_label)
        
        layout.addLayout(controls)
        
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
    
    def connect_signals(self):
        """Connect UI update signals from API feed"""
        self.signals.feed_update.connect(self.process_feed_update)
        self.signals.connection_status.connect(self.update_connection_status)
        self.signals.raw_message.connect(self.append_raw_message, Qt.QueuedConnection)
        self.signals.error_message.connect(self.show_error)
        self.signals.batch_status.connect(self.update_batch_status)
        self.signals.instrument_list.connect(self.update_instrument_list)
    
    def start_websocket(self):
        """Start WebSocket connection using API feed"""
        self.api_feed.start()
    
    def process_feed_update(self, feed_data):
        """Process feed updates from API signal"""
        try:
            self.feed_data = feed_data
            
            self.instrument_count_label.setText(f"Instruments: {len(feed_data)}")
            
            self.update_overview_table(feed_data)
            
            if self.selected_instrument and self.selected_instrument in feed_data:
                self.update_depth_view(self.selected_instrument)
            elif feed_data and not self.selected_instrument:
                first_key = list(feed_data.keys())[0]
                self.selected_instrument = first_key
                self.update_depth_view(first_key)
                friendly_name = INSTRUMENTS_CONFIG.get(first_key, first_key)
                index = self.instrument_combo.findText(friendly_name)
                if index >= 0:
                    self.instrument_combo.setCurrentIndex(index)
            
            if self.selected_instrument and self.selected_instrument in feed_data:
                self.update_detail_view(self.selected_instrument, 
                                       feed_data[self.selected_instrument])
            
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
        except Exception as e:
            print(f"Error processing feed update: {e}")
    
    def update_depth_view(self, instrument_key):
        """Update the depth view with 30 levels"""
        if instrument_key in self.feed_data:
            market_data = self.feed_data[instrument_key]["data"]
            self.market_depth_widget.update_depth(market_data)
        else:
            self.market_depth_widget.clear_depth()
    
    def update_overview_table(self, feed_data):
        """Update the overview table with latest data"""
        try:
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
                
                ltpc = market_data.get("ltpc", {})
                if not isinstance(ltpc, dict):
                    ltpc = {}
                
                friendly_name = INSTRUMENTS_CONFIG.get(instrument, instrument)
                
                ltp = ltpc.get("ltp", 0)
                cp = ltpc.get("cp", 0)
                change = ltp - cp if cp else 0
                change_pct = (change / cp * 100) if cp else 0
                
                vtt = market_data.get("vtt", "0")
                oi = market_data.get("oi", 0)
                
                best_bid = 0
                best_ask = 0
                
                market_level = market_data.get("marketLevel", {})
                if isinstance(market_level, dict):
                    bid_ask = market_level.get("bidAskQuote", [])
                    if isinstance(bid_ask, list) and len(bid_ask) > 0:
                        if isinstance(bid_ask[0], dict):
                            best_bid = float(bid_ask[0].get("bidP", 0))
                            best_ask = float(bid_ask[0].get("askP", 0))
                
                if best_bid == 0 and best_ask == 0:
                    depth = market_data.get("depth", {})
                    if isinstance(depth, dict):
                        bids = depth.get("bids", [])
                        asks = depth.get("asks", [])
                        if isinstance(bids, list) and len(bids) > 0:
                            if isinstance(bids[0], dict):
                                best_bid = float(bids[0].get("price", 0))
                            elif isinstance(bids[0], (list, tuple)):
                                best_bid = float(bids[0][0])
                        if isinstance(asks, list) and len(asks) > 0:
                            if isinstance(asks[0], dict):
                                best_ask = float(asks[0].get("price", 0))
                            elif isinstance(asks[0], (list, tuple)):
                                best_ask = float(asks[0][0])
                
                spread = best_ask - best_bid if best_ask and best_bid else 0
                atp = market_data.get("atp", 0)
                iv = market_data.get("iv", 0)
                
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
        except Exception as e:
            print(f"Error updating overview table: {e}")
    
    def update_detail_view(self, instrument, data):
        """Update detailed view for selected instrument"""
        try:
            market_data = data["data"]
            
            if not market_data or not isinstance(market_data, dict):
                for key in self.ohlc_labels:
                    self.ohlc_labels[key].setText(f"{key.replace('_', ' ').title()}: --")
                for greek in self.greek_labels:
                    self.greek_labels[greek].setText(f"{greek}: --")
                for key in self.stats_labels:
                    self.stats_labels[key].setText(f"{key.replace('_', ' ').title()}: --")
                return
            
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
        except Exception as e:
            print(f"Error updating detail view: {e}")
    
    def update_connection_status(self, status, message):
        """Update connection status display cleanly without popup dialogs"""
        self.is_connected = (status == "connected")
        self.status_label.setText(f"Status: {message}")
        
        if status == "connected":
            self.status_label.setStyleSheet("color: #2ecc71; font-weight: bold;")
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
        elif status == "error":
            self.status_label.setStyleSheet("color: #ff5555; font-weight: bold;")
            self.connect_btn.setText("Reconnect")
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
            self.statusBar().showMessage(f"Status Notice: {message}", 6000)
        else:
            self.status_label.setStyleSheet("color: #e67e22; font-weight: bold;")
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
    
    def update_batch_status(self, current_batch, total_batches, message):
        """Update batch status in status bar"""
        self.statusBar().showMessage(f"Batch {current_batch + 1}/{total_batches}: {message}", 5000)
    
    def update_instrument_list(self, instruments):
        """Update the instrument search bar with present stocks only"""
        # Limit to present stocks (up to 50)
        present_instruments = {k: v for i, (k, v) in enumerate(instruments.items()) if i < 50}
        
        self.instrument_combo.blockSignals(True)
        self.instrument_combo.clear()
        for key, name in present_instruments.items():
            self.instrument_combo.addItem(name, key)
        
        # Refresh completer model
        completer = QCompleter(self.instrument_combo.model(), self)
        completer.setCaseSensitivity(Qt.CaseInsensitive)
        completer.setFilterMode(Qt.MatchContains)
        completer.setCompletionMode(QCompleter.PopupCompletion)
        self.instrument_combo.setCompleter(completer)
        self.instrument_combo.blockSignals(False)
        
        if present_instruments:
            self.instrument_combo.setCurrentIndex(0)
            first_key = list(present_instruments.keys())[0]
            first_name = present_instruments[first_key]
            self.selected_instrument = first_key
            self.instrument_count_label.setText(f"Instruments: {len(present_instruments)}")
            
            if hasattr(self, 'chart_widget') and self.chart_widget:
                self.chart_widget.set_instrument(first_name, first_key)
            
            # Update selection tab to match
            if hasattr(self, 'selection_tab'):
                self.selection_tab.selected_instruments = set(present_instruments.keys())
                self.selection_tab.populate_table(self.selection_tab.search_input.text())
                self.selection_tab.update_count_label()
    
    def append_raw_message(self, message):
        """Append raw message to text area with throttling"""
        try:
            import time
            
            if hasattr(self, 'pause_btn') and self.pause_btn.isChecked():
                return
            
            current_time = time.time()
            self.raw_message_counter += 1
            
            if (current_time - self.last_raw_update_time < 0.5 and 
                self.raw_message_counter % 5 != 0):
                return
            
            self.last_raw_update_time = current_time
            
            timestamp = datetime.now().strftime("%H:%M:%S.%f")[:-3]
            
            if isinstance(message, (dict, list)):
                try:
                    message_str = json.dumps(message, indent=2, ensure_ascii=False)
                except:
                    message_str = str(message)
            else:
                message_str = str(message)
            
            max_message_length = 5000
            if len(message_str) > max_message_length:
                message_str = message_str[:max_message_length] + f"\n... [Message truncated, original length: {len(message_str)}]"
            
            formatted_message = f"[{timestamp}]\n{message_str}\n{'='*80}\n"
            
            self.raw_text.append(formatted_message)
            
            if self.auto_scroll_btn.isChecked():
                scrollbar = self.raw_text.verticalScrollBar()
                scrollbar.setValue(scrollbar.maximum())
            
            self.message_count_label.setText(f"Messages: {self.raw_message_counter}")
            
        except Exception as e:
            print(f"Error appending raw message: {e}")
    
    def toggle_raw_updates(self, checked):
        """Pause/resume raw data updates"""
        if checked:
            self.pause_btn.setText("Resume Updates")
            self.statusBar().showMessage("Raw data updates paused", 3000)
        else:
            self.pause_btn.setText("Pause Updates")
            self.statusBar().showMessage("Raw data updates resumed", 3000)
    
    def on_instrument_activated(self, index):
        """Handle user selecting an item from the combo dropdown"""
        if index >= 0:
            key = self.instrument_combo.itemData(index)
            name = self.instrument_combo.itemText(index)
            self._apply_instrument_switch(name, key)

    def on_completer_activated(self, text):
        """Handle user selecting an item from the completer popup"""
        for i in range(self.instrument_combo.count()):
            if self.instrument_combo.itemText(i) == text:
                self.instrument_combo.setCurrentIndex(i)
                self.on_instrument_activated(i)
                return
        self.on_instrument_changed(text)

    def on_search_entered(self):
        """Handle Enter key pressed in the instrument search bar"""
        text = self.instrument_combo.currentText().strip()
        if text:
            self.on_instrument_changed(text)

    def _apply_instrument_switch(self, friendly_name, key):
        """Switch active instrument and update views"""
        if not key:
            return
        self.selected_instrument = key
        self.update_depth_view(key)
        if key in self.feed_data:
            self.update_detail_view(key, self.feed_data[key])
        if hasattr(self, 'chart_widget') and self.chart_widget:
            self.chart_widget.set_instrument(friendly_name, key)

    def on_instrument_changed(self, friendly_name):
        """Handle instrument selection change with fast index lookup"""
        if not friendly_name:
            return
        friendly_name = friendly_name.strip()
        
        key = None
        # 1. Check by current item data
        idx = self.instrument_combo.currentIndex()
        if idx >= 0 and self.instrument_combo.itemText(idx).lower() == friendly_name.lower():
            key = self.instrument_combo.itemData(idx)
            friendly_name = self.instrument_combo.itemText(idx)
        
        # 2. Search among present items in combo
        if not key:
            for i in range(self.instrument_combo.count()):
                if self.instrument_combo.itemText(i).lower() == friendly_name.lower():
                    key = self.instrument_combo.itemData(i)
                    friendly_name = self.instrument_combo.itemText(i)
                    break
        
        # 3. Direct match in INSTRUMENTS_CONFIG
        if not key:
            if friendly_name in INSTRUMENTS_CONFIG:
                key = friendly_name
                friendly_name = INSTRUMENTS_CONFIG[friendly_name]
            else:
                for k, name in INSTRUMENTS_CONFIG.items():
                    if name.lower() == friendly_name.lower() or k.lower() == friendly_name.lower():
                        key = k
                        friendly_name = name
                        break
                    
        # 4. Fuzzy / prefix search in INSTRUMENTS_CONFIG
        if not key:
            clean_search = re.sub(r'[^a-zA-Z0-9]', '', friendly_name).lower()
            if clean_search:
                for k, name in INSTRUMENTS_CONFIG.items():
                    clean_name = re.sub(r'[^a-zA-Z0-9]', '', name).lower()
                    clean_key = re.sub(r'[^a-zA-Z0-9]', '', k).lower()
                    if clean_name.startswith(clean_search) or clean_search in clean_name or clean_search in clean_key:
                        key = k
                        friendly_name = name
                        break
        
        if key:
            self._apply_instrument_switch(friendly_name, key)
    
    def on_overview_selection(self):
        """Handle selection in overview table"""
        selected_items = self.overview_table.selectedItems()
        if selected_items:
            row = selected_items[0].row()
            instrument_name = self.overview_table.item(row, 0).text()
            index = self.instrument_combo.findText(instrument_name)
            if index >= 0:
                self.instrument_combo.setCurrentIndex(index)
                self.on_instrument_activated(index)
    
    def toggle_connection(self):
        """Toggle WebSocket connection"""
        if self.is_connected:
            self.api_feed.stop()
            self.update_connection_status("disconnected", "Disconnected by user")
        else:
            self.api_feed.reconnect()


    def on_historical_updation_started(self):
        """Disconnect live API and pause all other background software resources during historical data updation"""
        self.logger.info("Historical Data Updation started: Disconnecting live API and pausing other software resources.")
        self.pause_all_other_resources_for_historical()

    def on_historical_updation_finished(self):
        """Restore live API and resume other background software resources after historical data updation completes"""
        self.logger.info("Historical Data Updation finished: Restoring live API and resuming software resources.")
        self.resume_all_other_resources_after_historical()

    def pause_all_other_resources_for_historical(self):
        """Disconnect live WebSocket feed and suspend background pollers to prioritize historical data download speed"""
        self._was_feed_connected_before_historical = getattr(self, 'is_connected', False)
        
        # 1. Disconnect WebSocket API feed completely
        if hasattr(self, 'api_feed') and self.api_feed:
            try:
                self.api_feed.stop()
            except Exception as e:
                self.logger.error(f"Error stopping api_feed: {e}")
        
        # 2. Update status label & badge
        self.update_connection_status("paused", "API Disconnected (Dedicated to Historical Data Updation)")
        
        # 3. Pause periodic UI timer
        if hasattr(self, 'update_timer') and self.update_timer.isActive():
            self.update_timer.stop()
            
        # 4. Pause Chart timer if loaded
        if hasattr(self, 'chart_widget') and self.chart_widget:
            try:
                if hasattr(self.chart_widget, 'live_chart') and hasattr(self.chart_widget.live_chart, 'update_timer'):
                    if self.chart_widget.live_chart.update_timer and self.chart_widget.live_chart.update_timer.isActive():
                        self.chart_widget.live_chart.update_timer.stop()
            except Exception:
                pass
                
        # 5. Pause Instruments script runner if active
        if hasattr(self, 'instruments_wrapper') and self.instruments_wrapper:
            try:
                if hasattr(self.instruments_wrapper, 'instruments_window'):
                    inst_win = self.instruments_wrapper.instruments_window
                    if hasattr(inst_win, 'timer') and inst_win.timer.isActive():
                        inst_win.timer.stop()
                    if hasattr(inst_win, 'script_runner') and inst_win.script_runner.isRunning():
                        inst_win.stop_script()
            except Exception:
                pass
                
        self.statusBar().showMessage("⚡ Historical Data Updation active: Live API and other software resources disconnected for maximum speed.", 8000)

    def resume_all_other_resources_after_historical(self):
        """Reconnect live WebSocket feed and resume software resources after historical data updation"""
        # 1. Restart periodic UI timer
        if hasattr(self, 'update_timer') and not self.update_timer.isActive():
            self.update_timer.start(1000)
            
        # 2. Resume Chart timer if loaded
        if hasattr(self, 'chart_widget') and self.chart_widget:
            try:
                if hasattr(self.chart_widget, 'live_chart') and hasattr(self.chart_widget.live_chart, 'update_timer'):
                    if self.chart_widget.live_chart.update_timer and not self.chart_widget.live_chart.update_timer.isActive():
                        self.chart_widget.live_chart.update_timer.start(1000)
            except Exception:
                pass
                
        # 3. Reconnect WebSocket API feed if it was previously active or by default
        if getattr(self, '_was_feed_connected_before_historical', True):
            if hasattr(self, 'api_feed') and self.api_feed:
                try:
                    self.api_feed.reconnect()
                except Exception as e:
                    self.logger.error(f"Error reconnecting api_feed: {e}")
                    
        self.statusBar().showMessage("Historical data updation completed. Live market feed and software resources restored.", 5000)
    
    def on_instruments_file_updated(self):
        """Handle new/updated INSTRUMENTS.csv: reload configs, update tabs, dropdowns, and live feed"""
        self.logger.info("INSTRUMENTS.csv updated! Reloading configuration across application...")
        
        # 1. Reload instruments from CSV in upstox.fetch
        new_config = reload_instruments_config()
        if not new_config:
            self.statusBar().showMessage("INSTRUMENTS.csv is empty or not found.", 5000)
            return
            
        # 2. Update default selection (first 50)
        select_instruments()
        selected_dict = get_selected_instruments()
        selected_keys = list(selected_dict.keys())
        
        # 3. Update the Instrument Selection tab
        if hasattr(self, 'selection_tab') and self.selection_tab:
            self.selection_tab.reload_instruments()
            
        # 4. Update the search bar combo box and completer
        if hasattr(self, 'instrument_combo'):
            self.instrument_combo.blockSignals(True)
            self.instrument_combo.clear()
            for key, name in selected_dict.items():
                self.instrument_combo.addItem(name, key)
            
            completer = QCompleter(self.instrument_combo.model(), self)
            completer.setCaseSensitivity(Qt.CaseInsensitive)
            completer.setFilterMode(Qt.MatchContains)
            completer.setCompletionMode(QCompleter.PopupCompletion)
            self.instrument_combo.setCompleter(completer)
            self.instrument_combo.blockSignals(False)
            
            if selected_keys:
                self.instrument_combo.setCurrentIndex(0)
                self.selected_instrument = selected_keys[0]
                first_name = selected_dict.get(selected_keys[0], selected_keys[0])
                self.update_depth_view(self.selected_instrument)
                if self.selected_instrument in self.feed_data:
                    self.update_detail_view(self.selected_instrument, self.feed_data[self.selected_instrument])
                if hasattr(self, 'chart_widget') and self.chart_widget:
                    self.chart_widget.set_instrument(first_name, self.selected_instrument)
                    
        # 5. Update instrument count label
        if hasattr(self, 'instrument_count_label'):
            self.instrument_count_label.setText(f"Instruments: {len(selected_keys)}")
            
        # 6. Update the UPDATE DATA tab (HistoricalDataUpdater)
        if hasattr(self, 'historical_updater') and self.historical_updater:
            try:
                self.historical_updater.load_instruments()
            except Exception as e:
                self.logger.error(f"Error refreshing historical updater instruments: {e}")
                
        # 7. Update Charts tab available instruments
        if hasattr(self, 'chart_widget') and self.chart_widget:
            try:
                self.chart_widget.reload_instruments()
            except Exception as e:
                self.logger.error(f"Error refreshing chart instruments: {e}")
                
        # 8. Reset overview table for clean population with new feeds
        if hasattr(self, 'overview_table'):
            self.overview_table.setRowCount(0)
            
        # 9. Update running WebSocket feed subscription dynamically
        if hasattr(self, 'api_feed') and self.api_feed:
            try:
                self.api_feed.update_selected_instruments(selected_keys)
            except Exception as e:
                self.logger.error(f"Error updating API feed instruments: {e}")
                
        self.statusBar().showMessage(
            f"Successfully updated! Loaded {len(new_config)} total instruments ({len(selected_keys)} active in feed).", 
            8000
        )
    
    def refresh_all_data(self):
        """Refresh all displayed data and reload instruments"""
        self.on_instruments_file_updated()
        if self.feed_data:
            self.process_feed_update(self.feed_data)
        self.statusBar().showMessage("Data and instruments refreshed", 3000)
    
    def periodic_update(self):
        """Periodic UI update"""
        try:
            if not self.feed_data:
                self.timestamp_label.setText("Waiting for data...")
            
            if hasattr(self, 'raw_text'):
                doc = self.raw_text.document()
                if doc.blockCount() > 300:
                    cursor = self.raw_text.textCursor()
                    cursor.movePosition(cursor.Start)
                    cursor.movePosition(cursor.Down, cursor.KeepAnchor, doc.blockCount() - 300)
                    cursor.removeSelectedText()
                    cursor.movePosition(cursor.End)
                    self.raw_text.setTextCursor(cursor)
        except Exception as e:
            print(f"Error in periodic update: {e}")
    
    def show_error(self, error_message):
        """Log error to System Logs viewer and status bar silently without disruptive modal popups"""
        self.logger.error(f"Feed Error: {error_message}")
        self.statusBar().showMessage(f"Notice: {str(error_message)[:80]}", 5000)
    
    def on_sidebar_tool_clicked(self, tool_id, tool_name):
        """Handle secondary sidebar tool selection"""
        self.logger.info(f"Secondary sidebar tool selected: {tool_name} (ID: {tool_id})")
        self.statusBar().showMessage(f"Active Tool: {tool_name} [{tool_id}]", 4000)
    
    def closeEvent(self, event):
        """Handle window close event"""
        reply = QMessageBox.question(
            self, 'Confirm Exit',
            'Are you sure you want to exit?\nAll unsaved data will be saved.',
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No
        )
        
        if reply == QMessageBox.Yes:
            if self.api_feed:
                self.api_feed.force_save_all()
                self.api_feed.stop()
            
            # Clean up open subapplication pages from secondary sidebar
            if hasattr(self, 'secondary_sidebar') and hasattr(self.secondary_sidebar, 'open_pages'):
                for page in self.secondary_sidebar.open_pages.values():
                    try:
                        page.close()
                    except:
                        pass
            
            # Clean up chart resources
            if hasattr(self, 'chart_widget'):
                try:
                    live_chart = self.chart_widget.get_live_chart()
                    if hasattr(live_chart, 'closeEvent'):
                        live_chart.closeEvent(event)
                    historical_chart = self.chart_widget.get_historical_chart()
                    if hasattr(historical_chart, 'web'):
                        historical_chart.web = None
                except:
                    pass
            
            # Clean up Instruments UI resources
            if hasattr(self, 'instruments_wrapper'):
                try:
                    if hasattr(self.instruments_wrapper, 'instruments_window'):
                        if hasattr(self.instruments_wrapper.instruments_window, 'timer'):
                            self.instruments_wrapper.instruments_window.timer.stop()
                        if hasattr(self.instruments_wrapper.instruments_window, 'script_runner'):
                            self.instruments_wrapper.instruments_window.stop_script()
                except:
                    pass
            
            event.accept()
        else:
            event.ignore()


def main():
    from PyQt5.QtCore import QCoreApplication
    QCoreApplication.setAttribute(Qt.AA_ShareOpenGLContexts)
    app = QApplication(sys.argv)
    app.setStyle('Fusion')
    
    font = QFont("Segoe UI", 9)
    app.setFont(font)
    
    window = MarketFeedUI()
    window.show()
    
    sys.exit(app.exec_())



if __name__ == "__main__":
    main()







