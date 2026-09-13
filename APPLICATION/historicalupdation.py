# APPLICATION/historicalupdation.py
"""
High-Performance Historical Data Updater GUI (PyQt5).
Provides parallel downloads, centralized rate limiting, DuckDB master storage,
incremental timeframe aggregation, live throughput telemetry, log filtering,
and high-speed data browser with colored OHLC visualization.
"""

import sys
import os
import queue
import time
from datetime import datetime, timedelta, timezone
import pandas as pd
import numpy as np
import warnings
from dotenv import load_dotenv

from PyQt5.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QPushButton, QLabel, QTextEdit, QTableWidget, QTableWidgetItem,
    QFileDialog, QMessageBox, QProgressBar, QGroupBox, QGridLayout,
    QHeaderView, QSplitter, QFrame, QComboBox, QCheckBox, QSpinBox,
    QTabWidget, QLineEdit, QDateTimeEdit, QStatusBar, QMenuBar, QAction,
    QDialog, QDialogButtonBox, QFormLayout, QListWidget, QAbstractItemView,
    QTreeWidget, QTreeWidgetItem, QProgressDialog
)
from PyQt5.QtCore import (
    Qt, QThread, pyqtSignal, pyqtSlot, QTimer, QDateTime, QSettings
)
from PyQt5.QtGui import (
    QFont, QColor, QPalette, QTextCursor, QBrush
)

warnings.filterwarnings("ignore", category=FutureWarning)

# Ensure project root is on sys.path
base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if base_dir not in sys.path:
    sys.path.insert(0, base_dir)

from HistoricalD.config import AppConfig
from HistoricalD.storage import MarketDataStore
from HistoricalD.downloader import HistoricalDownloadEngine
from HistoricalD.gap_detector import GapDetector

NUM_PARALLEL_WORKERS = 8

# =============================================================================
# WORKER THREAD FOR PRE-DOWNLOAD INSPECTION (NON-BLOCKING QT THREAD)
# =============================================================================

class PreviousDataInspectionWorker(QThread):
    """
    QThread that inspects previously updated data in DuckDB master store in the background.
    Completely eliminates UI freeze / (Not Responding) when opening or checking update status.
    """
    inspection_complete = pyqtSignal(dict, list)  # summary dict, row_data list
    inspection_error = pyqtSignal(str)

    def __init__(self, instruments, store, config, parent=None):
        super().__init__(parent)
        self.instruments = instruments
        self.store = store
        self.config = config
        self.is_running = True

    def stop(self):
        self.is_running = False

    def run(self):
        try:
            # 1. Reconcile stale checkpoints from interrupted runs
            try:
                self.store.reconcile_stale_checkpoints()
            except Exception:
                pass

            if not self.is_running:
                return

            # 2. Fast single-query batch stats across DuckDB
            full_stats = self.store.get_all_instruments_full_stats()
            now_ist = datetime.now(timezone(timedelta(hours=5, minutes=30)))
            default_start_str = self.config.historical.default_start_date

            total_candles = 0
            up_to_date_count = 0
            partial_count = 0
            pending_count = 0
            row_data = []

            for inst in self.instruments:
                if not self.is_running:
                    return

                key = inst['key']
                name = inst['name']
                stat = full_stats.get(key)
                earliest_ts = stat.get('earliest_ts') if stat else None
                latest_ts = stat.get('latest_ts') if stat else None
                cnt = stat.get('count', 0) if stat else 0

                if latest_ts and cnt > 0:
                    total_candles += cnt
                    delta = now_ist - latest_ts
                    days_missing = max(0, delta.days)

                    is_up_to_date = (days_missing <= 1) or (days_missing <= 3 and now_ist.weekday() in (0, 6))

                    if is_up_to_date:
                        up_to_date_count += 1
                        status_text = "[OK] Up-to-Date"
                        status_color = "#34D399"
                        resume_from = "Complete (Skipped)"
                        missing_span = "0 days (Up to date)"
                    else:
                        partial_count += 1
                        next_candle = latest_ts + timedelta(minutes=1)
                        status_text = "[PARTIAL] Partially Updated"
                        status_color = "#FBBF24"
                        resume_from = next_candle.strftime("%Y-%m-%d %H:%M")
                        missing_span = f"~{days_missing} days missing"

                    date_range_str = f"{earliest_ts.strftime('%Y-%m-%d')} -> {latest_ts.strftime('%Y-%m-%d %H:%M')}" if earliest_ts else latest_ts.strftime('%Y-%m-%d %H:%M')
                else:
                    pending_count += 1
                    status_text = "[PENDING] Not Downloaded"
                    status_color = "#94A3B8"
                    date_range_str = "None (No data)"
                    resume_from = f"{default_start_str} (Full)"
                    missing_span = "Full History (~56 mos)"

                row_data.append({
                    'key': key,
                    'name': name,
                    'status_text': status_text,
                    'status_color': status_color,
                    'date_range_str': date_range_str,
                    'cnt': cnt,
                    'resume_from': resume_from,
                    'missing_span': missing_span
                })

            summary = {
                "total": len(self.instruments),
                "up_to_date": up_to_date_count,
                "partial": partial_count,
                "pending": pending_count,
                "total_candles": total_candles
            }

            if self.is_running:
                self.inspection_complete.emit(summary, row_data)

        except Exception as e:
            if self.is_running:
                self.inspection_error.emit(str(e))


# =============================================================================
# WORKER THREAD FOR PARALLEL DOWNLOADS (NON-BLOCKING QT THREAD)
# =============================================================================

class ParallelDownloadManager(QThread):
    """
    QThread that manages non-blocking parallel downloads using the high-performance engine.
    """
    log_signal = pyqtSignal(str, str)             # message, level
    progress_signal = pyqtSignal(int, int)        # current_jobs, total_jobs
    instrument_progress = pyqtSignal(str, int)    # instrument_name, progress_percentage
    download_complete = pyqtSignal(str, bool)     # instrument_name, success
    telemetry_signal = pyqtSignal(dict)           # telemetry dictionary
    all_complete = pyqtSignal()

    def __init__(self, instruments, config: AppConfig, num_workers=NUM_PARALLEL_WORKERS, parent=None):
        super().__init__(parent)
        self.instruments = instruments
        self.config = config
        self.num_workers = num_workers
        self.engine = None
        self.is_running = True

    def stop(self):
        """Stop the download engine cleanly"""
        self.is_running = False
        if self.engine:
            self.engine.stop()
        self.log_signal.emit("Stopping download process...", "WARNING")

    def run(self):
        """Execute parallel downloader in background thread"""
        try:
            self.engine = HistoricalDownloadEngine(
                config=self.config,
                log_callback=lambda msg, lvl: self.log_signal.emit(msg, lvl),
                progress_callback=self._on_engine_progress,
                instrument_progress_callback=lambda name, pct: self.instrument_progress.emit(name, pct)
            )

            self.log_signal.emit(
                f"Starting parallel download with {self.num_workers} workers (DuckDB Master Engine)",
                "INFO"
            )

            summary = self.engine.run(
                instruments=self.instruments,
                num_workers=self.num_workers
            )

            self.telemetry_signal.emit(summary)
            self.all_complete.emit()

        except Exception as e:
            self.log_signal.emit(f"Fatal download manager error: {str(e)}", "ERROR")
            self.all_complete.emit()

    def _on_engine_progress(self, completed: int, total: int, telemetry: dict):
        self.progress_signal.emit(completed, total)
        self.telemetry_signal.emit(telemetry)


# =============================================================================
# WORKER THREAD FOR DATA PREVIEW LOADING
# =============================================================================

