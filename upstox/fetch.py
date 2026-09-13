# upstox/fetch.py

import json
import threading
import time
import ssl
import uuid
import requests
import websocket
from google.protobuf import json_format
from upstox_client.feeder.proto import MarketDataFeedV3_pb2
import upstox_client
from dotenv import load_dotenv
import os
import csv
import re
from datetime import datetime
from PyQt5.QtCore import QObject, pyqtSignal
import copy
from collections import deque
import random

# Safe patch for upstox_client.ApiClient.__del__ to prevent [WinError 6] The handle is invalid during Python shutdown on Windows
def _safe_upstox_api_client_del(self):
    try:
        if hasattr(self, 'pool') and self.pool is not None:
            self.pool.close()
            self.pool.terminate()
    except Exception:
        pass
if hasattr(upstox_client, "ApiClient"):
    upstox_client.ApiClient.__del__ = _safe_upstox_api_client_del

# Load environment variables
base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
env_path = os.path.join(base_dir, "config", ".env")

try:
    from utils.app_logger import get_logger
    logger = get_logger("MarketFeed")
except Exception:
    import logging
    logger = logging.getLogger("MarketFeed")

from upstox.live_duckdb_store import LiveDuckDBStore

def get_access_token():
    """Dynamically load and sanitize ACCESS_TOKEN from config/.env"""
    if os.path.exists(env_path):
        load_dotenv(env_path, override=True)
    raw_token = os.getenv("ACCESS_TOKEN", "") or os.getenv("UPSTOX_ACCESS_TOKEN", "") or os.getenv("UPSTOX_TOKEN", "")
    if raw_token:
        # Strip extraneous quotes, newlines, and surrounding whitespace
        token = raw_token.strip().strip('"\'').strip()
        if token.startswith("Bearer "):
            token = token[7:].strip()
        return token
    return ""

ACCESS_TOKEN = get_access_token()

# Global variable to store instruments configuration
INSTRUMENTS_CONFIG = {}
SELECTED_INSTRUMENTS = {}  # Store only selected instruments

# Upstox Subscription Limits
SUBSCRIPTION_LIMITS = {
    "full_d30": {
        "individual": 50,
        "combined": 1500,
        "batch_size": 50,
    },
    "ltpc": {
        "individual": 5000,
        "combined": 2000,
        "batch_size": 2000,
    },
    "option_greeks": {
        "individual": 3000,
        "combined": 2000,
        "batch_size": 2000,
    },
    "full": {
        "individual": 2000,
        "combined": 1500,
        "batch_size": 1500,
    }
}

BATCH_SIZE = 1500
MAX_INSTRUMENTS_PER_BATCH = 1500  # Supports up to 1500 instruments for full OHLCV feed
RECONNECT_DELAY = 5


def sanitize_filename(filename):
    """Sanitize filename by removing/replacing invalid characters"""
    invalid_chars = r'[<>:"/\\|?*]'
    sanitized = re.sub(invalid_chars, '_', filename)
    sanitized = sanitized.strip('. ')
    if len(sanitized) > 255:
        sanitized = sanitized[:255]
    return sanitized


def parse_instrument_line(line):
    """Parse a single instrument line from the CSV"""
    line = line.strip()
    
    if ':' in line:
        parts = line.split(':', 1)
        instrument_key = parts[0].strip()
        instrument_name = parts[1].strip()
        
        match = re.search(r'^([^(]+)', instrument_name)
        if match:
            clean_name = match.group(1).strip()
            if '|' in instrument_key:
                exchange_part = instrument_key.split('|')[0]
                if exchange_part:
                    clean_name = f"{clean_name}_{exchange_part}"
            instrument_name = clean_name
        else:
            instrument_name = instrument_name.replace(' ', '_')
        
        return instrument_key, instrument_name
    else:
        instrument_key = line
        if '|' in instrument_key:
            parts = instrument_key.split('|')
            if len(parts) == 2:
                exchange, symbol = parts
                instrument_name = f"{symbol}_{exchange}"
            else:
                instrument_name = instrument_key
        else:
            instrument_name = instrument_key
        
        return instrument_key, instrument_name


def load_instruments_from_csv():
    """Load instruments configuration from INSTRUMENTS.csv file, with auto-generation fallback"""
    global INSTRUMENTS_CONFIG
    
    try:
        csv_path = os.path.join(base_dir, "INSTRUMENTS", "INSTRUMENTS.csv")
        
        # Auto-generate if missing or empty
        if not os.path.exists(csv_path) or os.path.getsize(csv_path) == 0:
            print(f"[INFO] INSTRUMENTS.csv not found or empty at {csv_path}. Auto-generating high-volume instruments...")
            try:
                sys.path.insert(0, os.path.join(base_dir, "INSTRUMENTS"))
                from extract_instrument import extract_instruments
                extract_instruments(output_file=csv_path)
            except Exception as gen_err:
                print(f"[WARN] Auto-generation failed: {gen_err}")

        if not os.path.exists(csv_path):
            print(f"ERROR: INSTRUMENTS.csv not found at {csv_path}")
            INSTRUMENTS_CONFIG.clear()
            return INSTRUMENTS_CONFIG
        
        print(f"Loading instruments from: {csv_path}")
        
        with open(csv_path, 'r', encoding='utf-8') as csvfile:
            lines = csvfile.readlines()
        
        print(f"Read {len(lines)} lines from CSV file")
        
        new_config = {}
        for line_num, line in enumerate(lines, 1):
            if not line or line.strip() == '':
                continue
            
            line_lower = line.lower()
            if any(keyword in line_lower for keyword in ['instrument_key', 'key', 'symbol', 'name', 'instrument_name']):
                print(f"Skipping header line {line_num}: {line.strip()}")
                continue
            
            try:
                instrument_key, instrument_name = parse_instrument_line(line)
                instrument_name = sanitize_filename(instrument_name)
                
                if instrument_key and instrument_name:
                    new_config[instrument_key] = instrument_name
                    print(f"  Loaded: {instrument_key} -> {instrument_name}")
                else:
                    print(f"  Warning: Could not parse line {line_num}: {line.strip()}")
                    
            except Exception as e:
                print(f"  Error parsing line {line_num}: {line.strip()}")
                print(f"  Error: {e}")
        
        INSTRUMENTS_CONFIG.clear()
        INSTRUMENTS_CONFIG.update(new_config)
        print(f"\nTotal instruments loaded from CSV: {len(INSTRUMENTS_CONFIG)}")
        
        if not INSTRUMENTS_CONFIG:
            print("WARNING: No instruments loaded from CSV")
        
        return INSTRUMENTS_CONFIG
        
    except Exception as e:
        print(f"Error loading instruments from CSV: {e}")
        import traceback
        traceback.print_exc()
        INSTRUMENTS_CONFIG.clear()
        return INSTRUMENTS_CONFIG


def select_instruments(instrument_keys=None):
    """
    Select specific instruments to track.
    If instrument_keys is None or empty, all instruments in INSTRUMENTS_CONFIG will be selected.
    """
    global SELECTED_INSTRUMENTS
    
    new_selected = {}
    if not instrument_keys:
        for key, name in INSTRUMENTS_CONFIG.items():
            new_selected[key] = name
        print(f"Selected all {len(new_selected)} instruments for live tracking")
    else:
        for key in list(instrument_keys):
            if key in INSTRUMENTS_CONFIG:
                new_selected[key] = INSTRUMENTS_CONFIG[key]
        print(f"Selected {len(new_selected)} instruments out of {len(INSTRUMENTS_CONFIG)}")
    
    SELECTED_INSTRUMENTS.clear()
    SELECTED_INSTRUMENTS.update(new_selected)
    return SELECTED_INSTRUMENTS


def get_selected_instruments():
    """Get currently selected instruments"""
    return SELECTED_INSTRUMENTS


class MarketDataSignals(QObject):
    """Signals for updating UI from WebSocket thread"""
    feed_update = pyqtSignal(dict)
    connection_status = pyqtSignal(str, str)
    raw_message = pyqtSignal(str)
    error_message = pyqtSignal(str)
    batch_status = pyqtSignal(int, int, str)
    instrument_list = pyqtSignal(dict)  # Signal to send instrument list to UI


