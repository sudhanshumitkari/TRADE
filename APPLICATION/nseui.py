"""
nseui.py - PyQt5 UI for NSE Data Fetcher & Manager
Provides a comprehensive GUI for the Dhan Fetcher backend with:
- Token management & authentication
- Stock/Index data fetching
- Timeframe generation
- Progress monitoring
- Settings configuration
"""

import sys
import os
import json
import threading
import queue
import subprocess
import time
import signal
from datetime import datetime, timedelta
from pathlib import Path

from PyQt5.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QPushButton, QLabel, QLineEdit, QTextEdit, QProgressBar,
    QComboBox, QSpinBox, QDoubleSpinBox, QCheckBox, QGroupBox,
    QTabWidget, QFileDialog, QMessageBox, QSplitter, QFrame,
    QGridLayout, QDateEdit, QTableWidget, QTableWidgetItem, QHeaderView,
    QSystemTrayIcon, QMenu, QAction, QStyle, QDialog, QDialogButtonBox,
    QFormLayout, QListWidget, QListWidgetItem, QRadioButton, QButtonGroup,
    QScrollArea, QToolBar
)
from PyQt5.QtCore import (
    Qt, QThread, pyqtSignal, pyqtSlot, QTimer, QDate, QSettings,
    QProcess, QUrl, QSize
)
from PyQt5.QtGui import (
    QFont, QIcon, QTextCursor, QColor, QPalette, QPixmap,
    QTextCharFormat, QSyntaxHighlighter, QKeySequence
)


# ==============================
# Custom Widgets
# ==============================

class LogHighlighter(QSyntaxHighlighter):
    """Syntax highlighter for log output"""
    
    def __init__(self, parent=None):
        super().__init__(parent)
        self._formats = {}
        
        # Error format (red)
        fmt_error = QTextCharFormat()
        fmt_error.setForeground(QColor("#FF4444"))
        fmt_error.setFontWeight(QFont.Bold)
        self._formats['error'] = (['ERROR', 'CRITICAL', 'FATAL', 'FAILED'], fmt_error)
        
        # Warning format (orange)
        fmt_warning = QTextCharFormat()
        fmt_warning.setForeground(QColor("#FFA500"))
        self._formats['warning'] = (['WARNING', 'WARN', 'RETRY'], fmt_warning)
        
        # Success format (green)
        fmt_success = QTextCharFormat()
        fmt_success.setForeground(QColor("#44FF44"))
        self._formats['success'] = (['OK', 'SUCCESS', 'SAVED', 'COMPLETED', '✅'], fmt_success)
        
        # Info format (cyan)
        fmt_info = QTextCharFormat()
        fmt_info.setForeground(QColor("#44CCFF"))
        self._formats['info'] = (['INFO', 'RESUME', 'PHASE', 'GENERATED', 'FETCH'], fmt_info)

    def highlightBlock(self, text):
        for format_name, (patterns, char_format) in self._formats.items():
            for pattern in patterns:
                index = text.upper().find(pattern)
                while index >= 0:
                    length = len(pattern)
                    self.setFormat(index, length, char_format)
                    index = text.upper().find(pattern, index + length)


class ProgressWidget(QWidget):
    """Custom progress widget with detailed status"""
    
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setup_ui()
        
    def setup_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        
        # Main progress bar
        self.main_progress = QProgressBar()
        self.main_progress.setMinimum(0)
        self.main_progress.setMaximum(100)
        self.main_progress.setTextVisible(True)
        layout.addWidget(self.main_progress)
        
        # Status label
        self.status_label = QLabel("Ready")
        self.status_label.setStyleSheet("color: #888; font-size: 11px;")
        layout.addWidget(self.status_label)
        
        # Sub-task progress
        self.sub_progress = QProgressBar()
        self.sub_progress.setMinimum(0)
        self.sub_progress.setMaximum(100)
        self.sub_progress.setTextVisible(True)
        self.sub_progress.setMaximumHeight(15)
        self.sub_progress.setVisible(False)
        layout.addWidget(self.sub_progress)
        
        # Time elapsed
        self.time_label = QLabel("")
        self.time_label.setStyleSheet("color: #888; font-size: 10px;")
        layout.addWidget(self.time_label)
    
    def update_main(self, value, text=""):
        self.main_progress.setValue(value)
        if text:
            self.status_label.setText(text)
    
    def update_sub(self, value, text=""):
        self.sub_progress.setVisible(True)
        self.sub_progress.setValue(value)
        if text:
            self.status_label.setText(text)
    
    def hide_sub(self):
        self.sub_progress.setVisible(False)
    
    def reset(self):
        self.main_progress.setValue(0)
        self.status_label.setText("Ready")
        self.sub_progress.setVisible(False)
        self.time_label.setText("")


# ==============================
# Worker Threads
# ==============================

class ScriptWorker(QThread):
    """Worker thread to run backend scripts"""
    
    output_received = pyqtSignal(str)
    progress_update = pyqtSignal(int, str)
    sub_progress_update = pyqtSignal(int, str)
    finished = pyqtSignal(int, str)
    error_occurred = pyqtSignal(str)
    
    def __init__(self, script_path, args=None):
        super().__init__()
        self.script_path = script_path
        self.args = args or []
        self.process = None
        self._is_running = False
        
    def run(self):
        self._is_running = True
        
        try:
            # Build command
            cmd = [sys.executable, self.script_path] + self.args
            
            # Create process with CREATE_NO_WINDOW flag on Windows to hide console
            if sys.platform == "win32":
                startupinfo = subprocess.STARTUPINFO()
                startupinfo.dwFlags |= subprocess.STARTF_USESHOWWINDOW
                startupinfo.wShowWindow = subprocess.SW_HIDE
                self.process = subprocess.Popen(
                    cmd,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.STDOUT,
                    text=True,
                    bufsize=1,
                    universal_newlines=True,
                    startupinfo=startupinfo
                )
            else:
                self.process = subprocess.Popen(
                    cmd,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.STDOUT,
                    text=True,
                    bufsize=1,
                    universal_newlines=True
                )
            
            for line in self.process.stdout:
                if not self._is_running:
                    break
                    
                line = line.strip()
                if line:
                    self.output_received.emit(line)
                    self._parse_progress(line)
            
            self.process.wait()
            return_code = self.process.returncode
            
            if return_code == 0:
                self.finished.emit(return_code, "Process completed successfully")
            else:
                self.finished.emit(return_code, f"Process failed with code {return_code}")
                
        except Exception as e:
            self.error_occurred.emit(str(e))
        finally:
            self._is_running = False
    
    def stop(self):
        self._is_running = False
        if self.process:
            self.process.terminate()
            # Give it a moment to terminate
            time.sleep(1)
            if self.process.poll() is None:
                self.process.kill()
    
    def _parse_progress(self, line):
        """Parse output lines for progress information"""
        # Parse completion counts from Phase 1
        if "Completed" in line and "/" in line:
            try:
                import re
                match = re.search(r'Completed\s+(\d+)/(\d+)', line)
                if match:
                    completed = int(match.group(1))
                    total = int(match.group(2))
                    pct = int(completed / total * 100) if total > 0 else 0
                    self.progress_update.emit(pct, line)
            except:
                pass
        
        # Parse Phase 2 progress
        if "Phase 2:" in line and "/" in line:
            try:
                import re
                match = re.search(r'(\d+)/(\d+)', line)
                if match:
                    completed = int(match.group(1))
                    total = int(match.group(2))
                    pct = int(completed / total * 100) if total > 0 else 0
                    self.sub_progress_update.emit(pct, line)
            except:
                pass


