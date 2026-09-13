import sys
import os
from datetime import datetime

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.append(ROOT_DIR)

from dotenv import load_dotenv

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
from PyQt5.QtCore import Qt, QObject, pyqtSignal

from fyers_apiv3.FyersWebsocket import data_ws


env_path = os.path.join(ROOT_DIR, "config", ".env")

load_dotenv(env_path)


class FyersWebSocket(QObject):

    data_received = pyqtSignal(dict)

    def __init__(self):

        super().__init__()

        access_token = os.getenv("access_token")

        self.fyers = data_ws.FyersDataSocket(

            access_token=access_token,

            log_path="",

            litemode=False,

            write_to_file=False,

            reconnect=True,

            on_connect=self.onopen,

            on_close=self.onclose,

            on_error=self.onerror,

            on_message=self.onmessage
        )

    def onmessage(self, message):

        print("Response:", message)

        if isinstance(message, dict):

            self.data_received.emit(message)

    def onerror(self, message):

        print("Error:", message)

    def onclose(self, message):

        print("Connection closed:", message)

    def onopen(self):

        data_type = "SymbolUpdate"

        symbols = [

            'NSE:SBIN-EQ',
            'NSE:ADANIENT-EQ',
            'NSE:RELIANCE-EQ',
            'NSE:TCS-EQ',
            'NSE:HDFCBANK-EQ',
            'NSE:INFY-EQ',
            'NSE:ITC-EQ',
            'NSE:ICICIBANK-EQ',
            'NSE:LT-EQ',
            'NSE:AXISBANK-EQ'

        ]

        self.fyers.subscribe(
            symbols=symbols,
            data_type=data_type
        )

        self.fyers.keep_running()

    def connect(self):

        self.fyers.connect()


class SymbolCard(QFrame):

    def __init__(self, symbol):

        super().__init__()

        self.symbol = symbol

        self.setFrameShape(QFrame.Box)

        self.setStyleSheet("""

            QFrame {
                background-color: #111111;
                border: 1px solid #444444;
                border-radius: 10px;
                padding: 10px;
            }

            QLabel {
                color: white;
                font-size: 12px;
            }

        """)

        self.layout = QGridLayout()

        self.title = QLabel(symbol)
        self.title.setFont(QFont("Arial", 15))

        self.ltp = QLabel()
        self.change = QLabel()
        self.change_percent = QLabel()

        self.open_price = QLabel()
        self.high_price = QLabel()
        self.low_price = QLabel()
        self.prev_close = QLabel()

        self.bid_price = QLabel()
        self.ask_price = QLabel()

        self.bid_size = QLabel()
        self.ask_size = QLabel()

        self.buy_qty = QLabel()
        self.sell_qty = QLabel()

        self.volume = QLabel()
        self.avg_trade_price = QLabel()

        self.last_qty = QLabel()

        self.upper_ckt = QLabel()
        self.lower_ckt = QLabel()

        self.trade_time = QLabel()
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
        self.layout.addWidget(self.bid_price, row, 0)
        self.layout.addWidget(self.ask_price, row, 1)

        row += 1
        self.layout.addWidget(self.bid_size, row, 0)
        self.layout.addWidget(self.ask_size, row, 1)

        row += 1
        self.layout.addWidget(self.buy_qty, row, 0)
        self.layout.addWidget(self.sell_qty, row, 1)

        row += 1
        self.layout.addWidget(self.volume, row, 0)
        self.layout.addWidget(self.avg_trade_price, row, 1)

        row += 1
        self.layout.addWidget(self.last_qty, row, 0)

        row += 1
        self.layout.addWidget(self.upper_ckt, row, 0)
        self.layout.addWidget(self.lower_ckt, row, 1)

        row += 1
        self.layout.addWidget(self.trade_time, row, 0)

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

        if ch >= 0:
            color = "lime"
        else:
            color = "red"

        self.title.setText(data.get("symbol", self.symbol))

        self.ltp.setText(f"LTP : {ltp}")

        self.ltp.setStyleSheet(f"""
            color:{color};
            font-size:18px;
            font-weight:bold;
        """)

        self.change.setText(f"Change : {ch}")

        self.change_percent.setText(
            f"Change % : {data.get('chp', 0)}%"
        )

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

        self.bid_price.setText(
            f"Bid Price : {data.get('bid_price', 0)}"
        )

        self.ask_price.setText(
            f"Ask Price : {data.get('ask_price', 0)}"
        )

        self.bid_size.setText(
            f"Bid Size : {data.get('bid_size', 0)}"
        )

        self.ask_size.setText(
            f"Ask Size : {data.get('ask_size', 0)}"
        )

        self.buy_qty.setText(
            f"Total Buy Qty : {data.get('tot_buy_qty', 0)}"
        )

        self.sell_qty.setText(
            f"Total Sell Qty : {data.get('tot_sell_qty', 0)}"
        )

        self.volume.setText(
            f"Volume : {data.get('vol_traded_today', 0)}"
        )

        self.avg_trade_price.setText(
            f"Avg Trade Price : {data.get('avg_trade_price', 0)}"
        )

        self.last_qty.setText(
            f"Last Traded Qty : {data.get('last_traded_qty', 0)}"
        )

        self.upper_ckt.setText(
            f"Upper Circuit : {data.get('upper_ckt', 0)}"
        )

        self.lower_ckt.setText(
            f"Lower Circuit : {data.get('lower_ckt', 0)}"
        )

        self.trade_time.setText(
            f"Last Trade Time : {self.convert_time(data.get('last_traded_time', 0))}"
        )

        self.feed_time.setText(
            f"Exchange Feed Time : {self.convert_time(data.get('exch_feed_time', 0))}"
        )


class TradingWindow(QWidget):

    def __init__(self):

        super().__init__()

        self.setWindowTitle("LIVE MARKET WATCH")

        self.setGeometry(100, 100, 900, 900)

        self.setStyleSheet("""

            QWidget {
                background-color: black;
                color: white;
            }

        """)

        self.main_layout = QVBoxLayout()

        self.header = QLabel("LIVE STOCK MARKET DATA")

        self.header.setFont(QFont("Arial", 22))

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

    def update_data(self, response):

        try:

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


app = QApplication(sys.argv)

window = TradingWindow()

ws = FyersWebSocket()

ws.data_received.connect(window.update_data)

window.show()

ws.connect()

sys.exit(app.exec_())