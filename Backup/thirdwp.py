import sys
import os

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

sys.path.append(ROOT_DIR)

from PyQt5.QtWidgets import (
    QApplication,
    QWidget,
    QLabel,
    QVBoxLayout,
    QScrollArea,
    QFrame,
    QGridLayout,
    QHBoxLayout
)

from PyQt5.QtGui import QFont

from PyQt5.QtCore import Qt

from fyers_ws.thirdW import FyersWebSocket


# =========================================
# DEPTH CARD
# =========================================

class DepthCard(QFrame):

    def __init__(self, symbol):

        super().__init__()

        self.symbol = symbol

        self.setMinimumHeight(320)

        self.setStyleSheet("""

            QFrame {
                background-color: #121826;
                border: 1px solid #1E293B;
                border-radius: 18px;
            }

            QLabel {
                color: #E2E8F0;
                font-size: 13px;
                font-family: Segoe UI;
            }

        """)

        self.main_layout = QVBoxLayout()

        self.main_layout.setContentsMargins(18, 18, 18, 18)

        # =========================================
        # HEADER
        # =========================================

        header_layout = QHBoxLayout()

        self.title = QLabel(symbol)

        self.title.setFont(QFont("Segoe UI", 15, QFont.Bold))

        self.live_dot = QLabel("● LIVE")

        self.live_dot.setStyleSheet("""

            QLabel {
                color: #22C55E;
                font-size: 12px;
                font-weight: bold;
            }

        """)

        header_layout.addWidget(self.title)

        header_layout.addStretch()

        header_layout.addWidget(self.live_dot)

        self.main_layout.addLayout(header_layout)

        # =========================================
        # DEPTH GRID
        # =========================================

        self.grid = QGridLayout()

        self.grid.setHorizontalSpacing(40)

        self.grid.setVerticalSpacing(10)

        # =========================================
        # HEADINGS
        # =========================================

        headers = [

            "LEVEL",
            "BID PRICE",
            "BID SIZE",
            "BID ORDERS",
            "ASK PRICE",
            "ASK SIZE",
            "ASK ORDERS"

        ]

        for col, text in enumerate(headers):

            label = QLabel(text)

            label.setStyleSheet("""

                QLabel {
                    color: #94A3B8;
                    font-size: 12px;
                    font-weight: bold;
                }

            """)

            self.grid.addWidget(label, 0, col)

        # =========================================
        # DATA LABELS
        # =========================================

        self.bid_price_labels = []
        self.bid_size_labels = []
        self.bid_order_labels = []

        self.ask_price_labels = []
        self.ask_size_labels = []
        self.ask_order_labels = []

        for i in range(5):

            level = QLabel(f"{i+1}")

            level.setStyleSheet("""

                QLabel {
                    color: #CBD5E1;
                    font-weight: bold;
                }

            """)

            bid_price = QLabel("-")
            bid_size = QLabel("-")
            bid_order = QLabel("-")

            ask_price = QLabel("-")
            ask_size = QLabel("-")
            ask_order = QLabel("-")

            bid_price.setStyleSheet("color:#22C55E;")
            ask_price.setStyleSheet("color:#EF4444;")

            self.bid_price_labels.append(bid_price)
            self.bid_size_labels.append(bid_size)
            self.bid_order_labels.append(bid_order)

            self.ask_price_labels.append(ask_price)
            self.ask_size_labels.append(ask_size)
            self.ask_order_labels.append(ask_order)

            row = i + 1

            self.grid.addWidget(level, row, 0)

            self.grid.addWidget(bid_price, row, 1)
            self.grid.addWidget(bid_size, row, 2)
            self.grid.addWidget(bid_order, row, 3)

            self.grid.addWidget(ask_price, row, 4)
            self.grid.addWidget(ask_size, row, 5)
            self.grid.addWidget(ask_order, row, 6)

        self.main_layout.addLayout(self.grid)

        # =========================================
        # FOOTER
        # =========================================

        self.footer = QLabel("Real-Time Market Depth")

        self.footer.setAlignment(Qt.AlignRight)

        self.footer.setStyleSheet("""

            QLabel {
                color: #64748B;
                font-size: 11px;
            }

        """)

        self.main_layout.addSpacing(10)

        self.main_layout.addWidget(self.footer)

        self.setLayout(self.main_layout)

    # =========================================
    # UPDATE DATA
    # =========================================

    def update_data(self, data):

        self.title.setText(data.get("symbol", self.symbol))

        for i in range(5):

            self.bid_price_labels[i].setText(
                str(data.get(f"bid_price{i+1}", 0))
            )

            self.bid_size_labels[i].setText(
                str(data.get(f"bid_size{i+1}", 0))
            )

            self.bid_order_labels[i].setText(
                str(data.get(f"bid_order{i+1}", 0))
            )

            self.ask_price_labels[i].setText(
                str(data.get(f"ask_price{i+1}", 0))
            )

            self.ask_size_labels[i].setText(
                str(data.get(f"ask_size{i+1}", 0))
            )

            self.ask_order_labels[i].setText(
                str(data.get(f"ask_order{i+1}", 0))
            )


