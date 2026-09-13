# APPLICATION/NEWSUI.py

import sys
import os
import json
from datetime import datetime
from pathlib import Path
from PyQt5.QtWidgets import (QApplication, QMainWindow, QWidget, QVBoxLayout, 
                             QHBoxLayout, QPushButton, QTableWidget, QTableWidgetItem,
                             QLabel, QTabWidget, QTextEdit, QTreeWidget, QTreeWidgetItem,
                             QProgressBar, QMessageBox, QSplitter, QGroupBox, QComboBox,
                             QLineEdit, QHeaderView, QFileDialog)
from PyQt5.QtCore import Qt, QThread, pyqtSignal, QTimer
from PyQt5.QtGui import QFont, QColor, QBrush, QTextCursor

# ==========================================
# Fix Windows console encoding issues
# ==========================================
if sys.platform == 'win32':
    import io
    try:
        if hasattr(sys.stdout, 'buffer') and sys.stdout.buffer is not None and not isinstance(sys.stdout, io.TextIOWrapper):
            sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')
        if hasattr(sys.stderr, 'buffer') and sys.stderr.buffer is not None and not isinstance(sys.stderr, io.TextIOWrapper):
            sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding='utf-8', errors='replace')
    except Exception:
        pass

# ==========================================
# PROJECT PATHS
# ==========================================
PROJECT_ROOT = Path(__file__).resolve().parent.parent

# Support both:
# DATA_MEARGE
# DATA MEARGE
possible_paths = [
    PROJECT_ROOT / "DATA_MEARGE",
    PROJECT_ROOT / "DATA MEARGE"
]

DATA_MEARGE_PATH = None

for p in possible_paths:
    if p.exists():
        DATA_MEARGE_PATH = p
        break

if DATA_MEARGE_PATH is None:
    raise FileNotFoundError(
        f"""
Could not find backend folder.

Expected one of:

{PROJECT_ROOT / 'DATA_MEARGE'}

or

{PROJECT_ROOT / 'DATA MEARGE'}
"""
    )

# ==========================================
# IMPORT NEWS.PY DIRECTLY
# ==========================================
import importlib.util

NEWS_FILE = DATA_MEARGE_PATH / "NEWS.py"

if not NEWS_FILE.exists():
    raise FileNotFoundError(
        f"NEWS.py not found:\n{NEWS_FILE}"
    )

spec = importlib.util.spec_from_file_location(
    "NEWS",
    str(NEWS_FILE)
)

NEWS = importlib.util.module_from_spec(spec)

try:
    spec.loader.exec_module(NEWS)
    # Use ASCII characters to avoid encoding issues
    print(f"[OK] NEWS loaded from: {NEWS_FILE}")
except Exception as e:
    raise RuntimeError(
        f"""
Failed loading NEWS.py

File:
{NEWS_FILE}

Error:
{e}
"""
    )

# ==========================================
# LOAD ENV
# ==========================================
from dotenv import load_dotenv

env_file = None
for candidate in [
    PROJECT_ROOT / "config" / ".env",
    DATA_MEARGE_PATH / ".env",
    PROJECT_ROOT / ".env"
]:
    if candidate.exists():
        env_file = candidate
        break

if env_file and env_file.exists():
    load_dotenv(env_file)
    print(f"[OK] Loaded env: {env_file}")
else:
    print("[WARN] .env file not found")

