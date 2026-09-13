# APPLICATION/mainui.py
# =============================================================================
# NSE PRO SCREENER v3  |  WORLD-CLASS EDITION  |  PyQt5 GUI
# =============================================================================
# This file contains the complete PyQt5 UI for the NSE Pro Screener.
# It connects to main.py through subprocess calls and displays results in
# a modern, professional interface.
# =============================================================================

import sys
import os
import json
import subprocess
import threading

# Prevent QtWebEngine GPU disk cache access denied error on Windows
os.environ.setdefault("QTWEBENGINE_CHROMIUM_FLAGS", "--disable-gpu-shader-disk-cache --disable-gpu-program-cache")

import pandas as pd
from datetime import datetime
from PyQt5.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QPushButton, QLabel, QComboBox, QLineEdit, QTextEdit, QTableWidget,
    QTableWidgetItem, QTabWidget, QSplitter, QProgressBar, QFileDialog,
    QMessageBox, QGroupBox, QGridLayout, QScrollArea, QCheckBox,
    QSpinBox, QDoubleSpinBox, QFrame
)
from PyQt5.QtCore import (
    Qt, QThread, pyqtSignal, QTimer, QDateTime
)
from PyQt5.QtGui import (
    QFont, QColor, QPalette, QIcon, QPixmap, QTextCursor
)

# =============================================================================
# STYLESHEET - Dark Professional Theme
# =============================================================================

DARK_STYLE = """
QMainWindow {
    background-color: #1a1a2e;
}
QWidget {
    background-color: #1a1a2e;
    color: #e0e0e0;
    font-family: 'Segoe UI', 'Arial', sans-serif;
    font-size: 10pt;
}
QTabWidget::pane {
    border: 1px solid #2d2d44;
    background-color: #1a1a2e;
}
QTabBar::tab {
    background-color: #2d2d44;
    color: #b0b0b0;
    padding: 8px 16px;
    margin: 2px;
    border-top-left-radius: 4px;
    border-top-right-radius: 4px;
}
QTabBar::tab:selected {
    background-color: #4a4a6a;
    color: #ffffff;
}
QGroupBox {
    border: 1px solid #2d2d44;
    border-radius: 6px;
    margin-top: 12px;
    padding-top: 10px;
    font-weight: bold;
}
QGroupBox::title {
    subcontrol-origin: margin;
    left: 12px;
    padding: 0 8px;
    color: #a0a0c0;
}
QPushButton {
    background-color: #3a3a5a;
    border: none;
    border-radius: 6px;
    padding: 8px 16px;
    color: #ffffff;
    font-weight: bold;
}
QPushButton:hover {
    background-color: #5a5a8a;
}
QPushButton:pressed {
    background-color: #2a2a4a;
}
QPushButton:disabled {
    background-color: #2a2a3a;
    color: #666666;
}
QLineEdit, QComboBox, QSpinBox, QDoubleSpinBox {
    background-color: #2a2a42;
    border: 1px solid #3a3a5a;
    border-radius: 4px;
    padding: 6px 10px;
    color: #e0e0e0;
}
QLineEdit:focus, QComboBox:focus {
    border: 1px solid #6a6aaa;
}
QTextEdit {
    background-color: #12121e;
    border: 1px solid #2d2d44;
    border-radius: 4px;
    color: #d0d0d0;
    font-family: 'Consolas', 'Courier New', monospace;
    font-size: 9pt;
}
QTableWidget {
    background-color: #12121e;
    gridline-color: #2d2d44;
    alternate-background-color: #1a1a2e;
    selection-background-color: #4a4a8a;
    border: none;
}
QTableWidget::item {
    padding: 4px;
}
QHeaderView::section {
    background-color: #2d2d44;
    padding: 6px;
    border: none;
    font-weight: bold;
    color: #a0a0c0;
}
QProgressBar {
    border: 1px solid #2d2d44;
    border-radius: 4px;
    background-color: #1a1a2e;
    text-align: center;
    color: #ffffff;
}
QProgressBar::chunk {
    background-color: qlineargradient(x1:0, y1:0, x2:1, y2:0,
        stop:0 #4a6a8a, stop:1 #6a9aaa);
    border-radius: 4px;
}
QScrollBar:vertical {
    background-color: #1a1a2e;
    width: 12px;
    border-radius: 6px;
}
QScrollBar::handle:vertical {
    background-color: #3a3a5a;
    border-radius: 6px;
    min-height: 20px;
}
QScrollBar::handle:vertical:hover {
    background-color: #5a5a8a;
}
QScrollBar:horizontal {
    background-color: #1a1a2e;
    height: 12px;
    border-radius: 6px;
}
QScrollBar::handle:horizontal {
    background-color: #3a3a5a;
    border-radius: 6px;
    min-width: 20px;
}
QScrollBar::handle:horizontal:hover {
    background-color: #5a5a8a;
}
QLabel#titleLabel {
    font-size: 18pt;
    font-weight: bold;
    color: #8a8acc;
}
QLabel#statusLabel {
    color: #8a8a8a;
    font-style: italic;
}
QLabel#regimeLabel {
    font-weight: bold;
}
QLabel#regimeLabel[BULL] {
    color: #4a9a4a;
}
QLabel#regimeLabel[BEAR] {
    color: #cc4a4a;
}
QLabel#regimeLabel[NEUTRAL] {
    color: #ccaa4a;
}
"""