# =========================================
# MAIN WINDOW
# =========================================

class TradingWindow(QWidget):

    def __init__(self):

        super().__init__()

        self.setWindowTitle("FYERS DEPTH TERMINAL")

        self.setGeometry(100, 50, 1400, 900)

        self.setStyleSheet("""

            QWidget {
                background-color: #0B1120;
                color: white;
                font-family: Segoe UI;
            }

            QScrollArea {
                border: none;
            }

            QScrollBar:vertical {
                background: #0F172A;
                width: 10px;
            }

            QScrollBar::handle:vertical {
                background: #334155;
                border-radius: 5px;
            }

        """)

        self.main_layout = QVBoxLayout()

        self.main_layout.setContentsMargins(20, 20, 20, 20)

        self.main_layout.setSpacing(20)

        # =========================================
        # TOP HEADER
        # =========================================

        self.header = QLabel("FYERS LIVE MARKET DEPTH")

        self.header.setFont(QFont("Segoe UI", 24, QFont.Bold))

        self.header.setAlignment(Qt.AlignCenter)

        self.header.setStyleSheet("""

            QLabel {
                color: #F8FAFC;
                padding: 15px;
            }

        """)

        self.sub_header = QLabel(
            "Professional Real-Time Order Book Terminal"
        )

        self.sub_header.setAlignment(Qt.AlignCenter)

        self.sub_header.setStyleSheet("""

            QLabel {
                color: #94A3B8;
                font-size: 13px;
                margin-bottom: 10px;
            }

        """)

        self.main_layout.addWidget(self.header)

        self.main_layout.addWidget(self.sub_header)

        # =========================================
        # SCROLL AREA
        # =========================================

        self.scroll = QScrollArea()

        self.scroll.setWidgetResizable(True)

        self.scroll_widget = QWidget()

        self.scroll_layout = QVBoxLayout()

        self.scroll_layout.setSpacing(20)

        self.scroll_widget.setLayout(self.scroll_layout)

        self.scroll.setWidget(self.scroll_widget)

        self.main_layout.addWidget(self.scroll)

        self.setLayout(self.main_layout)

        self.symbol_cards = {}

    # =========================================
    # UPDATE DATA
    # =========================================

    def update_data(self, response):

        try:

            symbol = response.get("symbol", "")

            if not symbol:
                return

            if symbol not in self.symbol_cards:

                card = DepthCard(symbol)

                self.symbol_cards[symbol] = card

                self.scroll_layout.addWidget(card)

            self.symbol_cards[symbol].update_data(response)

        except Exception as e:

            print("Update Error:", e)


# =========================================
# START APPLICATION
# =========================================

app = QApplication(sys.argv)

window = TradingWindow()

ws = FyersWebSocket()

ws.data_received.connect(window.update_data)

window.show()

ws.connect()

sys.exit(app.exec_())