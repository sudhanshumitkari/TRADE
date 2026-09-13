# chart\chart.py
import sys
import os
from PyQt5.QtCore import Qt
from PyQt5.QtWidgets import (QApplication, QMainWindow, QVBoxLayout, QHBoxLayout, 
                             QWidget, QTabWidget, QStatusBar, QLabel, QFrame)
from PyQt5.QtGui import QIcon, QFont

# Import the chart widgets from the separate files
from chartlive import ChartWidget as LiveChartWidget
from chartHistorical import ChartWidget as HistoricalChartWidget


class ChartTabsWindow(QMainWindow):
    """Main window with two tabs: Live Chart and Historical Chart"""
    
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Financial Trading Charts - Live & Historical")
        self.resize(1500, 900)
        
        # Set minimum window size
        self.setMinimumSize(1200, 700)
        
        # Apply dark theme
        self.setStyleSheet("""
            QMainWindow {
                background-color: #000000;
            }
            QTabWidget {
                background-color: #000000;
                border: none;
            }
            QTabWidget::pane {
                background-color: #000000;
                border: 1px solid #1e222d;
                border-top: none;
            }
            QTabBar::tab {
                background-color: #0c0d10;
                color: #848e9c;
                padding: 8px 24px;
                min-height: 26px;
                margin-right: 3px;
                border: 1px solid #1e222d;
                border-bottom: 2px solid #0c0d10;
                font-weight: 700;
                font-size: 13px;
                letter-spacing: 0.5px;
                min-width: 130px;
                text-align: center;
                border-top-left-radius: 6px;
                border-top-right-radius: 6px;
            }
            QTabBar::tab:hover {
                background-color: #1e222d;
                color: #ffffff;
            }
            QTabBar::tab:selected {
                background-color: #000000;
                color: #ffffff;
                border: 1px solid #2962ff;
                border-bottom: 2px solid #2962ff;
                font-weight: 800;
            }
            QTabBar::tab:!selected {
                background-color: #08090c;
            }
            QStatusBar {
                background-color: #000000;
                color: #848e9c;
                border-top: 1px solid #1e222d;
                padding: 6px 12px;
                font-size: 13px;
                font-weight: bold;
            }
            QStatusBar::item {
                border: none;
            }
        """)
        
        # Create central widget
        central_widget = QWidget()
        self.setCentralWidget(central_widget)
        
        # Main layout
        main_layout = QVBoxLayout(central_widget)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(0)
        
        # Create tab widget
        self.tab_widget = QTabWidget()
        self.tab_widget.setDocumentMode(True)
        self.tab_widget.setTabsClosable(False)
        self.tab_widget.setMovable(False)
        
        # Create Live Chart Tab
        self.live_tab = QWidget()
        live_layout = QVBoxLayout(self.live_tab)
        live_layout.setContentsMargins(0, 0, 0, 0)
        live_layout.setSpacing(0)
        
        self.live_chart = LiveChartWidget()
        live_layout.addWidget(self.live_chart)
        
        # Create Historical Chart Tab
        self.historical_tab = QWidget()
        historical_layout = QVBoxLayout(self.historical_tab)
        historical_layout.setContentsMargins(0, 0, 0, 0)
        historical_layout.setSpacing(0)
        
        self.historical_chart = HistoricalChartWidget()
        historical_layout.addWidget(self.historical_chart)
        
        # Add tabs without icons
        self.tab_widget.addTab(self.live_tab, "Live Data")
        self.tab_widget.addTab(self.historical_tab, "Historical Data")
        
        # Set tooltips for tabs
        self.tab_widget.setTabToolTip(0, "Real-time market data with WebSocket connection")
        self.tab_widget.setTabToolTip(1, "Historical OHLCV data from DuckDB / Parquet")
        
        # Connect tab change signal
        self.tab_widget.currentChanged.connect(self.on_tab_changed)
        
        # Add tab widget to main layout
        main_layout.addWidget(self.tab_widget)
        
        # Create status bar with enhanced information
        self.statusBar = QStatusBar()
        self.setStatusBar(self.statusBar)
        
        # Add permanent widgets to status bar
        # Left side - status message
        self.status_label = QLabel("Application ready")
        self.status_label.setStyleSheet("color: #00D4AA; font-weight: bold;")
        self.statusBar.addWidget(self.status_label, 1)
        
        # Right side - tab info
        self.tab_info_label = QLabel("Live Data Tab")
        self.tab_info_label.setStyleSheet("color: #A0A0B0; padding-right: 10px;")
        self.statusBar.addPermanentWidget(self.tab_info_label)
        
        # Separator
        separator = QFrame()
        separator.setFrameShape(QFrame.VLine)
        separator.setFixedWidth(1)
        separator.setStyleSheet("background-color: #2A2A3A; border: none; margin: 4px 8px;")
        self.statusBar.addPermanentWidget(separator)
        
        # Connection status
        self.connection_status = QLabel("WebSocket: Connecting...")
        self.connection_status.setStyleSheet("color: #FFD700; padding-right: 10px;")
        self.statusBar.addPermanentWidget(self.connection_status)
        
        # Show initial status
        self.statusBar.showMessage("Charts initialized successfully")
        
        # Update connection status after a delay
        self.update_connection_status()
        
    def on_tab_changed(self, index):
        """Handle tab change events"""
        if index == 0:
            self.tab_info_label.setText("Live Data Tab")
            self.statusBar.showMessage("Switched to Live Data - Real-time WebSocket streaming")
            # Update connection status for live tab
            self.update_connection_status()
        elif index == 1:
            self.tab_info_label.setText("Historical Data Tab")
            self.statusBar.showMessage("Switched to Historical Data - CSV file based charts")
            self.connection_status.setText("Historical Mode")
            self.connection_status.setStyleSheet("color: #4A90D9; padding-right: 10px;")
    
    def update_connection_status(self):
        """Update the connection status in status bar"""
        try:
            # Check if live chart has connection
            if hasattr(self.live_chart, 'connection_label'):
                if self.live_chart.connection_label.text() == "Connected":
                    self.connection_status.setText("WebSocket: Connected")
                    self.connection_status.setStyleSheet("color: #00D4AA; padding-right: 10px;")
                else:
                    self.connection_status.setText("WebSocket: Disconnected")
                    self.connection_status.setStyleSheet("color: #FF4757; padding-right: 10px;")
        except:
            pass
    
    def closeEvent(self, event):
        """Handle cleanup when window is closed"""
        try:
            # Clean up live chart resources
            if hasattr(self, 'live_chart'):
                self.live_chart.closeEvent(event)
            # Clean up historical chart resources
            if hasattr(self, 'historical_chart'):
                if hasattr(self.historical_chart, 'web'):
                    self.historical_chart.web = None
        except:
            pass
        event.accept()


