from fyers_apiv3.FyersWebsocket import data_ws
from dotenv import load_dotenv
from PyQt5.QtCore import QObject, pyqtSignal

import os

# =========================================
# LOAD ENV
# =========================================

base_dir = os.path.dirname(os.path.dirname(__file__))

env_path = os.path.join(base_dir, "config", ".env")

load_dotenv(env_path)

# =========================================
# WEBSOCKET CLASS
# =========================================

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

    # =========================================
    # MESSAGE CALLBACK
    # =========================================

    def onmessage(self, message):

        try:

            print("Response:", message)

            if not isinstance(message, dict):
                return

            # Only process depth packets
            if message.get("type") != "dp":
                return

            formatted = {}

            formatted["symbol"] = message.get("symbol", "")

            # =========================================
            # DEPTH 1 → 50
            # =========================================

            for i in range(1, 51):

                # BID

                formatted[f"bid_price{i}"] = message.get(
                    f"bid_price{i}", 0
                )

                formatted[f"bid_size{i}"] = message.get(
                    f"bid_size{i}", 0
                )

                formatted[f"bid_order{i}"] = message.get(
                    f"bid_order{i}", 0
                )

                # ASK

                formatted[f"ask_price{i}"] = message.get(
                    f"ask_price{i}", 0
                )

                formatted[f"ask_size{i}"] = message.get(
                    f"ask_size{i}", 0
                )

                formatted[f"ask_order{i}"] = message.get(
                    f"ask_order{i}", 0
                )

            self.data_received.emit(formatted)

        except Exception as e:

            print("Message Error:", e)

    # =========================================
    # ERROR CALLBACK
    # =========================================

    def onerror(self, message):

        print("Error:", message)

    # =========================================
    # CLOSE CALLBACK
    # =========================================

    def onclose(self, message):

        print("Connection closed:", message)

    # =========================================
    # OPEN CALLBACK
    # =========================================

    def onopen(self):

        print("WebSocket Connected")

        data_type = "DepthUpdate"

        symbols = [

            # NSE
            'NSE:SBIN-EQ',
            'NSE:ADANIENT-EQ',
            'NSE:RELIANCE-EQ',
            'NSE:TCS-EQ',
            'NSE:HDFCBANK-EQ',
            'NSE:INFY-EQ',

            # BSE
            'BSE:SBIN-A',
            'BSE:TCS-A'

        ]

        self.fyers.subscribe(
            symbols=symbols,
            data_type=data_type
        )

        self.fyers.keep_running()

    # =========================================
    # CONNECT SOCKET
    # =========================================

    def connect(self):

        self.fyers.connect()