class DataPreviewWorker(QThread):
    """Worker thread for loading data preview without blocking GUI"""
    data_loaded = pyqtSignal(pd.DataFrame, int)
    loading_error = pyqtSignal(str)
    progress_update = pyqtSignal(int)

    def __init__(self, file_or_key_path: str, show_all_rows: bool = False, row_limit: int = 100):
        super().__init__()
        self.path = file_or_key_path
        self.show_all_rows = show_all_rows
        self.row_limit = row_limit
        self.is_running = True

    def stop(self):
        self.is_running = False

    def run(self):
        try:
            if not os.path.exists(self.path):
                self.loading_error.emit("File does not exist")
                return

            if self.path.endswith('.parquet'):
                df_all = pd.read_parquet(self.path)
                total_rows = len(df_all)
                self.progress_update.emit(50)
                if self.show_all_rows or len(df_all) <= self.row_limit:
                    df = df_all
                else:
                    df = df_all.head(self.row_limit)
                self.progress_update.emit(90)
            elif self.show_all_rows:
                with open(self.path, 'r', encoding='utf-8') as f:
                    total_rows = sum(1 for _ in f) - 1
                self.progress_update.emit(30)

                chunks = []
                chunk_size = 10000
                chunks_loaded = 0
                for chunk in pd.read_csv(self.path, chunksize=chunk_size):
                    if not self.is_running:
                        return
                    chunks.append(chunk)
                    chunks_loaded += len(chunk)
                    pct = 30 + int((chunks_loaded / max(1, total_rows)) * 60)
                    self.progress_update.emit(min(pct, 95))

                df = pd.concat(chunks, ignore_index=True) if chunks else pd.DataFrame()
            else:
                with open(self.path, 'r', encoding='utf-8') as f:
                    total_rows = sum(1 for _ in f) - 1
                df = pd.read_csv(self.path, nrows=self.row_limit)
                self.progress_update.emit(90)

            self.progress_update.emit(100)
            if self.is_running:
                self.data_loaded.emit(df, total_rows)

        except Exception as e:
            if self.is_running:
                self.loading_error.emit(str(e))


# =============================================================================
# MAIN WINDOW: HistoricalDataUpdater
# =============================================================================