class BackendRunner:
    """Manages backend script execution"""
    
    def __init__(self, backend_path):
        self.backend_path = backend_path
        self.current_worker = None
        self.output_queue = queue.Queue()
        
    def run_fetch(self, args_dict):
        """Run fetch operation with given arguments"""
        args = []
        
        # Map UI settings to command line arguments (matches dhan_fetcher_incremental.py)
        arg_map = {
            'token': '--token',
            'token_file': '--token-file',
            'client_id': '--client-id',
            'csv_file': '--csv',
            'nifty_csv': '--nifty-csv',
            'base_dir': '--base-dir',
            'start_date': '--start',
            'end_date': '--end',
            'max_symbols': '--max-symbols',
            'fetch_workers': '--fetch-workers',
            'target_rps': '--target-rps',
            'max_retries': '--max-retries',
            'verbose': '--verbose',
            'symbol': '--symbol',
            'stale_days': '--stale-days',
            'instruments_cache_days': '--instruments-cache-days',
            'auth_grace_mins': '--auth-grace-mins',
            'chunk_sleep': '--chunk-sleep',
            'min_sleep': '--min-sleep',
            'max_sleep': '--max-sleep',
        }
        
        for key, arg in arg_map.items():
            if key in args_dict and args_dict[key] is not None:
                if isinstance(args_dict[key], bool):
                    if args_dict[key]:
                        args.append(arg)
                else:
                    args.extend([arg, str(args_dict[key])])
        
        # Add flags
        if args_dict.get('dry_run'):
            args.append('--dry-run')
        if args_dict.get('single_line_progress'):
            args.append('--single-line-progress')
        if args_dict.get('skip_indices'):
            args.append('--skip-indices')
        if args_dict.get('rebuild_derived'):
            args.append('--rebuild-derived')
        if args_dict.get('prune_no_5'):
            args.append('--prune-no-5')
        if args_dict.get('update_stale_only'):
            args.append('--update-stale-only')
        if args_dict.get('no_auto_refresh'):
            args.append('--no-auto-refresh')
        
        self.current_worker = ScriptWorker(self.backend_path, args)
        return self.current_worker
    
    def stop_current(self):
        if self.current_worker:
            self.current_worker.stop()


# ==============================
# Settings Manager
# ==============================

class SettingsManager:
    """Manage application settings persistence"""
    
    def __init__(self, org_name="NSEFetcher", app_name="NSE Data Manager"):
        self.settings = QSettings(org_name, app_name)
        
        # Get project root - go up from script location
        script_dir = os.path.dirname(os.path.abspath(__file__))
        # Use the correct folder name (DATA MERGE instead of DATA MEARGE)
        project_root = os.path.dirname(script_dir)
        
        self.defaults = {
            'backend_path': os.path.join(project_root, 'DATA MEARGE\\nse.py'),
            'token': '',
            'token_file': os.path.join(project_root, 'config', 'token.txt'),
            'client_id': '',
            'csv_file': os.path.join(project_root, 'INSTRUMENTS\\instruments_compact.csv'),
            'nifty_csv': os.path.join(project_root, 'INSTRUMENTS\\nifty1000.csv'),
            'base_dir': os.path.join(os.getenv("DATA_DIR", r"D:\DATA"), 'stocks'),
            'start_date': '2020-01-01',
            'end_date': datetime.now().strftime('%Y-%m-%d'),
            'max_symbols': 0,
            'fetch_workers': 3,
            'target_rps': 5.0,
            'max_retries': 10,
            'stale_days': 0,
            'instruments_cache_days': 1,
            'auth_grace_mins': 5,
            'theme': 'dark',
            'auto_scroll': True,
            'show_system_tray': True,
            'minimize_to_tray': False,
        }
    
    def get(self, key, default=None):
        value = self.settings.value(key, self.defaults.get(key, default))
        
        # Handle boolean conversion for known boolean keys
        boolean_keys = ['auto_scroll', 'show_system_tray', 'minimize_to_tray']
        
        if key in boolean_keys:
            if isinstance(value, bool):
                return value
            elif isinstance(value, str):
                return value.lower() in ['true', '1', 'yes', 'on']
            elif isinstance(value, int):
                return bool(value)
        
        # Handle integer conversion
        if key in ['max_symbols', 'fetch_workers', 'max_retries', 'stale_days', 
                   'instruments_cache_days', 'auth_grace_mins']:
            try:
                return int(value)
            except (ValueError, TypeError):
                return self.defaults.get(key, default)
        
        # Handle float conversion
        if key in ['target_rps']:
            try:
                return float(value)
            except (ValueError, TypeError):
                return self.defaults.get(key, default)
        
        return value
    
    def set(self, key, value):
        self.settings.setValue(key, value)
    
    def get_all(self):
        result = {}
        for key in self.defaults:
            result[key] = self.get(key)
        return result


# ==============================
# Token Dialog
# ==============================

class TokenDialog(QDialog):
    """Dialog for managing access tokens"""
    
    def __init__(self, parent=None, current_token="", current_token_file="", current_client_id=""):
        super().__init__(parent)
        self.current_token = current_token
        self.current_token_file = current_token_file
        self.current_client_id = current_client_id
        self.setup_ui()
        
    def setup_ui(self):
        self.setWindowTitle("Manage Access Token")
        self.setMinimumWidth(550)
        self.setMinimumHeight(400)
        
        layout = QVBoxLayout(self)
        
        # Instructions
        instructions = QLabel(
            "Enter your Dhan API access token. You can get this from your Dhan trading account settings.\n"
            "The token will be saved to the specified token file."
        )
        instructions.setWordWrap(True)
        instructions.setStyleSheet("color: #888; margin-bottom: 10px;")
        layout.addWidget(instructions)
        
        # Token input
        form = QFormLayout()
        
        self.token_input = QLineEdit(self.current_token)
        self.token_input.setEchoMode(QLineEdit.Password)
        self.token_input.setPlaceholderText("Enter access token...")
        form.addRow("Access Token:", self.token_input)
        
        # Show/hide toggle
        self.show_token = QCheckBox("Show token")
        self.show_token.toggled.connect(self._toggle_token_visibility)
        form.addRow("", self.show_token)
        
        # Token file path
        token_file_layout = QHBoxLayout()
        self.token_file_input = QLineEdit(self.current_token_file or "token.txt")
        self.token_file_input.setPlaceholderText("token.txt")
        token_file_layout.addWidget(self.token_file_input)
        browse_btn = QPushButton("Browse")
        browse_btn.clicked.connect(self._browse_token_file)
        token_file_layout.addWidget(browse_btn)
        form.addRow("Token File:", token_file_layout)
        
        layout.addLayout(form)
        
        # Client ID
        client_layout = QFormLayout()
        self.client_id_input = QLineEdit(self.current_client_id)
        self.client_id_input.setPlaceholderText("Auto-detect from token...")
        client_layout.addRow("Client ID (optional):", self.client_id_input)
        layout.addLayout(client_layout)
        
        # Info about token file location
        info_label = QLabel(
            "💡 Tip: Create a 'config' folder in your project root and place token.txt there.\n"
            "The token can also be set via DHAN_ACCESS_TOKEN environment variable."
        )
        info_label.setWordWrap(True)
        info_label.setStyleSheet("color: #666; font-size: 10px; margin-top: 10px;")
        layout.addWidget(info_label)
        
        # Status
        self.status_label = QLabel("")
        self.status_label.setStyleSheet("color: #888;")
        layout.addWidget(self.status_label)
        
        # Validate button
        self.validate_btn = QPushButton("Validate Token")
        self.validate_btn.clicked.connect(self._validate_token)
        layout.addWidget(self.validate_btn)
        
        # Buttons
        buttons = QDialogButtonBox(
            QDialogButtonBox.Ok | QDialogButtonBox.Cancel
        )
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        
        self._apply_theme()
    
    def _toggle_token_visibility(self, checked):
        self.token_input.setEchoMode(
            QLineEdit.Normal if checked else QLineEdit.Password
        )
    
    def _browse_token_file(self):
        # Ensure config directory exists
        project_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        config_dir = os.path.join(project_root, "config")
        
        file_path, _ = QFileDialog.getOpenFileName(
            self, "Select Token File", config_dir, "Text Files (*.txt);;All Files (*)"
        )
        if file_path:
            self.token_file_input.setText(file_path)
    
    def _validate_token(self):
        """Basic token validation (check JWT structure)"""
        token = self.token_input.text().strip()
        if not token:
            self.status_label.setText("❌ Token is empty")
            self.status_label.setStyleSheet("color: #FF4444;")
            return
        
        # Basic JWT check (3 parts separated by dots)
        parts = token.split('.')
        if len(parts) == 3:
            self.status_label.setText("✅ Token format looks valid (JWT structure detected)")
            self.status_label.setStyleSheet("color: #44FF44;")
        else:
            self.status_label.setText("⚠️ Token doesn't appear to be JWT format (may still work)")
            self.status_label.setStyleSheet("color: #FFA500;")
    
    def get_token(self):
        return self.token_input.text().strip()
    
    def get_token_file(self):
        return self.token_file_input.text().strip()
    
    def get_client_id(self):
        return self.client_id_input.text().strip()
    
    def _apply_theme(self):
        """Apply dark theme styling"""
        self.setStyleSheet("""
            QDialog {
                background-color: #2b2b2b;
                color: #e0e0e0;
            }
            QLabel {
                color: #e0e0e0;
            }
            QLineEdit {
                background-color: #3c3c3c;
                color: #e0e0e0;
                border: 1px solid #555;
                padding: 5px;
                border-radius: 3px;
            }
            QCheckBox {
                color: #e0e0e0;
            }
            QPushButton {
                background-color: #0d7377;
                color: white;
                border: none;
                padding: 8px 15px;
                border-radius: 4px;
                min-width: 80px;
            }
            QPushButton:hover {
                background-color: #14a3a8;
            }
            QDialogButtonBox QPushButton {
                min-width: 60px;
            }
        """)


