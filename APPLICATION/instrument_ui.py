# APPLICATION/instrument_ui.py

import sys
import os
import subprocess
import threading
import queue
from PyQt5.QtWidgets import *
from PyQt5.QtCore import *
from PyQt5.QtGui import *
from datetime import datetime, timedelta

# Add parent directory to path for imports
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

class CalendarPopup(QDialog):
    """Popup calendar dialog for date selection"""
    date_selected = pyqtSignal(str)
    
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Select Date")
        self.setModal(True)
        self.setFixedSize(300, 250)
        self.init_ui()
        
    def init_ui(self):
        layout = QVBoxLayout()
        
        # Create calendar widget
        self.calendar = QCalendarWidget()
        self.calendar.setGridVisible(True)
        self.calendar.clicked.connect(self.on_date_selected)
        layout.addWidget(self.calendar)
        
        # Buttons
        button_layout = QHBoxLayout()
        
        self.today_btn = QPushButton("Today")
        self.today_btn.clicked.connect(self.go_to_today)
        button_layout.addWidget(self.today_btn)
        
        self.clear_btn = QPushButton("Clear")
        self.clear_btn.clicked.connect(self.clear_selection)
        button_layout.addWidget(self.clear_btn)
        
        self.close_btn = QPushButton("Close")
        self.close_btn.clicked.connect(self.reject)
        button_layout.addWidget(self.close_btn)
        
        layout.addLayout(button_layout)
        self.setLayout(layout)
        
    def go_to_today(self):
        """Navigate to today's date"""
        today = QDate.currentDate()
        self.calendar.setSelectedDate(today)
        self.on_date_selected(today)
        
    def clear_selection(self):
        """Clear date selection"""
        self.calendar.setSelectedDate(QDate())
        self.date_selected.emit("")
        self.accept()
        
    def on_date_selected(self, date):
        """Handle date selection from calendar"""
        if date.isValid():
            date_str = date.toString("yyyy-MM-dd")
            self.date_selected.emit(date_str)
            self.accept()

class ConsoleRedirector(QThread):
    """Thread to capture console output from subprocess"""
    output_signal = pyqtSignal(str)
    
    def __init__(self, script_path):
        super().__init__()
        self.script_path = script_path
        self.process = None
        self.running = False
        
    def run(self):
        self.running = True
        try:
            # Use python -u for unbuffered output
            self.process = subprocess.Popen(
                [sys.executable, "-u", self.script_path],
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                bufsize=0,  # Unbuffered
                universal_newlines=True,
                encoding='utf-8',
                errors='replace'
            )
            
            # Read line by line in real-time
            for line in iter(self.process.stdout.readline, ''):
                if not self.running:
                    break
                if line:
                    self.output_signal.emit(line)
                
        except Exception as e:
            self.output_signal.emit(f"Error: {str(e)}\n")
        finally:
            if self.process:
                self.process.stdout.close()
                self.process.wait()
            self.output_signal.emit("\n--- Script execution completed ---\n")
    
    def stop(self):
        self.running = False
        if self.process:
            self.process.terminate()
            self.process.kill()