class HistoricalDataUpdater(QMainWindow):
    """
    Main Historical Data Updater Window.
    Fully backward compatible with main trading terminal.
    """
    updation_started = pyqtSignal()
    updation_finished = pyqtSignal()

    def __init__(self, parent_window=None):
        super().__init__()
        self.parent_window = parent_window
        self.base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        self.config = AppConfig(self.base_dir)
        self.store = MarketDataStore.get_instance(self.config.db_path)

        self.instruments = []
        self.download_manager = None
        self.preview_worker = None
        self.inspection_worker = None
        self.last_summary = None
        self.log_queue = queue.Queue()
        self.instruments_file = self.config.instruments_file
        self.num_parallel_workers = self.config.workers.num_workers
        self.is_downloading = False

        # Batched 80ms log flushing timer to eliminate UI stutter/freezing
        self.log_flush_timer = QTimer(self)
        self.log_flush_timer.timeout.connect(self.process_log_queue)
        self.log_flush_timer.start(80)

        self.init_ui()
        self.load_instruments()

    def init_ui(self):
        """Initialize UI components and tabs"""
        self.setWindowTitle("Historical Data Updater - Parallel Engine (DuckDB)")
        self.setGeometry(100, 100, 1400, 900)

        central_widget = QWidget()
        self.setCentralWidget(central_widget)
        main_layout = QVBoxLayout(central_widget)

        self.tab_widget = QTabWidget()
        main_layout.addWidget(self.tab_widget)

        # Tab 1: Instruments & Download
        self.control_tab = QWidget()
        self.tab_widget.addTab(self.control_tab, "Instruments & Download")
        self.setup_control_tab()

        # Tab 2: Log
        self.log_tab = QWidget()
        self.tab_widget.addTab(self.log_tab, "Log")
        self.setup_log_tab()

        # Tab 3: Data Browser
        self.data_browser_tab = QWidget()
        self.tab_widget.addTab(self.data_browser_tab, "Data Browser")
        self.setup_data_browser_tab()

        # Status bar
        self.status_bar = QStatusBar()
        self.setStatusBar(self.status_bar)
        self.status_bar.showMessage("Ready")

        self.apply_styles()

    def setup_control_tab(self):
        """Setup Instruments & Download Control Panel with Pre-Download Inspection & Smart Resume"""
        layout = QVBoxLayout(self.control_tab)

        # 0. Previous Data Inspection & Smart Resume Summary Banner
        self.prev_data_group = QGroupBox("Previous Data Inspection & Smart Resume Status")
        prev_data_layout = QVBoxLayout(self.prev_data_group)

        banner_stats_layout = QHBoxLayout()

        # Stat Card 1: Stored Candles
        c1 = QFrame()
        c1.setStyleSheet("background-color: #172554; border-radius: 6px; padding: 6px;")
        l1 = QVBoxLayout(c1)
        l1.setContentsMargins(4, 4, 4, 4)
        lbl1 = QLabel("Stored 1m Candles:")
        lbl1.setAlignment(Qt.AlignCenter)
        l1.addWidget(lbl1)
        self.lbl_stat_total_candles = QLabel("0")
        self.lbl_stat_total_candles.setStyleSheet("font-size: 13pt; font-weight: bold; color: #38BDF8;")
        self.lbl_stat_total_candles.setAlignment(Qt.AlignCenter)
        l1.addWidget(self.lbl_stat_total_candles)
        banner_stats_layout.addWidget(c1)

        # Stat Card 2: Fully Up-to-Date
        c2 = QFrame()
        c2.setStyleSheet("background-color: #064E3B; border-radius: 6px; padding: 6px;")
        l2 = QVBoxLayout(c2)
        l2.setContentsMargins(4, 4, 4, 4)
        lbl2 = QLabel("Fully Up-to-Date:")
        lbl2.setAlignment(Qt.AlignCenter)
        l2.addWidget(lbl2)
        self.lbl_stat_uptodate = QLabel("0 / 0")
        self.lbl_stat_uptodate.setStyleSheet("font-size: 13pt; font-weight: bold; color: #34D399;")
        self.lbl_stat_uptodate.setAlignment(Qt.AlignCenter)
        l2.addWidget(self.lbl_stat_uptodate)
        banner_stats_layout.addWidget(c2)

        # Stat Card 3: Partially Updated
        c3 = QFrame()
        c3.setStyleSheet("background-color: #78350F; border-radius: 6px; padding: 6px;")
        l3 = QVBoxLayout(c3)
        l3.setContentsMargins(4, 4, 4, 4)
        lbl3 = QLabel("Partially Updated:")
        lbl3.setAlignment(Qt.AlignCenter)
        l3.addWidget(lbl3)
        self.lbl_stat_partial = QLabel("0 / 0")
        self.lbl_stat_partial.setStyleSheet("font-size: 13pt; font-weight: bold; color: #FBBF24;")
        self.lbl_stat_partial.setAlignment(Qt.AlignCenter)
        l3.addWidget(self.lbl_stat_partial)
        banner_stats_layout.addWidget(c3)

        # Stat Card 4: Pending
        c4 = QFrame()
        c4.setStyleSheet("background-color: #334155; border-radius: 6px; padding: 6px;")
        l4 = QVBoxLayout(c4)
        l4.setContentsMargins(4, 4, 4, 4)
        lbl4 = QLabel("Pending / New:")
        lbl4.setAlignment(Qt.AlignCenter)
        l4.addWidget(lbl4)
        self.lbl_stat_pending = QLabel("0 / 0")
        self.lbl_stat_pending.setStyleSheet("font-size: 13pt; font-weight: bold; color: #94A3B8;")
        self.lbl_stat_pending.setAlignment(Qt.AlignCenter)
        l4.addWidget(self.lbl_stat_pending)
        banner_stats_layout.addWidget(c4)

        prev_data_layout.addLayout(banner_stats_layout)

        self.resume_info_label = QLabel(
            "💡 Smart Resume Active: Prior updated data is checked first. "
            "Up-to-date instruments are skipped; partially updated instruments continue strictly from their latest candle."
        )
        self.resume_info_label.setStyleSheet("color: #94A3B8; font-size: 9pt; font-style: italic;")
        prev_data_layout.addWidget(self.resume_info_label)

        layout.addWidget(self.prev_data_group)

        # Instruments Table Group
        instruments_group = QGroupBox("Configured Instruments & Previous Data Status (Master 1-Minute Store)")
        instruments_layout = QVBoxLayout(instruments_group)

        self.instruments_table = QTableWidget()
        self.instruments_table.setColumnCount(7)
        self.instruments_table.setHorizontalHeaderLabels([
            "Instrument Key", "Name", "Update Status", "Stored Date Range", "Total Candles", "Resume From", "Missing Span"
        ])
        self.instruments_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeToContents)
        self.instruments_table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeToContents)
        self.instruments_table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeToContents)
        self.instruments_table.horizontalHeader().setSectionResizeMode(3, QHeaderView.Stretch)
        self.instruments_table.horizontalHeader().setSectionResizeMode(4, QHeaderView.ResizeToContents)
        self.instruments_table.horizontalHeader().setSectionResizeMode(5, QHeaderView.ResizeToContents)
        self.instruments_table.horizontalHeader().setSectionResizeMode(6, QHeaderView.ResizeToContents)
        self.instruments_table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.instruments_table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        instruments_layout.addWidget(self.instruments_table)

        layout.addWidget(instruments_group)

        # Parallel Engine Settings
        settings_group = QGroupBox("Parallel Engine & Rate Limiter Settings")
        settings_layout = QHBoxLayout(settings_group)

        settings_layout.addWidget(QLabel("Parallel Workers:"))
        self.worker_spinbox = QSpinBox()
        self.worker_spinbox.setRange(1, 16)
        self.worker_spinbox.setValue(self.num_parallel_workers)
        self.worker_spinbox.valueChanged.connect(self.on_worker_count_changed)
        settings_layout.addWidget(self.worker_spinbox)

        settings_layout.addWidget(QLabel("Max Rate (req/s):"))
        self.rps_spinbox = QSpinBox()
        self.rps_spinbox.setRange(5, 50)
        self.rps_spinbox.setValue(int(self.config.rate_limit.requests_per_second))
        self.rps_spinbox.valueChanged.connect(self.on_rps_changed)
        settings_layout.addWidget(self.rps_spinbox)

        # Gap Scanner Button
        self.gap_scan_btn = QPushButton("Scan Historical Gaps")
        self.gap_scan_btn.clicked.connect(self.scan_gaps)
        settings_layout.addWidget(self.gap_scan_btn)

        # Full Rebuild Button (Explicit Separate Operation)
        self.rebuild_btn = QPushButton("Rebuild Derived Timeframes (Full)")
        self.rebuild_btn.setStyleSheet("background-color: #475569; color: white;")
        self.rebuild_btn.clicked.connect(self.rebuild_derived_timeframes)
        settings_layout.addWidget(self.rebuild_btn)

        settings_layout.addStretch()
        layout.addWidget(settings_group)

        # Download Progress Group
        progress_group = QGroupBox("Live Download & Engine Telemetry (Decoupled Pipeline)")
        progress_layout = QVBoxLayout(progress_group)

        # Overall progress
        self.overall_progress_label = QLabel("Overall Progress: 0/0 Jobs")
        progress_layout.addWidget(self.overall_progress_label)

        self.overall_progress_bar = QProgressBar()
        self.overall_progress_bar.setRange(0, 100)
        self.overall_progress_bar.setValue(0)
        progress_layout.addWidget(self.overall_progress_bar)

        # Current status & Worker states
        self.current_instrument_label = QLabel("Current Instrument: None")
        progress_layout.addWidget(self.current_instrument_label)

        self.worker_states_label = QLabel("Worker States: IDLE")
        self.worker_states_label.setStyleSheet("color: #94A3B8; font-size: 9pt;")
        progress_layout.addWidget(self.worker_states_label)

        # Telemetry Stats Grid
        stats_layout = QGridLayout()

        stats_layout.addWidget(QLabel("Completed Jobs:"), 0, 0)
        self.processed_count_label = QLabel("0")
        stats_layout.addWidget(self.processed_count_label, 0, 1)

        stats_layout.addWidget(QLabel("Success Jobs:"), 0, 2)
        self.success_count_label = QLabel("0")
        stats_layout.addWidget(self.success_count_label, 0, 3)

        stats_layout.addWidget(QLabel("Failed Jobs:"), 0, 4)
        self.failure_count_label = QLabel("0")
        stats_layout.addWidget(self.failure_count_label, 0, 5)

        stats_layout.addWidget(QLabel("Success Rate:"), 1, 0)
        self.success_rate_label = QLabel("100%")
        stats_layout.addWidget(self.success_rate_label, 1, 1)

        stats_layout.addWidget(QLabel("Active Workers:"), 1, 2)
        self.active_workers_label = QLabel("0")
        stats_layout.addWidget(self.active_workers_label, 1, 3)

        stats_layout.addWidget(QLabel("Throughput:"), 1, 4)
        self.candles_sec_label = QLabel("0.0 candles/s")
        stats_layout.addWidget(self.candles_sec_label, 1, 5)

        stats_layout.addWidget(QLabel("Avg Latency (P50/P95):"), 2, 0)
        self.latency_label = QLabel("0 ms")
        stats_layout.addWidget(self.latency_label, 2, 1)

        stats_layout.addWidget(QLabel("429 Throttles:"), 2, 2)
        self.count_429_label = QLabel("0")
        stats_layout.addWidget(self.count_429_label, 2, 3)

        stats_layout.addWidget(QLabel("Time Elapsed:"), 2, 4)
        self.time_elapsed_label = QLabel("00:00:00")
        stats_layout.addWidget(self.time_elapsed_label, 2, 5)

        stats_layout.addWidget(QLabel("Agg Wall / Worker Time:"), 3, 0)
        self.agg_time_label = QLabel("0.0s / 0.0s")
        stats_layout.addWidget(self.agg_time_label, 3, 1)

        stats_layout.addWidget(QLabel("DB Wall Time:"), 3, 2)
        self.db_time_label = QLabel("0.0s")
        stats_layout.addWidget(self.db_time_label, 3, 3)

        stats_layout.addWidget(QLabel("Pipeline Status:"), 3, 4)
        self.pipeline_status_label = QLabel("Ready")
        stats_layout.addWidget(self.pipeline_status_label, 3, 5)

        progress_layout.addLayout(stats_layout)
        layout.addWidget(progress_group)

        # Control Buttons
        controls_layout = QHBoxLayout()
        self.start_btn = QPushButton("Start Update Data (Smart Resume)")
        self.start_btn.setStyleSheet("background-color: #16A34A; color: white; font-weight: bold; padding: 8px 18px;")
        self.start_btn.clicked.connect(self.start_download)
        controls_layout.addWidget(self.start_btn)

        self.check_prev_btn = QPushButton("Check Previous Data")
        self.check_prev_btn.setStyleSheet("background-color: #2563EB; color: white; font-weight: bold;")
        self.check_prev_btn.clicked.connect(lambda: self.check_previous_updated_data(show_dialog=True))
        controls_layout.addWidget(self.check_prev_btn)

        self.stop_btn = QPushButton("Stop")
        self.stop_btn.clicked.connect(self.stop_download)
        self.stop_btn.setEnabled(False)
        controls_layout.addWidget(self.stop_btn)

        self.reload_btn = QPushButton("Reload Instruments")
        self.reload_btn.setToolTip("Reload instruments from INSTRUMENTS.csv")
        self.reload_btn.clicked.connect(self.load_instruments)
        controls_layout.addWidget(self.reload_btn)

        controls_layout.addStretch()
        layout.addLayout(controls_layout)

    def setup_log_tab(self):
        """Setup the Log Viewer Tab"""
        layout = QVBoxLayout(self.log_tab)

        log_controls = QHBoxLayout()
        self.log_level_combo = QComboBox()
        self.log_level_combo.addItems(["ALL", "INFO", "SUCCESS", "WARNING", "ERROR"])
        self.log_level_combo.currentTextChanged.connect(self.filter_log)
        log_controls.addWidget(QLabel("Filter Level:"))
        log_controls.addWidget(self.log_level_combo)

        log_controls.addStretch()

        clear_log_btn = QPushButton("Clear Log")
        clear_log_btn.clicked.connect(self.clear_log)
        log_controls.addWidget(clear_log_btn)

        save_log_btn = QPushButton("Save Log")
        save_log_btn.clicked.connect(self.save_log)
        log_controls.addWidget(save_log_btn)

        layout.addLayout(log_controls)

        self.log_text = QTextEdit()
        self.log_text.setReadOnly(True)
        self.log_text.setFont(QFont("Consolas", 10))
        layout.addWidget(self.log_text)

        self.log_entries = []

    def setup_data_browser_tab(self):
        """Setup Data Browser Tab with colored OHLC grid"""
        layout = QVBoxLayout(self.data_browser_tab)

        browser_controls = QHBoxLayout()
        browser_controls.addWidget(QLabel("Data Directory:"))

        self.data_dir_path = QLineEdit()
        self.data_dir_path.setReadOnly(True)
        self.data_dir_path.setText(self.config.parquet_dir)
        self.data_dir_path.setVisible(False)
        browser_controls.addWidget(self.data_dir_path)

        browse_dir_btn = QPushButton("Browse")
        browse_dir_btn.clicked.connect(self.browse_data_directory)
        browser_controls.addWidget(browse_dir_btn)

        refresh_btn = QPushButton("Refresh")
        refresh_btn.clicked.connect(self.refresh_data_browser)
        browser_controls.addWidget(refresh_btn)

        browser_controls.addStretch()
        layout.addLayout(browser_controls)

        splitter = QSplitter(Qt.Horizontal)

        # Left side - Directory Tree
        left_widget = QWidget()
        left_layout = QVBoxLayout(left_widget)
        left_layout.setContentsMargins(0, 0, 0, 0)
        left_layout.addWidget(QLabel("Data Folders & Timeframe Files:"))

        self.data_tree = QTreeWidget()
        self.data_tree.setHeaderLabels(["Name", "Type", "Size / Candles", "Modified"])
        self.data_tree.setColumnWidth(0, 250)
        self.data_tree.setColumnWidth(1, 80)
        self.data_tree.setColumnWidth(2, 120)
        self.data_tree.setColumnWidth(3, 150)
        self.data_tree.itemClicked.connect(self.on_tree_item_clicked)
        self.data_tree.itemExpanded.connect(self.on_tree_item_expanded)
        left_layout.addWidget(self.data_tree)

        splitter.addWidget(left_widget)

        # Right side - Data Preview
        right_widget = QWidget()
        right_layout = QVBoxLayout(right_widget)
        right_layout.setContentsMargins(0, 0, 0, 0)

        # File Info Box
        file_info_group = QGroupBox("File / Table Details")
        file_info_layout = QGridLayout(file_info_group)

        file_info_layout.addWidget(QLabel("Target:"), 0, 0)
        self.file_name_label = QLabel("-")
        file_info_layout.addWidget(self.file_name_label, 0, 1)

        file_info_layout.addWidget(QLabel("Total Rows:"), 0, 2)
        self.file_rows_label = QLabel("-")
        file_info_layout.addWidget(self.file_rows_label, 0, 3)

        file_info_layout.addWidget(QLabel("Size:"), 1, 0)
        self.file_size_label = QLabel("-")
        file_info_layout.addWidget(self.file_size_label, 1, 1)

        file_info_layout.addWidget(QLabel("Date Range:"), 1, 2)
        self.file_date_range_label = QLabel("-")
        file_info_layout.addWidget(self.file_date_range_label, 1, 3)

        right_layout.addWidget(file_info_group)

        # Preview Controls
        preview_controls = QHBoxLayout()
        self.show_all_checkbox = QCheckBox("Show All Rows")
        self.show_all_checkbox.setChecked(False)
        self.show_all_checkbox.stateChanged.connect(self.on_show_all_changed)
        preview_controls.addWidget(self.show_all_checkbox)

        preview_controls.addWidget(QLabel("Limit:"))
        self.rows_spinbox = QSpinBox()
        self.rows_spinbox.setRange(10, 10000)
        self.rows_spinbox.setValue(100)
        self.rows_spinbox.setSingleStep(50)
        preview_controls.addWidget(self.rows_spinbox)

        load_preview_btn = QPushButton("Load Preview")
        load_preview_btn.clicked.connect(self.load_data_preview)
        preview_controls.addWidget(load_preview_btn)

        cancel_load_btn = QPushButton("Cancel")
        cancel_load_btn.clicked.connect(self.cancel_preview_load)
        preview_controls.addWidget(cancel_load_btn)

        export_btn = QPushButton("Export View")
        export_btn.clicked.connect(self.export_current_view)
        preview_controls.addWidget(export_btn)

        quick_stats_btn = QPushButton("Show Statistics")
        quick_stats_btn.clicked.connect(self.show_file_statistics)
        preview_controls.addWidget(quick_stats_btn)

        preview_controls.addStretch()
        right_layout.addLayout(preview_controls)

        self.preview_progress_bar = QProgressBar()
        self.preview_progress_bar.setVisible(False)
        right_layout.addWidget(self.preview_progress_bar)

        self.data_preview_table = QTableWidget()
        self.data_preview_table.setAlternatingRowColors(True)
        right_layout.addWidget(self.data_preview_table)

        splitter.addWidget(right_widget)
        splitter.setStretchFactor(0, 1)
        splitter.setStretchFactor(1, 3)
        layout.addWidget(splitter)

        self.populate_data_tree()

    # =========================================================================
    # EVENT HANDLERS & SLOTS
    # =========================================================================

    def on_worker_count_changed(self, value):
        self.num_parallel_workers = value
        self.log_message(f"Parallel workers configured to {value}", "INFO")

    def on_rps_changed(self, value):
        self.config.rate_limit.requests_per_second = float(value)
        self.log_message(f"Central rate limit adjusted to {value} req/s", "INFO")

    def load_instruments(self):
        """Load instruments from CSV file quickly and trigger background data inspection"""
        if not os.path.exists(self.instruments_file):
            self.log_message(f"Instruments file not found: {self.instruments_file}", "WARNING")
            return

        try:
            instruments_df = pd.read_csv(self.instruments_file, header=None)
            self.instruments = []

            for _, row in instruments_df.iterrows():
                line = str(row[0]).strip()
                if line and ':' in line:
                    parts = line.split(':', 1)
                    key = parts[0].strip()
                    name = parts[1].strip() if len(parts) > 1 else key
                    self.instruments.append({'key': key, 'name': name})

            # Fast initial table setup without heavy DuckDB queries
            self.instrument_row_map = {}
            self.instruments_table.setUpdatesEnabled(False)
            self.instruments_table.setSortingEnabled(False)
            self.instruments_table.setRowCount(len(self.instruments))
            for i, inst in enumerate(self.instruments):
                key = inst['key']
                name = inst['name']
                self.instrument_row_map[key] = i
                self.instrument_row_map[name] = i

                it_key = QTableWidgetItem(key)
                it_name = QTableWidgetItem(name)
                it_status = QTableWidgetItem("Inspecting...")
                it_status.setForeground(QBrush(QColor("#94A3B8")))
                it_range = QTableWidgetItem("-")
                it_candles = QTableWidgetItem("0")
                it_candles.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
                it_resume = QTableWidgetItem("-")
                it_missing = QTableWidgetItem("-")

                self.instruments_table.setItem(i, 0, it_key)
                self.instruments_table.setItem(i, 1, it_name)
                self.instruments_table.setItem(i, 2, it_status)
                self.instruments_table.setItem(i, 3, it_range)
                self.instruments_table.setItem(i, 4, it_candles)
                self.instruments_table.setItem(i, 5, it_resume)
                self.instruments_table.setItem(i, 6, it_missing)

            self.instruments_table.setUpdatesEnabled(True)

            self.log_message(f"Loaded {len(self.instruments)} instruments. Inspecting previous data in background...", "INFO")
            # Start background inspection non-blocking
            self.check_previous_updated_data(show_dialog=False)
        except Exception as e:
            self.log_message(f"Error loading instruments: {str(e)}", "ERROR")

    def update_instruments_table(self):
        """Refresh instruments table with non-blocking check of previous updated data"""
        self.check_previous_updated_data(show_dialog=False)

    def check_previous_updated_data(self, show_dialog: bool = False) -> dict:
        """
        Inspect previously updated data across all instruments in background QThread.
        Completely non-blocking - avoids (Not Responding) freeze.
        """
        if not self.instruments:
            if show_dialog:
                QMessageBox.warning(self, "Warning", "No instruments loaded to inspect.")
            return {"total": 0, "up_to_date": 0, "partial": 0, "pending": 0, "total_candles": 0}

        if self.inspection_worker and self.inspection_worker.isRunning():
            self.status_bar.showMessage("Previous data inspection is running in background...")
            return self.last_summary or {"total": len(self.instruments)}

        self.status_bar.showMessage("Inspecting previous updated data in background...")
        self.check_prev_btn.setEnabled(False)

        self.inspection_worker = PreviousDataInspectionWorker(
            instruments=self.instruments,
            store=self.store,
            config=self.config,
            parent=self
        )
        self.inspection_worker.inspection_complete.connect(
            lambda summary, row_data: self._on_inspection_complete(summary, row_data, show_dialog)
        )
        self.inspection_worker.inspection_error.connect(self._on_inspection_error)
        self.inspection_worker.start()

        return self.last_summary or {"total": len(self.instruments)}

    def _on_inspection_complete(self, summary: dict, row_data: list, show_dialog: bool = False):
        """Handle completed inspection results on the main UI thread with fast atomic update"""
        self.check_prev_btn.setEnabled(True)
        self.last_summary = summary

        self.instruments_table.setUpdatesEnabled(False)
        self.instruments_table.setSortingEnabled(False)

        for i, item in enumerate(row_data):
            if i >= self.instruments_table.rowCount():
                break

            it_key = self.instruments_table.item(i, 0)
            if it_key is None:
                it_key = QTableWidgetItem(item['key'])
                self.instruments_table.setItem(i, 0, it_key)
            else:
                it_key.setText(item['key'])

            it_name = self.instruments_table.item(i, 1)
            if it_name is None:
                it_name = QTableWidgetItem(item['name'])
                self.instruments_table.setItem(i, 1, it_name)
            else:
                it_name.setText(item['name'])

            it_status = self.instruments_table.item(i, 2)
            if it_status is None:
                it_status = QTableWidgetItem(item['status_text'])
                it_status.setFont(QFont("Segoe UI", 9, QFont.Bold))
                self.instruments_table.setItem(i, 2, it_status)
            else:
                it_status.setText(item['status_text'])
            it_status.setForeground(QBrush(QColor(item['status_color'])))

            it_range = self.instruments_table.item(i, 3)
            if it_range is None:
                it_range = QTableWidgetItem(item['date_range_str'])
                self.instruments_table.setItem(i, 3, it_range)
            else:
                it_range.setText(item['date_range_str'])

            it_candles = self.instruments_table.item(i, 4)
            if it_candles is None:
                it_candles = QTableWidgetItem(f"{item['cnt']:,}")
                it_candles.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
                self.instruments_table.setItem(i, 4, it_candles)
            else:
                it_candles.setText(f"{item['cnt']:,}")

            it_resume = self.instruments_table.item(i, 5)
            if it_resume is None:
                it_resume = QTableWidgetItem(item['resume_from'])
                self.instruments_table.setItem(i, 5, it_resume)
            else:
                it_resume.setText(item['resume_from'])

            if "Complete" in item['resume_from']:
                it_resume.setForeground(QBrush(QColor("#34D399")))
            elif "Full" in item['resume_from']:
                it_resume.setForeground(QBrush(QColor("#94A3B8")))
            else:
                it_resume.setForeground(QBrush(QColor("#FBBF24")))
                it_resume.setFont(QFont("Segoe UI", 9, QFont.Bold))

            it_missing = self.instruments_table.item(i, 6)
            if it_missing is None:
                it_missing = QTableWidgetItem(item['missing_span'])
                self.instruments_table.setItem(i, 6, it_missing)
            else:
                it_missing.setText(item['missing_span'])

        self.instruments_table.setUpdatesEnabled(True)
        self.instruments_table.setSortingEnabled(True)

        # Update summary banner labels
        self.lbl_stat_total_candles.setText(f"{summary['total_candles']:,}")
        self.lbl_stat_uptodate.setText(f"{summary['up_to_date']} / {summary['total']}")
        self.lbl_stat_partial.setText(f"{summary['partial']} / {summary['total']}")
        self.lbl_stat_pending.setText(f"{summary['pending']} / {summary['total']}")

        # Log inspection report
        self.log_message(f"Total Configured Instruments : {summary['total']}", "INFO")
        self.log_message(f"Total Previous 1m Candles    : {summary['total_candles']:,} stored in DuckDB & Parquet", "INFO")
        self.log_message(f"Already Fully Up-to-Date     : {summary['up_to_date']} instruments (SKIPPED in download)", "SUCCESS")
        self.log_message(f"Partially Updated            : {summary['partial']} instruments (RESUMING from latest candle)", "WARNING" if summary['partial'] > 0 else "INFO")
        self.log_message(f"Pending / Not Started        : {summary['pending']} instruments", "INFO")
        self.log_message("Smart Resume Ready: Ready to continue update without restarting.", "SUCCESS")

        self.status_bar.showMessage(
            f"Previous data check complete: {summary['total_candles']:,} candles | {summary['up_to_date']} Up-to-Date | {summary['partial']} Partial | {summary['pending']} Pending",
            5000
        )

        if show_dialog:
            default_start_str = self.config.historical.default_start_date
            msg = (
                f"<b>Previous Updated Data Inspection Summary:</b><br><br>"
                f"• <b>Total Instruments Configured:</b> {summary['total']}<br>"
                f"• <b>Total 1m Candles in Store:</b> {summary['total_candles']:,}<br><br>"
                f"• <span style='color: #10B981;'><b>✓ Fully Up-to-Date:</b></span> {summary['up_to_date']} instruments (will be skipped)<br>"
                f"• <span style='color: #FBBF24;'><b>↻ Partially Updated:</b></span> {summary['partial']} instruments (will resume from last candle)<br>"
                f"• <span style='color: #94A3B8;'><b>⏳ Pending / New:</b></span> {summary['pending']} instruments (will fetch from {default_start_str})<br><br>"
                f"<b>Resume Strategy:</b><br>"
                f"Starting update will <b>preserve all previous data</b> and continue strictly from where each instrument left off."
            )
            QMessageBox.information(self, "Previous Data Check", msg)

    def _on_inspection_error(self, err_msg: str):
        self.check_prev_btn.setEnabled(True)
        self.log_message(f"Error inspecting previous data: {err_msg}", "ERROR")
        self.status_bar.showMessage(f"Inspection error: {err_msg}", 5000)

    def start_download(self):
        """Start non-blocking parallel download with smart resume and disconnect all other API resources"""
        if not self.instruments:
            QMessageBox.warning(self, "Warning", "No instruments loaded")
            return

        if not self.config.access_token:
            QMessageBox.critical(self, "Error", "ACCESS_TOKEN not found in config/.env")
            return

        # Check if all instruments are already known to be up-to-date
        if self.last_summary and self.last_summary["pending"] == 0 and self.last_summary["partial"] == 0 and self.last_summary["total"] > 0:
            QMessageBox.information(
                self, "Already Up-to-Date",
                f"All {self.last_summary['total']} instruments are already completely up-to-date!\n\n"
                f"Total stored candles: {self.last_summary['total_candles']:,}\n"
                f"No additional downloads required."
            )
            return

        # Cancel any active inspection worker before starting download
        if self.inspection_worker and self.inspection_worker.isRunning():
            self.inspection_worker.stop()
            self.inspection_worker.wait(300)

        # 1. NOTIFY APPLICATION TO DISCONNECT LIVE WEBSOCKET & PAUSE ALL OTHER RESOURCES
        self.updation_started.emit()

        # Extra safety check: Disconnect UpstoxMarketFeed singleton directly
        try:
            from upstox.fetch import UpstoxMarketFeed
            feed = UpstoxMarketFeed.get_instance()
            if feed and getattr(feed, 'is_connected', False):
                feed.stop()
        except Exception:
            pass

        self.start_btn.setEnabled(False)
        self.stop_btn.setEnabled(True)
        self.check_prev_btn.setEnabled(False)
        self.is_downloading = True

        self.overall_progress_bar.setValue(0)
        self.processed_count_label.setText("0")
        self.success_count_label.setText("0")
        self.failure_count_label.setText("0")
        self.success_rate_label.setText("100%")
        self.active_workers_label.setText(str(self.num_parallel_workers))

        self.start_time = datetime.now()
        if hasattr(self, 'elapsed_timer') and self.elapsed_timer:
            self.elapsed_timer.stop()
        self.elapsed_timer = QTimer(self)
        self.elapsed_timer.timeout.connect(self.update_elapsed_time)
        self.elapsed_timer.start(1000)

        self.log_message(
            "⚡ Historical Data Updation Started: Disconnected all other software API resources for maximum throughput.",
            "SUCCESS"
        )

        # Launch background QThread
        self.download_manager = ParallelDownloadManager(
            instruments=self.instruments,
            config=self.config,
            num_workers=self.num_parallel_workers,
            parent=self
        )
        self.download_manager.log_signal.connect(self.log_message)
        self.download_manager.progress_signal.connect(self.update_overall_progress)
        self.download_manager.instrument_progress.connect(self.update_instrument_progress)
        self.download_manager.telemetry_signal.connect(self.update_telemetry)
        self.download_manager.all_complete.connect(self.on_download_complete)
        self.download_manager.finished.connect(self.on_download_complete)
        self.download_manager.start()

        self.status_bar.showMessage("Updating historical data in parallel (All other software resources disconnected)...")

    def stop_download(self):
        """Request stop of running downloader"""
        if hasattr(self, 'download_manager') and self.download_manager and self.download_manager.isRunning():
            reply = QMessageBox.question(
                self, 'Confirm Stop', 'Are you sure you want to stop the download process?',
                QMessageBox.Yes | QMessageBox.No, QMessageBox.No
            )
            if reply == QMessageBox.Yes:
                self.stop_btn.setEnabled(False)
                self.status_bar.showMessage("Stopping workers...")
                self.pipeline_status_label.setText("Stopping...")
                self.download_manager.stop()
                self.updation_finished.emit()

    def scan_gaps(self):
        """Execute historical gap scanner across all instruments"""
        gap_detector = GapDetector(self.store)
        total_gaps = 0
        self.log_message("Starting historical gap scan...", "INFO")

        for i, inst in enumerate(self.instruments):
            gaps = gap_detector.find_gaps(inst["key"], max_allowed_gap_minutes=10)
            if gaps:
                total_gaps += len(gaps)
                for g in gaps:
                    self.log_message(
                        f"Gap detected for {inst['name']}: {g['from_date']} ({g['missing_minutes']} mins)",
                        "WARNING"
                    )
            if (i + 1) % 10 == 0:
                QApplication.processEvents()

        if total_gaps == 0:
            self.log_message("Gap scan complete: No historical gaps found.", "SUCCESS")
            QMessageBox.information(self, "Gap Scan", "All historical 1-minute datasets are complete with no gaps!")
        else:
            self.log_message(f"Gap scan complete: Found {total_gaps} gaps across instruments.", "WARNING")
            QMessageBox.warning(self, "Gap Scan", f"Detected {total_gaps} gaps. Chunks will be fetched during next sync.")

    def rebuild_derived_timeframes(self):
        """Explicit separate operation to rebuild all derived timeframes from master 1-minute dataset"""
        if not self.instruments:
            QMessageBox.warning(self, "Warning", "No instruments loaded")
            return

        reply = QMessageBox.question(
            self, 'Confirm Rebuild',
            'This will execute a full SQL rebuild of all derived timeframes (5m, 10m, 15m, 30m, 1h, 1D, 1mo) directly from the 1-minute master DuckDB store.\n\nProceed?',
            QMessageBox.Yes | QMessageBox.No, QMessageBox.No
        )
        if reply != QMessageBox.Yes:
            return

        self.log_message("Starting full rebuild of all derived timeframes from master store...", "INFO")
        self.status_bar.showMessage("Rebuilding derived timeframes...")
        t0 = time.perf_counter()

        from HistoricalD.aggregator import TimeframeAggregator
        agg = TimeframeAggregator(self.store)

        total_rebuilt = 0
        for i, inst in enumerate(self.instruments):
            try:
                res = agg.aggregate_all(inst["key"])
                self.log_message(f"Rebuilt derived timeframes for {inst['name']}: {res}", "SUCCESS")
                total_rebuilt += 1
            except Exception as e:
                self.log_message(f"Rebuild failed for {inst['name']}: {e}", "ERROR")
            if (i + 1) % 5 == 0:
                QApplication.processEvents()

        elapsed = time.perf_counter() - t0
        self.log_message(f"Full derived timeframe rebuild complete for {total_rebuilt} instruments in {elapsed:.2f}s", "SUCCESS")
        self.status_bar.showMessage("Derived timeframes rebuild complete")
        QMessageBox.information(self, "Rebuild Complete", f"Rebuilt all derived timeframes for {total_rebuilt} instruments in {elapsed:.2f}s")

    @pyqtSlot(int, int)
    def update_overall_progress(self, current: int, total: int):
        self.overall_progress_label.setText(f"Overall Progress: {current}/{total} Jobs")
        if total > 0:
            self.overall_progress_bar.setValue(int((current / total) * 100))
        self.processed_count_label.setText(str(current))

    @pyqtSlot(str, int)
    def update_instrument_progress(self, instrument_name: str, progress: int):
        self.current_instrument_label.setText(f"Current Instrument: {instrument_name} ({progress}%)")

        # Dynamic row status update in table
        row = getattr(self, 'instrument_row_map', {}).get(instrument_name)
        if row is not None and row < self.instruments_table.rowCount():
            item_status = self.instruments_table.item(row, 2)
            if item_status:
                if progress >= 100:
                    item_status.setText("[OK] Up-to-Date")
                    item_status.setForeground(QBrush(QColor("#34D399")))
                    item_resume = self.instruments_table.item(row, 5)
                    if item_resume:
                        item_resume.setText("Complete (Skipped)")
                        item_resume.setForeground(QBrush(QColor("#34D399")))
                    item_missing = self.instruments_table.item(row, 6)
                    if item_missing:
                        item_missing.setText("0 days (Up to date)")
                else:
                    item_status.setText(f"Downloading ({progress}%)")
                    item_status.setForeground(QBrush(QColor("#60A5FA")))

    @pyqtSlot(dict)
    def update_telemetry(self, telemetry: dict):
        if "success_jobs" in telemetry:
            self.success_count_label.setText(str(telemetry["success_jobs"]))
        if "failed_jobs" in telemetry:
            self.failure_count_label.setText(str(telemetry["failed_jobs"]))
        if "active_workers" in telemetry:
            self.active_workers_label.setText(str(telemetry["active_workers"]))
        if "candles_per_sec" in telemetry:
            self.candles_sec_label.setText(f"{telemetry['candles_per_sec']:.1f} c/s")
        if "count_429" in telemetry:
            self.count_429_label.setText(str(telemetry["count_429"]))
        if "avg_latency_ms" in telemetry:
            p50 = telemetry.get("p50_latency_ms", 0.0)
            p95 = telemetry.get("p95_latency_ms", 0.0)
            self.latency_label.setText(f"{telemetry['avg_latency_ms']:.0f}ms (P50: {p50:.0f} / P95: {p95:.0f})")

        # Worker States
        if "worker_states" in telemetry:
            states = telemetry["worker_states"]
            counts = {}
            for w, st in states.items():
                counts[st] = counts.get(st, 0) + 1
            summary_parts = [f"{st}: {cnt}" for st, cnt in sorted(counts.items())]
            self.worker_states_label.setText("Worker States: " + " | ".join(summary_parts))

        # Dual Aggregation Timings (Wall Time vs Accumulated Worker Time)
        agg_wall = telemetry.get("aggregation_wall_time_sec", 0.0)
        agg_worker = telemetry.get("aggregation_worker_time_sec", 0.0)
        self.agg_time_label.setText(f"{agg_wall:.2f}s / {agg_worker:.2f}s")

        # DB Write Wall Time
        db_wall = telemetry.get("db_write_wall_time_sec", 0.0)
        self.db_time_label.setText(f"{db_wall:.2f}s")

        self.pipeline_status_label.setText("Running (Decoupled)")

        total = int(self.processed_count_label.text())
        success = int(self.success_count_label.text())
        if total > 0:
            self.success_rate_label.setText(f"{(success / total) * 100:.1f}%")

    @pyqtSlot()
    def on_download_complete(self):
        self.start_btn.setEnabled(True)
        self.stop_btn.setEnabled(False)
        self.check_prev_btn.setEnabled(True)

        if not getattr(self, 'is_downloading', False):
            return
        self.is_downloading = False

        if hasattr(self, 'elapsed_timer') and self.elapsed_timer.isActive():
            self.elapsed_timer.stop()

        # Emit updation_finished signal so all other software API resources are restored
        self.updation_finished.emit()

        # Non-blocking update of table to reflect downloaded data
        self.update_instruments_table()

        was_stopped = False
        if hasattr(self, 'download_manager') and self.download_manager and not self.download_manager.is_running:
            was_stopped = True

        if was_stopped:
            self.pipeline_status_label.setText("Stopped")
            self.status_bar.showMessage("Download stopped. Software resources restored.")
            self.log_message("Historical data update process stopped by user. Live resources restored.", "WARNING")
            QMessageBox.information(
                self, "Stopped",
                f"Historical data update was stopped by user.\n\n"
                f"Completed Jobs: {self.processed_count_label.text()}\n"
                f"Success Jobs: {self.success_count_label.text()}\n"
                f"Failed Jobs: {self.failure_count_label.text()}\n\n"
                f"All live feeds and software resources have been restored."
            )
        else:
            self.pipeline_status_label.setText("Idle / Complete")
            self.status_bar.showMessage("Download complete. Software resources restored.")
            self.log_message("Historical data update process finished. Live resources restored.", "SUCCESS")

            QMessageBox.information(
                self, "Complete",
                f"Historical data update complete!\n\n"
                f"Success Jobs: {self.success_count_label.text()}\n"
                f"Failed Jobs: {self.failure_count_label.text()}\n"
                f"Success Rate: {self.success_rate_label.text()}\n"
                f"Agg Wall / Worker: {self.agg_time_label.text()}\n\n"
                f"All live feeds and software resources have been restored."
            )

    def closeEvent(self, event):
        """Cleanly handle window close while download is running"""
        if hasattr(self, 'download_manager') and self.download_manager and self.download_manager.isRunning():
            reply = QMessageBox.question(
                self, 'Confirm Close',
                'A download is currently running. Do you want to stop it and exit?',
                QMessageBox.Yes | QMessageBox.No, QMessageBox.No
            )
            if reply == QMessageBox.Yes:
                self.download_manager.stop()
                self.download_manager.wait(2000)
                self.updation_finished.emit()
                event.accept()
            else:
                event.ignore()
        else:
            event.accept()

    def update_elapsed_time(self):
        if hasattr(self, 'start_time') and self.start_time:
            elapsed = datetime.now() - self.start_time
            hrs, rem = divmod(elapsed.seconds, 3600)
            mins, secs = divmod(rem, 60)
            self.time_elapsed_label.setText(f"{hrs:02d}:{mins:02d}:{secs:02d}")

    # =========================================================================
    # LOGGING
    # =========================================================================

    @pyqtSlot(str, str)
    def log_message(self, message: str, level: str = "INFO"):
        """Thread-safe, non-blocking log queueing (drained smoothly by QTimer)"""
        timestamp = datetime.now().strftime("%H:%M:%S")
        self.log_queue.put((timestamp, level, message))

    def process_log_queue(self):
        """Batched log renderer running every 80ms to keep GUI 100% fluid without freezing"""
        if self.log_queue.empty():
            return

        color_map = {
            "ERROR": "#ff6b6b",
            "WARNING": "#ffd93d",
            "SUCCESS": "#51cf66",
            "INFO": "#74c0fc"
        }
        current_filter = self.log_level_combo.currentText()
        new_html_chunks = []

        count = 0
        while not self.log_queue.empty() and count < 200:
            count += 1
            timestamp, level, message = self.log_queue.get()
            color = color_map.get(level, "#d4d4d4")
            log_entry = f'<span style="color: {color}">[{timestamp}] {level}: {message}</span>'
            self.log_entries.append((level, log_entry))

            if current_filter == "ALL" or current_filter == level:
                new_html_chunks.append(log_entry)

        # Cap entries to prevent excessive memory usage
        if len(self.log_entries) > 5000:
            self.log_entries = self.log_entries[-4000:]

        if new_html_chunks:
            cursor = self.log_text.textCursor()
            cursor.movePosition(QTextCursor.End)
            cursor.insertHtml("<br>".join(new_html_chunks) + "<br>")
            self.log_text.setTextCursor(cursor)
            self.log_text.ensureCursorVisible()

    def filter_log(self, level: str):
        self.log_text.clear()
        matching = [entry_text for entry_level, entry_text in self.log_entries if level == "ALL" or level == entry_level]
        if matching:
            cursor = self.log_text.textCursor()
            cursor.insertHtml("<br>".join(matching) + "<br>")
            self.log_text.setTextCursor(cursor)
            self.log_text.ensureCursorVisible()

    def clear_log(self):
        self.log_text.clear()
        self.log_entries.clear()

    def save_log(self):
        file_path, _ = QFileDialog.getSaveFileName(
            self, "Save Log", "download_log.txt", "Text Files (*.txt);;All Files (*)"
        )
        if file_path:
            try:
                with open(file_path, 'w', encoding='utf-8') as f:
                    for _, entry_text in self.log_entries:
                        import re
                        clean = re.sub(r'<[^>]+>', '', entry_text)
                        f.write(clean + '\n')
                self.log_message(f"Log saved to {file_path}", "SUCCESS")
            except Exception as e:
                self.log_message(f"Error saving log: {str(e)}", "ERROR")

    # =========================================================================
    # DATA BROWSER & VISUALIZATION
    # =========================================================================

    def browse_data_directory(self):
        dir_path = QFileDialog.getExistingDirectory(self, "Select Data Directory", self.data_dir_path.text())
        if dir_path:
            self.data_dir_path.setText(dir_path)
            self.refresh_data_browser()

    def refresh_data_browser(self):
        self.data_preview_table.clear()
        self.data_preview_table.setRowCount(0)
        self.data_preview_table.setColumnCount(0)
        self.file_name_label.setText("-")
        self.file_rows_label.setText("-")
        self.file_size_label.setText("-")
        self.file_date_range_label.setText("-")
        self.populate_data_tree()

    def populate_data_tree(self):
        self.data_tree.clear()
        data_dir = self.data_dir_path.text()
        if not os.path.exists(data_dir):
            return

        root_item = QTreeWidgetItem(self.data_tree)
        root_item.setText(0, os.path.basename(data_dir))
        root_item.setText(1, "Folder")
        root_item.setData(0, Qt.UserRole, data_dir)

        for item in sorted(os.listdir(data_dir)):
            item_path = os.path.join(data_dir, item)
            if os.path.isdir(item_path):
                folder_item = QTreeWidgetItem(root_item)
                folder_item.setText(0, item)
                folder_item.setText(1, "Instrument")
                folder_item.setData(0, Qt.UserRole, item_path)

                sub_items = os.listdir(item_path)
                folder_item.setText(2, f"{len(sub_items)} items")

                if sub_items:
                    placeholder = QTreeWidgetItem(folder_item)
                    placeholder.setText(0, "Loading...")

        self.data_tree.expandItem(root_item)

    def on_tree_item_expanded(self, item):
        if item.childCount() == 1 and item.child(0).text(0) == "Loading...":
            item.removeChild(item.child(0))
            folder_path = item.data(0, Qt.UserRole)
            if folder_path and os.path.exists(folder_path):
                for sub_name in sorted(os.listdir(folder_path)):
                    sub_path = os.path.join(folder_path, sub_name)
                    child_item = QTreeWidgetItem(item)
                    child_item.setText(0, sub_name)
                    child_item.setData(0, Qt.UserRole, sub_path)

                    if os.path.isdir(sub_path):
                        child_item.setText(1, "Directory")
                        inner = os.listdir(sub_path)
                        child_item.setText(2, f"{len(inner)} items")
                        if inner:
                            placeholder = QTreeWidgetItem(child_item)
                            placeholder.setText(0, "Loading...")
                    elif sub_name.endswith('.parquet'):
                        child_item.setText(1, "Parquet")
                        size_bytes = os.path.getsize(sub_path)
                        size_str = f"{size_bytes / 1024:.1f} KB" if size_bytes < 1024 * 1024 else f"{size_bytes / (1024*1024):.1f} MB"
                        child_item.setText(2, size_str)
                        mod_time = os.path.getmtime(sub_path)
                        child_item.setText(3, datetime.fromtimestamp(mod_time).strftime("%Y-%m-%d %H:%M"))
                    elif sub_name.endswith('.csv'):
                        child_item.setText(1, "CSV")
                        size_bytes = os.path.getsize(sub_path)
                        size_str = f"{size_bytes / 1024:.1f} KB" if size_bytes < 1024 * 1024 else f"{size_bytes / (1024*1024):.1f} MB"
                        child_item.setText(2, size_str)
                        mod_time = os.path.getmtime(sub_path)
                        child_item.setText(3, datetime.fromtimestamp(mod_time).strftime("%Y-%m-%d %H:%M"))

    def on_tree_item_clicked(self, item, column):
        file_path = item.data(0, Qt.UserRole)
        if file_path and os.path.isfile(file_path):
            self.current_file_path = file_path
            self.file_name_label.setText(os.path.basename(file_path))

            size_bytes = os.path.getsize(file_path)
            size_str = f"{size_bytes / 1024:.1f} KB" if size_bytes < 1024 * 1024 else f"{size_bytes / (1024*1024):.1f} MB"
            self.file_size_label.setText(size_str)

            # Read date range and row count
            try:
                if file_path.endswith('.parquet'):
                    df_sample = pd.read_parquet(file_path)
                    if 'timestamp' in df_sample.columns and not df_sample.empty:
                        first_date = str(df_sample['timestamp'].iloc[0])[:16]
                        last_date = str(df_sample['timestamp'].iloc[-1])[:16]
                        self.file_date_range_label.setText(f"{first_date} to {last_date}")
                        self.file_rows_label.setText(f"{len(df_sample):,}")
                    else:
                        self.file_date_range_label.setText("N/A")
                else:
                    first_rows = pd.read_csv(file_path, nrows=5)
                    if 'timestamp' in first_rows.columns:
                        first_date = str(first_rows['timestamp'].iloc[0])[:16]
                        with open(file_path, 'rb') as f:
                            f.seek(-min(size_bytes, 4096), 2)
                            last_lines = f.read().decode('utf-8', errors='ignore').strip().split('\n')
                            last_date = last_lines[-1].split(',')[0][:16] if len(last_lines) > 1 else first_date
                        self.file_date_range_label.setText(f"{first_date} to {last_date}")
                    else:
                        self.file_date_range_label.setText("No timestamp column")
            except Exception as e:
                self.file_date_range_label.setText(f"Info error: {e}")

            self.load_data_preview()

    def on_show_all_changed(self, state):
        self.rows_spinbox.setEnabled(state != Qt.Checked)
        if hasattr(self, 'current_file_path') and self.current_file_path:
            self.load_data_preview()

    def cancel_preview_load(self):
        if self.preview_worker and self.preview_worker.isRunning():
            self.preview_worker.stop()
            self.preview_worker.wait(500)
            self.preview_worker = None
            self.preview_progress_bar.setVisible(False)

    def load_data_preview(self):
        if not hasattr(self, 'current_file_path') or not self.current_file_path:
            return

        self.cancel_preview_load()
        self.data_preview_table.clear()
        self.data_preview_table.setRowCount(0)
        self.data_preview_table.setColumnCount(0)

        self.preview_progress_bar.setVisible(True)
        self.preview_progress_bar.setValue(0)

        self.preview_worker = DataPreviewWorker(
            self.current_file_path,
            self.show_all_checkbox.isChecked(),
            self.rows_spinbox.value()
        )
        self.preview_worker.data_loaded.connect(self.on_preview_data_loaded)
        self.preview_worker.loading_error.connect(self.on_preview_load_error)
        self.preview_worker.progress_update.connect(lambda v: self.preview_progress_bar.setValue(v))
        self.preview_worker.start()

    @pyqtSlot(pd.DataFrame, int)
    def on_preview_data_loaded(self, df: pd.DataFrame, total_rows: int):
        self.preview_progress_bar.setVisible(False)
        self.file_rows_label.setText(f"{total_rows:,}")

        if df.empty:
            return

        self.data_preview_table.setColumnCount(len(df.columns))
        self.data_preview_table.setHorizontalHeaderLabels(df.columns.tolist())
        self.data_preview_table.setRowCount(len(df))
        self.data_preview_table.setUpdatesEnabled(False)

        cols = [c.lower() for c in df.columns]
        open_idx = cols.index("open") if "open" in cols else -1
        high_idx = cols.index("high") if "high" in cols else -1
        low_idx = cols.index("low") if "low" in cols else -1
        close_idx = cols.index("close") if "close" in cols else -1
        vol_idx = cols.index("volume") if "volume" in cols else -1

        for r in range(len(df)):
            for c in range(len(df.columns)):
                val = df.iloc[r, c]
                display_str = str(val)
                if isinstance(val, float):
                    display_str = f"{val:.2f}"
                elif isinstance(val, (int, np.integer)):
                    display_str = f"{val:,}"

                item = QTableWidgetItem(display_str)
                item.setFlags(item.flags() & ~Qt.ItemIsEditable)
                item.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)

                # Visual OHLC Coloring
                if c == open_idx:
                    item.setForeground(QBrush(QColor("#60A5FA")))
                elif c == high_idx:
                    item.setForeground(QBrush(QColor("#34D399")))
                elif c == low_idx:
                    item.setForeground(QBrush(QColor("#F87171")))
                elif c == close_idx:
                    prev_c = df.iloc[r - 1, close_idx] if r > 0 and close_idx >= 0 else val
                    if val >= prev_c:
                        item.setForeground(QBrush(QColor("#10B981")))
                    else:
                        item.setForeground(QBrush(QColor("#EF4444")))
                elif c == vol_idx:
                    item.setForeground(QBrush(QColor("#A78BFA")))

                self.data_preview_table.setItem(r, c, item)

        self.data_preview_table.setUpdatesEnabled(True)
        self.data_preview_table.resizeColumnsToContents()

    @pyqtSlot(str)
    def on_preview_load_error(self, err: str):
        self.preview_progress_bar.setVisible(False)
        self.log_message(f"Data preview error: {err}", "ERROR")

    def show_file_statistics(self):
        if not hasattr(self, 'current_file_path') or not self.current_file_path:
            QMessageBox.information(self, "Info", "Please select a data file first")
            return

        try:
            df = pd.read_csv(self.current_file_path)
            stats = df.describe().to_string()
            QMessageBox.information(self, "Statistics", stats)
        except Exception as e:
            QMessageBox.warning(self, "Error", f"Could not compute statistics: {e}")

    def export_current_view(self):
        if self.data_preview_table.rowCount() == 0:
            QMessageBox.information(self, "Info", "No data to export")
            return
        save_path, _ = QFileDialog.getSaveFileName(self, "Export View", "export.csv", "CSV Files (*.csv)")
        if save_path:
            try:
                headers = [self.data_preview_table.horizontalHeaderItem(c).text() for c in range(self.data_preview_table.columnCount())]
                rows = []
                for r in range(self.data_preview_table.rowCount()):
                    rows.append([self.data_preview_table.item(r, c).text() for c in range(self.data_preview_table.columnCount())])
                pd.DataFrame(rows, columns=headers).to_csv(save_path, index=False)
                QMessageBox.information(self, "Export Complete", f"Exported successfully to {save_path}")
            except Exception as e:
                QMessageBox.warning(self, "Export Error", str(e))

    def apply_styles(self):
        """Trading Terminal Dark Theme"""
        self.setStyleSheet("""
            QMainWindow { background-color: #0F172A; color: #F8FAFC; }
            QWidget { background-color: #0F172A; color: #F8FAFC; font-size: 10pt; }
            QGroupBox { font-weight: bold; border: 1px solid #334155; border-radius: 10px; margin-top: 12px; padding-top: 14px; background-color: #1E293B; }
            QGroupBox::title { subcontrol-origin: margin; left: 12px; padding: 0 8px; color: #60A5FA; }
            QPushButton { background-color: #2563EB; color: white; border: none; border-radius: 8px; padding: 8px 16px; font-weight: 600; }
            QPushButton:hover { background-color: #3B82F6; }
            QPushButton:pressed { background-color: #1D4ED8; }
            QPushButton:disabled { background-color: #334155; color: #94A3B8; }
            QTableWidget { background-color: #1E293B; alternate-background-color: #243247; color: #F8FAFC; border: 1px solid #334155; gridline-color: #334155; selection-background-color: #2563EB; }
            QHeaderView::section { background-color: #172554; color: #E2E8F0; padding: 8px; border: none; font-weight: bold; }
            QTextEdit { background-color: #0B1220; color: #E2E8F0; border: 1px solid #334155; border-radius: 8px; font-family: Consolas; }
            QTreeWidget { background-color: #1E293B; color: #F8FAFC; border: 1px solid #334155; border-radius: 8px; }
            QProgressBar { background-color: #0B1220; border: 1px solid #334155; border-radius: 8px; text-align: center; color: white; height: 20px; }
            QProgressBar::chunk { background-color: #10B981; border-radius: 8px; }
            QLineEdit, QSpinBox, QComboBox { background-color: #1E293B; color: #F8FAFC; border: 1px solid #334155; border-radius: 8px; padding: 4px 8px; }
            QTabWidget::pane { border: 1px solid #334155; background: #0F172A; }
            QTabBar::tab { background: #1E293B; color: #CBD5E1; padding: 10px 18px; margin-right: 2px; border-top-left-radius: 8px; border-top-right-radius: 8px; }
            QTabBar::tab:selected { background: #2563EB; color: white; font-weight: bold; }
            QStatusBar { background-color: #1E293B; color: #E2E8F0; }
        """)

def main():
    app = QApplication(sys.argv)
    app.setApplicationName("Historical Data Updater - Parallel Engine")
    window = HistoricalDataUpdater()
    window.show()
    sys.exit(app.exec_())

if __name__ == "__main__":
    main()