# ==============================
# Main Window
# ==============================

class MainWindow(QMainWindow):
    """Main application window"""
    
    def __init__(self):
        super().__init__()
        self.settings_manager = SettingsManager()
        self.backend_runner = None
        self.worker = None
        self.start_time = None
        self.timer = QTimer()
        self.timer.timeout.connect(self._update_elapsed_time)
        
        self._init_backend()
        self.setup_ui()
        self._load_settings()
        self._create_system_tray()
        self._update_token_status()
        
    def _init_backend(self):
        """Initialize backend runner"""
        backend_path = self.settings_manager.get('backend_path')
        
        # Search for backend file
        if not os.path.exists(backend_path):
            # Try relative paths
            possible_paths = [
                'nse.py',
                os.path.join(os.path.dirname(__file__), 'nse.py'),
                os.path.join(os.path.dirname(os.path.dirname(__file__)), 'nse.py'),
            ]
            for path in possible_paths:
                if os.path.exists(path):
                    backend_path = path
                    self.settings_manager.set('backend_path', path)
                    break
        
        self.backend_path = backend_path
        self.backend_runner = BackendRunner(backend_path)
    
    def setup_ui(self):
        """Setup the main UI"""
        self.setWindowTitle("NSE Data Manager - Dhan Fetcher")
        self.setMinimumSize(1200, 800)
        
        # Central widget
        central_widget = QWidget()
        self.setCentralWidget(central_widget)
        
        # Main layout
        main_layout = QVBoxLayout(central_widget)
        main_layout.setContentsMargins(10, 10, 10, 10)
        
        # Header
        header = self._create_header()
        main_layout.addWidget(header)
        
        # Tab widget
        self.tab_widget = QTabWidget()
        self.tab_widget.addTab(self._create_control_tab(), "🎮 Control Panel")
        self.tab_widget.addTab(self._create_settings_tab(), "⚙️ Settings")
        self.tab_widget.addTab(self._create_logs_tab(), "📊 Logs")
        self.tab_widget.addTab(self._create_data_viewer_tab(), "📁 Data Viewer")
        main_layout.addWidget(self.tab_widget)
        
        # Status bar
        self.status_bar = self.statusBar()
        self.status_bar.showMessage("Ready")
        
        # Apply theme
        self._apply_theme()
    
    def _create_header(self):
        """Create header widget"""
        header = QFrame()
        header.setFrameStyle(QFrame.StyledPanel)
        header.setMaximumHeight(60)
        
        layout = QHBoxLayout(header)
        
        # Title
        title_label = QLabel("📈 NSE Data Manager")
        title_font = QFont("Arial", 16, QFont.Bold)
        title_label.setFont(title_font)
        layout.addWidget(title_label)
        
        layout.addStretch()
        
        # Quick info
        self.header_info = QLabel("Dhan API Fetcher | NSE Cash Market")
        self.header_info.setStyleSheet("color: #888;")
        layout.addWidget(self.header_info)
        
        return header
    
    def _create_control_tab(self):
        """Create control panel tab"""
        widget = QWidget()
        layout = QVBoxLayout(widget)
        
        # Split into left and right panels
        splitter = QSplitter(Qt.Horizontal)
        
        # Left panel - Controls
        left_panel = QWidget()
        left_layout = QVBoxLayout(left_panel)
        left_layout.setContentsMargins(5, 5, 5, 5)
        
        # Token section
        token_group = QGroupBox("🔑 Authentication")
        token_layout = QVBoxLayout(token_group)
        
        token_info = QHBoxLayout()
        self.token_status = QLabel("Token: Not set")
        self.token_status.setStyleSheet("color: #FFA500; font-weight: bold;")
        token_info.addWidget(self.token_status)
        
        manage_token_btn = QPushButton("Manage Token")
        manage_token_btn.clicked.connect(self._manage_token)
        token_info.addWidget(manage_token_btn)
        token_layout.addLayout(token_info)
        
        left_layout.addWidget(token_group)
        
        # Fetch controls
        fetch_group = QGroupBox("🎯 Data Fetching")
        fetch_layout = QGridLayout(fetch_group)
        
        # Symbol selection
        fetch_layout.addWidget(QLabel("Symbol:"), 0, 0)
        self.symbol_input = QLineEdit()
        self.symbol_input.setPlaceholderText("All symbols (leave empty)")
        fetch_layout.addWidget(self.symbol_input, 0, 1, 1, 2)
        
        # Date range
        fetch_layout.addWidget(QLabel("Start Date:"), 1, 0)
        self.start_date = QDateEdit()
        self.start_date.setCalendarPopup(True)
        self.start_date.setDate(QDate(2020, 1, 1))
        fetch_layout.addWidget(self.start_date, 1, 1)
        
        fetch_layout.addWidget(QLabel("End Date:"), 1, 2)
        self.end_date = QDateEdit()
        self.end_date.setCalendarPopup(True)
        self.end_date.setDate(QDate.currentDate())
        fetch_layout.addWidget(self.end_date, 2, 1)
        
        # Quick date buttons
        date_buttons = QHBoxLayout()
        for text, months in [("1M", 1), ("3M", 3), ("6M", 6), ("1Y", 12), ("3Y", 36), ("5Y", 60)]:
            btn = QPushButton(text)
            btn.clicked.connect(lambda checked, m=months: self._set_date_range(m))
            btn.setMaximumWidth(50)
            date_buttons.addWidget(btn)
        fetch_layout.addWidget(QLabel("Quick:"), 3, 0)
        fetch_layout.addLayout(date_buttons, 3, 1, 1, 2)
        
        # Options
        options_layout = QHBoxLayout()
        self.dry_run_cb = QCheckBox("Dry Run")
        self.dry_run_cb.setToolTip("Only list symbols, don't fetch data")
        options_layout.addWidget(self.dry_run_cb)
        
        self.rebuild_cb = QCheckBox("Rebuild Only")
        self.rebuild_cb.setToolTip("Skip API fetch, rebuild derived timeframes")
        options_layout.addWidget(self.rebuild_cb)
        
        self.skip_indices_cb = QCheckBox("Skip Indices")
        options_layout.addWidget(self.skip_indices_cb)
        
        self.update_stale_cb = QCheckBox("Update Stale Only")
        self.update_stale_cb.setToolTip("Only update symbols with stale data")
        options_layout.addWidget(self.update_stale_cb)
        
        self.prune_no_5_cb = QCheckBox("Prune No 5-min")
        self.prune_no_5_cb.setToolTip("Remove folders without 5-min data")
        options_layout.addWidget(self.prune_no_5_cb)
        
        fetch_layout.addWidget(QLabel("Options:"), 4, 0)
        fetch_layout.addLayout(options_layout, 4, 1, 1, 2)
        
        left_layout.addWidget(fetch_group)
        
        # Action buttons
        action_group = QGroupBox("⚡ Actions")
        action_layout = QVBoxLayout(action_group)
        
        button_layout = QHBoxLayout()
        
        self.fetch_btn = QPushButton("🚀 Start Fetch")
        self.fetch_btn.setStyleSheet("""
            QPushButton {
                background-color: #00b894;
                color: white;
                font-size: 14px;
                font-weight: bold;
                padding: 12px;
                border-radius: 6px;
            }
            QPushButton:hover {
                background-color: #00d2a0;
            }
            QPushButton:disabled {
                background-color: #555;
            }
        """)
        self.fetch_btn.clicked.connect(self._start_fetch)
        button_layout.addWidget(self.fetch_btn)
        
        self.stop_btn = QPushButton("⏹️ Stop")
        self.stop_btn.setStyleSheet("""
            QPushButton {
                background-color: #d63031;
                color: white;
                font-size: 14px;
                font-weight: bold;
                padding: 12px;
                border-radius: 6px;
            }
            QPushButton:hover {
                background-color: #ff4444;
            }
            QPushButton:disabled {
                background-color: #555;
            }
        """)
        self.stop_btn.clicked.connect(self._stop_fetch)
        self.stop_btn.setEnabled(False)
        button_layout.addWidget(self.stop_btn)
        
        action_layout.addLayout(button_layout)
        
        # Progress
        self.progress_widget = ProgressWidget()
        action_layout.addWidget(self.progress_widget)
        
        left_layout.addWidget(action_group)
        left_layout.addStretch()
        
        # Right panel - Quick info
        right_panel = QWidget()
        right_layout = QVBoxLayout(right_panel)
        right_layout.setContentsMargins(5, 5, 5, 5)
        
        # Backend info
        backend_group = QGroupBox("📡 Backend Status")
        backend_layout = QVBoxLayout(backend_group)
        
        self.backend_status = QLabel("Backend: Checking...")
        backend_layout.addWidget(self.backend_status)
        
        self.backend_path_label = QLabel("Path: N/A")
        self.backend_path_label.setWordWrap(True)
        backend_layout.addWidget(self.backend_path_label)
        
        right_layout.addWidget(backend_group)
        
        # Quick stats
        stats_group = QGroupBox("📊 Quick Stats")
        stats_layout = QGridLayout(stats_group)
        
        self.stats_labels = {}
        for i, (key, label) in enumerate([
            ('symbols', 'Total Symbols:'), ('processed', 'Processed:'),
            ('errors', 'Errors:'), ('duration', 'Duration:')
        ]):
            stats_layout.addWidget(QLabel(label), i, 0)
            self.stats_labels[key] = QLabel("-")
            self.stats_labels[key].setStyleSheet("font-weight: bold; color: #44CCFF;")
            stats_layout.addWidget(self.stats_labels[key], i, 1)
        
        right_layout.addWidget(stats_group)
        
        # Data directory info
        data_group = QGroupBox("📁 Data Location")
        data_layout = QVBoxLayout(data_group)
        
        self.data_dir_label = QLabel()
        self.data_dir_label.setWordWrap(True)
        self.data_dir_label.setStyleSheet("color: #888; font-size: 10px;")
        data_layout.addWidget(self.data_dir_label)
        
        open_data_btn = QPushButton("Open Data Folder")
        open_data_btn.clicked.connect(self._open_data_folder)
        data_layout.addWidget(open_data_btn)
        
        right_layout.addWidget(data_group)
        right_layout.addStretch()
        
        # Add to splitter
        splitter.addWidget(left_panel)
        splitter.addWidget(right_panel)
        splitter.setStretchFactor(0, 3)
        splitter.setStretchFactor(1, 2)
        
        layout.addWidget(splitter)
        
        return widget
    
    def _create_settings_tab(self):
        """Create settings tab"""
        widget = QWidget()
        layout = QVBoxLayout(widget)
        
        # Performance settings
        perf_group = QGroupBox("⚡ Performance")
        perf_layout = QGridLayout(perf_group)
        
        perf_layout.addWidget(QLabel("Fetch Workers:"), 0, 0)
        self.fetch_workers_spin = QSpinBox()
        self.fetch_workers_spin.setRange(1, 20)
        self.fetch_workers_spin.setValue(3)
        perf_layout.addWidget(self.fetch_workers_spin, 0, 1)
        
        perf_layout.addWidget(QLabel("Target RPS:"), 0, 2)
        self.target_rps_spin = QDoubleSpinBox()
        self.target_rps_spin.setRange(0.5, 50)
        self.target_rps_spin.setValue(5.0)
        self.target_rps_spin.setDecimals(1)
        perf_layout.addWidget(self.target_rps_spin, 0, 3)
        
        perf_layout.addWidget(QLabel("Max Retries:"), 1, 0)
        self.max_retries_spin = QSpinBox()
        self.max_retries_spin.setRange(1, 20)
        self.max_retries_spin.setValue(10)
        perf_layout.addWidget(self.max_retries_spin, 1, 1)
        
        perf_layout.addWidget(QLabel("Max Symbols:"), 1, 2)
        self.max_symbols_spin = QSpinBox()
        self.max_symbols_spin.setRange(0, 10000)
        self.max_symbols_spin.setValue(0)
        self.max_symbols_spin.setSpecialValueText("All")
        perf_layout.addWidget(self.max_symbols_spin, 1, 3)
        
        perf_layout.addWidget(QLabel("Stale Days:"), 2, 0)
        self.stale_days_spin = QSpinBox()
        self.stale_days_spin.setRange(0, 365)
        self.stale_days_spin.setValue(0)
        self.stale_days_spin.setSpecialValueText("Today")
        perf_layout.addWidget(self.stale_days_spin, 2, 1)
        
        perf_layout.addWidget(QLabel("Instruments Cache (days):"), 2, 2)
        self.instruments_cache_spin = QSpinBox()
        self.instruments_cache_spin.setRange(1, 30)
        self.instruments_cache_spin.setValue(1)
        perf_layout.addWidget(self.instruments_cache_spin, 2, 3)
        
        layout.addWidget(perf_group)
        
        # Path settings
        path_group = QGroupBox("📁 Paths")
        path_layout = QGridLayout(path_group)
        
        path_layout.addWidget(QLabel("Backend Script:"), 0, 0)
        self.backend_path_edit = QLineEdit()
        backend_browse = QPushButton("Browse")
        backend_browse.clicked.connect(self._browse_backend)
        path_layout.addWidget(self.backend_path_edit, 0, 1)
        path_layout.addWidget(backend_browse, 0, 2)
        
        path_layout.addWidget(QLabel("Data Directory:"), 1, 0)
        self.base_dir_edit = QLineEdit()
        base_dir_browse = QPushButton("Browse")
        base_dir_browse.clicked.connect(self._browse_base_dir)
        path_layout.addWidget(self.base_dir_edit, 1, 1)
        path_layout.addWidget(base_dir_browse, 1, 2)
        
        path_layout.addWidget(QLabel("Instruments CSV:"), 2, 0)
        self.csv_edit = QLineEdit()
        csv_browse = QPushButton("Browse")
        csv_browse.clicked.connect(self._browse_csv)
        path_layout.addWidget(self.csv_edit, 2, 1)
        path_layout.addWidget(csv_browse, 2, 2)
        
        path_layout.addWidget(QLabel("NIFTY CSV:"), 3, 0)
        self.nifty_csv_edit = QLineEdit()
        nifty_browse = QPushButton("Browse")
        nifty_browse.clicked.connect(self._browse_nifty_csv)
        path_layout.addWidget(self.nifty_csv_edit, 3, 1)
        path_layout.addWidget(nifty_browse, 3, 2)
        
        layout.addWidget(path_group)
        
        # UI settings
        ui_group = QGroupBox("🖥️ User Interface")
        ui_layout = QVBoxLayout(ui_group)
        
        self.auto_scroll_cb = QCheckBox("Auto-scroll logs")
        self.auto_scroll_cb.setChecked(True)
        ui_layout.addWidget(self.auto_scroll_cb)
        
        self.show_tray_cb = QCheckBox("Show system tray icon")
        self.show_tray_cb.setChecked(True)
        ui_layout.addWidget(self.show_tray_cb)
        
        self.minimize_tray_cb = QCheckBox("Minimize to tray instead of closing")
        ui_layout.addWidget(self.minimize_tray_cb)
        
        layout.addWidget(ui_group)
        
        # Save/Reset buttons
        button_layout = QHBoxLayout()
        
        save_btn = QPushButton("💾 Save Settings")
        save_btn.clicked.connect(self._save_settings)
        button_layout.addWidget(save_btn)
        
        reset_btn = QPushButton("🔄 Reset Defaults")
        reset_btn.clicked.connect(self._reset_settings)
        button_layout.addWidget(reset_btn)
        
        layout.addLayout(button_layout)
        layout.addStretch()
        
        return widget
    
    def _create_logs_tab(self):
        """Create logs tab"""
        widget = QWidget()
        layout = QVBoxLayout(widget)
        
        # Log controls
        controls = QHBoxLayout()
        
        self.log_filter = QComboBox()
        self.log_filter.addItems(["All", "Errors", "Warnings", "Info", "Success"])
        self.log_filter.currentTextChanged.connect(self._filter_logs)
        controls.addWidget(QLabel("Filter:"))
        controls.addWidget(self.log_filter)
        
        controls.addStretch()
        
        clear_btn = QPushButton("Clear Logs")
        clear_btn.clicked.connect(self._clear_logs)
        controls.addWidget(clear_btn)
        
        export_btn = QPushButton("Export Logs")
        export_btn.clicked.connect(self._export_logs)
        controls.addWidget(export_btn)
        
        layout.addLayout(controls)
        
        # Log output
        self.log_output = QTextEdit()
        self.log_output.setReadOnly(True)
        self.log_output.setFont(QFont("Consolas", 10))
        
        # Apply syntax highlighter
        self.log_highlighter = LogHighlighter(self.log_output.document())
        
        layout.addWidget(self.log_output)
        
        return widget
    
    def _create_data_viewer_tab(self):
        """Create data viewer tab"""
        widget = QWidget()
        layout = QVBoxLayout(widget)
        
        # Path navigation
        nav_layout = QHBoxLayout()
        
        self.data_path_edit = QLineEdit()
        self.data_path_edit.setPlaceholderText("Enter path to data directory...")
        nav_layout.addWidget(self.data_path_edit)
        
        browse_btn = QPushButton("Browse")
        browse_btn.clicked.connect(self._browse_data)
        nav_layout.addWidget(browse_btn)
        
        refresh_btn = QPushButton("Refresh")
        refresh_btn.clicked.connect(self._refresh_data)
        nav_layout.addWidget(refresh_btn)
        
        layout.addLayout(nav_layout)
        
        # File list
        self.file_list = QListWidget()
        self.file_list.itemClicked.connect(self._file_selected)
        layout.addWidget(self.file_list)
        
        # Data preview
        preview_group = QGroupBox("Data Preview")
        preview_layout = QVBoxLayout(preview_group)
        
        self.data_table = QTableWidget()
        self.data_table.setColumnCount(6)
        self.data_table.setHorizontalHeaderLabels(
            ["Timestamp", "Open", "High", "Low", "Close", "Volume"]
        )
        self.data_table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        preview_layout.addWidget(self.data_table)
        
        layout.addWidget(preview_group)
        
        return widget
    
    def _apply_theme(self):
        """Apply dark theme to application"""
        dark_style = """
        QMainWindow {
            background-color: #1e1e1e;
        }
        QWidget {
            background-color: #2b2b2b;
            color: #e0e0e0;
            font-size: 12px;
        }
        QGroupBox {
            border: 1px solid #555;
            border-radius: 5px;
            margin-top: 10px;
            padding-top: 10px;
        }
        QGroupBox::title {
            subcontrol-origin: margin;
            left: 10px;
            padding: 0 5px 0 5px;
        }
        QPushButton {
            background-color: #0d7377;
            color: white;
            border: none;
            padding: 8px 15px;
            border-radius: 4px;
            min-width: 80px;
        }
        QPushButton:hover {
            background-color: #14a3a8;
        }
        QPushButton:pressed {
            background-color: #0a5d61;
        }
        QPushButton:disabled {
            background-color: #555;
            color: #888;
        }
        QLineEdit, QSpinBox, QDoubleSpinBox, QComboBox, QDateEdit {
            background-color: #3c3c3c;
            color: #e0e0e0;
            border: 1px solid #555;
            padding: 5px;
            border-radius: 3px;
        }
        QLineEdit:focus, QSpinBox:focus, QDoubleSpinBox:focus {
            border-color: #14a3a8;
        }
        QComboBox::drop-down {
            border: none;
        }
        QTabWidget::pane {
            border: 1px solid #555;
            background-color: #2b2b2b;
        }
        QTabBar::tab {
            background-color: #3c3c3c;
            color: #e0e0e0;
            padding: 8px 15px;
            margin-right: 2px;
        }
        QTabBar::tab:selected {
            background-color: #0d7377;
        }
        QTabBar::tab:hover {
            background-color: #14a3a8;
        }
        QProgressBar {
            border: 1px solid #555;
            border-radius: 3px;
            text-align: center;
        }
        QProgressBar::chunk {
            background-color: #00b894;
            border-radius: 2px;
        }
        QTextEdit {
            background-color: #1e1e1e;
            color: #e0e0e0;
            border: 1px solid #555;
            font-family: 'Consolas', monospace;
        }
        QTableWidget {
            background-color: #1e1e1e;
            color: #e0e0e0;
            gridline-color: #555;
        }
        QTableWidget::item:selected {
            background-color: #0d7377;
        }
        QHeaderView::section {
            background-color: #3c3c3c;
            color: #e0e0e0;
            border: 1px solid #555;
            padding: 5px;
        }
        QListWidget {
            background-color: #3c3c3c;
            color: #e0e0e0;
            border: 1px solid #555;
        }
        QListWidget::item:selected {
            background-color: #0d7377;
        }
        QListWidget::item:hover {
            background-color: #4a4a4a;
        }
        QCheckBox {
            color: #e0e0e0;
        }
        QCheckBox::indicator {
            width: 18px;
            height: 18px;
        }
        QCheckBox::indicator:unchecked {
            border: 1px solid #555;
            background-color: #3c3c3c;
        }
        QCheckBox::indicator:checked {
            border: 1px solid #0d7377;
            background-color: #0d7377;
        }
        QSplitter::handle {
            background-color: #555;
        }
        QScrollBar:vertical {
            background-color: #2b2b2b;
            width: 12px;
            margin: 0;
        }
        QScrollBar::handle:vertical {
            background-color: #555;
            border-radius: 5px;
            min-height: 20px;
        }
        QScrollBar::handle:vertical:hover {
            background-color: #777;
        }
        QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
            height: 0;
        }
        QMenuBar {
            background-color: #2b2b2b;
            color: #e0e0e0;
        }
        QMenuBar::item:selected {
            background-color: #0d7377;
        }
        QMenu {
            background-color: #2b2b2b;
            color: #e0e0e0;
            border: 1px solid #555;
        }
        QMenu::item:selected {
            background-color: #0d7377;
        }
        """
        self.setStyleSheet(dark_style)
    
    def _create_system_tray(self):
        """Create system tray icon"""
        self.tray_icon = QSystemTrayIcon(self)
        
        # Create icon (using a styled text icon if no image available)
        pixmap = QPixmap(32, 32)
        pixmap.fill(QColor("#00b894"))
        icon = QIcon(pixmap)
        self.tray_icon.setIcon(icon)
        
        # Tray menu
        tray_menu = QMenu()
        
        show_action = QAction("Show", self)
        show_action.triggered.connect(self.show)
        tray_menu.addAction(show_action)
        
        hide_action = QAction("Hide", self)
        hide_action.triggered.connect(self.hide)
        tray_menu.addAction(hide_action)
        
        tray_menu.addSeparator()
        
        quit_action = QAction("Quit", self)
        quit_action.triggered.connect(self._quit_app)
        tray_menu.addAction(quit_action)
        
        self.tray_icon.setContextMenu(tray_menu)
        self.tray_icon.activated.connect(self._tray_activated)
        
        if self.settings_manager.get('show_system_tray'):
            self.tray_icon.show()
    
    def _tray_activated(self, reason):
        if reason == QSystemTrayIcon.DoubleClick:
            self.show()
            self.raise_()
    
    def _quit_app(self):
        """Properly quit the application"""
        if self.worker and self.worker.isRunning():
            reply = QMessageBox.question(
                self, "Quit",
                "A fetch operation is in progress. Are you sure you want to quit?",
                QMessageBox.Yes | QMessageBox.No
            )
            if reply == QMessageBox.Yes:
                self.worker.stop()
                QApplication.quit()
        else:
            QApplication.quit()
    
    def closeEvent(self, event):
        if self.settings_manager.get('minimize_to_tray'):
            event.ignore()
            self.hide()
            self.tray_icon.showMessage(
                "NSE Data Manager",
                "Application minimized to tray. Double-click to restore.",
                QSystemTrayIcon.Information,
                2000
            )
        else:
            event.accept()
    
    # ==============================
    # Settings Methods
    # ==============================
    
    def _load_settings(self):
        """Load settings from storage"""
        self.fetch_workers_spin.setValue(int(self.settings_manager.get('fetch_workers', 3)))
        self.target_rps_spin.setValue(float(self.settings_manager.get('target_rps', 5.0)))
        self.max_retries_spin.setValue(int(self.settings_manager.get('max_retries', 10)))
        self.max_symbols_spin.setValue(int(self.settings_manager.get('max_symbols', 0)))
        self.stale_days_spin.setValue(int(self.settings_manager.get('stale_days', 0)))
        self.instruments_cache_spin.setValue(int(self.settings_manager.get('instruments_cache_days', 1)))
        self.backend_path_edit.setText(self.settings_manager.get('backend_path', ''))
        self.base_dir_edit.setText(self.settings_manager.get('base_dir', ''))
        self.csv_edit.setText(self.settings_manager.get('csv_file', ''))
        self.nifty_csv_edit.setText(self.settings_manager.get('nifty_csv', ''))
        self.auto_scroll_cb.setChecked(bool(self.settings_manager.get('auto_scroll', True)))
        self.show_tray_cb.setChecked(bool(self.settings_manager.get('show_system_tray', True)))
        self.minimize_tray_cb.setChecked(bool(self.settings_manager.get('minimize_to_tray', False)))
        
        # Update data directory display
        self._update_data_dir_display()
        
        # Update backend status
        self._update_backend_status()
    
    def _save_settings(self):
        """Save settings to storage"""
        self.settings_manager.set('fetch_workers', self.fetch_workers_spin.value())
        self.settings_manager.set('target_rps', self.target_rps_spin.value())
        self.settings_manager.set('max_retries', self.max_retries_spin.value())
        self.settings_manager.set('max_symbols', self.max_symbols_spin.value())
        self.settings_manager.set('stale_days', self.stale_days_spin.value())
        self.settings_manager.set('instruments_cache_days', self.instruments_cache_spin.value())
        self.settings_manager.set('backend_path', self.backend_path_edit.text())
        self.settings_manager.set('base_dir', self.base_dir_edit.text())
        self.settings_manager.set('csv_file', self.csv_edit.text())
        self.settings_manager.set('nifty_csv', self.nifty_csv_edit.text())
        self.settings_manager.set('auto_scroll', self.auto_scroll_cb.isChecked())
        self.settings_manager.set('show_system_tray', self.show_tray_cb.isChecked())
        self.settings_manager.set('minimize_to_tray', self.minimize_tray_cb.isChecked())
        
        QMessageBox.information(self, "Settings Saved", "Settings have been saved successfully.")
        
        # Update data directory display
        self._update_data_dir_display()
    
    def _reset_settings(self):
        """Reset settings to defaults"""
        reply = QMessageBox.question(
            self, "Reset Settings",
            "Are you sure you want to reset all settings to defaults?",
            QMessageBox.Yes | QMessageBox.No
        )
        
        if reply == QMessageBox.Yes:
            for key, default in self.settings_manager.defaults.items():
                self.settings_manager.set(key, default)
            self._load_settings()
    
    def _update_backend_status(self):
        """Update backend status indicators"""
        backend_path = self.backend_path_edit.text() or self.settings_manager.get('backend_path')
        
        if backend_path and os.path.exists(backend_path):
            self.backend_status.setText("✅ Backend: Ready")
            self.backend_status.setStyleSheet("color: #44FF44; font-weight: bold;")
            self.backend_path_label.setText(f"Path: {backend_path}")
        else:
            self.backend_status.setText("❌ Backend: Not Found")
            self.backend_status.setStyleSheet("color: #FF4444; font-weight: bold;")
            self.backend_path_label.setText(f"Path: {backend_path} (not found)")
    
    def _update_data_dir_display(self):
        """Update data directory display"""
        base_dir = self.base_dir_edit.text() or self.settings_manager.get('base_dir')
        if base_dir:
            self.data_dir_label.setText(f"Data Directory: {base_dir}")
        else:
            self.data_dir_label.setText("Data Directory: Not set")
    
    def _update_token_status(self):
        """Update token status display"""
        token = self.settings_manager.get('token')
        token_file = self.settings_manager.get('token_file')
        
        if token:
            self.token_status.setText("Token: Set ✅")
            self.token_status.setStyleSheet("color: #44FF44; font-weight: bold;")
        elif token_file and os.path.exists(token_file):
            self.token_status.setText("Token: From file ✅")
            self.token_status.setStyleSheet("color: #44FF44; font-weight: bold;")
        else:
            self.token_status.setText("Token: Not set")
            self.token_status.setStyleSheet("color: #FFA500; font-weight: bold;")
    
    # ==============================
    # Token Management
    # ==============================
    
    def _manage_token(self):
        """Open token management dialog"""
        dialog = TokenDialog(
            self, 
            self.settings_manager.get('token', ''),
            self.settings_manager.get('token_file', ''),
            self.settings_manager.get('client_id', '')
        )
        
        if dialog.exec_() == QDialog.Accepted:
            token = dialog.get_token()
            token_file = dialog.get_token_file()
            client_id = dialog.get_client_id()
            
            # Save token to file if path provided
            if token and token_file:
                try:
                    # Ensure directory exists
                    os.makedirs(os.path.dirname(token_file), exist_ok=True)
                    with open(token_file, 'w') as f:
                        f.write(token)
                    self._log_message(f"Token saved to {token_file}", "SUCCESS")
                except Exception as e:
                    self._log_message(f"Failed to save token to file: {e}", "ERROR")
            
            self.settings_manager.set('token', token)
            self.settings_manager.set('token_file', token_file)
            self.settings_manager.set('client_id', client_id)
            
            self._update_token_status()
    
    # ==============================
    # File Browsing
    # ==============================
    
    def _browse_backend(self):
        file_path, _ = QFileDialog.getOpenFileName(
            self, "Select Backend Script", "", "Python Files (*.py);;All Files (*)"
        )
        if file_path:
            self.backend_path_edit.setText(file_path)
            self._update_backend_status()
    
    def _browse_base_dir(self):
        dir_path = QFileDialog.getExistingDirectory(
            self, "Select Data Directory"
        )
        if dir_path:
            self.base_dir_edit.setText(dir_path)
            self._update_data_dir_display()
    
    def _browse_csv(self):
        file_path, _ = QFileDialog.getOpenFileName(
            self, "Select Instruments CSV", "", "CSV Files (*.csv);;All Files (*)"
        )
        if file_path:
            self.csv_edit.setText(file_path)
    
    def _browse_nifty_csv(self):
        file_path, _ = QFileDialog.getOpenFileName(
            self, "Select NIFTY CSV", "", "CSV Files (*.csv);;All Files (*)"
        )
        if file_path:
            self.nifty_csv_edit.setText(file_path)
    
    def _open_data_folder(self):
        """Open the data folder in file explorer"""
        base_dir = self.base_dir_edit.text() or self.settings_manager.get('base_dir')
        if base_dir and os.path.exists(base_dir):
            import subprocess
            import sys
            if sys.platform == 'win32':
                os.startfile(base_dir)
            elif sys.platform == 'darwin':
                subprocess.run(['open', base_dir])
            else:
                subprocess.run(['xdg-open', base_dir])
        else:
            QMessageBox.warning(self, "Error", f"Data directory not found: {base_dir}")
    
    def _browse_data(self):
        dir_path = QFileDialog.getExistingDirectory(
            self, "Select Data Directory to View"
        )
        if dir_path:
            self.data_path_edit.setText(dir_path)
            self._refresh_data()
    
    def _refresh_data(self):
        """Refresh data viewer"""
        path = self.data_path_edit.text()
        if not path or not os.path.exists(path):
            return
        
        self.file_list.clear()
        
        try:
            for item in os.listdir(path):
                item_path = os.path.join(path, item)
                if os.path.isdir(item_path):
                    self.file_list.addItem(f"📁 {item}")
                elif item.endswith(('.parquet', '.csv')):
                    self.file_list.addItem(f"📄 {item}")
        except Exception as e:
            self._log_message(f"Error reading directory: {e}", "ERROR")
    
    def _file_selected(self, item):
        """Handle file selection in data viewer"""
        path = self.data_path_edit.text()
        item_text = item.text()
        
        # Remove icon prefix if present
        if item_text.startswith('📁 ') or item_text.startswith('📄 '):
            item_text = item_text[2:]
        
        file_path = os.path.join(path, item_text)
        
        if os.path.isdir(file_path):
            # Navigate into directory
            self.data_path_edit.setText(file_path)
            self._refresh_data()
            return
        
        if not os.path.exists(file_path):
            return
        
        try:
            if file_path.endswith('.parquet'):
                self._preview_parquet(file_path)
            elif file_path.endswith('.csv'):
                self._preview_csv(file_path)
        except Exception as e:
            self._log_message(f"Error reading file: {e}", "ERROR")
    
    def _preview_parquet(self, file_path):
        try:
            import pandas as pd
            df = pd.read_parquet(file_path)
            self._populate_table(df)
            self._log_message(f"Previewed {len(df)} rows from {os.path.basename(file_path)}", "INFO")
        except ImportError:
            self._log_message("Pandas not installed. Cannot read parquet files.", "ERROR")
        except Exception as e:
            self._log_message(f"Error reading parquet: {e}", "ERROR")
    
    def _preview_csv(self, file_path):
        try:
            import pandas as pd
            df = pd.read_csv(file_path)
            self._populate_table(df)
            self._log_message(f"Previewed {len(df)} rows from {os.path.basename(file_path)}", "INFO")
        except ImportError:
            self._log_message("Pandas not installed. Cannot read CSV files.", "ERROR")
        except Exception as e:
            self._log_message(f"Error reading CSV: {e}", "ERROR")
    
    def _populate_table(self, df):
        """Populate data table with DataFrame"""
        self.data_table.setRowCount(min(len(df), 1000))  # Limit to 1000 rows
        
        # Determine which columns to show
        expected_cols = ['timestamp', 'open', 'high', 'low', 'close', 'volume']
        col_map = {}
        for i, col in enumerate(expected_cols):
            if col in df.columns:
                col_map[col] = df.columns.get_loc(col)
        
        for i in range(min(len(df), 1000)):
            row = df.iloc[i]
            for j, col in enumerate(expected_cols):
                if col in col_map:
                    value = row.iloc[col_map[col]] if col_map[col] < len(row) else ""
                    item = QTableWidgetItem(str(value))
                    self.data_table.setItem(i, j, item)
    
    # ==============================
    # Fetch Control
    # ==============================
    
    def _start_fetch(self):
        """Start data fetching"""
        # Validate backend
        backend_path = self.backend_path_edit.text() or self.settings_manager.get('backend_path')
        if not backend_path or not os.path.exists(backend_path):
            QMessageBox.critical(self, "Error", f"Backend script not found: {backend_path}")
            return
        
        # Check token
        token = self.settings_manager.get('token')
        token_file = self.settings_manager.get('token_file')
        
        if not token and (not token_file or not os.path.exists(token_file)):
            reply = QMessageBox.question(
                self, "Token Missing",
                "No access token found. Would you like to configure it now?",
                QMessageBox.Yes | QMessageBox.No
            )
            if reply == QMessageBox.Yes:
                self._manage_token()
            return
        
        # Collect arguments
        args = {
            'token': self.settings_manager.get('token'),
            'token_file': self.settings_manager.get('token_file', ''),
            'client_id': self.settings_manager.get('client_id'),
            'csv_file': self.csv_edit.text() or self.settings_manager.get('csv_file'),
            'nifty_csv': self.nifty_csv_edit.text() or self.settings_manager.get('nifty_csv'),
            'base_dir': self.base_dir_edit.text() or self.settings_manager.get('base_dir'),
            'start_date': self.start_date.date().toString('yyyy-MM-dd'),
            'end_date': self.end_date.date().toString('yyyy-MM-dd'),
            'fetch_workers': self.fetch_workers_spin.value(),
            'target_rps': self.target_rps_spin.value(),
            'max_retries': self.max_retries_spin.value(),
            'max_symbols': self.max_symbols_spin.value(),
            'stale_days': self.stale_days_spin.value(),
            'instruments_cache_days': self.instruments_cache_spin.value(),
            'verbose': True,
            'single_line_progress': True,
        }
        
        # Symbol filter
        symbol = self.symbol_input.text().strip()
        if symbol:
            args['symbol'] = symbol
        
        # Flags
        if self.dry_run_cb.isChecked():
            args['dry_run'] = True
        if self.rebuild_cb.isChecked():
            args['rebuild_derived'] = True
        if self.skip_indices_cb.isChecked():
            args['skip_indices'] = True
        if self.update_stale_cb.isChecked():
            args['update_stale_only'] = True
        if self.prune_no_5_cb.isChecked():
            args['prune_no_5'] = True
        
        # Start worker
        self.worker = self.backend_runner.run_fetch(args)
        self.worker.output_received.connect(self._on_output)
        self.worker.progress_update.connect(self._on_progress)
        self.worker.sub_progress_update.connect(self._on_sub_progress)
        self.worker.finished.connect(self._on_finished)
        self.worker.error_occurred.connect(self._on_error)
        self.worker.start()
        
        # Update UI state
        self.fetch_btn.setEnabled(False)
        self.stop_btn.setEnabled(True)
        self.progress_widget.reset()
        self.progress_widget.update_main(0, "Starting...")
        
        # Reset stats
        self.stats_labels['processed'].setText("0")
        self.stats_labels['errors'].setText("0")
        
        # Start timer
        self.start_time = time.time()
        self.timer.start(1000)
        
        self._log_message("=" * 60, "INFO")
        self._log_message("FETCH OPERATION STARTED", "INFO")
        self._log_message("=" * 60, "INFO")
    
    def _stop_fetch(self):
        """Stop data fetching"""
        if self.worker and self.worker.isRunning():
            reply = QMessageBox.question(
                self, "Stop Fetch",
                "Are you sure you want to stop the current fetch operation?",
                QMessageBox.Yes | QMessageBox.No
            )
            
            if reply == QMessageBox.Yes:
                self.worker.stop()
                self.worker.wait(5000)
                self._log_message("=" * 60, "WARNING")
                self._log_message("FETCH STOPPED BY USER", "WARNING")
                self._log_message("=" * 60, "WARNING")
                self._reset_fetch_state()
    
    def _reset_fetch_state(self):
        """Reset UI state after fetch completes or stops"""
        self.fetch_btn.setEnabled(True)
        self.stop_btn.setEnabled(False)
        self.timer.stop()
        self.start_time = None
    
    @pyqtSlot(str)
    def _on_output(self, line):
        """Handle output from worker"""
        # Parse for stats
        if "Completed" in line and "/" in line:
            try:
                import re
                match = re.search(r'Completed\s+(\d+)/(\d+)', line)
                if match:
                    completed = match.group(1)
                    total = match.group(2)
                    self.stats_labels['processed'].setText(f"{completed}/{total}")
            except:
                pass
        
        # Parse for symbol count
        if "Total NSE equities to process:" in line:
            try:
                import re
                match = re.search(r'(\d+)', line)
                if match:
                    self.stats_labels['symbols'].setText(match.group(1))
            except:
                pass
        
        self._log_message(line)
    
    @pyqtSlot(int, str)
    def _on_progress(self, percentage, message):
        """Handle progress updates"""
        self.progress_widget.update_main(percentage, message)
    
    @pyqtSlot(int, str)
    def _on_sub_progress(self, percentage, message):
        """Handle sub-progress updates"""
        self.progress_widget.update_sub(percentage, message)
    
    @pyqtSlot(int, str)
    def _on_finished(self, exit_code, message):
        """Handle completion"""
        self._reset_fetch_state()
        
        if exit_code == 0:
            self.progress_widget.update_main(100, "✅ Completed")
            self.status_bar.showMessage("Fetch completed successfully")
            self._log_message("=" * 60, "SUCCESS")
            self._log_message(f"✅ {message}", "SUCCESS")
            self._log_message("=" * 60, "SUCCESS")
            
            # Show completion message
            if hasattr(self, 'tray_icon') and self.tray_icon:
                self.tray_icon.showMessage(
                    "NSE Data Manager",
                    "Data fetch completed successfully!",
                    QSystemTrayIcon.Information,
                    3000
                )
        else:
            self.progress_widget.update_main(100, "❌ Failed")
            self.status_bar.showMessage(f"Fetch failed with code {exit_code}")
            self._log_message("=" * 60, "ERROR")
            self._log_message(f"❌ {message}", "ERROR")
            self._log_message("=" * 60, "ERROR")
        
        if self.start_time:
            duration = int(time.time() - self.start_time)
            self.stats_labels['duration'].setText(str(timedelta(seconds=duration)))
            self.progress_widget.time_label.setText(f"Total time: {str(timedelta(seconds=duration))}")
    
    @pyqtSlot(str)
    def _on_error(self, error_msg):
        """Handle errors"""
        self._reset_fetch_state()
        self.progress_widget.update_main(100, "❌ Error")
        self._log_message(f"❌ Error: {error_msg}", "ERROR")
        
        QMessageBox.critical(self, "Error", f"An error occurred:\n{error_msg}")
    
    def _update_elapsed_time(self):
        """Update elapsed time display"""
        if self.start_time:
            elapsed = int(time.time() - self.start_time)
            self.progress_widget.time_label.setText(
                f"Elapsed: {str(timedelta(seconds=elapsed))}"
            )
    
    # ==============================
    # Logging
    # ==============================
    
    def _log_message(self, message, level="INFO"):
        """Add message to log output"""
        # Color code based on level
        colors = {
            "ERROR": "#FF4444",
            "WARNING": "#FFA500",
            "SUCCESS": "#44FF44",
            "INFO": "#e0e0e0",
        }
        
        color = colors.get(level.upper(), "#e0e0e0")
        
        # Add timestamp
        timestamp = datetime.now().strftime("%H:%M:%S")
        formatted = f'<span style="color:#888888">[{timestamp}]</span> <span style="color:{color}">{message}</span>'
        
        self.log_output.append(formatted)
        
        # Auto-scroll
        if self.auto_scroll_cb.isChecked():
            cursor = self.log_output.textCursor()
            cursor.movePosition(QTextCursor.End)
            self.log_output.setTextCursor(cursor)
    
    def _filter_logs(self, filter_text):
        """Filter log display (placeholder for advanced filtering)"""
        # This is a simplified filter - for full implementation,
        # you'd need to store all logs and re-apply filter
        pass
    
    def _clear_logs(self):
        self.log_output.clear()
        self._log_message("Logs cleared", "INFO")
    
    def _export_logs(self):
        file_path, _ = QFileDialog.getSaveFileName(
            self, "Export Logs", "nse_fetcher.log", "Log Files (*.log);;Text Files (*.txt)"
        )
        
        if file_path:
            try:
                # Extract plain text from HTML
                plain_text = self.log_output.toPlainText()
                with open(file_path, 'w', encoding='utf-8') as f:
                    f.write(plain_text)
                self._log_message(f"Logs exported to {file_path}", "SUCCESS")
            except Exception as e:
                QMessageBox.critical(self, "Error", f"Failed to export logs: {e}")
    
    # ==============================
    # Date Helpers
    # ==============================
    
    def _set_date_range(self, months):
        """Set date range based on months back from today"""
        end = QDate.currentDate()
        start = end.addMonths(-months)
        start.setDate(start.year(), start.month(), 1)
        
        self.start_date.setDate(start)
        self.end_date.setDate(end)


# ==============================
# Application Entry Point
# ==============================

def main():
    app = QApplication(sys.argv)
    app.setApplicationName("NSE Data Manager")
    app.setOrganizationName("NSEFetcher")
    
    # Set application icon
    app.setWindowIcon(app.style().standardIcon(QStyle.SP_ComputerIcon))
    
    # Enable high DPI scaling
    app.setAttribute(Qt.AA_EnableHighDpiScaling, True)
    app.setAttribute(Qt.AA_UseHighDpiPixmaps, True)
    
    # Create and show main window
    window = MainWindow()
    window.show()
    
    sys.exit(app.exec_())


if __name__ == "__main__":
    main()