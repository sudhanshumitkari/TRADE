from fyers_apiv3.FyersWebsocket import data_ws
from dotenv import load_dotenv
from PyQt5.QtCore import QObject, pyqtSignal

import os

base_dir = os.path.dirname(os.path.dirname(__file__))

env_path = os.path.join(base_dir, "config", ".env")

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

            "NSE:NIFTY50-INDEX",
            "NSE:NIFTYBANK-INDEX"

        ]

        self.fyers.subscribe(
            symbols=symbols,
            data_type=data_type
        )

        self.fyers.keep_running()

    def connect(self):

        self.fyers.connect()