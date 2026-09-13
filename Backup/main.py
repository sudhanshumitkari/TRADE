from fyers_apiv3.FyersWebsocket import data_ws
from dotenv import load_dotenv
from PyQt5.QtCore import QObject, pyqtSignal

import os

# =========================================================
# LOAD ENV
# =========================================================

base_dir = os.path.dirname(os.path.dirname(__file__))

env_path = os.path.join(base_dir, "config", ".env")

load_dotenv(env_path)


class FyersWebSocket(QObject):

    # Emit complete websocket response
    data_received = pyqtSignal(dict)

    # Separate signals if needed
    stock_data_received = pyqtSignal(dict)
    index_data_received = pyqtSignal(dict)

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

    # =========================================================
    # MESSAGE CALLBACK
    # =========================================================

    def onmessage(self, message):

        print("\n=================================================")
        print("RAW RESPONSE:")
        print(message)
        print("=================================================\n")

        if not isinstance(message, dict):
            return

        # Emit all data
        self.data_received.emit(message)

        # -----------------------------------------------------
        # STOCK DATA
        # type = sf
        # -----------------------------------------------------

        if message.get("type") == "sf":

            stock_data = {

                "symbol": message.get("symbol"),
                "ltp": message.get("ltp"),
                "change": message.get("ch"),
                "change_percent": message.get("chp"),
                "open": message.get("open_price"),
                "high": message.get("high_price"),
                "low": message.get("low_price"),
                "prev_close": message.get("prev_close_price"),
                "volume": message.get("vol_traded_today"),
                "bid_price": message.get("bid_price"),
                "ask_price": message.get("ask_price"),
                "bid_size": message.get("bid_size"),
                "ask_size": message.get("ask_size"),
                "feed_time": message.get("exch_feed_time")
            }

            print("STOCK DATA:")
            print(stock_data)

            self.stock_data_received.emit(stock_data)

        # -----------------------------------------------------
        # INDEX DATA
        # type = if
        # -----------------------------------------------------

        elif message.get("type") == "if":

            index_data = {

                "symbol": message.get("symbol"),
                "ltp": message.get("ltp"),
                "change": message.get("ch"),
                "change_percent": message.get("chp"),
                "open": message.get("open_price"),
                "high": message.get("high_price"),
                "low": message.get("low_price"),
                "prev_close": message.get("prev_close_price"),
                "feed_time": message.get("exch_feed_time")
            }

            print("INDEX DATA:")
            print(index_data)

            self.index_data_received.emit(index_data)

    # =========================================================
    # ERROR CALLBACK
    # =========================================================

    def onerror(self, message):

        print("Error:", message)

    # =========================================================
    # CLOSE CALLBACK
    # =========================================================

    def onclose(self, message):

        print("Connection closed:", message)

    # =========================================================
    # OPEN CALLBACK
    # =========================================================

    def onopen(self):

        data_type = "SymbolUpdate"

        # -------------------------------
        # STOCK SYMBOLS
        # -------------------------------

        stock_symbols = [

            "NSE:SBIN-EQ",
            "NSE:ADANIENT-EQ"

        ]

        # -------------------------------
        # INDEX SYMBOLS
        # -------------------------------

        index_symbols = [

            "NSE:NIFTY50-INDEX",
            "NSE:NIFTYBANK-INDEX"

        ]

        # Merge both
        all_symbols = stock_symbols + index_symbols

        print("\nSubscribing Symbols:")
        print(all_symbols)

        self.fyers.subscribe(
            symbols=all_symbols,
            data_type=data_type
        )

        self.fyers.keep_running()

    # =========================================================
    # CONNECT
    # =========================================================

    def connect(self):

        self.fyers.connect()