class InstrumentBatchManager:
    """Manages batching of instruments for WebSocket subscriptions"""
    
    def __init__(self, instruments, batch_size=None):
        self.all_instruments = list(instruments.keys())
        total = len(self.all_instruments)
        if batch_size is None:
            # If <= 50, batch 50 for full_d30 (30-depth). If > 50, batch up to 1500 for full mode (OHLCV)
            self.batch_size = 50 if total <= 50 else 1500
        else:
            self.batch_size = min(batch_size, MAX_INSTRUMENTS_PER_BATCH)
        self.mode = "full_d30" if self.batch_size <= 50 and total <= 50 else "full"
        self.batches = self._create_batches()
        self.current_batch_index = 0
        self.active_batches = {}
        self.batch_status = {}
        self.lock = threading.Lock()
        self.rotation_interval = 30
        
    def _create_batches(self):
        """Split instruments into batches"""
        batches = []
        for i in range(0, len(self.all_instruments), self.batch_size):
            batch = self.all_instruments[i:i + self.batch_size]
            batches.append(batch)
        return batches
    
    def get_total_batches(self):
        return len(self.batches)
    
    def get_batch(self, index):
        """Get batch by index"""
        if 0 <= index < len(self.batches):
            return self.batches[index]
        return []
    
    def get_next_batch(self):
        """Get next batch in rotation"""
        with self.lock:
            batch = self.get_batch(self.current_batch_index)
            self.current_batch_index = (self.current_batch_index + 1) % len(self.batches)
            return batch, self.current_batch_index
    
    def get_current_batch(self):
        """Get current batch without advancing"""
        with self.lock:
            return self.get_batch(self.current_batch_index)
    
    def get_all_batches(self):
        """Get all batches"""
        return self.batches
    
    def get_batch_count(self):
        return len(self.batches)
    
    def set_batch_active(self, batch_index, active=True):
        """Set batch active status"""
        with self.lock:
            self.batch_status[batch_index] = active
    
    def is_batch_active(self, batch_index):
        """Check if batch is active"""
        with self.lock:
            return self.batch_status.get(batch_index, False)
    
    def get_all_instrument_names(self):
        """Get all instrument names with their keys"""
        return self.all_instruments
    
    def get_batch_size(self):
        """Get the current batch size"""

class UpstoxV3WebSocketClient:
    """
    Robust Upstox Market Data Feed V3 WebSocket Client.
    Follows official Upstox WebSocket specifications:
    https://upstox.com/developer/api-documentation/websocket
    
    Key Features:
    1. Fetches authorizedRedirectUri via GET /v3/feed/market-data-feed/authorize.
    2. Enforces ping_interval=20, ping_timeout=10 in run_forever() to prevent Upstox
       server-side idle timeout disconnects ('Connection to remote host was lost - goodbye').
    3. Handles subscription chunking (100 instruments per frame) to prevent WebSocket buffer overflows.
    4. Automatically decodes binary Protobuf frames (MarketDataFeedV3_pb2.FeedResponse) into Python dicts.
    5. Drop-in compatible with Upstox Streamer event API (.on('open'|'message'|'error'|'close')).
    """
    def __init__(self, access_token, instrument_keys=None, mode="full"):
        self.access_token = access_token
        self.mode = mode
        self.initial_keys = list(instrument_keys) if instrument_keys else []
        self.ws = None
        self.ws_thread = None
        self.is_connected = False
        self.user_disconnected = False
        self.enable_auto_reconnect = False
        self.reconnect_interval = 5
        self.retry_count = 5
        self.reconnect_attempts = 0
        self.lock = threading.RLock()
        
        self.subscriptions = {
            "ltpc": set(),
            "full": set(),
            "option_greeks": set(),
            "full_d30": set()
        }
        if self.initial_keys:
            target_mode = mode if mode in self.subscriptions else "full"
            self.subscriptions[target_mode].update(self.initial_keys)
            
        self.listeners = {
            "open": [],
            "message": [],
            "error": [],
            "close": [],
            "reconnecting": []
        }

    def on(self, event, listener):
        """Register event listener: 'open', 'message', 'error', 'close', 'reconnecting'"""
        if event in self.listeners:
            self.listeners[event].append(listener)
        else:
            raise ValueError(f"Unknown event: {event}")

    def emit(self, event, *args):
        """Emit event to all registered listeners"""
        if event in self.listeners:
            for listener in list(self.listeners[event]):
                try:
                    listener(*args)
                except Exception as e:
                    logger.error(f"Error in {event} listener: {e}")

    def get_authorized_url(self):
        """
        Request authorized WebSocket endpoint from Upstox API V3.
        GET https://api.upstox.com/v3/feed/market-data-feed/authorize
        """
        url = "https://api.upstox.com/v3/feed/market-data-feed/authorize"
        headers = {
            "Authorization": f"Bearer {self.access_token}",
            "Accept": "application/json"
        }
        resp = requests.get(url, headers=headers, timeout=12)
        if resp.status_code == 200:
            data = resp.json()
            auth_url = (
                data.get("data", {}).get("authorizedRedirectUri") or
                data.get("data", {}).get("authorized_redirect_uri")
            )
            if auth_url:
                return auth_url
            raise ValueError(f"authorizedRedirectUri missing in response: {resp.text}")
        elif resp.status_code in (401, 403):
            raise PermissionError(f"HTTP {resp.status_code} Auth/Concurrency Error: {resp.text}")
        else:
            raise RuntimeError(f"HTTP {resp.status_code}: {resp.text}")

    def connect(self):
        """Connect to WebSocket using authorized redirect URL and ping keepalive"""
        self.user_disconnected = False
        
        def _connection_runner():
            headers = []
            try:
                auth_url = self.get_authorized_url()
            except PermissionError as pe:
                self.emit("error", str(pe))
                self.emit("close", 403, str(pe))
                return
            except Exception as e:
                logger.warning(f"Authorize endpoint failed: {e}. Falling back to direct WSS endpoint.")
                auth_url = "wss://api.upstox.com/v3/feed/market-data-feed"
                headers = [f"Authorization: Bearer {self.access_token}"]

            sslopt = {"cert_reqs": ssl.CERT_NONE, "check_hostname": False}

            self.ws = websocket.WebSocketApp(
                auth_url,
                header=headers,
                on_open=self._on_open,
                on_message=self._on_message,
                on_error=self._on_error,
                on_close=self._on_close
            )

            # Crucial: ping_interval=20 sends periodic RFC 6455 Ping frames keeping connection alive.
            # ping_timeout=None prevents client-side 'ping/pong timed out' disconnects because Upstox server
            # does not reliably return pong frames to client pings (Upstox initiates its own server pings).
            self.ws.run_forever(
                sslopt=sslopt,
                ping_interval=20,
                ping_timeout=None,
                ping_payload=""
            )

        self.ws_thread = threading.Thread(target=_connection_runner, daemon=True, name="UpstoxV3WebSocketRunner")
        self.ws_thread.start()

    def _on_open(self, ws):
        self.is_connected = True
        self.reconnect_attempts = 0
        self.emit("open")
        self._subscribe_all_current()

    def _subscribe_all_current(self):
        """Subscribe all configured instruments in chunks of 100 instruments"""
        with self.lock:
            for mode, keys in self.subscriptions.items():
                if keys:
                    self._send_chunked_subscription(list(keys), mode)

    def _send_chunked_subscription(self, keys, mode):
        """Send subscription frames chunked into blocks of 100 instruments"""
        if not self.ws or not self.ws.sock or not self.is_connected:
            return
        
        chunk_size = 100
        for i in range(0, len(keys), chunk_size):
            chunk = keys[i:i + chunk_size]
            req_obj = {
                "guid": str(uuid.uuid4()),
                "method": "sub",
                "data": {
                    "instrumentKeys": chunk,
                    "mode": mode
                }
            }
            try:
                payload = json.dumps(req_obj).encode("utf-8")
                self.ws.send(payload, opcode=websocket.ABNF.OPCODE_BINARY)
                if len(keys) > chunk_size:
                    time.sleep(0.02)
            except Exception as send_err:
                self.emit("error", f"Subscription send failed: {send_err}")
                break

    def subscribe(self, instrument_keys, mode=None):
        """Subscribe to given instruments in specified mode"""
        if not instrument_keys:
            return
        if mode is None:
            mode = self.mode
        if mode not in self.subscriptions:
            mode = "full"
            
        with self.lock:
            self.subscriptions[mode].update(instrument_keys)
            
        if self.is_connected and self.ws and self.ws.sock:
            self._send_chunked_subscription(instrument_keys, mode)

    def unsubscribe(self, instrument_keys):
        """Unsubscribe from given instruments"""
        if not instrument_keys:
            return
        with self.lock:
            for mode_keys in self.subscriptions.values():
                mode_keys.difference_update(instrument_keys)
                
        if self.is_connected and self.ws and self.ws.sock:
            req_obj = {
                "guid": str(uuid.uuid4()),
                "method": "unsub",
                "data": {
                    "instrumentKeys": list(instrument_keys)
                }
            }
            try:
                payload = json.dumps(req_obj).encode("utf-8")
                self.ws.send(payload, opcode=websocket.ABNF.OPCODE_BINARY)
            except Exception as e:
                self.emit("error", f"Unsubscribe failed: {e}")

    def clear_subscriptions(self):
        """Clear all active subscriptions"""
        all_keys = []
        with self.lock:
            for mode_keys in self.subscriptions.values():
                all_keys.extend(list(mode_keys))
                mode_keys.clear()
        if all_keys and self.is_connected and self.ws and self.ws.sock:
            self.unsubscribe(all_keys)

    def _on_message(self, ws, raw_message):
        """Decode incoming binary Protobuf frame or JSON string"""
        try:
            if isinstance(raw_message, bytes):
                feed_response = MarketDataFeedV3_pb2.FeedResponse.FromString(raw_message)
                data_dict = json_format.MessageToDict(feed_response)
                self.emit("message", data_dict)
            elif isinstance(raw_message, str):
                try:
                    data_dict = json.loads(raw_message)
                except Exception:
                    data_dict = raw_message
                self.emit("message", data_dict)
        except Exception as e:
            self.emit("error", f"Protobuf decode error: {e}")

    def _on_error(self, ws, error):
        self.emit("error", error)

    def _on_close(self, ws, close_status_code, close_msg):
        self.is_connected = False
        self.emit("close", close_status_code, close_msg)
        
        if not self.user_disconnected and self.enable_auto_reconnect:
            if self.reconnect_attempts < self.retry_count:
                self.reconnect_attempts += 1
                delay = min(self.reconnect_interval * (2 ** (self.reconnect_attempts - 1)), 60)
                self.emit("reconnecting", f"Auto reconnecting in {delay}s ({self.reconnect_attempts}/{self.retry_count})...")
                def _delayed_reconnect():
                    time.sleep(delay)
                    if not self.user_disconnected and not self.is_connected:
                        self.connect()
                threading.Thread(target=_delayed_reconnect, daemon=True).start()

    def auto_reconnect(self, enable, interval=5, retry_count=5):
        self.enable_auto_reconnect = enable
        self.reconnect_interval = interval
        self.retry_count = retry_count

    def disconnect(self):
        """Disconnect WebSocket cleanly"""
        self.user_disconnected = True
        self.is_connected = False
        if self.ws:
            try:
                self.ws.close(status=1000)
            except Exception:
                pass
            self.ws = None