class DataFetcherThread(QThread):
    """Thread for fetching data without freezing UI"""
    progress_update = pyqtSignal(int, str)
    data_fetched = pyqtSignal(dict)
    error_occurred = pyqtSignal(str)
    
    def __init__(self, fetch_type, params=None):
        super().__init__()
        self.fetch_type = fetch_type
        self.params = params or {}
        
    def run(self):
        try:
            if self.fetch_type == 'symbols':
                self.fetch_symbols()
            elif self.fetch_type == 'commodity_prices':
                self.fetch_commodity_prices()
            elif self.fetch_type == 'load_local':
                self.load_local_data()
        except Exception as e:
            self.error_occurred.emit(str(e))
    
    def fetch_symbols(self):
        self.progress_update.emit(10, "Fetching symbol lists...")
        folder = NEWS.get_today_folder()
        
        for name, endpoint in NEWS.SYMBOL_ENDPOINTS.items():
            self.progress_update.emit(30, f"Fetching {name}...")
            data = NEWS.fetch_all_pages(endpoint)
            if data:
                NEWS.save_json(data, os.path.join(folder, f'{name}.json'))
                if name == 'international_stock_symbols':
                    indian = NEWS.filter_indian_symbols(data)
                    if indian:
                        NEWS.save_json(indian, os.path.join(folder, 'indian_stock_symbols.json'))
        
        self.progress_update.emit(100, "Symbol fetch complete!")
        self.data_fetched.emit({'type': 'symbols', 'folder': folder})
    
    def fetch_commodity_prices(self):
        self.progress_update.emit(10, "Fetching commodity prices...")
        folder = NEWS.get_today_folder()
        
        comm_path = os.path.join(folder, 'commodity_symbols.json')
        if not os.path.exists(comm_path):
            self.error_occurred.emit("Commodity symbols not found. Fetch symbols first!")
            return
        
        with open(comm_path, 'r', encoding='utf-8') as f:
            commodities = json.load(f)
        
        prices_dir = os.path.join(folder, 'commodity_prices')
        os.makedirs(prices_dir, exist_ok=True)
        
        total = len(commodities)
        for idx, comm in enumerate(commodities):
            sym = comm.get('trading_symbol', '')
            if not sym:
                continue
            
            progress = int((idx / total) * 100)
            self.progress_update.emit(progress, f"Fetching {sym} ({idx+1}/{total})...")
            
            data = NEWS.fetch_data(NEWS.PRICE_ENDPOINTS['commodity_prices'], 
                                   params={'identifier': sym})
            if data:
                NEWS.save_json(data, os.path.join(prices_dir, f'{sym}.json'))
            
            self.msleep(300)  # Small delay to avoid rate limiting
        
        self.progress_update.emit(100, "Commodity prices fetch complete!")
        self.data_fetched.emit({'type': 'commodity', 'folder': folder})
    
    def load_local_data(self):
        """Load data from local JSON files"""
        self.progress_update.emit(20, "Loading local data...")
        folder = self.params.get('folder', NEWS.get_today_folder())
        
        data = {}
        
        # Load symbol files
        for name in NEWS.SYMBOL_ENDPOINTS.keys():
            file_path = os.path.join(folder, f'{name}.json')
            if os.path.exists(file_path):
                with open(file_path, 'r', encoding='utf-8') as f:
                    data[name] = json.load(f)
        
        # Load Indian symbols
        indian_path = os.path.join(folder, 'indian_stock_symbols.json')
        if os.path.exists(indian_path):
            with open(indian_path, 'r', encoding='utf-8') as f:
                data['indian_stock_symbols'] = json.load(f)
        
        # Load commodity prices
        prices_dir = os.path.join(folder, 'commodity_prices')
        if os.path.exists(prices_dir):
            data['commodity_prices'] = {}
            for filename in os.listdir(prices_dir):
                if filename.endswith('.json'):
                    sym = filename.replace('.json', '')
                    with open(os.path.join(prices_dir, filename), 'r', encoding='utf-8') as f:
                        data['commodity_prices'][sym] = json.load(f)
        
        self.progress_update.emit(100, "Data loaded!")
        self.data_fetched.emit({'type': 'loaded', 'data': data, 'folder': folder})