class InstrumentsUI(QMainWindow):
    """Main UI window for Instruments automation"""
    instruments_updated = pyqtSignal()
    
    def __init__(self):
        super().__init__()
        
        # Get the base directory (project root) - MUST be before init_ui()
        self.base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        self.instruments_dir = os.path.join(self.base_dir, "INSTRUMENTS")
        self.config_dir = os.path.join(self.base_dir, "config")
        
        self.current_thread = None
        self.init_ui()
        self.console_output = queue.Queue()
        self.timer = QTimer()
        self.timer.timeout.connect(self.update_console)
        self.timer.start(100)  # Update every 100ms
        
    def get_script_path(self, script_name):
        """Get the full path to a script in the INSTRUMENTS directory"""
        return os.path.join(self.instruments_dir, script_name)
        
    def init_ui(self):
        """Initialize the UI components"""
        self.setWindowTitle("Instruments Automation Tool")
        self.setGeometry(100, 100, 1300, 1000)
        
        # Set style
        self.setStyleSheet("""
            QMainWindow {
                background-color: #2b2b2b;
            }
            QLabel {
                color: #ffffff;
                font-size: 12px;
            }
            QPushButton {
                background-color: #4a4a4a;
                color: white;
                border: 1px solid #5a5a5a;
                padding: 8px;
                border-radius: 4px;
                font-weight: bold;
                font-size: 12px;
            }
            QPushButton:hover {
                background-color: #5a5a5a;
            }
            QPushButton:disabled {
                background-color: #3a3a3a;
                color: #888888;
            }
            QTextEdit {
                background-color: #1e1e1e;
                color: #00ff00;
                font-family: 'Courier New', monospace;
                font-size: 11px;
                border: 1px solid #4a4a4a;
                border-radius: 4px;
            }
            QGroupBox {
                color: white;
                border: 2px solid #4a4a4a;
                border-radius: 6px;
                margin-top: 12px;
                font-weight: bold;
            }
            QGroupBox::title {
                subcontrol-origin: margin;
                left: 10px;
                padding: 0 5px 0 5px;
            }
            QProgressBar {
                border: 1px solid #4a4a4a;
                border-radius: 4px;
                text-align: center;
                color: white;
                background-color: #1e1e1e;
            }
            QProgressBar::chunk {
                background-color: #4CAF50;
                border-radius: 4px;
            }
            QStatusBar {
                color: #cccccc;
                background-color: #2b2b2b;
            }
            QCheckBox {
                color: white;
            }
            QCheckBox::indicator {
                width: 18px;
                height: 18px;
            }
            QComboBox {
                background-color: #3a3a3a;
                color: white;
                border: 1px solid #5a5a5a;
                padding: 5px;
                border-radius: 4px;
                min-width: 200px;
            }
            QComboBox::drop-down {
                border: none;
            }
            QComboBox::down-arrow {
                image: none;
                border-left: 5px solid transparent;
                border-right: 5px solid transparent;
                border-top: 5px solid white;
                margin-right: 5px;
            }
            QComboBox QAbstractItemView {
                background-color: #3a3a3a;
                color: white;
                selection-background-color: #4a4a4a;
            }
            QLineEdit {
                background-color: #3a3a3a;
                color: white;
                border: 1px solid #5a5a5a;
                padding: 5px;
                border-radius: 4px;
            }
            QSpinBox {
                background-color: #3a3a3a;
                color: white;
                border: 1px solid #5a5a5a;
                padding: 5px;
                border-radius: 4px;
            }
            QCalendarWidget QWidget {
                background-color: #3a3a3a;
                color: white;
            }
            QDialog {
                background-color: #2b2b2b;
            }
        """)
        
        # Central widget
        central_widget = QWidget()
        self.setCentralWidget(central_widget)
        main_layout = QVBoxLayout(central_widget)
        main_layout.setSpacing(10)
        
        # Title
        title_label = QLabel("INSTRUMENTS Automation Suite")
        title_label.setStyleSheet("font-size: 20px; font-weight: bold; color: #4CAF50; padding: 10px;")
        title_label.setAlignment(Qt.AlignCenter)
        main_layout.addWidget(title_label)
        
        # Main content layout (split into left and right)
        content_layout = QHBoxLayout()
        
        # Left side - Controls
        left_panel = QWidget()
        left_layout = QVBoxLayout(left_panel)
        
        # Control Buttons Layout
        control_group = QGroupBox("Control Panel")
        control_layout = QVBoxLayout()
        
        # Script selection
        script_layout = QHBoxLayout()
        script_layout.addWidget(QLabel("Select Script:"))
        
        self.script_combo = QComboBox()
        self.script_combo.addItems([
            "All Scripts (Complete Process)",
            "Step 1: Extract NSE_EQ (get_instrument.py)",
            "Step 2: Validate & Filter (ValidateInstrument.py)",
            "Step 3: Format Output (extract_instrument.py)"
        ])
        script_layout.addWidget(self.script_combo)
        script_layout.addStretch()
        control_layout.addLayout(script_layout)
        
        # Date Configuration with Calendar Button
        date_config_group = QGroupBox("Date Configuration (for ValidateInstrument.py)")
        date_config_layout = QVBoxLayout()
        
        # Date selection buttons
        date_buttons_layout = QHBoxLayout()
        
        self.latest_btn = QPushButton("Latest Trading Day")
        self.latest_btn.clicked.connect(lambda: self.set_date_config("latest"))
        date_buttons_layout.addWidget(self.latest_btn)
        
        self.yesterday_btn = QPushButton("Yesterday")
        self.yesterday_btn.clicked.connect(lambda: self.set_date_config("yesterday"))
        date_buttons_layout.addWidget(self.yesterday_btn)
        
        self.lastweek_btn = QPushButton("Last Week")
        self.lastweek_btn.clicked.connect(lambda: self.set_date_config("lastweek"))
        date_buttons_layout.addWidget(self.lastweek_btn)
        
        date_config_layout.addLayout(date_buttons_layout)
        
        # Custom date input with calendar button
        custom_date_layout = QHBoxLayout()
        custom_date_layout.addWidget(QLabel("Custom Date:"))
        self.custom_date_input = QLineEdit()
        self.custom_date_input.setPlaceholderText("YYYY-MM-DD")
        self.custom_date_input.setMaximumWidth(120)
        custom_date_layout.addWidget(self.custom_date_input)
        
        # Calendar popup button
        self.calendar_btn = QPushButton("📅")
        self.calendar_btn.setFixedSize(35, 30)
        self.calendar_btn.clicked.connect(self.open_calendar_popup)
        self.calendar_btn.setToolTip("Open calendar to select date")
        custom_date_layout.addWidget(self.calendar_btn)
        
        self.custom_date_btn = QPushButton("Set Custom Date")
        self.custom_date_btn.clicked.connect(self.set_custom_date)
        custom_date_layout.addWidget(self.custom_date_btn)
        custom_date_layout.addStretch()
        date_config_layout.addLayout(custom_date_layout)
        
        date_config_group.setLayout(date_config_layout)
        control_layout.addWidget(date_config_group)
        
        # Selected date display
        self.date_display = QLabel("Selected Date: Not set")
        self.date_display.setStyleSheet("color: #4CAF50; font-weight: bold; font-size: 14px;")
        control_layout.addWidget(self.date_display)
        
        # Workers Configuration
        workers_group = QGroupBox("Performance Settings")
        workers_layout = QHBoxLayout()
        
        workers_layout.addWidget(QLabel("Number of Workers:"))
        self.workers_spinbox = QSpinBox()
        self.workers_spinbox.setRange(1, 8)
        self.workers_spinbox.setValue(4)
        self.workers_spinbox.setMaximumWidth(60)
        workers_layout.addWidget(self.workers_spinbox)
        
        workers_layout.addWidget(QLabel("Volume Threshold:"))
        self.volume_spinbox = QSpinBox()
        self.volume_spinbox.setRange(100000, 1000000)
        self.volume_spinbox.setValue(400000)
        self.volume_spinbox.setSingleStep(50000)
        self.volume_spinbox.setMaximumWidth(100)
        workers_layout.addWidget(self.volume_spinbox)
        
        workers_layout.addStretch()
        workers_group.setLayout(workers_layout)
        control_layout.addWidget(workers_group)
        
        # Buttons
        button_layout = QHBoxLayout()
        
        self.run_btn = QPushButton("RUN SELECTED")
        self.run_btn.clicked.connect(self.run_selected_script)
        self.run_btn.setStyleSheet("""
            QPushButton {
                background-color: #4CAF50;
                color: white;
                font-weight: bold;
                min-width: 120px;
            }
            QPushButton:hover {
                background-color: #45a049;
            }
        """)
        button_layout.addWidget(self.run_btn)
        
        self.stop_btn = QPushButton("STOP")
        self.stop_btn.clicked.connect(self.stop_script)
        self.stop_btn.setEnabled(False)
        self.stop_btn.setStyleSheet("""
            QPushButton {
                background-color: #f44336;
                color: white;
                font-weight: bold;
                min-width: 120px;
            }
            QPushButton:hover {
                background-color: #da190b;
            }
        """)
        button_layout.addWidget(self.stop_btn)
        
        self.clear_btn = QPushButton("CLEAR OUTPUT")
        self.clear_btn.clicked.connect(self.clear_output)
        button_layout.addWidget(self.clear_btn)
        
        button_layout.addStretch()
        control_layout.addLayout(button_layout)
        
        # Progress Bar
        progress_layout = QHBoxLayout()
        progress_layout.addWidget(QLabel("Progress:"))
        self.progress_bar = QProgressBar()
        self.progress_bar.setValue(0)
        self.progress_bar.setRange(0, 100)
        progress_layout.addWidget(self.progress_bar)
        control_layout.addLayout(progress_layout)
        
        control_group.setLayout(control_layout)
        left_layout.addWidget(control_group)
        
        # File Status Group - SMALLER VERSION
        file_group = QGroupBox("File Status")
        file_group.setMaximumHeight(100)  # Make it smaller
        file_layout = QGridLayout()
        file_layout.setSpacing(3)  # Reduce spacing
        file_layout.setContentsMargins(5, 5, 5, 5)  # Reduce margins
        
        self.files_status = {}
        file_names = [
            ("NSE.json", "config/NSE.json"),
            ("NSE_EQ_Stocks.csv", "INSTRUMENTS/NSE_EQ_Stocks.csv"),
            ("High_Volume_Stocks.csv", "INSTRUMENTS/High_Volume_Stocks.csv"),
            ("INSTRUMENTS.csv", "INSTRUMENTS/INSTRUMENTS.csv")
        ]
        
        # Display files in a more compact 2x2 grid
        for i, (name, path) in enumerate(file_names):
            row = i // 2
            col = (i % 2) * 3  # 3 columns per file entry
            
            # File name label (smaller font)
            name_label = QLabel(name + ":")
            name_label.setStyleSheet("font-size: 10px; color: #cccccc;")
            file_layout.addWidget(name_label, row, col)
            
            # Status label
            status_label = QLabel("")
            status_label.setStyleSheet("font-size: 12px;")
            self.files_status[name] = status_label
            file_layout.addWidget(status_label, row, col + 1)
            
            # Add a small spacer
            spacer = QLabel("  ")
            file_layout.addWidget(spacer, row, col + 2)
        
        file_group.setLayout(file_layout)
        left_layout.addWidget(file_group)
        
        left_panel.setMaximumWidth(500)
        content_layout.addWidget(left_panel)
        
        # Right side - Console Output
        right_panel = QWidget()
        right_layout = QVBoxLayout(right_panel)
        
        console_group = QGroupBox("Console Output")
        console_layout = QVBoxLayout()
        
        self.console_display = QTextEdit()
        self.console_display.setReadOnly(True)
        self.console_display.setLineWrapMode(QTextEdit.NoWrap)
        console_layout.addWidget(self.console_display)
        
        console_group.setLayout(console_layout)
        right_layout.addWidget(console_group)
        
        content_layout.addWidget(right_panel)
        main_layout.addLayout(content_layout)
        
        # Status Bar
        self.status_bar = QStatusBar()
        self.setStatusBar(self.status_bar)
        self.status_bar.showMessage("Ready")
        
        # Update file status initially
        self.update_file_status()
        
        # Add refresh button to status bar
        refresh_btn = QPushButton("Refresh Status")
        refresh_btn.clicked.connect(self.update_file_status)
        refresh_btn.setStyleSheet("""
            QPushButton {
                background-color: transparent;
                color: #4CAF50;
                border: none;
                padding: 2px 8px;
                font-weight: bold;
            }
            QPushButton:hover {
                color: #45a049;
            }
        """)
        self.status_bar.addPermanentWidget(refresh_btn)
        
        sync_btn = QPushButton("Sync to App")
        sync_btn.setToolTip("Notify application and live feed to reload INSTRUMENTS.csv")
        sync_btn.clicked.connect(self.manual_sync_instruments)
        sync_btn.setStyleSheet("""
            QPushButton {
                background-color: #27ae60;
                color: white;
                border: none;
                border-radius: 3px;
                padding: 3px 10px;
                font-weight: bold;
            }
            QPushButton:hover {
                background-color: #2ecc71;
            }
        """)
        self.status_bar.addPermanentWidget(sync_btn)
        
        # Set initial date to latest trading day
        self.set_date_config("latest")
    
    def open_calendar_popup(self):
        """Open calendar popup dialog"""
        dialog = CalendarPopup(self)
        dialog.date_selected.connect(self.on_calendar_date_selected)
        dialog.exec_()
    
    def set_date_config(self, date_type):
        """Set date configuration from preset options"""
        self.selected_date_type = date_type
        if date_type == "latest":
            display_text = "Latest Trading Day"
        elif date_type == "yesterday":
            display_text = "Yesterday"
        elif date_type == "lastweek":
            display_text = "Last Week"
        else:
            display_text = date_type
        
        self.date_display.setText(f"Selected Date: {display_text}")
        self.custom_date_input.clear()
    
    def set_custom_date(self):
        """Set custom date from input"""
        custom_date = self.custom_date_input.text().strip()
        if custom_date:
            try:
                datetime.strptime(custom_date, "%Y-%m-%d")
                self.selected_date_type = custom_date
                self.date_display.setText(f"Selected Date: {custom_date}")
            except ValueError:
                QMessageBox.warning(self, "Invalid Date", "Please use format YYYY-MM-DD")
    
    def on_calendar_date_selected(self, date_str):
        """Handle date selection from calendar popup"""
        if date_str:
            self.selected_date_type = date_str
            self.custom_date_input.setText(date_str)
            self.date_display.setText(f"Selected Date: {date_str}")
    
    def update_file_status(self):
        """Update file existence status indicators"""
        for name, rel_path in [
            ("NSE.json", "config/NSE.json"),
            ("NSE_EQ_Stocks.csv", "INSTRUMENTS/NSE_EQ_Stocks.csv"),
            ("High_Volume_Stocks.csv", "INSTRUMENTS/High_Volume_Stocks.csv"),
            ("INSTRUMENTS.csv", "INSTRUMENTS/INSTRUMENTS.csv")
        ]:
            full_path = os.path.join(self.base_dir, rel_path)
            exists = os.path.exists(full_path) and os.path.getsize(full_path) > 0
            
            if name in self.files_status:
                status_label = self.files_status[name]
                if exists:
                    size_kb = os.path.getsize(full_path) / 1024
                    status_label.setText("✓")
                    status_label.setStyleSheet("color: #4CAF50; font-size: 14px; font-weight: bold;")
                    status_label.setToolTip(f"File exists: {full_path} ({size_kb:.1f} KB)")
                else:
                    status_label.setText("✗")
                    status_label.setStyleSheet("color: #ff6b6b; font-size: 14px; font-weight: bold;")
                    status_label.setToolTip(f"File not found: {full_path}")
    
    def update_console(self):
        """Update console display with queued output"""
        if not self.console_output.empty():
            # Process all pending output
            output_chunks = []
            while not self.console_output.empty():
                text = self.console_output.get_nowait()
                output_chunks.append(text.rstrip())
            
            # Append all at once for performance
            if output_chunks:
                self.console_display.append("\n".join(output_chunks))
                # Auto-scroll to bottom
                scrollbar = self.console_display.verticalScrollBar()
                scrollbar.setValue(scrollbar.maximum())
    
    def run_selected_script(self):
        """Run the selected script(s)"""
        selection = self.script_combo.currentIndex()
        
        # Configure common parameters for all runs
        date_val = getattr(self, 'selected_date_type', 'latest') or 'latest'
        workers_val = str(self.workers_spinbox.value())
        volume_val = str(self.volume_spinbox.value())

        os.environ['VALIDATE_DATE'] = date_val
        os.environ['VALIDATE_WORKERS'] = workers_val
        os.environ['VALIDATE_VOLUME'] = volume_val
        
        # Map selection to scripts
        scripts_to_run = []
        
        if selection == 0:  # All scripts
            scripts_to_run = [
                self.get_script_path("get_instrument.py"),
                self.get_script_path("ValidateInstrument.py"),
                self.get_script_path("extract_instrument.py")
            ]
            self.status_bar.showMessage("Running complete process...")
        elif selection == 1:
            scripts_to_run = [self.get_script_path("get_instrument.py")]
            self.status_bar.showMessage("Running Step 1: Extract NSE_EQ...")
        elif selection == 2:
            scripts_to_run = [self.get_script_path("ValidateInstrument.py")]
            self.status_bar.showMessage("Running Step 2: Validate & Filter...")
        elif selection == 3:
            scripts_to_run = [self.get_script_path("extract_instrument.py")]
            self.status_bar.showMessage("Running Step 3: Format Output...")
            
        # Disable buttons during execution
        self.run_btn.setEnabled(False)
        self.stop_btn.setEnabled(True)
        self.script_combo.setEnabled(False)
        
        # Clear previous output
        self.console_display.clear()
        self.progress_bar.setValue(0)
        
        # Run scripts sequentially in separate thread
        self.script_runner = ScriptRunner(
            scripts=scripts_to_run,
            target_date=date_val,
            workers=workers_val,
            volume=volume_val
        )
        self.script_runner.output_signal.connect(self.handle_output)
        self.script_runner.finished_signal.connect(self.script_finished)
        self.script_runner.progress_signal.connect(self.update_progress)
        self.script_runner.start()
    
    def handle_output(self, text):
        """Handle output from the script runner"""
        self.console_output.put(text)
        # Update file status if files are modified
        if "Done!" in text or "Saved" in text or "Successfully" in text or "SUCCESS" in text or "COMPLETE" in text:
            QTimer.singleShot(300, self.update_file_status)
    
    def update_progress(self, value):
        """Update progress bar"""
        self.progress_bar.setValue(value)
    
    def script_finished(self):
        """Handle script completion"""
        self.run_btn.setEnabled(True)
        self.stop_btn.setEnabled(False)
        self.script_combo.setEnabled(True)
        self.progress_bar.setValue(100)
        self.status_bar.showMessage("Script execution completed. Synced to application!")
        self.update_file_status()  # Final status update
        self.instruments_updated.emit()
    
    def manual_sync_instruments(self):
        """Manually trigger application reload of instruments"""
        self.update_file_status()
        self.instruments_updated.emit()
        self.status_bar.showMessage("Instruments sync signal sent to application!", 4000)
    
    def stop_script(self):
        """Stop the currently running script"""
        if hasattr(self, 'script_runner'):
            self.script_runner.stop()
            self.status_bar.showMessage("Script stopped by user")
    
    def clear_output(self):
        """Clear the console output"""
        self.console_display.clear()
        self.progress_bar.setValue(0)

