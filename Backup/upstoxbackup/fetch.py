# upstox/fetch.py

import json
import threading
import upstox_client
from dotenv import load_dotenv
import os
from PyQt5.QtCore import QObject, pyqtSignal

# Load environment variables
base_dir = os.path.dirname(os.path.dirname(__file__))
env_path = os.path.join(base_dir, "config", ".env")
load_dotenv(env_path)

ACCESS_TOKEN = os.getenv("ACCESS_TOKEN")
# Define instruments with friendly names
INSTRUMENTS_CONFIG = {
    "NSE_EQ|INE062A01020": "RELIANCE (NSE)",
    "BSE_EQ|INE062A01020": "RELIANCE (BSE)",
    "NSE_EQ|INE009A01021": "INFOSYS (NSE)",
    "BSE_EQ|INE009A01021": "INFOSYS (BSE)",
    "NSE_EQ|INE237A01028": "HDFC BANK (NSE)",
    "BSE_EQ|INE237A01028": "HDFC BANK (BSE)",
    "NSE_EQ|INE040A01034": "HDFC (NSE)",
    "BSE_EQ|INE040A01034": "HDFC (BSE)",
    "NSE_FO|61755": "F&O INSTRUMENT 1",
    "NSE_FO|61756": "F&O INSTRUMENT 2",
}


class MarketDataSignals(QObject):
    """Signals for updating UI from WebSocket thread"""
    feed_update = pyqtSignal(dict)
    connection_status = pyqtSignal(str, str)
    raw_message = pyqtSignal(str)
    error_message = pyqtSignal(str)


class UpstoxMarketFeed:
    """
    Class to handle Upstox WebSocket market data feed
    """
    
    def __init__(self):
        self.signals = MarketDataSignals()
        self.feed_data = {}
        self.streamer = None
        self.is_connected = False
        self.websocket_thread = None
    
    def start(self):
        """Start WebSocket connection in a separate thread"""
        self.websocket_thread = threading.Thread(target=self._run_websocket, daemon=True)
        self.websocket_thread.start()
    
    def stop(self):
        """Stop WebSocket connection"""
        if self.streamer:
            self.streamer.disconnect()
            self.is_connected = False
    
    def _run_websocket(self):
        """Run WebSocket connection"""
        try:
            configuration = upstox_client.Configuration()
            configuration.access_token = ACCESS_TOKEN
            
            api_client = upstox_client.ApiClient(configuration)
            
            # Use all configured instruments
            instrument_keys = list(INSTRUMENTS_CONFIG.keys())
            
            self.streamer = upstox_client.MarketDataStreamerV3(
                api_client,
                instrument_keys,
                "full_d30"  # Using full_d30 for complete 30-level depth
            )
            
            self.streamer.on("open", self._on_ws_open)
            self.streamer.on("message", self._on_ws_message)
            self.streamer.on("error", self._on_ws_error)
            self.streamer.on("close", self._on_ws_close)
            
            self.streamer.connect()
            
        except Exception as e:
            self.signals.connection_status.emit("error", str(e))
            self.signals.error_message.emit(f"Connection Error: {str(e)}")
    
    def _on_ws_open(self):
        """WebSocket open callback"""
        self.is_connected = True
        self.signals.connection_status.emit("connected", "Connected to Upstox WebSocket")
        print("WebSocket Connected Successfully")
    
    def _on_ws_message(self, message):
        """WebSocket message callback"""
        try:
            if isinstance(message, str):
                data = json.loads(message)
            else:
                data = message
            
            # Send raw message to UI
            raw_json = json.dumps(data, indent=2, ensure_ascii=False, default=str)
            self.signals.raw_message.emit(raw_json)
            
            # Print data structure for debugging
            print(f"Received message type: {type(data)}")
            if isinstance(data, dict):
                print(f"Message keys: {data.keys()}")
            
            # Process feed data - Updated handling for different possible structures
            feeds = {}
            current_ts = ""
            
            if isinstance(data, dict):
                # Check if it's a live_feed type
                if data.get("type") == "live_feed":
                    feeds = data.get("feeds", {})
                    current_ts = data.get("currentTs", "")
                # Sometimes the feeds might be directly at top level
                elif "feeds" in data:
                    feeds = data["feeds"]
                    current_ts = data.get("currentTs", "")
                # Or it might be a single instrument update
                else:
                    # Try to use the entire data as a feed
                    feeds = data
            
            # Process each feed
            for instrument_key, feed_data in feeds.items():
                if not isinstance(feed_data, dict):
                    continue
                
                # Try different possible paths for market data
                market_data = None
                
                # Path 1: feed_data.fullFeed.marketFF
                full_feed = feed_data.get("fullFeed", {})
                if isinstance(full_feed, dict):
                    market_data = full_feed.get("marketFF", {})
                
                # Path 2: feed_data directly contains market data
                if not market_data or not isinstance(market_data, dict):
                    if "ltpc" in feed_data:
                        market_data = feed_data
                
                # Path 3: feed_data.ff.marketFF (alternative structure)
                if not market_data or not isinstance(market_data, dict):
                    ff = feed_data.get("ff", {})
                    if isinstance(ff, dict):
                        market_data = ff.get("marketFF", {})
                
                if market_data and isinstance(market_data, dict):
                    self.feed_data[instrument_key] = {
                        "timestamp": current_ts,
                        "data": market_data
                    }
                    print(f"Updated data for {instrument_key}: {list(market_data.keys())}")
            
            # Emit signal with all feed data if we have any
            if self.feed_data:
                self.signals.feed_update.emit(self.feed_data.copy())
                print(f"Emitted feed update with {len(self.feed_data)} instruments")
                
        except Exception as e:
            print(f"Message processing error: {e}")
            import traceback
            traceback.print_exc()
    
    def _on_ws_error(self, error):
        """WebSocket error callback"""
        self.is_connected = False
        self.signals.connection_status.emit("error", f"WebSocket Error: {error}")
        print(f"WebSocket Error: {error}")
    
    def _on_ws_close(self, code=None, reason=None):
        """WebSocket close callback"""
        self.is_connected = False
        self.signals.connection_status.emit("disconnected", 
                                          f"Disconnected - Code: {code}, Reason: {reason}")
        print(f"WebSocket Closed - Code: {code}, Reason: {reason}")
    
    def get_feed_data(self):
        """Get current feed data"""
        return self.feed_data.copy()


def get_instruments_config():
    """Get instruments configuration"""
    return INSTRUMENTS_CONFIG