class UpstoxMarketFeed:
    """Class to handle Upstox WebSocket market data feed with batching and singleton connection management"""
    _instance = None
    _instance_lock = threading.RLock()

    @classmethod
    def get_instance(cls):
        """Get or create the singleton instance of UpstoxMarketFeed"""
        with cls._instance_lock:
            if cls._instance is None:
                cls._instance = cls()
            return cls._instance
    
    def __init__(self):
        with UpstoxMarketFeed._instance_lock:
            if UpstoxMarketFeed._instance is None:
                UpstoxMarketFeed._instance = self

        self.logger = get_logger("MarketFeed")
        self.signals = MarketDataSignals()
        self.feed_data = {}
        self.ohlc_data = {}
        self.streamer = None
        self.active_api_client = None
        self.is_connected = False
        self.is_connecting = False
        self.is_auth_failed = False
        self.user_stopped = False
        self.connect_lock = threading.Lock()
        self.reconnect_thread = None
        self.websocket_thread = None
        self.data_dir = os.getenv("DATA_DIR", r"D:\DATA")
        self.details_dir = os.path.join(self.data_dir, "DETAILS")
        self.lived_dir = os.path.join(self.data_dir, "LIVED")
        self.today_data = {}
        self.last_save_snapshot = {}
        self.last_save_time = {}
        self.save_queue = {}
        self.save_thread_running = False
        self.save_thread = None
        self.lock = threading.RLock()
        self.last_saved_row_count = {}
        self.duckdb_store = LiveDuckDBStore.get_instance()
        
        # Batching specific attributes
        self.batch_manager = None
        self.batch_rotation_timer = None
        self.batch_thread = None
        self.batch_rotation_enabled = True
        self.connection_attempts = 0
        self.max_reconnect_attempts = 5
        
        # Raw message throttling
        self.enable_raw_logging = True
        self.message_counter = 0
        self.last_raw_emit_time = 0
        
        # Data accumulation for batching
        self.batch_data_buffer = {}
        self.buffer_lock = threading.Lock()
        
        # Authentication
        self.access_token = get_access_token()
        
        # Create directories
        self._create_directories()
        
        # Load existing data asynchronously in background thread
        threading.Thread(target=self._load_existing_data, daemon=True, name="LoadExistingDataThread").start()
        
        # Initialize batch manager with selected instruments
        self._initialize_batch_manager()
        
        # Start save thread
        self._start_save_thread()
        
        # Start batch rotation thread
        self._start_batch_rotation_thread()
        
        # Emit instrument list to UI
        self._emit_instrument_list()
    
    def _create_directories(self):
        """Create necessary directories"""
        if not os.path.exists(self.data_dir):
            os.makedirs(self.data_dir)
        if not os.path.exists(self.details_dir):
            os.makedirs(self.details_dir)
            self.logger.info(f"Created DETAILS directory: {self.details_dir}")
        if not os.path.exists(self.lived_dir):
            os.makedirs(self.lived_dir)
            self.logger.info(f"Created LIVED directory: {self.lived_dir}")
    
    def _initialize_batch_manager(self):
        """Initialize batch manager with selected instruments"""
        instruments_to_use = SELECTED_INSTRUMENTS if SELECTED_INSTRUMENTS else INSTRUMENTS_CONFIG
        
        if instruments_to_use:
            self.batch_manager = InstrumentBatchManager(instruments_to_use)
            total_batches = self.batch_manager.get_batch_count()
            total_instruments = len(instruments_to_use)
            batch_size = self.batch_manager.get_batch_size()
            self.logger.info(f"Created {total_batches} batches with {batch_size} instruments each in '{self.batch_manager.mode}' mode (Total: {total_instruments})")
            
            # Emit batch status
            self.signals.batch_status.emit(0, total_batches, f"Initialized with {total_instruments} instruments ({self.batch_manager.mode})")
    
    def _emit_instrument_list(self):
        """Emit the list of instruments to UI"""
        instruments_to_show = SELECTED_INSTRUMENTS if SELECTED_INSTRUMENTS else INSTRUMENTS_CONFIG
        self.signals.instrument_list.emit(instruments_to_show)
    
    def _start_batch_rotation_thread(self):
        """Start background thread for batch rotation"""
        self.batch_rotation_enabled = True
        self.batch_thread = threading.Thread(target=self._batch_rotation_worker, daemon=True)
        self.batch_thread.start()
    
    def _batch_rotation_worker(self):
        """Background thread worker for rotating batches seamlessly without closing WebSocket"""
        while True:
            if not self.batch_rotation_enabled:
                time.sleep(1)
                continue
            try:
                # If authentication failed or user stopped, do not attempt rotation
                if self.is_auth_failed or self.user_stopped:
                    time.sleep(2)
                    continue

                if self.batch_manager and self.is_connected and self.streamer:
                    total_batches = self.batch_manager.get_batch_count()
                    if total_batches > 1:
                        # Rotate to next batch
                        next_batch, batch_index = self.batch_manager.get_next_batch()
                        
                        try:
                            # Seamless in-place subscription rotation without socket disconnect
                            sub_mode = "full_d30" if len(next_batch) <= 50 else "full"
                            self.streamer.clear_subscriptions()
                            self.streamer.subscribe(next_batch, sub_mode)
                            
                            self.batch_manager.set_batch_active(batch_index, True)
                            self.signals.batch_status.emit(
                                batch_index, 
                                total_batches, 
                                f"Batch {batch_index + 1}/{total_batches} - {len(next_batch)} instruments"
                            )
                            self.logger.info(f"Rotated to batch {batch_index + 1}/{total_batches} ({len(next_batch)} instruments in {sub_mode} mode)")
                        except Exception as rot_err:
                            self.logger.warning(f"Batch subscription rotation failed: {rot_err}. Reconnecting batch...")
                            self._connect_batch(next_batch, batch_index)
                
                # Wait before rotating to next batch
                wait_time = self.batch_manager.rotation_interval if self.batch_manager else 30
                time.sleep(wait_time)
                
            except Exception as e:
                self.logger.error(f"Batch rotation error: {e}")
                time.sleep(5)
    
    def _connect_batch(self, instrument_keys, batch_index):
        """Connect to WebSocket for a specific batch with single-thread mutex protection"""
        with self.connect_lock:
            if self.is_connecting:
                self.logger.warning("Connection already in progress, skipping concurrent attempt")
                return
            self.is_connecting = True

        try:
            # Dynamically reload latest token from config/.env
            self.access_token = get_access_token()

            if not self.access_token:
                error_msg = "ACCESS_TOKEN is missing or empty. Please check your config/.env file."
                self.logger.error(error_msg)
                self.signals.error_message.emit(error_msg)
                self.signals.connection_status.emit("error", "No Access Token (Check config/.env)")
                self.is_auth_failed = True
                return
            
            if not instrument_keys:
                self.logger.warning(f"Batch {batch_index + 1} has no instruments to subscribe")
                return
            
            if len(instrument_keys) > MAX_INSTRUMENTS_PER_BATCH:
                self.logger.warning(f"Batch has {len(instrument_keys)} instruments, limiting to {MAX_INSTRUMENTS_PER_BATCH}")
                instrument_keys = instrument_keys[:MAX_INSTRUMENTS_PER_BATCH]
            
            sub_mode = "full_d30" if len(instrument_keys) <= 50 else "full"
            self.logger.info(f"Connecting to batch {batch_index + 1} with {len(instrument_keys)} instruments (mode: {sub_mode})...")
            self.signals.connection_status.emit("connecting", f"Connecting Batch {batch_index + 1} ({sub_mode})...")

            # Cleanly disconnect any previous streamer to avoid duplicate WebSocket collision (403 Forbidden)
            if self.streamer:
                try:
                    self.streamer.auto_reconnect(False)
                    self.streamer.disconnect()
                except Exception:
                    pass
                self.streamer = None
            
            # Create robust Upstox V3 WebSocket client with ping keepalive and official authorize endpoint
            self.streamer = UpstoxV3WebSocketClient(
                access_token=self.access_token,
                instrument_keys=instrument_keys,
                mode=sub_mode
            )
            # Disable internal auto_reconnect so it does not race with UpstoxMarketFeed manager
            self.streamer.auto_reconnect(False)
            
            # Set event handlers
            self.streamer.on("open", lambda: self._on_ws_open_batch(batch_index))
            self.streamer.on("message", self._on_ws_message)
            self.streamer.on("error", self._on_ws_error)
            self.streamer.on("close", lambda code, reason: self._on_ws_close_batch(code, reason, batch_index))
            
            # Connect with proper keepalive ping and official authorize URL
            self.streamer.connect()
            
            if self.batch_manager:
                self.batch_manager.set_batch_active(batch_index, True)
            self.logger.info(f"Batch {batch_index + 1} connection initiated")
            
        except Exception as e:
            error_str = str(e)
            error_msg = f"Error connecting to batch {batch_index + 1}: {error_str}"
            self.logger.error(error_msg)
            self.signals.error_message.emit(error_msg)
            if self.batch_manager:
                self.batch_manager.set_batch_active(batch_index, False)
            
            # Check for 403 Forbidden / 401 Unauthorized
            if "403" in error_str or "Forbidden" in error_str:
                self.is_auth_failed = True
                self.signals.connection_status.emit("error", "Auth / Concurrency Error (403 Forbidden)")
                self.logger.critical("Authentication / Concurrency error (403 Forbidden): Upstox token is invalid/expired or multiple concurrent sessions are active.")
                return
            elif "401" in error_str or "Unauthorized" in error_str:
                self.is_auth_failed = True
                self.signals.connection_status.emit("error", "Auth Failed (401 Unauthorized - Check Token)")
                self.logger.critical("Authentication failed (401 Unauthorized): Invalid credentials in config/.env.")
                return

            # Try to reconnect with exponential backoff if not an auth error and not stopped
            if not self.is_auth_failed and not self.user_stopped and self.connection_attempts < self.max_reconnect_attempts:
                self._schedule_reconnect(batch_index)
        finally:
            with self.connect_lock:
                self.is_connecting = False
    
    def _schedule_reconnect(self, batch_index=0):
        """Schedule a single reconnection attempt with exponential backoff on a background thread"""
        if self.is_auth_failed or self.user_stopped:
            return
        
        if self.connection_attempts >= self.max_reconnect_attempts:
            self.logger.warning(f"Maximum reconnection attempts ({self.max_reconnect_attempts}) reached. Pausing reconnection.")
            self.signals.connection_status.emit("error", f"Reconnection limit reached ({self.max_reconnect_attempts})")
            return

        self.connection_attempts += 1
        backoff_delay = min(RECONNECT_DELAY * (2 ** (self.connection_attempts - 1)), 60)
        self.logger.info(f"Scheduling reconnection in {backoff_delay}s (Attempt {self.connection_attempts}/{self.max_reconnect_attempts})...")
        self.signals.connection_status.emit("reconnecting", f"Reconnecting in {backoff_delay}s ({self.connection_attempts}/{self.max_reconnect_attempts})...")

        def delayed_reconnect():
            time.sleep(backoff_delay)
            if not self.is_auth_failed and not self.user_stopped and not self.is_connected:
                batch = self.batch_manager.get_batch(batch_index) if self.batch_manager else []
                self._connect_batch(batch, batch_index)

        threading.Thread(target=delayed_reconnect, daemon=True).start()
    
    def _on_ws_open_batch(self, batch_index):
        """WebSocket open callback for batch"""
        self.is_connected = True
        self.is_auth_failed = False
        self.connection_attempts = 0
        self.logger.info(f"✅ Batch {batch_index + 1} Connected Successfully")
        self.signals.connection_status.emit("connected", f"Batch {batch_index + 1} Connected")
    
    def _on_ws_close_batch(self, code, reason, batch_index):
        """WebSocket close callback for batch"""
        self.is_connected = False
        if self.batch_manager:
            self.batch_manager.set_batch_active(batch_index, False)
        
        reason_str = str(reason) if reason is not None else "None"
        self.logger.info(f"Batch {batch_index + 1} Closed - Code: {code}, Reason: {reason_str}")
        
        # If user explicitly stopped, do nothing
        if self.user_stopped:
            self.signals.connection_status.emit("disconnected", "Disconnected by user")
            return

        # If close was caused by 403 auth failure, do not spam reconnect attempts
        if self.is_auth_failed:
            self.signals.connection_status.emit("error", "Disconnected: Auth / Concurrency Failed (403)")
            self.logger.warning("Reconnection paused due to authentication failure (403/401). Please update ACCESS_TOKEN in config/.env and click Connect.")
            return

        self.signals.connection_status.emit("disconnected", f"Batch {batch_index + 1} Disconnected")
        
        # Attempt reconnection with bounded backoff if needed and not auth failed
        if not self.user_stopped and not self.is_auth_failed:
            self._schedule_reconnect(batch_index)
    
    def _start_save_thread(self):
        """Start background thread for saving data"""
        self.save_thread_running = True
        self.save_thread = threading.Thread(target=self._save_thread_worker, daemon=True)
        self.save_thread.start()
    
    def _stop_save_thread(self):
        """Stop background save thread"""
        self.save_thread_running = False
        if self.save_thread:
            self.save_thread.join(timeout=2)
    
    def _save_thread_worker(self):
        """Background thread worker for saving data with high-performance batch DuckDB persistence"""
        while self.save_thread_running:
            try:
                with self.lock:
                    instruments_to_save = list(self.save_queue.keys())
                
                if instruments_to_save:
                    current_time = time.time()
                    ready_instruments = []
                    for instrument_key in instruments_to_save:
                        last_save = self.last_save_time.get(instrument_key, 0)
                        if current_time - last_save >= 1:
                            ready_instruments.append(instrument_key)
                    
                    if ready_instruments:
                        # 1. Batch save to DuckDB for all ready instruments in a single fast transaction
                        multi_duckdb_data = {}
                        with self.lock:
                            instruments = SELECTED_INSTRUMENTS if SELECTED_INSTRUMENTS else INSTRUMENTS_CONFIG
                            for inst_key in ready_instruments:
                                if inst_key in self.today_data:
                                    pts = self.today_data[inst_key].get("data_points", [])
                                    if pts:
                                        sym = instruments.get(inst_key, inst_key)
                                        # Pass latest candles (e.g. top 25 recent candles)
                                        multi_duckdb_data[inst_key] = (sym, pts[:25])
                                self.last_save_time[inst_key] = current_time
                                if inst_key in self.save_queue:
                                    del self.save_queue[inst_key]
                        
                        if multi_duckdb_data:
                            try:
                                self.duckdb_store.batch_insert_multi_instrument_chart_data(multi_duckdb_data)
                            except Exception as dbe:
                                self.logger.error(f"DuckDB batch save error: {dbe}")

                        # 2. File saving (throttled)
                        for inst_key in ready_instruments:
                            try:
                                self._save_today_data_to_file(inst_key)
                                self._save_to_csv_lived(inst_key)
                            except Exception:
                                pass
                
                time.sleep(0.2)
                
            except Exception as e:
                print(f"Save thread error: {e}")
                
            except Exception as e:
                print(f"Save thread error: {e}")
    
    def _get_instrument_details_path(self, instrument_key):
        """Get the path for instrument data inside DETAILS folder"""
        instruments = SELECTED_INSTRUMENTS if SELECTED_INSTRUMENTS else INSTRUMENTS_CONFIG
        instrument_name = instruments.get(instrument_key, instrument_key)
        safe_name = sanitize_filename(instrument_name)
        
        instrument_dir = os.path.join(self.details_dir, safe_name)
        try:
            if not os.path.exists(instrument_dir):
                os.makedirs(instrument_dir)
        except OSError as e:
            print(f"Error creating directory {instrument_dir}: {e}")
            safe_key = sanitize_filename(instrument_key)
            instrument_dir = os.path.join(self.details_dir, f"fallback_{safe_key}")
            if not os.path.exists(instrument_dir):
                os.makedirs(instrument_dir)
        
        return instrument_dir
    
    def _get_instrument_lived_path(self, instrument_key):
        """Get the path for instrument data inside LIVED folder"""
        instruments = SELECTED_INSTRUMENTS if SELECTED_INSTRUMENTS else INSTRUMENTS_CONFIG
        instrument_name = instruments.get(instrument_key, instrument_key)
        safe_name = sanitize_filename(instrument_name)
        
        instrument_dir = os.path.join(self.lived_dir, safe_name)
        try:
            if not os.path.exists(instrument_dir):
                os.makedirs(instrument_dir)
        except OSError as e:
            print(f"Error creating directory {instrument_dir}: {e}")
            safe_key = sanitize_filename(instrument_key)
            instrument_dir = os.path.join(self.lived_dir, f"fallback_{safe_key}")
            if not os.path.exists(instrument_dir):
                os.makedirs(instrument_dir)
        
        return instrument_dir
    
    def _load_existing_data(self):
        """Load today's data and automatically purge previous days' data from live DB and live folders"""
        try:
            # 1. Enforce Strictly Intraday-Only Policy: delete all previous day data from Live DuckDB
            try:
                purge_res = self.duckdb_store.purge_old_data()
                if purge_res["deleted_chart_rows"] > 0 or purge_res["deleted_depth_rows"] > 0:
                    self.logger.info(f"Startup Intraday Purge: Deleted {purge_res['deleted_chart_rows']} previous-day chart rows and {purge_res['deleted_depth_rows']} depth rows from live DB.")
                
                # 2. Cleanup legacy previous-day files from DETAILS and LIVED folders
                file_cleanup_res = self.duckdb_store.cleanup_previous_days_files(self.data_dir)
                if file_cleanup_res["deleted_files"] > 0:
                    self.logger.info(f"Startup Disk Cleanup: Deleted {file_cleanup_res['deleted_files']} previous-day files from live data folders.")
            except Exception as pe:
                self.logger.warning(f"Startup purge notice: {pe}")

            current_date = datetime.now().strftime("%Y-%m-%d")
            instruments = SELECTED_INSTRUMENTS if SELECTED_INSTRUMENTS else INSTRUMENTS_CONFIG
            
            for instrument_key, instrument_name in instruments.items():
                try:
                    instrument_dir = self._get_instrument_details_path(instrument_key)
                    filename = f"{current_date}_market_data.json"
                    filepath = os.path.join(instrument_dir, filename)
                    
                    if os.path.exists(filepath):
                        with open(filepath, 'r', encoding='utf-8') as f:
                            loaded_data = json.load(f)
                        
                        self.today_data[instrument_key] = loaded_data
                        self.last_save_snapshot[instrument_key] = copy.deepcopy(loaded_data)
                        
                        print(f"Loaded today's intraday data for {instrument_name}: {len(loaded_data.get('data_points', []))} data points")
                except Exception as e:
                    print(f"Error loading data for {instrument_key}: {e}")
                    
        except Exception as e:
            print(f"Error loading existing data: {e}")
    
    def start(self):
        """Start WebSocket connection with first batch"""
        self.user_stopped = False
        self.is_auth_failed = False
        self.connection_attempts = 0
        self.access_token = get_access_token()

        if not self.access_token:
            error_msg = "ACCESS_TOKEN is not set. Please set it in config/.env file"
            self.logger.error(error_msg)
            self.signals.error_message.emit(error_msg)
            self.signals.connection_status.emit("error", "No Access Token (Check config/.env)")
            self.is_auth_failed = True
            return
        
        if not self.save_thread_running:
            self._start_save_thread()

        if self.batch_manager is None or self.batch_manager.get_batch_count() == 0:
            if not SELECTED_INSTRUMENTS:
                select_instruments()
            self._initialize_batch_manager()

        if self.batch_manager and self.batch_manager.get_batch_count() > 0:
            first_batch = self.batch_manager.get_batch(0)
            threading.Thread(target=self._connect_batch, args=(first_batch, 0), daemon=True).start()
            
            total_batches = self.batch_manager.get_batch_count()
            self.signals.batch_status.emit(0, total_batches, f"Starting batch 1/{total_batches}")
            self.logger.info("🚀 Started WebSocket connection with first batch")
        else:
            self.logger.warning("No instruments to connect. Please select instruments first.")
            self.signals.error_message.emit("No instruments selected. Please load instruments first.")
    
    def reconnect(self):
        """Force a clean reconnection: re-read config/.env, clear error flags, and connect"""
        self.logger.info("Reconnecting Market Feed...")
        self.user_stopped = False
        self.is_auth_failed = False
        self.connection_attempts = 0
        self.access_token = get_access_token()
        self.batch_rotation_enabled = True

        if self.streamer:
            try:
                self.streamer.auto_reconnect(False)
                self.streamer.disconnect()
            except Exception:
                pass
            self.streamer = None
        self.is_connected = False

        if self.active_api_client:
            try:
                if hasattr(self.active_api_client, 'pool') and self.active_api_client.pool is not None:
                    self.active_api_client.pool.close()
                    self.active_api_client.pool.terminate()
            except Exception:
                pass
            self.active_api_client = None

        if not self.save_thread_running:
            self._start_save_thread()

        if self.batch_manager:
            first_batch = self.batch_manager.get_batch(0)
            threading.Thread(target=self._connect_batch, args=(first_batch, 0), daemon=True).start()
        else:
            self._initialize_batch_manager()
            if self.batch_manager:
                first_batch = self.batch_manager.get_batch(0)
                self._connect_batch(first_batch, 0)
    
    def stop(self):
        """Stop WebSocket connection"""
        self.user_stopped = True
        self.batch_rotation_enabled = False
        self._stop_save_thread()
        
        if self.streamer:
            try:
                self.streamer.auto_reconnect(False)
                self.streamer.disconnect()
            except Exception:
                pass
            self.streamer = None
            self.is_connected = False

        if self.active_api_client:
            try:
                if hasattr(self.active_api_client, 'pool') and self.active_api_client.pool is not None:
                    self.active_api_client.pool.close()
                    self.active_api_client.pool.terminate()
            except Exception:
                pass
            self.active_api_client = None
        
        self.signals.connection_status.emit("disconnected", "Disconnected by user")
        self.logger.info("Saving all remaining data before shutdown...")
        self.force_save_all()
    
    def _on_ws_message(self, message):
        """WebSocket message callback"""
        try:
            if isinstance(message, str):
                data = json.loads(message)
            else:
                data = message
            
            # Throttle raw message emission
            current_time = time.time()
            self.message_counter += 1
            
            if self.enable_raw_logging and (
                self.message_counter % 10 == 0 or 
                current_time - self.last_raw_emit_time > 2
            ):
                try:
                    raw_json = json.dumps(data, indent=2, ensure_ascii=False, default=str)
                    if len(raw_json) > 10000:
                        raw_json = raw_json[:10000] + f"\n... [truncated, full size: {len(raw_json)}]"
                    self.signals.raw_message.emit(raw_json)
                except:
                    self.signals.raw_message.emit(str(data)[:10000])
                self.last_raw_emit_time = current_time
            
            # Process feed data
            feeds = {}
            current_ts = ""
            
            if isinstance(data, dict):
                if data.get("type") == "live_feed":
                    feeds = data.get("feeds", {})
                    current_ts = data.get("currentTs", "")
                elif "feeds" in data:
                    feeds = data["feeds"]
                    current_ts = data.get("currentTs", "")
                else:
                    feeds = data
            
            # Process each feed
            for instrument_key, feed_data in feeds.items():
                if not isinstance(feed_data, dict):
                    continue
                
                # Only process if instrument is in selected list
                instruments = SELECTED_INSTRUMENTS if SELECTED_INSTRUMENTS else INSTRUMENTS_CONFIG
                if instrument_key not in instruments:
                    continue
                
                market_data = None
                
                full_feed = feed_data.get("fullFeed", {})
                if isinstance(full_feed, dict):
                    market_data = full_feed.get("marketFF", {})
                
                if not market_data or not isinstance(market_data, dict):
                    if "ltpc" in feed_data:
                        market_data = feed_data
                
                if not market_data or not isinstance(market_data, dict):
                    ff = feed_data.get("ff", {})
                    if isinstance(ff, dict):
                        market_data = ff.get("marketFF", {})
                
                if market_data and isinstance(market_data, dict):
                    self.feed_data[instrument_key] = {
                        "timestamp": current_ts,
                        "data": market_data
                    }
                    
                    self._process_ohlc_data(instrument_key, market_data)

                    # Extract and store 30-level Market Depth in DuckDB
                    try:
                        depth_record = self._extract_market_depth_record(market_data, current_ts)
                        if depth_record:
                            instruments = SELECTED_INSTRUMENTS if SELECTED_INSTRUMENTS else INSTRUMENTS_CONFIG
                            sym = instruments.get(instrument_key, instrument_key)
                            self.duckdb_store.insert_market_depth(instrument_key, sym, depth_record)
                    except Exception as depth_err:
                        pass
            
            if self.feed_data:
                self.signals.feed_update.emit(self.feed_data.copy())
                
        except Exception as e:
            print(f"Message processing error: {e}")
            import traceback
            traceback.print_exc()
    
    def _process_ohlc_data(self, instrument_key, market_data):
        """
        Continuously process, synthesize, and store real-time OHLCV candles
        from live ticks and broker marketOHLC packets.
        Ensures continuous 1-minute (I1) and daily (1d) OHLCV updates for all instruments.
        """
        try:
            if not market_data or not isinstance(market_data, dict):
                return

            now_dt = datetime.now()
            current_time = now_dt.strftime("%H:%M:%S")
            iso_now = now_dt.isoformat()

            ltpc = market_data.get("ltpc", {})
            if not isinstance(ltpc, dict):
                ltpc = {}
            ltp = ltpc.get("ltp")
            ltq = ltpc.get("ltq")
            cp = ltpc.get("cp")
            ltt = ltpc.get("ltt")

            # Determine minute bucket timestamp
            if ltt and (isinstance(ltt, (int, float)) or (isinstance(ltt, str) and str(ltt).isdigit())):
                ltt_num = float(ltt)
                if ltt_num > 10**11:
                    tick_dt = datetime.fromtimestamp(ltt_num / 1000)
                else:
                    tick_dt = datetime.fromtimestamp(ltt_num)
                minute_dt = tick_dt.replace(second=0, microsecond=0)
            else:
                minute_dt = now_dt.replace(second=0, microsecond=0)

            minute_ts = str(int(minute_dt.timestamp() * 1000))

            vtt_val = market_data.get("vtt", 0)
            oi_val = market_data.get("oi", 0)
            atp_val = market_data.get("atp", 0.0)
            iv_val = market_data.get("iv", 0.0)

            market_level = market_data.get("marketLevel", {})
            bid_ask_list = market_level.get("bidAskQuote", []) if isinstance(market_level, dict) else []

            best_bid = None
            best_ask = None
            bid_qty = None
            ask_qty = None
            if bid_ask_list and len(bid_ask_list) > 0 and isinstance(bid_ask_list[0], dict):
                best_bid = bid_ask_list[0].get("bidP")
                best_ask = bid_ask_list[0].get("askP")
                bid_qty = bid_ask_list[0].get("bidQ")
                ask_qty = bid_ask_list[0].get("askQ")

            market_ohlc = market_data.get("marketOHLC", {})
            ohlc_list = market_ohlc.get("ohlc", []) if isinstance(market_ohlc, dict) else []

            with self.lock:
                if instrument_key not in self.today_data:
                    instruments = SELECTED_INSTRUMENTS if SELECTED_INSTRUMENTS else INSTRUMENTS_CONFIG
                    self.today_data[instrument_key] = {
                        "symbol": instruments.get(instrument_key, instrument_key),
                        "instrument_key": instrument_key,
                        "date": now_dt.strftime("%Y-%m-%d"),
                        "data_points": [],
                        "last_updated": None
                    }

                data_changed = False
                existing_data = self.today_data[instrument_key]["data_points"]

                # 1. Continuous Live 1-Minute (I1) Candle Builder from Live Ticks
                if ltp is not None:
                    try:
                        ltp_float = float(ltp)
                    except (ValueError, TypeError):
                        ltp_float = None

                    if ltp_float is not None and ltp_float > 0:
                        candle_found = False
                        for existing in existing_data:
                            if existing.get("interval") == "I1" and str(existing.get("timestamp")) == minute_ts:
                                # Update current active 1-minute candle
                                existing["high"] = max(float(existing.get("high", ltp_float) or ltp_float), ltp_float)
                                existing["low"] = min(float(existing.get("low", ltp_float) or ltp_float), ltp_float)
                                existing["close"] = ltp_float
                                existing["ltp"] = ltp_float
                                if ltq is not None:
                                    existing["ltq"] = ltq
                                if cp is not None:
                                    existing["cp"] = cp
                                existing["vtt"] = vtt_val
                                existing["oi"] = oi_val
                                existing["atp"] = atp_val
                                existing["iv"] = iv_val
                                existing["time"] = current_time
                                existing["received_at"] = iso_now
                                if best_bid is not None:
                                    existing["best_bid"] = best_bid
                                    existing["best_ask"] = best_ask
                                    existing["bid_qty"] = bid_qty
                                    existing["ask_qty"] = ask_qty
                                candle_found = True
                                data_changed = True
                                break

                        if not candle_found:
                            # Start new 1-minute candle for the current minute
                            new_candle = {
                                "time": current_time,
                                "interval": "I1",
                                "open": ltp_float,
                                "high": ltp_float,
                                "low": ltp_float,
                                "close": ltp_float,
                                "volume": 0,
                                "timestamp": minute_ts,
                                "ltp": ltp_float,
                                "ltq": ltq,
                                "cp": cp,
                                "oi": oi_val,
                                "atp": atp_val,
                                "vtt": vtt_val,
                                "iv": iv_val,
                                "best_bid": best_bid,
                                "best_ask": best_ask,
                                "bid_qty": bid_qty,
                                "ask_qty": ask_qty,
                                "received_at": iso_now
                            }
                            existing_data.append(new_candle)
                            data_changed = True

                # 2. Process / Merge Broker MarketOHLC Packets (I1, 1d, etc.)
                if ohlc_list:
                    for ohlc_item in ohlc_list:
                        if not isinstance(ohlc_item, dict):
                            continue
                        interval = ohlc_item.get("interval", "unknown")
                        ohlc_ts = ohlc_item.get("ts")
                        if not ohlc_ts:
                            continue
                        ohlc_ts_str = str(ohlc_ts)

                        item_found = False
                        for existing in existing_data:
                            if existing.get("interval") == interval and str(existing.get("timestamp")) == ohlc_ts_str:
                                existing["time"] = current_time
                                if ohlc_item.get("open") is not None:
                                    existing["open"] = ohlc_item.get("open")
                                if ohlc_item.get("high") is not None:
                                    existing["high"] = max(float(existing.get("high", 0) or 0), float(ohlc_item.get("high", 0)))
                                if ohlc_item.get("low") is not None:
                                    existing["low"] = min(float(existing.get("low", 999999999) or 999999999), float(ohlc_item.get("low", 999999999)))
                                if ohlc_item.get("close") is not None:
                                    existing["close"] = ohlc_item.get("close")
                                if ohlc_item.get("vol") is not None:
                                    existing["volume"] = ohlc_item.get("vol")
                                if ltp is not None:
                                    existing["ltp"] = ltp
                                if ltq is not None:
                                    existing["ltq"] = ltq
                                if cp is not None:
                                    existing["cp"] = cp
                                existing["oi"] = oi_val
                                existing["atp"] = atp_val
                                existing["vtt"] = vtt_val
                                existing["iv"] = iv_val
                                existing["received_at"] = iso_now
                                if best_bid is not None:
                                    existing["best_bid"] = best_bid
                                    existing["best_ask"] = best_ask
                                    existing["bid_qty"] = bid_qty
                                    existing["ask_qty"] = ask_qty
                                item_found = True
                                data_changed = True
                                break

                        if not item_found:
                            ohlc_entry = {
                                "time": current_time,
                                "interval": interval,
                                "open": ohlc_item.get("open", ltp),
                                "high": ohlc_item.get("high", ltp),
                                "low": ohlc_item.get("low", ltp),
                                "close": ohlc_item.get("close", ltp),
                                "volume": ohlc_item.get("vol", 0),
                                "timestamp": ohlc_ts_str,
                                "ltp": ltp,
                                "ltq": ltq,
                                "cp": cp,
                                "oi": oi_val,
                                "atp": atp_val,
                                "vtt": vtt_val,
                                "iv": iv_val,
                                "best_bid": best_bid,
                                "best_ask": best_ask,
                                "bid_qty": bid_qty,
                                "ask_qty": ask_qty,
                                "received_at": iso_now
                            }
                            existing_data.append(ohlc_entry)
                            data_changed = True

                if data_changed:
                    self.today_data[instrument_key]["last_updated"] = iso_now
                    # Sort data points descending by timestamp
                    self.today_data[instrument_key]["data_points"].sort(
                        key=lambda x: str(x.get("timestamp") or ""),
                        reverse=True
                    )
                    # Limit memory retention to 500 intraday points per instrument
                    if len(self.today_data[instrument_key]["data_points"]) > 500:
                        self.today_data[instrument_key]["data_points"] = self.today_data[instrument_key]["data_points"][:500]
                    self.save_queue[instrument_key] = True
                
        except Exception as e:
            print(f"Error processing OHLC data: {e}")
            import traceback
            traceback.print_exc()
    
    def _save_to_csv_lived(self, instrument_key):
        """Save data to CSV format in LIVED folder"""
        try:
            with self.lock:
                if instrument_key not in self.today_data:
                    return
                
                instrument_dir = self._get_instrument_lived_path(instrument_key)
                current_date = datetime.now().strftime("%Y-%m-%d")
                filename = f"{current_date}_live_data.csv"
                filepath = os.path.join(instrument_dir, filename)
                
                data_points = self.today_data[instrument_key].get("data_points", [])
                
                if not data_points:
                    return
                
                csv_columns = [
                    'timestamp', 'time', 'interval', 'open', 'high', 'low', 'close', 
                    'volume', 'ltp', 'ltq', 'cp', 'oi', 'atp', 'vtt', 'iv', 
                    'best_bid', 'best_ask', 'bid_qty', 'ask_qty', 'received_at'
                ]
                
                existing_rows = set()
                file_exists = os.path.exists(filepath)
                
                if file_exists:
                    try:
                        with open(filepath, 'r', encoding='utf-8') as csvfile:
                            reader = csv.DictReader(csvfile)
                            for row in reader:
                                key = f"{row.get('timestamp', '')}_{row.get('interval', '')}_{row.get('time', '')}"
                                existing_rows.add(key)
                    except Exception as e:
                        print(f"Error reading existing CSV: {e}")
                
                with open(filepath, 'a', newline='', encoding='utf-8') as csvfile:
                    writer = csv.DictWriter(csvfile, fieldnames=csv_columns)
                    
                    if not file_exists:
                        writer.writeheader()
                    
                    new_rows_added = 0
                    for point in data_points:
                        ts = point.get('timestamp', '')
                        interval = point.get('interval', '')
                        time_val = point.get('time', '')
                        
                        if not ts:
                            continue
                        
                        key = f"{ts}_{interval}_{time_val}"
                        
                        if key in existing_rows:
                            continue
                        
                        row_data = {
                            'timestamp': ts,
                            'time': time_val,
                            'interval': interval,
                            'open': point.get('open', ''),
                            'high': point.get('high', ''),
                            'low': point.get('low', ''),
                            'close': point.get('close', ''),
                            'volume': point.get('volume', ''),
                            'ltp': point.get('ltp', ''),
                            'ltq': point.get('ltq', ''),
                            'cp': point.get('cp', ''),
                            'oi': point.get('oi', ''),
                            'atp': point.get('atp', ''),
                            'vtt': point.get('vtt', ''),
                            'iv': point.get('iv', ''),
                            'best_bid': point.get('best_bid', ''),
                            'best_ask': point.get('best_ask', ''),
                            'bid_qty': point.get('bid_qty', ''),
                            'ask_qty': point.get('ask_qty', ''),
                            'received_at': point.get('received_at', '')
                        }
                        
                        writer.writerow(row_data)
                        existing_rows.add(key)
                        new_rows_added += 1
                    

                    
        except OSError as e:
            print(f"OS Error saving to CSV: {e}")
        except Exception as e:
            print(f"Error saving to CSV: {e}")

    def _save_to_duckdb(self, instrument_key):
        """Save latest live chart data points to DuckDB"""
        try:
            with self.lock:
                if instrument_key not in self.today_data:
                    return
                data_points = self.today_data[instrument_key].get("data_points", [])
                if not data_points:
                    return
                instruments = SELECTED_INSTRUMENTS if SELECTED_INSTRUMENTS else INSTRUMENTS_CONFIG
                symbol = instruments.get(instrument_key, instrument_key)
                
            self.duckdb_store.insert_live_chart_data(instrument_key, symbol, data_points)
        except Exception as e:
            print(f"Error saving to DuckDB: {e}")

    def _extract_market_depth_record(self, market_data, timestamp=None):
        """Extract 30-level depth bids/asks and stats for DuckDB storage"""
        if not market_data or not isinstance(market_data, dict):
            return None
            
        bids = []
        asks = []
        market_level = market_data.get("marketLevel", {})
        if isinstance(market_level, dict):
            bid_ask = market_level.get("bidAskQuote", [])
            if isinstance(bid_ask, list):
                for quote in bid_ask:
                    if isinstance(quote, dict):
                        b_price = float(quote.get("bidP", 0.0) or 0.0)
                        b_qty = int(float(quote.get("bidQ", 0) or 0))
                        b_ord = int(float(quote.get("bidO", 0) or 0))
                        a_price = float(quote.get("askP", 0.0) or 0.0)
                        a_qty = int(float(quote.get("askQ", 0) or 0))
                        a_ord = int(float(quote.get("askO", 0) or 0))
                        if b_price > 0 or b_qty > 0:
                            bids.append({"price": b_price, "quantity": b_qty, "orders": b_ord})
                        if a_price > 0 or a_qty > 0:
                            asks.append({"price": a_price, "quantity": a_qty, "orders": a_ord})
                            
        if not bids and not asks:
            depth = market_data.get("depth", {})
            if isinstance(depth, dict):
                for b in depth.get("bids", []):
                    if isinstance(b, (list, tuple)) and len(b) >= 2:
                        bids.append({"price": float(b[0]), "quantity": int(float(b[1])), "orders": 0})
                    elif isinstance(b, dict):
                        bids.append({"price": float(b.get("price", 0)), "quantity": int(float(b.get("quantity", 0))), "orders": int(float(b.get("orders", 0)))})
                for a in depth.get("asks", []):
                    if isinstance(a, (list, tuple)) and len(a) >= 2:
                        asks.append({"price": float(a[0]), "quantity": int(float(a[1])), "orders": 0})
                    elif isinstance(a, dict):
                        asks.append({"price": float(a.get("price", 0)), "quantity": int(float(a.get("quantity", 0))), "orders": int(float(a.get("orders", 0)))})

        ltpc = market_data.get("ltpc", {})
        ltp = float(ltpc.get("ltp", 0.0) or 0.0) if isinstance(ltpc, dict) else 0.0
        cp = float(ltpc.get("cp", 0.0) or 0.0) if isinstance(ltpc, dict) else 0.0
        best_bid = bids[0]["price"] if bids else 0.0
        best_ask = asks[0]["price"] if asks else 0.0
        spread = round(best_ask - best_bid, 2) if best_ask and best_bid else 0.0
        spread_pct = round((spread / best_ask) * 100, 4) if best_ask > 0 else 0.0
        
        return {
            "timestamp": timestamp or datetime.now(),
            "ltp": ltp,
            "ltq": int(float(ltpc.get("ltq", 0) or 0)) if isinstance(ltpc, dict) else 0,
            "cp": cp,
            "vtt": int(float(market_data.get("vtt", 0) or 0)),
            "oi": int(float(market_data.get("oi", 0) or 0)),
            "atp": float(market_data.get("atp", 0.0) or 0.0),
            "iv": float(market_data.get("iv", 0.0) or 0.0),
            "best_bid": best_bid,
            "best_ask": best_ask,
            "spread": spread,
            "spread_pct": spread_pct,
            "total_buy_qty": int(float(market_data.get("tbq", 0) or 0)),
            "total_sell_qty": int(float(market_data.get("tsq", 0) or 0)),
            "bids": bids,
            "asks": asks
        }
    
    def _save_today_data_to_file(self, instrument_key):
        """Save all today's data to a single JSON file inside DETAILS folder"""
        try:
            with self.lock:
                if instrument_key not in self.today_data:
                    return
                
                instrument_dir = self._get_instrument_details_path(instrument_key)
                current_date = datetime.now().strftime("%Y-%m-%d")
                filename = f"{current_date}_market_data.json"
                filepath = os.path.join(instrument_dir, filename)
                
                existing_data = None
                if os.path.exists(filepath):
                    try:
                        with open(filepath, 'r', encoding='utf-8') as f:
                            existing_data = json.load(f)
                    except:
                        pass
                
                if existing_data and existing_data.get("instrument_key") == instrument_key:
                    existing_points = existing_data.get("data_points", [])
                    current_points = self.today_data[instrument_key].get("data_points", [])
                    
                    existing_points_dict = {}
                    for point in existing_points:
                        ts = point.get("timestamp")
                        interval = point.get("interval")
                        if ts and interval:
                            key = f"{ts}_{interval}"
                            existing_points_dict[key] = point
                    
                    for point in current_points:
                        ts = point.get("timestamp")
                        interval = point.get("interval")
                        if ts and interval:
                            key = f"{ts}_{interval}"
                            if key not in existing_points_dict:
                                existing_points.append(point)
                            else:
                                existing_points_dict[key].update(point)
                    
                    merged_data = copy.deepcopy(existing_data)
                    merged_data["data_points"] = existing_points
                    merged_data["last_updated"] = self.today_data[instrument_key].get("last_updated")
                    
                    with open(filepath, 'w', encoding='utf-8') as f:
                        json.dump(merged_data, f, indent=2, default=str)
                    
                    self.today_data[instrument_key] = merged_data
                    
                else:
                    with open(filepath, 'w', encoding='utf-8') as f:
                        json.dump(self.today_data[instrument_key], f, indent=2, default=str)
                
                self.last_save_snapshot[instrument_key] = copy.deepcopy(self.today_data[instrument_key])
                
        except OSError as e:
            print(f"OS Error saving today's data: {e}")
        except Exception as e:
            print(f"Error saving today's data: {e}")
    
    def _on_ws_error(self, error):
        """WebSocket error callback"""
        self.is_connected = False
        error_str = str(error)
        
        if "403" in error_str or "Forbidden" in error_str:
            self.is_auth_failed = True
            self.signals.connection_status.emit("error", "Auth / Concurrency Error (403 Forbidden)")
            self.logger.critical(
                "Authentication / Concurrency failed (403 Forbidden): "
                "Upstox ACCESS_TOKEN in config/.env may be expired/invalid or another active WebSocket session is connected. "
                "Ensure only one connection is active, verify config/.env, and click Reconnect."
            )
        elif "401" in error_str or "Unauthorized" in error_str:
            self.is_auth_failed = True
            self.signals.connection_status.emit("error", "Auth Failed (401 Unauthorized - Check Token)")
            self.logger.critical("Authentication failed (401 Unauthorized): Invalid credentials in config/.env.")
        elif "[Errno 11001]" in error_str or "getaddrinfo failed" in error_str:
            self.logger.warning(f"WebSocket Network/DNS Error: {error_str}. Auto-reconnect will resume when internet is available.")
            self.signals.connection_status.emit("error", "Network offline / DNS failed (Retrying...)")
        elif "Connection to remote host was lost" in error_str or "connection was closed" in error_str.lower():
            self.logger.warning(f"WebSocket connection dropped: {error_str}. Reconnecting...")
            self.signals.connection_status.emit("error", "Remote host disconnected (Reconnecting...)")
        else:
            self.logger.error(f"WebSocket Error: {error_str}")
            self.signals.connection_status.emit("error", f"WebSocket Error: {error_str[:60]}")
    
    def _on_ws_close(self, code=None, reason=None):
        """WebSocket close callback"""
        self.is_connected = False
        reason_str = str(reason) if reason is not None else "None"
        self.signals.connection_status.emit("disconnected", f"Disconnected - Code: {code}, Reason: {reason_str}")
        self.logger.info(f"WebSocket Closed - Code: {code}, Reason: {reason_str}")
    
    def get_feed_data(self):
        """Get current feed data"""
        return self.feed_data.copy()
    
    def get_today_data(self, instrument_key=None):
        """Get stored today's data"""
        with self.lock:
            if instrument_key:
                return self.today_data.get(instrument_key, {})
            return self.today_data.copy()
    
    def get_stored_data_files(self, instrument_key):
        """Get list of stored data files for an instrument from DETAILS folder"""
        try:
            instrument_dir = self._get_instrument_details_path(instrument_key)
            if os.path.exists(instrument_dir):
                files = [f for f in os.listdir(instrument_dir) if f.endswith('.json')]
                return files
        except Exception as e:
            print(f"Error getting stored data files: {e}")
        return []
    
    def get_lived_csv_files(self, instrument_key):
        """Get list of CSV files for an instrument from LIVED folder"""
        try:
            instrument_dir = self._get_instrument_lived_path(instrument_key)
            if os.path.exists(instrument_dir):
                files = [f for f in os.listdir(instrument_dir) if f.endswith('.csv')]
                return files
        except Exception as e:
            print(f"Error getting lived CSV files: {e}")
        return []
    
    def force_save_all(self):
        """Force save all queued and modified data to files and DuckDB immediately, and purge old data"""
        with self.lock:
            keys_to_save = set(self.save_queue.keys()) | set(self.feed_data.keys())
            if not keys_to_save:
                keys_to_save = set(self.today_data.keys())
            
            multi_duckdb_data = {}
            instruments = SELECTED_INSTRUMENTS if SELECTED_INSTRUMENTS else INSTRUMENTS_CONFIG
            for instrument_key in keys_to_save:
                self._save_today_data_to_file(instrument_key)
                self._save_to_csv_lived(instrument_key)
                if instrument_key in self.today_data:
                    pts = self.today_data[instrument_key].get("data_points", [])
                    if pts:
                        sym = instruments.get(instrument_key, instrument_key)
                        multi_duckdb_data[instrument_key] = (sym, pts)
            self.save_queue.clear()

        if multi_duckdb_data:
            try:
                self.duckdb_store.batch_insert_multi_instrument_chart_data(multi_duckdb_data)
            except Exception as dbe:
                self.logger.error(f"Error saving to DuckDB in force_save_all: {dbe}")
        
        # Purge data before today (strictly intraday retention) and cleanup legacy files
        try:
            purge_res = self.duckdb_store.purge_old_data()
            if purge_res["deleted_chart_rows"] > 0 or purge_res["deleted_depth_rows"] > 0:
                self.logger.info(f"Purged non-intraday data: {purge_res['deleted_chart_rows']} chart rows, {purge_res['deleted_depth_rows']} depth rows deleted")
            self.duckdb_store.cleanup_previous_days_files(self.data_dir)
        except Exception as e:
            self.logger.error(f"Error purging old data: {e}")

        self.logger.info("Forced save of intraday data and DuckDB sync completed")
    
    def get_batch_status(self):
        """Get current batch status"""
        if self.batch_manager:
            return {
                "total_batches": self.batch_manager.get_batch_count(),
                "current_batch": self.batch_manager.current_batch_index,
                "batch_size": self.batch_manager.get_batch_size(),
                "total_instruments": len(self.batch_manager.all_instruments)
            }
        return {}
    
    def rotate_batch_manually(self):
        """Manually rotate to next batch seamlessly without socket drop"""
        if self.batch_manager:
            next_batch, batch_index = self.batch_manager.get_next_batch()
            sub_mode = "full_d30" if len(next_batch) <= 50 else "full"
            if self.is_connected and self.streamer:
                try:
                    self.streamer.clear_subscriptions()
                    self.streamer.subscribe(next_batch, sub_mode)
                except Exception:
                    self._connect_batch(next_batch, batch_index)
            else:
                self._connect_batch(next_batch, batch_index)
            
            total_batches = self.batch_manager.get_batch_count()
            self.signals.batch_status.emit(
                batch_index, 
                total_batches, 
                f"Manual switch to batch {batch_index + 1}/{total_batches} ({sub_mode})"
            )
            return batch_index
        return -1
    
    def update_selected_instruments(self, instrument_keys):
        """Update the list of selected instruments (supports all instruments without 50-cap)"""
        global SELECTED_INSTRUMENTS
        
        if not instrument_keys:
            print("No instruments specified. Tracking all available instruments.")
            SELECTED_INSTRUMENTS = copy.deepcopy(INSTRUMENTS_CONFIG)
        else:
            SELECTED_INSTRUMENTS = {}
            for key in instrument_keys:
                if key in INSTRUMENTS_CONFIG:
                    SELECTED_INSTRUMENTS[key] = INSTRUMENTS_CONFIG[key]
        
        print(f"Updated selected instruments: {len(SELECTED_INSTRUMENTS)} instruments")
        
        # Reinitialize batch manager with new selection
        self._initialize_batch_manager()
        
        # Emit updated instrument list
        self._emit_instrument_list()
        
        # Update subscription seamlessly if streamer is active
        if self.is_connected and self.streamer:
            first_batch = self.batch_manager.get_batch(0) if self.batch_manager else []
            sub_mode = "full_d30" if len(first_batch) <= 50 else "full"
            try:
                self.streamer.clear_subscriptions()
                if first_batch:
                    self.streamer.subscribe(first_batch, sub_mode)
            except Exception:
                self.reconnect()
        elif not self.user_stopped:
            self.start()


