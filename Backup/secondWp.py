import sys
import os
from datetime import datetime

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.append(ROOT_DIR)

from PyQt5.QtWidgets import (
    QApplication,
    QWidget,
    QLabel,
    QVBoxLayout,
    QScrollArea,
    QFrame,
    QGridLayout
)

from PyQt5.QtGui import QFont

from PyQt5.QtCore import Qt

from fyers_ws.secondW import FyersWebSocket


class SymbolCard(QFrame):

    def __init__(self, symbol):

        super().__init__()

        self.symbol = symbol

        self.setFrameShape(QFrame.Box)

        self.setStyleSheet("""

            QFrame {
                background-color: #111111;
                border: 1px solid #444444;
                border-radius: 12px;
                padding: 15px;
            }

            QLabel {
                color: white;
                font-size: 13px;
            }

        """)

        self.layout = QGridLayout()

        self.title = QLabel(symbol)

        self.title.setFont(QFont("Arial", 16, QFont.Bold))

        self.ltp = QLabel()

        self.change = QLabel()

        self.change_percent = QLabel()

        self.open_price = QLabel()

        self.high_price = QLabel()

        self.low_price = QLabel()

        self.prev_close = QLabel()

        self.feed_time = QLabel()

        row = 0

        self.layout.addWidget(self.title, row, 0, 1, 2)

        row += 1

        self.layout.addWidget(self.ltp, row, 0)

        self.layout.addWidget(self.change, row, 1)

        row += 1

        self.layout.addWidget(self.change_percent, row, 0)

        row += 1

        self.layout.addWidget(self.open_price, row, 0)

        self.layout.addWidget(self.prev_close, row, 1)

        row += 1

        self.layout.addWidget(self.high_price, row, 0)

        self.layout.addWidget(self.low_price, row, 1)

        row += 1

        self.layout.addWidget(self.feed_time, row, 0)

        self.setLayout(self.layout)

    def convert_time(self, timestamp):

        try:

            return datetime.fromtimestamp(timestamp).strftime('%H:%M:%S')

        except:

            return "N/A"

    def update_data(self, data):

        ltp = data.get("ltp", 0)

        ch = data.get("ch", 0)

        chp = data.get("chp", 0)

        if ch >= 0:

            color = "lime"

            sign = "+"

        else:

            color = "red"

            sign = ""

        self.title.setText(data.get("symbol", self.symbol))

        self.ltp.setText(f"LTP : {ltp}")

        self.ltp.setStyleSheet(f"""
            color:{color};
            font-size:22px;
            font-weight:bold;
        """)

        self.change.setText(
            f"Change : {sign}{round(ch, 2)}"
        )

        self.change.setStyleSheet(f"""
            color:{color};
            font-size:16px;
            font-weight:bold;
        """)

        self.change_percent.setText(
            f"Change % : {sign}{round(chp, 2)}%"
        )

        self.change_percent.setStyleSheet(f"""
            color:{color};
            font-size:15px;
        """)

        self.open_price.setText(
            f"Open : {data.get('open_price', 0)}"
        )

        self.high_price.setText(
            f"High : {data.get('high_price', 0)}"
        )

        self.low_price.setText(
            f"Low : {data.get('low_price', 0)}"
        )

        self.prev_close.setText(
            f"Prev Close : {data.get('prev_close_price', 0)}"
        )

        self.feed_time.setText(
            f"Exchange Feed Time : {self.convert_time(data.get('exch_feed_time', 0))}"
        )


class TradingWindow(QWidget):

    def __init__(self):

        super().__init__()

        self.setWindowTitle("LIVE MARKET WATCH")

        self.setGeometry(100, 100, 700, 500)

        self.setStyleSheet("""

            QWidget {
                background-color: black;
                color: white;
            }

        """)

        self.main_layout = QVBoxLayout()

        self.header = QLabel("LIVE MARKET DATA")

        self.header.setFont(QFont("Arial", 24, QFont.Bold))

        self.header.setAlignment(Qt.AlignCenter)

        self.main_layout.addWidget(self.header)

        self.scroll = QScrollArea()

        self.scroll.setWidgetResizable(True)

        self.scroll_widget = QWidget()

        self.scroll_layout = QVBoxLayout()

        self.scroll_widget.setLayout(self.scroll_layout)

        self.scroll.setWidget(self.scroll_widget)

        self.main_layout.addWidget(self.scroll)

        self.setLayout(self.main_layout)

        self.symbol_cards = {}

        self.ws = FyersWebSocket()

        self.ws.data_received.connect(self.update_data)

        self.ws.connect()

    def update_data(self, response):

        try:

            print("UI Response:", response)

            symbol = response.get("symbol", "")

            if not symbol:

                return

            if symbol not in self.symbol_cards:

                card = SymbolCard(symbol)

                self.symbol_cards[symbol] = card

                self.scroll_layout.addWidget(card)

            self.symbol_cards[symbol].update_data(response)

        except Exception as e:

            print("Update Error:", e)


if __name__ == "__main__":

    app = QApplication(sys.argv)

    window = TradingWindow()

    window.show()

    sys.exit(app.exec_())