# =============================================================================
# WORKER THREAD - Runs main.py subprocess
# =============================================================================

class ScreenerWorker(QThread):
    """Worker thread to run the screener without freezing the UI."""
    
    output_received = pyqtSignal(str)
    finished = pyqtSignal(int, str)  # return_code, output_file
    error_occurred = pyqtSignal(str)
    stage_completed = pyqtSignal(int, str, int)  # stage, label, count
    
    def __init__(self, mode="screen", symbols=None, stage=6, data_file=None,
                 symbol=None, tf="1D", model_file=None, force=False,
                 bars_file=None, method="ga", trials=100, apply=False,
                 agent="ppo", steps=500000):
        super().__init__()
        self.mode = mode
        self.symbols = symbols
        self.stage = stage
        self.data_file = data_file
        self.symbol = symbol
        self.tf = tf
        self.model_file = model_file
        self.force = force
        self.bars_file = bars_file
        self.method = method
        self.trials = trials
        self.apply = apply
        self.agent = agent
        self.steps = steps
        self.process = None
        
    def run(self):
        """Build and execute the main.py command."""
        cmd = [sys.executable, "main.py", "--mode", self.mode]
        
        # Build command based on mode
        if self.mode == "screen":
            if self.symbols:
                cmd.extend(["--symbols", self.symbols])
            if self.stage is not None:
                cmd.extend(["--stage", str(self.stage)])
        
        elif self.mode == "train":
            if self.data_file:
                cmd.extend(["--data", self.data_file])
            if self.symbol:
                cmd.extend(["--symbol", self.symbol])
            if self.tf:
                cmd.extend(["--tf", self.tf])
            if self.force:
                cmd.append("--force")
        
        elif self.mode in ["backtest", "timeseries"]:
            if self.bars_file:
                cmd.extend(["--bars", self.bars_file])
            if self.model_file and self.mode == "backtest":
                cmd.extend(["--model", self.model_file])
        
        elif self.mode == "optimize":
            if self.bars_file:
                cmd.extend(["--bars", self.bars_file])
            cmd.extend(["--method", self.method])
            cmd.extend(["--trials", str(self.trials)])
            if self.apply:
                cmd.append("--apply")
        
        elif self.mode == "rl":
            if self.bars_file:
                cmd.extend(["--bars", self.bars_file])
            cmd.extend(["--agent", self.agent])
            cmd.extend(["--steps", str(self.steps)])
        
        elif self.mode in ["shap", "drift"]:
            if self.model_file and self.data_file:
                cmd.extend(["--model", self.model_file])
                cmd.extend(["--data", self.data_file])
        
        elif self.mode == "regime":
            pass  # No extra args needed
        
        self.output_received.emit(f"[CMD] {' '.join(cmd)}\n{'-'*60}\n")
        
        try:
            # Set environment variables
            env = os.environ.copy()
            env["PYTHONUNBUFFERED"] = "1"
            
            self.process = subprocess.Popen(
                cmd,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                bufsize=1,
                cwd=os.path.dirname(os.path.abspath(__file__)),
                env=env
            )
            
            # Read output line by line
            output_file = None
            for line in self.process.stdout:
                self.output_received.emit(line)
                
                # Detect stage completion from log messages
                if "Stage" in line and "→" in line:
                    try:
                        parts = line.split("→")
                        if len(parts) >= 2:
                            count_str = parts[1].strip().split()[0]
                            count = int(count_str)
                            stage_info = parts[0].strip()
                            stage_num = 0
                            for word in stage_info.split():
                                if word.isdigit():
                                    stage_num = int(word)
                                    break
                            self.stage_completed.emit(stage_num, f"Stage {stage_num}", count)
                    except:
                        pass
                
                # Detect final output file
                if "Saved:" in line and "stage6_output" in line:
                    output_file = line.split("Saved:")[-1].strip()
                elif "FINAL OUTPUT" in line:
                    # Try to find the output file
                    for root, dirs, files in os.walk("outputs"):
                        for f in files:
                            if f.endswith(".csv") and "stage" in f:
                                output_file = os.path.join(root, f)
                                break
            
            return_code = self.process.wait()
            
            if return_code == 0:
                self.finished.emit(return_code, output_file or "")
            else:
                self.error_occurred.emit(f"Process exited with code {return_code}")
                
        except Exception as e:
            self.error_occurred.emit(str(e))
    
    def stop(self):
        """Stop the running process."""
        if self.process and self.process.poll() is None:
            self.process.terminate()
            QTimer.singleShot(2000, self.kill_process)
    
    def kill_process(self):
        if self.process and self.process.poll() is None:
            self.process.kill()