def get_instruments_config():
    """Get instruments configuration"""
    return INSTRUMENTS_CONFIG


def reload_instruments_config():
    """Reload instruments configuration from CSV file"""
    return load_instruments_from_csv()


def get_all_instrument_names():
    """Get all instrument names with their keys"""
    return {key: name for key, name in INSTRUMENTS_CONFIG.items()}


# Load instruments on module initialization
load_instruments_from_csv()

# By default, select all instruments (limited to 50)
select_instruments()


# Test function
def test_instrument_parsing():
    """Test function to verify instrument parsing"""
    test_lines = [
        "NSE_EQ|INE0LLY01014: EIEL (NSE)",
        "NSE_EQ|INE0J1E01027: KCK (NSE)",
        "NSE_EQ|INE585B01010: MARUTI (NSE)",
    ]
    
    print("\nTesting instrument parsing:")
    print("-" * 50)
    for line in test_lines:
        key, name = parse_instrument_line(line)
        print(f"Input: {line}")
        print(f"  Key: {key}")
        print(f"  Name: {name}")
        print()


if __name__ == "__main__":
    test_instrument_parsing()
    config = load_instruments_from_csv()
    print("\nLoaded Instruments Configuration:")
    print("-" * 50)
    for key, name in config.items():
        print(f"{key} -> {name}")
    
    if len(config) > 0:
        print(f"\nTotal instruments: {len(config)}")
        print(f"Required batches: {(len(config) + BATCH_SIZE - 1) // BATCH_SIZE}")
        print(f"Batch size: {BATCH_SIZE}")
        print(f"Max instruments per batch: {MAX_INSTRUMENTS_PER_BATCH}")
    
    # Test selection
    print("\nTesting instrument selection:")
    all_keys = list(config.keys())
    selected_keys = all_keys[:5]  # Select first 5 instruments
    selected = select_instruments(selected_keys)
    print(f"Selected {len(selected)} instruments:")
    for key, name in selected.items():
        print(f"  {key} -> {name}")