class NewsUI(QMainWindow):
    def __init__(self):
        super().__init__()
        self.current_data = {}
        self.fetcher_thread = None
        self.all_symbols = []  # Initialize empty list
        self.init_ui()
        
    def init_ui(self):
        """Initialize the user interface"""
        self.setWindowTitle("Financial Data Manager - News & Symbols")
        self.setGeometry(100, 100, 1400, 800)
        
        # Set application style
        self.setStyleSheet("""
            QMainWindow {
                background-color: #f5f5f5;
            }
            QTabWidget::pane {
                border: 1px solid #ccc;
                background-color: white;
            }
            QTabBar::tab {
                background-color: #e0e0e0;
                padding: 8px 16px;
                margin-right: 2px;
            }
            QTabBar::tab:selected {
                background-color: #4CAF50;
                color: white;
            }
            QPushButton {
                background-color: #4CAF50;
                color: white;
                border: none;
                padding: 8px 16px;
                font-size: 12px;
                border-radius: 4px;
            }
            QPushButton:hover {
                background-color: #45a049;
            }
            QPushButton:pressed {
                background-color: #3d8b40;
            }
            QPushButton:disabled {
                background-color: #cccccc;
            }
            QTableWidget {
                background-color: white;
                alternate-background-color: #f9f9f9;
                gridline-color: #ddd;
            }
            QHeaderView::section {
                background-color: #4CAF50;
                color: white;
                padding: 5px;
                border: none;
            }
            QProgressBar {
                border: 1px solid #ccc;
                border-radius: 3px;
                text-align: center;
            }
            QProgressBar::chunk {
                background-color: #4CAF50;
                border-radius: 3px;
            }
        """)
        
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
        
        # Data folder info
        self.folder_label = QLabel(f"Data Folder: {NEWS.NEWS_DIR}")
        self.folder_label.setStyleSheet("color: #666; font-size: 10px;")
        layout.addWidget(self.folder_label)
        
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
        
        # API tier info
        tier_info = QTextEdit()
        tier_info.setReadOnly(True)
        tier_info.setMaximumHeight(150)
        tier_info.setStyleSheet("background-color: #f0f0f0;")
        
        # Get tier info from backend
        try:
            from io import StringIO
            import contextlib
            
            f = StringIO()
            with contextlib.redirect_stdout(f):
                NEWS.print_tier_summary()
            tier_info.setText(f.getvalue())
        except Exception as e:
            tier_info.setText(f"Unable to load tier information: {str(e)}")
        
        layout.addWidget(tier_info)
        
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
        """Handle errors cleanly without modal popup"""
        self.progress_bar.setVisible(False)
        self.add_log(f"ERROR: {error_msg}")
        self.statusBar().showMessage(f"Error: {error_msg[:80]}", 5000)
    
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
                for item in stock_data[:500]:  # Limit to 500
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
        
        # Store for filtering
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
            # Apply type filter
            if symbol_type == "Indian Stocks (NSE/BSE)" and symbol['type'] != "Indian Stock":
                continue
            elif symbol_type == "International Stocks" and symbol['type'] != "Stock":
                continue
            elif symbol_type == "Commodities" and symbol['type'] != "Commodity":
                continue
            
            # Apply search filter
            if search_text:
                if (search_text in symbol['symbol'].lower() or 
                    search_text in symbol['name'].lower()):
                    filtered.append(symbol)
            else:
                filtered.append(symbol)
        
        # Update table
        self.symbols_table.setUpdatesEnabled(False)
        self.symbols_table.setSortingEnabled(False)
        self.symbols_table.setRowCount(len(filtered))
        for row, symbol in enumerate(filtered):
            self.symbols_table.setItem(row, 0, QTableWidgetItem(symbol['symbol']))
            self.symbols_table.setItem(row, 1, QTableWidgetItem(symbol['name'][:100]))
            self.symbols_table.setItem(row, 2, QTableWidgetItem(symbol['exchange']))
            self.symbols_table.setItem(row, 3, QTableWidgetItem(symbol['type']))
        
        # Adjust column widths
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
        
        # Display in table
        if isinstance(data, list) and len(data) > 0:
            first_item = data[0] if data else {}
            columns = list(first_item.keys())
            
            self.commodity_table.setColumnCount(len(columns))
            self.commodity_table.setHorizontalHeaderLabels(columns)
            
            self.commodity_table.setRowCount(min(len(data), 100))  # Limit to 100 rows
            
            for row, item in enumerate(data[:100]):
                for col, key in enumerate(columns):
                    value = item.get(key, '')
                    self.commodity_table.setItem(row, col, QTableWidgetItem(str(value)))
            
            self.commodity_table.resizeColumnsToContents()
        
        # Display raw JSON
        self.commodity_raw.setText(json.dumps(data, indent=2, default=str))
    
    def display_summary(self):
        """Display summary of loaded data"""
        summary = []
        summary.append("=" * 60)
        summary.append("DATA SUMMARY")
        summary.append("=" * 60)
        summary.append(f"\nData Directory: {NEWS.NEWS_DIR}")
        summary.append(f"Date: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n")
        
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
        # Auto-scroll to bottom
        self.log_text.moveCursor(QTextCursor.End)
    
    def clear_log(self):
        """Clear the log text"""
        self.log_text.clear()
        self.add_log("Log cleared")


def main():
    app = QApplication(sys.argv)
    app.setStyle('Fusion')
    
    window = NewsUI()
    window.show()
    
    sys.exit(app.exec_())


if __name__ == '__main__':
    main()