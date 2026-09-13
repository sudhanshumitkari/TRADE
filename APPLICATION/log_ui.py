# APPLICATION/log_ui.py
"""
Log Viewer Widget for TRADE System
- Displays complete program logs and errors in real-time
- Filter by severity (All, Errors Only, Warnings & Errors, Info, WebSocket)
- Live keyword search and filtering
- Color-coded dark theme display with timestamps and stack traces
- Controls: Auto-scroll, Pause, Clear, Copy, Export, and Open Log Folder in Windows Explorer
"""

import os
import sys
import html
import subprocess
from datetime import datetime
from collections import deque

from PyQt5.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QPushButton, QLabel,
    QComboBox, QLineEdit, QTextEdit, QFileDialog, QMessageBox,
    QCheckBox, QFrame, QSplitter
)
from PyQt5.QtCore import Qt, pyqtSlot, QTimer
from PyQt5.QtGui import QFont, QTextCursor, QColor

# Import logger utilities
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from utils.app_logger import get_qt_bridge, get_log_dir, get_logger

logger = get_logger("LogUI")


class LogViewerWidget(QWidget):
    """Complete Program Log and Error Viewer Tab"""

    MAX_LOG_ENTRIES = 5000

    def __init__(self, parent=None):
        super().__init__(parent)
        self.parent_window = parent
        self.log_entries = deque(maxlen=self.MAX_LOG_ENTRIES)
        self.filtered_entries = []
        self.error_count = 0
        self.warning_count = 0
        self.total_count = 0
        self.is_paused = False
        self.auto_scroll = True
        self.current_filter_level = "ALL"
        self.current_search_query = ""

        self.init_ui()
        self.connect_signals()
        self.load_recent_file_logs()

    def init_ui(self):
        """Build UI layout and controls"""
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(8, 8, 8, 8)
        main_layout.setSpacing(6)

        # 1. Top Control & Filter Toolbar
        toolbar = QHBoxLayout()
        toolbar.setSpacing(8)

        # Level Filter Dropdown
        toolbar.addWidget(QLabel("Level Filter:"))
        self.level_combo = QComboBox()
        self.level_combo.addItems([
            "ALL LEVELS",
            "ERRORS ONLY (ERROR/CRITICAL)",
            "WARNINGS & ERRORS",
            "INFO, WARNINGS & ERRORS",
            "WEBSOCKET EVENTS",
            "DEBUG & ALL"
        ])
        self.level_combo.setMinimumWidth(220)
        self.level_combo.currentIndexChanged.connect(self.on_filter_changed)
        toolbar.addWidget(self.level_combo)

        # Live Search Field
        toolbar.addWidget(QLabel("Search:"))
        self.search_input = QLineEdit()
        self.search_input.setPlaceholderText("Search logs by text, error code, symbol...")
        self.search_input.setClearButtonEnabled(True)
        self.search_timer = QTimer(self)
        self.search_timer.setSingleShot(True)
        self.search_timer.setInterval(200)
        self.search_timer.timeout.connect(self._on_search_timer_timeout)
        self.search_input.textChanged.connect(self.on_search_changed)
        toolbar.addWidget(self.search_input)

        toolbar.addStretch()

        # Stats Badges
        self.total_badge = QLabel("Total: 0")
        self.total_badge.setStyleSheet("color: #ecf0f1; font-weight: bold; background-color: #2c3e50; padding: 4px 8px; border-radius: 4px;")
        toolbar.addWidget(self.total_badge)

        self.warning_badge = QLabel("Warnings: 0")
        self.warning_badge.setStyleSheet("color: #f39c12; font-weight: bold; background-color: #3d3015; padding: 4px 8px; border-radius: 4px;")
        toolbar.addWidget(self.warning_badge)

        self.error_badge = QLabel("Errors: 0")
        self.error_badge.setStyleSheet("color: #ff5555; font-weight: bold; background-color: #4a1515; padding: 4px 8px; border-radius: 4px;")
        toolbar.addWidget(self.error_badge)

        main_layout.addLayout(toolbar)

        # 2. Main Log Console (QTextEdit)
        self.log_text = QTextEdit()
        self.log_text.setReadOnly(True)
        self.log_text.setFont(QFont("Consolas", 10))
        self.log_text.setStyleSheet("""
            QTextEdit {
                background-color: #0b0d13;
                color: #e0e0e0;
                border: 1px solid #232733;
                border-radius: 6px;
                padding: 6px;
                line-height: 1.4;
            }
        """)
        main_layout.addWidget(self.log_text)

        # 3. Bottom Action Toolbar
        actions_layout = QHBoxLayout()
        actions_layout.setSpacing(8)

        # Auto-scroll Toggle
        self.auto_scroll_btn = QPushButton("Auto-scroll: ON")
        self.auto_scroll_btn.setCheckable(True)
        self.auto_scroll_btn.setChecked(True)
        self.auto_scroll_btn.setStyleSheet("background-color: #2980b9; color: white; font-weight: bold;")
        self.auto_scroll_btn.toggled.connect(self.toggle_auto_scroll)
        actions_layout.addWidget(self.auto_scroll_btn)

        # Pause Live Updates Toggle
        self.pause_btn = QPushButton("Pause Live View")
        self.pause_btn.setCheckable(True)
        self.pause_btn.setChecked(False)
        self.pause_btn.toggled.connect(self.toggle_pause)
        actions_layout.addWidget(self.pause_btn)

        # Clear Log View Button
        self.clear_btn = QPushButton("Clear Display")
        self.clear_btn.clicked.connect(self.clear_display)
        actions_layout.addWidget(self.clear_btn)

        # Copy Log Button
        self.copy_btn = QPushButton("Copy All Logs")
        self.copy_btn.clicked.connect(self.copy_logs)
        actions_layout.addWidget(self.copy_btn)

        # Export Log Button
        self.export_btn = QPushButton("Export Logs to File...")
        self.export_btn.clicked.connect(self.export_logs)
        actions_layout.addWidget(self.export_btn)

        actions_layout.addStretch()

        # Open Log Folder Button
        self.open_folder_btn = QPushButton("📁 Open Log Folder")
        self.open_folder_btn.setStyleSheet("""
            QPushButton {
                background-color: #27ae60;
                color: white;
                font-weight: bold;
                padding: 6px 14px;
                border-radius: 4px;
            }
            QPushButton:hover {
                background-color: #2ecc71;
            }
        """)
        self.open_folder_btn.clicked.connect(self.open_log_folder)
        actions_layout.addWidget(self.open_folder_btn)

        main_layout.addLayout(actions_layout)

    def connect_signals(self):
        """Connect to the global Qt log bridge"""
        bridge = get_qt_bridge()
        bridge.log_emitted.connect(self.on_log_received, Qt.QueuedConnection)

    def load_recent_file_logs(self):
        """Load recent entries from Log/application.log on startup"""
        try:
            log_dir = get_log_dir()
            app_log_path = os.path.join(log_dir, "application.log")
            if os.path.exists(app_log_path):
                with open(app_log_path, "r", encoding="utf-8", errors="replace") as f:
                    lines = f.readlines()
                    recent_lines = lines[-200:] if len(lines) > 200 else lines
                    for line in recent_lines:
                        line_str = line.strip()
                        if not line_str:
                            continue
                        level = "INFO"
                        if " [ERROR   ]" in line or " [CRITICAL]" in line or "ERROR" in line:
                            level = "ERROR"
                        elif " [WARNING ]" in line or "WARNING" in line:
                            level = "WARNING"
                        elif " [DEBUG   ]" in line:
                            level = "DEBUG"

                        entry = {
                            "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                            "level": level,
                            "logger": "TRADE",
                            "message": line_str,
                            "formatted": line_str,
                            "exc_text": None
                        }
                        self.append_log_entry(entry, update_stats=True, refresh_ui=False)
                self.rebuild_display()
        except Exception as e:
            logger.warning(f"Could not load recent file logs: {e}")

    @pyqtSlot(dict)
    def on_log_received(self, entry):
        """Slot called when a new log record is emitted by any thread"""
        self.append_log_entry(entry, update_stats=True, refresh_ui=True)

    def append_log_entry(self, entry, update_stats=True, refresh_ui=True):
        """Process and append a single log entry"""
        level = entry.get("level", "INFO").upper()
        self.log_entries.append(entry)

        if update_stats:
            self.total_count += 1
            if level in ("ERROR", "CRITICAL"):
                self.error_count += 1
            elif level == "WARNING":
                self.warning_count += 1
            self.update_badges()

        if self.is_paused:
            return

        if self._entry_matches_filter(entry):
            if refresh_ui:
                self.append_formatted_html(entry)

    def _entry_matches_filter(self, entry):
        """Check if an entry matches the active level filter and search term"""
        level = entry.get("level", "INFO").upper()
        msg = entry.get("message", "")
        formatted = entry.get("formatted", "")
        exc = entry.get("exc_text", "") or ""
        logger_name = entry.get("logger", "").upper()

        # 1. Level Filter
        if self.current_filter_level == "ERRORS ONLY (ERROR/CRITICAL)":
            if level not in ("ERROR", "CRITICAL"):
                return False
        elif self.current_filter_level == "WARNINGS & ERRORS":
            if level not in ("ERROR", "CRITICAL", "WARNING"):
                return False
        elif self.current_filter_level == "INFO, WARNINGS & ERRORS":
            if level not in ("ERROR", "CRITICAL", "WARNING", "INFO"):
                return False
        elif self.current_filter_level == "WEBSOCKET EVENTS":
            is_ws = ("WEBSOCKET" in msg.upper() or "WS" in msg.upper() or 
                     "BATCH" in msg.upper() or "FEED" in msg.upper() or 
                     "STREAMER" in msg.upper() or "WEBSOCKET" in logger_name)
            if not is_ws:
                return False
        elif self.current_filter_level == "DEBUG & ALL":
            pass  # Matches all

        # 2. Search Query Filter
        if self.current_search_query:
            query = self.current_search_query.lower()
            combined_text = f"{msg} {formatted} {exc} {logger_name} {level}".lower()
            if query not in combined_text:
                return False

        return True

    def append_formatted_html(self, entry):
        """Convert log entry to colored HTML and append to QTextEdit"""
        ts = entry.get("timestamp", "")
        level = entry.get("level", "INFO").upper()
        logger_name = entry.get("logger", "")
        msg = entry.get("message", "")
        exc = entry.get("exc_text")

        # Color scheme
        if level in ("ERROR", "CRITICAL"):
            level_color = "#ff5555"
            bg_color = "rgba(255, 85, 85, 0.08)"
            msg_color = "#ff6e6e"
            level_badge = f"<b style='color:{level_color};'>[{level}]</b>"
        elif level == "WARNING":
            level_color = "#f1fa8c"
            bg_color = "transparent"
            msg_color = "#f39c12"
            level_badge = f"<b style='color:{level_color};'>[WARN ]</b>"
        elif level == "DEBUG":
            level_color = "#6272a4"
            bg_color = "transparent"
            msg_color = "#8b949e"
            level_badge = f"<span style='color:{level_color};'>[DEBUG]</span>"
        else:
            # INFO / Normal
            if "connected" in msg.lower() or "success" in msg.lower():
                level_color = "#50fa7b"
                msg_color = "#2ecc71"
            elif "closed" in msg.lower() or "disconnect" in msg.lower():
                level_color = "#e67e22"
                msg_color = "#e67e22"
            else:
                level_color = "#8be9fd"
                msg_color = "#e0e0e0"
            bg_color = "transparent"
            level_badge = f"<span style='color:{level_color};'>[INFO ]</span>"

        safe_msg = html.escape(msg)
        safe_logger = html.escape(logger_name)
        safe_ts = html.escape(ts)

        html_line = f"<div style='background-color:{bg_color}; margin: 1px 0; padding: 2px 4px;'>"
        html_line += f"<span style='color:#6272a4;'>[{safe_ts}]</span> "
        html_line += f"{level_badge} "
        if safe_logger:
            html_line += f"<span style='color:#bd93f9;'>[{safe_logger}]</span> "
        html_line += f"<span style='color:{msg_color};'>{safe_msg}</span>"

        if exc:
            safe_exc = html.escape(exc).replace("\n", "<br/>&nbsp;&nbsp;&nbsp;&nbsp;")
            html_line += f"<br/><span style='color:#ff79c6; font-size: 9pt;'>&nbsp;&nbsp;&nbsp;&nbsp;{safe_exc}</span>"

        html_line += "</div>"

        self.log_text.append(html_line)

        if self.auto_scroll:
            scrollbar = self.log_text.verticalScrollBar()
            scrollbar.setValue(scrollbar.maximum())

    def rebuild_display(self):
        """Re-filter all recorded logs and rebuild the text area"""
        self.log_text.clear()
        matches = [e for e in self.log_entries if self._entry_matches_filter(e)]
        # Render up to last 1500 filtered entries for high performance
        render_slice = matches[-1500:] if len(matches) > 1500 else matches
        for entry in render_slice:
            self.append_formatted_html(entry)

        if self.auto_scroll:
            scrollbar = self.log_text.verticalScrollBar()
            scrollbar.setValue(scrollbar.maximum())

    def update_badges(self):
        """Update summary counter labels"""
        self.total_badge.setText(f"Total: {self.total_count}")
        self.warning_badge.setText(f"Warnings: {self.warning_count}")
        self.error_badge.setText(f"Errors: {self.error_count}")

    def on_filter_changed(self, index):
        """Handle level filter dropdown change"""
        self.current_filter_level = self.level_combo.currentText()
        self.rebuild_display()

    def on_search_changed(self, text):
        """Handle search input change with debounce"""
        self.search_timer.start()

    def _on_search_timer_timeout(self):
        """Execute debounced log search"""
        self.current_search_query = self.search_input.text().strip()
        self.rebuild_display()

    def toggle_auto_scroll(self, checked):
        """Toggle automatic scrolling to bottom"""
        self.auto_scroll = checked
        self.auto_scroll_btn.setText("Auto-scroll: ON" if checked else "Auto-scroll: OFF")
        self.auto_scroll_btn.setStyleSheet(
            "background-color: #2980b9; color: white; font-weight: bold;" if checked else
            "background-color: #34495e; color: #bdc3c7;"
        )

    def toggle_pause(self, checked):
        """Pause or resume live UI updates"""
        self.is_paused = checked
        self.pause_btn.setText("Resume Live View" if checked else "Pause Live View")
        self.pause_btn.setStyleSheet(
            "background-color: #e67e22; color: white; font-weight: bold;" if checked else
            "background-color: #2c2c2c; color: #e8e8e8;"
        )
        if not checked:
            self.rebuild_display()

    def clear_display(self):
        """Clear visible logs from the UI display"""
        self.log_text.clear()

    def copy_logs(self):
        """Copy currently displayed text to system clipboard"""
        from PyQt5.QtWidgets import QApplication
        plain_text = self.log_text.toPlainText()
        if plain_text:
            QApplication.clipboard().setText(plain_text)
            if self.parent_window and hasattr(self.parent_window, "statusBar"):
                self.parent_window.statusBar().showMessage("Logs copied to clipboard", 3000)

    def export_logs(self):
        """Export displayed logs to a text file"""
        plain_text = self.log_text.toPlainText()
        if not plain_text:
            return

        default_filename = f"trade_logs_{datetime.now().strftime('%Y%m%d_%H%M%S')}.txt"
        file_path, _ = QFileDialog.getSaveFileName(
            self, "Export Program Logs", default_filename, "Text Files (*.txt);;Log Files (*.log);;All Files (*)"
        )
        if file_path:
            try:
                with open(file_path, "w", encoding="utf-8") as f:
                    f.write(plain_text)
                if self.parent_window and hasattr(self.parent_window, "statusBar"):
                    self.parent_window.statusBar().showMessage(f"Logs exported to {os.path.basename(file_path)}", 4000)
            except Exception as e:
                logger.error(f"Failed to export logs: {e}")

    def open_log_folder(self):
        """Open the Log folder in Windows File Explorer"""
        log_dir = get_log_dir()
        try:
            if sys.platform == "win32":
                os.startfile(log_dir)
            else:
                subprocess.Popen(["xdg-open", log_dir])
        except Exception as e:
            logger.error(f"Failed to open log folder '{log_dir}': {e}")