# =============================================================================
# MAIN WINDOW
# =============================================================================

class MainWindow(QMainWindow):
    """Main window for NSE Pro Screener GUI."""
    
    def __init__(self):
        super().__init__()
        self.setWindowTitle("NSE Pro Screener v3 — World-Class Edition")
        self.setGeometry(100, 100, 1400, 900)
        self.setStyleSheet(DARK_STYLE)
        
        self.worker = None
        self.output_file = None
        self.current_results = None
        
        self.init_ui()
        self.check_regime()
    
    def init_ui(self):
        """Initialize the user interface."""
        central_widget = QWidget()
        self.setCentralWidget(central_widget)
        main_layout = QVBoxLayout(central_widget)
        main_layout.setContentsMargins(10, 10, 10, 10)
        main_layout.setSpacing(8)
        
        # ── HEADER ─────────────────────────────────────────────────────────────
        header_layout = QHBoxLayout()
        
        title = QLabel("📊 NSE PRO SCREENER v3")
        title.setObjectName("titleLabel")
        header_layout.addWidget(title)
        
        header_layout.addStretch()
        
        # Regime display
        self.regime_label = QLabel("Regime: LOADING...")
        self.regime_label.setObjectName("regimeLabel")
        header_layout.addWidget(self.regime_label)
        
        # Timestamp
        self.time_label = QLabel(datetime.now().strftime("%H:%M:%S"))
        self.time_label.setStyleSheet("color: #666688;")
        header_layout.addWidget(self.time_label)
        
        # Refresh timer
        self.timer = QTimer()
        self.timer.timeout.connect(self.update_time)
        self.timer.start(1000)
        
        main_layout.addLayout(header_layout)
        
        # ── MAIN SPLITTER ─────────────────────────────────────────────────────
        splitter = QSplitter(Qt.Horizontal)
        
        # Left Panel - Controls
        left_panel = self.create_controls_panel()
        splitter.addWidget(left_panel)
        
        # Right Panel - Results
        right_panel = self.create_results_panel()
        splitter.addWidget(right_panel)
        
        splitter.setSizes([400, 1000])
        main_layout.addWidget(splitter)
        
        # ── STATUS BAR ─────────────────────────────────────────────────────────
        self.status_bar = self.statusBar()
        self.status_bar.setStyleSheet("background-color: #12121e; color: #8888aa; padding: 4px;")
        self.progress_bar = QProgressBar()
        self.progress_bar.setMaximumWidth(200)
        self.progress_bar.setMaximumHeight(20)
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(0)
        self.status_bar.addPermanentWidget(self.progress_bar)
        self.status_label = QLabel("Ready")
        self.status_bar.addWidget(self.status_label)
    
    def create_controls_panel(self):
        """Create the left controls panel."""
        panel = QWidget()
        layout = QVBoxLayout(panel)
        layout.setSpacing(10)
        
        # ── Mode Selection ────────────────────────────────────────────────────
        mode_group = QGroupBox("Mode")
        mode_layout = QGridLayout()
        
        self.mode_combo = QComboBox()
        self.mode_combo.addItems([
            "screen", "regime", "backtest", "optimize", 
            "train", "rl", "timeseries", "shap", "drift"
        ])
        self.mode_combo.currentTextChanged.connect(self.on_mode_changed)
        mode_layout.addWidget(QLabel("Mode:"), 0, 0)
        mode_layout.addWidget(self.mode_combo, 0, 1)
        
        layout.addWidget(mode_group)
        layout.addLayout(mode_layout)
        
        # ── Screen Parameters ────────────────────────────────────────────────
        screen_group = QGroupBox("Screener Parameters")
        screen_layout = QGridLayout()
        
        screen_layout.addWidget(QLabel("Symbols:"), 0, 0)
        self.symbols_edit = QLineEdit()
        self.symbols_edit.setPlaceholderText("e.g., RELIANCE,TCS,INFY")
        screen_layout.addWidget(self.symbols_edit, 0, 1)
        
        screen_layout.addWidget(QLabel("Max Stage:"), 1, 0)
        self.stage_spin = QSpinBox()
        self.stage_spin.setRange(0, 6)
        self.stage_spin.setValue(6)
        screen_layout.addWidget(self.stage_spin, 1, 1)
        
        layout.addWidget(screen_group)
        layout.addLayout(screen_layout)
        
        # ── Training / Optimization Parameters ──────────────────────────────
        train_group = QGroupBox("ML / Training Parameters")
        train_layout = QGridLayout()
        
        train_layout.addWidget(QLabel("Data File:"), 0, 0)
        self.data_file_edit = QLineEdit()
        self.data_file_edit.setPlaceholderText("Path to CSV/Parquet")
        train_layout.addWidget(self.data_file_edit, 0, 1)
        data_btn = QPushButton("Browse")
        data_btn.clicked.connect(lambda: self.browse_file(self.data_file_edit, "Data Files (*.csv *.parquet)"))
        train_layout.addWidget(data_btn, 0, 2)
        
        train_layout.addWidget(QLabel("Symbol:"), 1, 0)
        self.symbol_edit = QLineEdit()
        self.symbol_edit.setPlaceholderText("e.g., RELIANCE")
        train_layout.addWidget(self.symbol_edit, 1, 1)
        
        train_layout.addWidget(QLabel("Timeframe:"), 2, 0)
        self.tf_combo = QComboBox()
        self.tf_combo.addItems(["1D", "1H", "30m", "15m", "5m"])
        train_layout.addWidget(self.tf_combo, 2, 1)
        
        self.force_check = QCheckBox("Force Retrain")
        train_layout.addWidget(self.force_check, 3, 0, 1, 2)
        
        layout.addWidget(train_group)
        layout.addLayout(train_layout)
        
        # ── Backtest / Optimization Parameters ──────────────────────────────
        bt_group = QGroupBox("Backtest / Optimization")
        bt_layout = QGridLayout()
        
        bt_layout.addWidget(QLabel("Bars File:"), 0, 0)
        self.bars_file_edit = QLineEdit()
        self.bars_file_edit.setPlaceholderText("Path to OHLCV data")
        bt_layout.addWidget(self.bars_file_edit, 0, 1)
        bars_btn = QPushButton("Browse")
        bars_btn.clicked.connect(lambda: self.browse_file(self.bars_file_edit, "CSV Files (*.csv)"))
        bt_layout.addWidget(bars_btn, 0, 2)
        
        bt_layout.addWidget(QLabel("Model File:"), 1, 0)
        self.model_file_edit = QLineEdit()
        self.model_file_edit.setPlaceholderText("Path to model.joblib")
        bt_layout.addWidget(self.model_file_edit, 1, 1)
        model_btn = QPushButton("Browse")
        model_btn.clicked.connect(lambda: self.browse_file(self.model_file_edit, "Model Files (*.joblib)"))
        bt_layout.addWidget(model_btn, 1, 2)
        
        bt_layout.addWidget(QLabel("Method:"), 2, 0)
        self.method_combo = QComboBox()
        self.method_combo.addItems(["ga", "tpe", "cmaes", "de"])
        bt_layout.addWidget(self.method_combo, 2, 1)
        
        bt_layout.addWidget(QLabel("Trials:"), 3, 0)
        self.trials_spin = QSpinBox()
        self.trials_spin.setRange(10, 10000)
        self.trials_spin.setValue(100)
        bt_layout.addWidget(self.trials_spin, 3, 1)
        
        self.apply_check = QCheckBox("Apply Best Params")
        bt_layout.addWidget(self.apply_check, 4, 0, 1, 2)
        
        layout.addWidget(bt_group)
        layout.addLayout(bt_layout)
        
        # ── RL Parameters ─────────────────────────────────────────────────────
        rl_group = QGroupBox("Reinforcement Learning")
        rl_layout = QGridLayout()
        
        rl_layout.addWidget(QLabel("Agent:"), 0, 0)
        self.agent_combo = QComboBox()
        self.agent_combo.addItems(["ppo", "dqn"])
        rl_layout.addWidget(self.agent_combo, 0, 1)
        
        rl_layout.addWidget(QLabel("Steps:"), 1, 0)
        self.steps_spin = QSpinBox()
        self.steps_spin.setRange(1000, 10000000)
        self.steps_spin.setSingleStep(100000)
        self.steps_spin.setValue(500000)
        rl_layout.addWidget(self.steps_spin, 1, 1)
        
        layout.addWidget(rl_group)
        layout.addLayout(rl_layout)
        
        # ── Action Buttons ────────────────────────────────────────────────────
        action_group = QGroupBox("Actions")
        action_layout = QHBoxLayout()
        
        self.run_btn = QPushButton("🚀 RUN")
        self.run_btn.setStyleSheet("""
            QPushButton {
                background-color: #4a8a5a;
                font-size: 14pt;
                padding: 12px 24px;
            }
            QPushButton:hover {
                background-color: #5aaa6a;
            }
            QPushButton:disabled {
                background-color: #2a4a3a;
                color: #666666;
            }
        """)
        self.run_btn.clicked.connect(self.run_screener)
        action_layout.addWidget(self.run_btn)
        
        self.stop_btn = QPushButton("⏹ STOP")
        self.stop_btn.setStyleSheet("""
            QPushButton {
                background-color: #8a3a3a;
                padding: 12px 24px;
            }
            QPushButton:hover {
                background-color: #aa4a4a;
            }
            QPushButton:disabled {
                background-color: #4a2a2a;
                color: #666666;
            }
        """)
        self.stop_btn.clicked.connect(self.stop_screener)
        self.stop_btn.setEnabled(False)
        action_layout.addWidget(self.stop_btn)
        
        layout.addWidget(action_group)
        layout.addLayout(action_layout)
        
        # ── Quick Actions ─────────────────────────────────────────────────────
        quick_group = QGroupBox("Quick Actions")
        quick_layout = QHBoxLayout()
        
        quick_layout.addWidget(QLabel("Fast:"))
        regime_btn = QPushButton("Regime")
        regime_btn.clicked.connect(lambda: self.run_quick("regime"))
        quick_layout.addWidget(regime_btn)
        
        screen_btn = QPushButton("Screen")
        screen_btn.clicked.connect(lambda: self.run_quick("screen"))
        quick_layout.addWidget(screen_btn)
        
        optimize_btn = QPushButton("Optimize")
        optimize_btn.clicked.connect(lambda: self.run_quick("optimize"))
        quick_layout.addWidget(optimize_btn)
        
        layout.addWidget(quick_group)
        layout.addLayout(quick_layout)
        
        layout.addStretch()
        
        return panel
    
    def create_results_panel(self):
        """Create the right results panel with tabs."""
        panel = QWidget()
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(0, 0, 0, 0)
        
        self.tab_widget = QTabWidget()
        
        # ── Output Tab ────────────────────────────────────────────────────────
        output_widget = QWidget()
        output_layout = QVBoxLayout(output_widget)
        
        self.output_text = QTextEdit()
        self.output_text.setReadOnly(True)
        self.output_text.setFont(QFont("Consolas", 9))
        self.output_text.setLineWrapMode(QTextEdit.NoWrap)
        output_layout.addWidget(self.output_text)
        
        self.tab_widget.addTab(output_widget, "📝 Output")
        
        # ── Results Table Tab ─────────────────────────────────────────────────
        results_widget = QWidget()
        results_layout = QVBoxLayout(results_widget)
        
        self.results_table = QTableWidget()
        self.results_table.setAlternatingRowColors(True)
        self.results_table.setSortingEnabled(True)
        results_layout.addWidget(self.results_table)
        
        # Export button
        export_layout = QHBoxLayout()
        export_layout.addStretch()
        export_btn = QPushButton("📤 Export CSV")
        export_btn.clicked.connect(self.export_results)
        export_layout.addWidget(export_btn)
        results_layout.addLayout(export_layout)
        
        self.tab_widget.addTab(results_widget, "📊 Results")
        
        # ── Summary Tab ───────────────────────────────────────────────────────
        summary_widget = QWidget()
        summary_layout = QVBoxLayout(summary_widget)
        
        self.summary_text = QTextEdit()
        self.summary_text.setReadOnly(True)
        self.summary_text.setFont(QFont("Consolas", 10))
        summary_layout.addWidget(self.summary_text)
        
        self.tab_widget.addTab(summary_widget, "📈 Summary")
        
        layout.addWidget(self.tab_widget)
        
        return panel
    
    # ── Event Handlers ────────────────────────────────────────────────────────
    
    def on_mode_changed(self, mode):
        """Show/hide relevant parameters based on mode."""
        is_screen = mode == "screen"
        is_train = mode == "train"
        is_backtest = mode == "backtest"
        is_optimize = mode == "optimize"
        is_rl = mode == "rl"
        is_shap_drift = mode in ["shap", "drift"]
        is_timeseries = mode == "timeseries"
        is_regime = mode == "regime"
        
        # Hide everything by default, then show relevant
        self.symbols_edit.setVisible(is_screen)
        self.stage_spin.setVisible(is_screen)
        self.data_file_edit.setVisible(is_train or is_shap_drift)
        self.symbol_edit.setVisible(is_train)
        self.tf_combo.setVisible(is_train)
        self.force_check.setVisible(is_train)
        self.bars_file_edit.setVisible(is_backtest or is_optimize or is_timeseries or is_rl)
        self.model_file_edit.setVisible(is_backtest or is_shap_drift)
        self.method_combo.setVisible(is_optimize)
        self.trials_spin.setVisible(is_optimize)
        self.apply_check.setVisible(is_optimize)
        self.agent_combo.setVisible(is_rl)
        self.steps_spin.setVisible(is_rl)
        
        # Update labels
        self.symbols_edit.setPlaceholderText("e.g., RELIANCE,TCS,INFY" if is_screen else "")
    
    def browse_file(self, line_edit, filter_str):
        """Open file browser and set the path."""
        file_path, _ = QFileDialog.getOpenFileName(
            self, "Select File", "", filter_str
        )
        if file_path:
            line_edit.setText(file_path)
    
    def update_time(self):
        """Update the timestamp label."""
        self.time_label.setText(datetime.now().strftime("%H:%M:%S"))
    
    def check_regime(self):
        """Check market regime in background."""
        def fetch_regime():
            try:
                result = subprocess.run(
                    [sys.executable, "main.py", "--mode", "regime"],
                    capture_output=True, text=True, cwd=os.path.dirname(os.path.abspath(__file__))
                )
                lines = result.stdout.split('\n')
                regime = "UNKNOWN"
                direction = "NEUTRAL"
                for line in lines:
                    if "regime" in line.lower():
                        parts = line.split(":")
                        if len(parts) >= 2:
                            regime = parts[1].strip()
                    if "direction" in line.lower():
                        parts = line.split(":")
                        if len(parts) >= 2:
                            direction = parts[1].strip().upper()
                self.regime_label.setText(f"Regime: {regime} | Bias: {direction}")
                self.regime_label.setProperty("regime", direction[:3])
                self.regime_label.style().unpolish(self.regime_label)
                self.regime_label.style().polish(self.regime_label)
            except:
                self.regime_label.setText("Regime: N/A")
        
        threading.Thread(target=fetch_regime, daemon=True).start()
    
    def run_quick(self, mode):
        """Run a quick action."""
        self.mode_combo.setCurrentText(mode)
        self.run_screener()
    
    def run_screener(self):
        """Start the screener in a worker thread."""
        if self.worker and self.worker.isRunning():
            QMessageBox.warning(self, "Busy", "A process is already running.")
            return
        
        # Clear previous output
        self.output_text.clear()
        self.results_table.setRowCount(0)
        self.results_table.setColumnCount(0)
        self.summary_text.clear()
        self.progress_bar.setValue(0)
        
        # Get parameters
        mode = self.mode_combo.currentText()
        symbols = self.symbols_edit.text().strip() or None
        stage = self.stage_spin.value()
        data_file = self.data_file_edit.text().strip() or None
        symbol = self.symbol_edit.text().strip() or "MARKET"
        tf = self.tf_combo.currentText()
        force = self.force_check.isChecked()
        bars_file = self.bars_file_edit.text().strip() or None
        model_file = self.model_file_edit.text().strip() or None
        method = self.method_combo.currentText()
        trials = self.trials_spin.value()
        apply = self.apply_check.isChecked()
        agent = self.agent_combo.currentText()
        steps = self.steps_spin.value()
        
        # Validate
        if mode in ["train", "shap", "drift"] and not data_file:
            QMessageBox.warning(self, "Missing File", "Please specify a data file.")
            return
        if mode in ["backtest", "optimize", "timeseries", "rl"] and not bars_file:
            QMessageBox.warning(self, "Missing File", "Please specify a bars file.")
            return
        if mode in ["backtest", "shap", "drift"] and not model_file:
            QMessageBox.warning(self, "Missing File", "Please specify a model file.")
            return
        
        # Create worker
        self.worker = ScreenerWorker(
            mode=mode,
            symbols=symbols,
            stage=stage,
            data_file=data_file,
            symbol=symbol,
            tf=tf,
            force=force,
            bars_file=bars_file,
            model_file=model_file,
            method=method,
            trials=trials,
            apply=apply,
            agent=agent,
            steps=steps
        )
        
        # Connect signals
        self.worker.output_received.connect(self.append_output)
        self.worker.finished.connect(self.on_finished)
        self.worker.error_occurred.connect(self.on_error)
        self.worker.stage_completed.connect(self.on_stage_completed)
        
        # Update UI
        self.run_btn.setEnabled(False)
        self.stop_btn.setEnabled(True)
        self.status_label.setText("Running...")
        self.progress_bar.setValue(0)
        self.progress_bar.setRange(0, 0)  # Indeterminate
        
        # Start
        self.worker.start()
    
    def stop_screener(self):
        """Stop the running process."""
        if self.worker:
            self.worker.stop()
            self.append_output("\n[STOP] Process terminated by user.\n")
            self.run_btn.setEnabled(True)
            self.stop_btn.setEnabled(False)
            self.status_label.setText("Stopped")
            self.progress_bar.setRange(0, 100)
            self.progress_bar.setValue(0)
    
    def append_output(self, text):
        """Append text to the output console."""
        self.output_text.moveCursor(QTextCursor.End)
        self.output_text.insertPlainText(text)
        self.output_text.moveCursor(QTextCursor.End)
        # Auto-scroll
        self.output_text.ensureCursorVisible()
    
    def on_stage_completed(self, stage, label, count):
        """Update progress when a stage completes."""
        self.status_label.setText(f"{label}: {count} stocks")
        # Update progress bar
        progress = int((stage / 6) * 100)
        if self.progress_bar.maximum() == 0:
            self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(progress)
    
    def on_finished(self, return_code, output_file):
        """Handle successful completion."""
        self.run_btn.setEnabled(True)
        self.stop_btn.setEnabled(False)
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(100)
        self.status_label.setText(f"Completed (code {return_code})")
        
        if output_file and os.path.exists(output_file):
            self.output_file = output_file
            self.append_output(f"\n[✓] Results saved to: {output_file}\n")
            self.load_results(output_file)
        else:
            # Try to find the latest output file
            outputs_dir = "outputs"
            if os.path.exists(outputs_dir):
                files = [os.path.join(outputs_dir, f) for f in os.listdir(outputs_dir) 
                        if f.endswith(".csv") and "stage" in f]
                if files:
                    latest = max(files, key=os.path.getmtime)
                    self.output_file = latest
                    self.load_results(latest)
    
    def on_error(self, error_msg):
        """Handle errors."""
        self.run_btn.setEnabled(True)
        self.stop_btn.setEnabled(False)
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(0)
        self.status_label.setText("Error")
        self.append_output(f"\n[✗] ERROR: {error_msg}\n")
        QMessageBox.critical(self, "Error", f"Process failed:\n{error_msg}")
    
    def load_results(self, file_path):
        """Load and display results from CSV."""
        try:
            df = pd.read_csv(file_path)
            self.current_results = df
            
            # Show in table
            self.results_table.setRowCount(len(df))
            self.results_table.setColumnCount(len(df.columns))
            self.results_table.setHorizontalHeaderLabels(df.columns)
            
            for i, row in df.iterrows():
                for j, col in enumerate(df.columns):
                    item = QTableWidgetItem(str(row[col]))
                    self.results_table.setItem(i, j, item)
            
            # Resize columns
            self.results_table.resizeColumnsToContents()
            
            # Show summary
            summary = f"""
═══════════════════════════════════════════════════════════════
  SCREENER RESULTS SUMMARY
═══════════════════════════════════════════════════════════════

  Total Stocks:       {len(df)}
  Columns:            {len(df.columns)}
  File:               {os.path.basename(file_path)}
  Generated:          {datetime.now():%Y-%m-%d %H:%M:%S}

───────────────────────────────────────────────────────────────

  Top 5 Candidates:

"""
            # Try to show top stocks
            display_cols = ['symbol', 'close', 'Change %', 'composite_score']
            display_cols = [c for c in display_cols if c in df.columns]
            if display_cols:
                top = df.head(5)[display_cols]
                for _, row in top.iterrows():
                    vals = [f"{row[c]}" for c in display_cols]
                    summary += f"    {' | '.join(vals)}\n"
            
            summary += """
───────────────────────────────────────────────────────────────

  Column Statistics:
"""
            for col in df.columns[:10]:
                if df[col].dtype in ['int64', 'float64']:
                    summary += f"    {col:20s}:  min={df[col].min():.2f}  max={df[col].max():.2f}  mean={df[col].mean():.2f}\n"
            
            self.summary_text.setText(summary)
            
            # Switch to results tab
            self.tab_widget.setCurrentIndex(1)
            
        except Exception as e:
            self.append_output(f"\n[✗] Failed to load results: {e}\n")
    
    def export_results(self):
        """Export the current results table to CSV."""
        if self.current_results is None:
            QMessageBox.warning(self, "No Data", "No results to export.")
            return
        
        file_path, _ = QFileDialog.getSaveFileName(
            self, "Export Results", "results_export.csv", "CSV Files (*.csv)"
        )
        if file_path:
            try:
                self.current_results.to_csv(file_path, index=False)
                QMessageBox.information(self, "Success", f"Results exported to:\n{file_path}")
            except Exception as e:
                QMessageBox.critical(self, "Error", f"Failed to export: {e}")
    
    def closeEvent(self, event):
        """Handle window close."""
        if self.worker and self.worker.isRunning():
            reply = QMessageBox.question(
                self, "Confirm Exit",
                "A process is still running. Are you sure you want to exit?",
                QMessageBox.Yes | QMessageBox.No
            )
            if reply == QMessageBox.Yes:
                self.worker.stop()
                event.accept()
            else:
                event.ignore()
        else:
            event.accept()


# =============================================================================
# ENTRY POINT
# =============================================================================

def main():
    app = QApplication(sys.argv)
    app.setStyleSheet(DARK_STYLE)
    
    window = MainWindow()
    window.show()
    
    sys.exit(app.exec_())


if __name__ == "__main__":
    main()