class ScriptRunner(QThread):
    """Thread to run scripts sequentially with real-time output"""
    output_signal = pyqtSignal(str)
    finished_signal = pyqtSignal()
    progress_signal = pyqtSignal(int)
    
    def __init__(self, scripts, target_date="latest", workers="4", volume="400000"):
        super().__init__()
        self.scripts = scripts
        self.target_date = target_date
        self.workers = workers
        self.volume = volume
        self.processes = []
        self.running = True
        
    def run(self):
        total_scripts = len(self.scripts)
        
        for idx, script_path in enumerate(self.scripts):
            if not self.running:
                break
                
            script_name = os.path.basename(script_path)
            self.output_signal.emit(f"\n{'='*70}")
            self.output_signal.emit(f"Running: {script_name}")
            self.output_signal.emit(f"Path: {script_path}")
            self.output_signal.emit(f"{'='*70}\n")
            
            try:
                # Update progress
                progress = int((idx / max(1, total_scripts)) * 100)
                self.progress_signal.emit(progress)
                
                # Prepare environment with custom settings
                env = os.environ.copy()
                env['VALIDATE_DATE'] = str(self.target_date)
                env['VALIDATE_WORKERS'] = str(self.workers)
                env['VALIDATE_VOLUME'] = str(self.volume)
                env['PYTHONUNBUFFERED'] = '1'
                
                # Build command args
                cmd = [sys.executable, "-u", script_path]
                if "ValidateInstrument.py" in script_name:
                    cmd.extend([
                        "--date", str(self.target_date),
                        "--workers", str(self.workers),
                        "--volume", str(self.volume),
                        "--non-interactive"
                    ])
                elif "extract_instrument.py" in script_name:
                    cmd.extend([
                        "--volume", str(self.volume)
                    ])
                
                script_dir = os.path.dirname(script_path)
                
                # Run script with unbuffered output (-u flag)
                process = subprocess.Popen(
                    cmd,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.STDOUT,
                    text=True,
                    bufsize=1,  # Line buffered
                    universal_newlines=True,
                    cwd=script_dir,
                    env=env,
                    encoding='utf-8',
                    errors='replace'
                )
                
                self.processes.append(process)
                
                # Read output line by line in real-time
                for line in iter(process.stdout.readline, ''):
                    if not self.running:
                        try:
                            process.terminate()
                        except Exception:
                            pass
                        break
                    if line:
                        cleaned_line = line.rstrip()
                        if cleaned_line:
                            self.output_signal.emit(cleaned_line)
                
                process.stdout.close()
                return_code = process.wait()
                
                if return_code != 0 and self.running:
                    self.output_signal.emit(f"\n[INFO] Script completed with exit code: {return_code}")
                    
            except Exception as e:
                self.output_signal.emit(f"\nError running script: {str(e)}")
                
        # Final progress
        if self.running:
            self.progress_signal.emit(100)
            self.output_signal.emit("\n" + "="*70)
            self.output_signal.emit("All steps completed successfully! High-volume instruments ready.")
            self.output_signal.emit("="*70)
        else:
            self.output_signal.emit("\n" + "="*70)
            self.output_signal.emit("Script execution stopped by user")
            self.output_signal.emit("="*70)
            
        self.finished_signal.emit()
        
    def stop(self):
        """Stop all running processes"""
        self.running = False
        for process in self.processes:
            try:
                process.terminate()
                # Give it a moment to terminate gracefully
                import time
                time.sleep(0.5)
                if process.poll() is None:
                    process.kill()
            except:
                pass

def main():
    """Main entry point"""
    app = QApplication(sys.argv)
    app.setStyle('Fusion')
    
    # Set application icon if available
    app.setApplicationName("Instruments Automation")
    
    window = InstrumentsUI()
    window.show()
    
    sys.exit(app.exec_())

if __name__ == "__main__":
    main()