def main():
    """Main entry point for the application"""
    # Enable high DPI scaling
    QApplication.setAttribute(Qt.AA_EnableHighDpiScaling, True)
    QApplication.setAttribute(Qt.AA_UseHighDpiPixmaps, True)
    
    # Create application
    app = QApplication(sys.argv)
    app.setStyle('Fusion')
    
    # Set application-wide dark theme
    app.setStyleSheet("""
        QMainWindow {
            background-color: #0a0a0f;
        }
        QWidget {
            background-color: #0a0a0f;
            color: #E8E8EC;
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
        QComboBox QAbstractItemView {
            background-color: #1A1A24;
            color: #E8E8EC;
            border: 1px solid #2A2A3A;
            selection-background-color: #4A90D9;
        }
        QPushButton {
            background-color: #4A90D9;
            color: white;
            border: none;
            border-radius: 4px;
            padding: 5px 14px;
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
        QFrame {
            border: none;
        }
        QSplitter::handle {
            background-color: #2A2A3A;
        }
        QCheckBox {
            color: #E8E8EC;
        }
        QCheckBox::indicator {
            width: 16px;
            height: 16px;
            border-radius: 8px;
            border: 2px solid #4A90D9;
            background-color: #0a0a0f;
        }
        QCheckBox::indicator:checked {
            background-color: #00D4AA;
            border-color: #00D4AA;
        }
        QProgressBar {
            background-color: #1A1A24;
            border: 1px solid #2A2A3A;
            border-radius: 4px;
            text-align: center;
            color: #E8E8EC;
        }
        QProgressBar::chunk {
            background-color: #4A90D9;
            border-radius: 3px;
        }
        QListWidget {
            background-color: #0a0a0f;
            border: 1px solid #2A2A3A;
            color: #E8E8EC;
        }
        QListWidget::item:selected {
            background-color: #4A90D9;
        }
        QListWidget::item:hover {
            background-color: #1A1A24;
        }
        QScrollBar:vertical {
            background-color: #0a0a0f;
            width: 10px;
            border-radius: 5px;
        }
        QScrollBar::handle:vertical {
            background-color: #2A2A3A;
            border-radius: 5px;
            min-height: 20px;
        }
        QScrollBar::handle:vertical:hover {
            background-color: #3A3A4A;
        }
        QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
            border: none;
            background: none;
        }
        QScrollBar:horizontal {
            background-color: #0a0a0f;
            height: 10px;
            border-radius: 5px;
        }
        QScrollBar::handle:horizontal {
            background-color: #2A2A3A;
            border-radius: 5px;
            min-width: 20px;
        }
        QScrollBar::handle:horizontal:hover {
            background-color: #3A3A4A;
        }
        QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {
            border: none;
            background: none;
        }
    """)
    
    # Create and show main window
    window = ChartTabsWindow()
    window.show()
    
    # Execute application
    sys.exit(app.exec_())


if __name__ == "__main__":
    main()