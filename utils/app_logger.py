# utils/app_logger.py
"""
Centralized Application Logger for TRADE System
- Automatically creates and manages 'Log/' directory at project root
- Writes to Log/application.log, Log/error.log, and daily log files
- Captures sys.stdout, sys.stderr, print statements, and unhandled exceptions
- Emits thread-safe Qt signals for live GUI log viewer integration
"""

import os
import sys
import logging
import threading
import traceback
from datetime import datetime
from logging.handlers import RotatingFileHandler
from PyQt5.QtCore import QObject, pyqtSignal

# Base Directory & Log Directory Resolution
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LOG_DIR = os.path.join(BASE_DIR, "Log")

# Global Qt Log Signal Emitter
class QtLogBridge(QObject):
    """Bridge to safely emit log records as Qt signals to GUI components across threads"""
    log_emitted = pyqtSignal(dict)

# Global bridge instance
_QT_BRIDGE = None

def get_qt_bridge():
    global _QT_BRIDGE
    if _QT_BRIDGE is None:
        _QT_BRIDGE = QtLogBridge()
    return _QT_BRIDGE


class QtLogHandler(logging.Handler):
    """Custom logging handler that dispatches log records to PyQt GUI via signals"""
    def __init__(self):
        super().__init__()
        self.bridge = get_qt_bridge()

    def emit(self, record):
        try:
            # Check if Qt application is active and bridge exists
            from PyQt5.QtCore import QCoreApplication
            if QCoreApplication.instance() is None:
                return

            bridge = get_qt_bridge()
            if bridge is None:
                return

            msg = self.format(record)
            exc_text = None
            if record.exc_info:
                exc_text = "".join(traceback.format_exception(*record.exc_info))
            
            payload = {
                "timestamp": datetime.fromtimestamp(record.created).strftime("%Y-%m-%d %H:%M:%S.%f")[:-3],
                "time_short": datetime.fromtimestamp(record.created).strftime("%H:%M:%S"),
                "level": record.levelname,
                "logger": record.name,
                "message": record.getMessage(),
                "formatted": msg,
                "exc_text": exc_text
            }
            bridge.log_emitted.emit(payload)
        except Exception:
            # Never invoke self.handleError(record) from Qt GUI handler.
            # When the UI tears down or C++ bridge is deleted, emitting fails normally.
            # Calling handleError writes to stderr, which triggers an infinite logging cascade.
            pass


class SafeStreamHandler(logging.StreamHandler):
    """StreamHandler that safely encodes characters for Windows console streams without UnicodeEncodeError"""
    def emit(self, record):
        try:
            msg = self.format(record)
            stream = self.stream
            try:
                stream.write(msg + self.terminator)
            except UnicodeEncodeError:
                encoding = getattr(stream, 'encoding', 'utf-8') or 'utf-8'
                safe_msg = msg.encode(encoding, errors='replace').decode(encoding)
                stream.write(safe_msg + self.terminator)
            self.flush()
        except Exception:
            # Silently pass to avoid cascading errors during stream closure / process shutdown
            pass


class StreamToLogger:
    """Redirects stdout/stderr writes to Python logger while preserving original streams safely"""
    def __init__(self, logger, level=logging.INFO, original_stream=None):
        self.logger = logger
        self.level = level
        self.original_stream = original_stream or (sys.__stdout__ if level == logging.INFO else sys.__stderr__)
        self._buffer = ""
        self.encoding = "utf-8"
        self.errors = "replace"
        self._local = threading.local()

    @property
    def buffer(self):
        if self.original_stream and hasattr(self.original_stream, "buffer"):
            return self.original_stream.buffer
        return None

    def write(self, buf):
        try:
            if isinstance(buf, bytes):
                buf = buf.decode(self.encoding, errors=self.errors)
            if self.original_stream:
                try:
                    self.original_stream.write(buf)
                except UnicodeEncodeError:
                    encoding = getattr(self.original_stream, 'encoding', 'utf-8') or 'utf-8'
                    safe_buf = buf.encode(encoding, errors='replace').decode(encoding)
                    self.original_stream.write(safe_buf)
                self.original_stream.flush()
        except Exception:
            pass

        # If interpreter is shutting down or already handling a write on this thread, don't re-log
        if getattr(sys, 'is_shutting_down', None) and sys.is_shutting_down():
            return
        if getattr(self._local, 'in_write', False):
            return

        self._buffer += buf
        while "\n" in self._buffer:
            line, self._buffer = self._buffer.split("\n", 1)
            line = line.strip()
            if not line:
                continue

            # Suppress internal logging errors and shutdown unraisable hooks from cascading
            if "--- Logging error ---" in line or "Logging error" in line:
                continue
            if "sys.unraisablehook" in line or "ApiClient.__del__" in line:
                continue

            self._local.in_write = True
            try:
                self.logger.log(self.level, line)
            except Exception:
                pass
            finally:
                self._local.in_write = False

    def flush(self):
        try:
            if self.original_stream:
                self.original_stream.flush()
        except Exception:
            pass

        if getattr(sys, 'is_shutting_down', None) and sys.is_shutting_down():
            self._buffer = ""
            return
        if getattr(self._local, 'in_write', False):
            return

        line = self._buffer.strip()
        self._buffer = ""
        if line and "--- Logging error ---" not in line and "Logging error" not in line:
            self._local.in_write = True
            try:
                self.logger.log(self.level, line)
            except Exception:
                pass
            finally:
                self._local.in_write = False

    def isatty(self):
        if self.original_stream and hasattr(self.original_stream, "isatty"):
            try:
                return self.original_stream.isatty()
            except Exception:
                return False
        return False


_LOGGING_INITIALIZED = False

def setup_logging(app_name="TRADE", level=logging.INFO, redirect_stdout_stderr=True):
    """
    Initialize comprehensive logging subsystem:
    - Creates Log/ folder
    - Sets up application.log and error.log with 10MB rotating backups
    - Sets up daily trade_YYYY-MM-DD.log
    - Configures QtLogHandler for GUI
    - Hooks sys.excepthook and redirects standard output/error
    """
    global _LOGGING_INITIALIZED
    if _LOGGING_INITIALIZED:
        return logging.getLogger(app_name)

    os.makedirs(LOG_DIR, exist_ok=True)

    root_logger = logging.getLogger()
    root_logger.setLevel(logging.DEBUG)  # Root captures all, handlers filter

    # Remove existing default handlers to avoid duplication
    for handler in list(root_logger.handlers):
        root_logger.removeHandler(handler)

    # Formatters
    file_formatter = logging.Formatter(
        "[%(asctime)s] [%(levelname)-8s] [%(name)s:%(threadName)s] %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S"
    )
    console_formatter = logging.Formatter(
        "[%(asctime)s] [%(levelname)-8s] %(message)s",
        datefmt="%H:%M:%S"
    )

    # 1. Main Application Log (All events INFO and above, 10MB rotating, 5 backups)
    app_log_file = os.path.join(LOG_DIR, "application.log")
    app_file_handler = RotatingFileHandler(
        app_log_file, maxBytes=10 * 1024 * 1024, backupCount=5, encoding="utf-8"
    )
    app_file_handler.setLevel(level)
    app_file_handler.setFormatter(file_formatter)
    root_logger.addHandler(app_file_handler)

    # 2. Dedicated Error Log (WARNING, ERROR, CRITICAL only, 10MB rotating)
    error_log_file = os.path.join(LOG_DIR, "error.log")
    error_file_handler = RotatingFileHandler(
        error_log_file, maxBytes=10 * 1024 * 1024, backupCount=5, encoding="utf-8"
    )
    error_file_handler.setLevel(logging.WARNING)
    error_file_handler.setFormatter(file_formatter)
    root_logger.addHandler(error_file_handler)

    # 3. Daily Log File (trade_YYYY-MM-DD.log)
    today_str = datetime.now().strftime("%Y-%m-%d")
    daily_log_file = os.path.join(LOG_DIR, f"trade_{today_str}.log")
    daily_file_handler = logging.FileHandler(daily_log_file, encoding="utf-8")
    daily_file_handler.setLevel(level)
    daily_file_handler.setFormatter(file_formatter)
    root_logger.addHandler(daily_file_handler)

    # 4. Console Output Handler (Console stream with safe unicode encoding)
    console_handler = SafeStreamHandler(sys.__stdout__)
    console_handler.setLevel(level)
    console_handler.setFormatter(console_formatter)
    root_logger.addHandler(console_handler)

    # 5. Qt GUI Log Handler
    qt_handler = QtLogHandler()
    qt_handler.setLevel(logging.DEBUG)
    qt_handler.setFormatter(file_formatter)
    root_logger.addHandler(qt_handler)

    # Suppress verbose third-party loggers if desired
    logging.getLogger("urllib3").setLevel(logging.WARNING)
    logging.getLogger("requests").setLevel(logging.WARNING)
    logging.getLogger("websocket").setLevel(logging.INFO)

    # Hook uncaught exceptions to log them with full traceback
    def global_excepthook(exc_type, exc_value, exc_traceback):
        if issubclass(exc_type, KeyboardInterrupt):
            sys.__excepthook__(exc_type, exc_value, exc_traceback)
            return
        root_logger.critical("Uncaught Exception Detected:", exc_info=(exc_type, exc_value, exc_traceback))

    sys.excepthook = global_excepthook

    # Redirect stdout & stderr if requested
    if redirect_stdout_stderr:
        stdout_logger = logging.getLogger("STDOUT")
        stderr_logger = logging.getLogger("STDERR")
        sys.stdout = StreamToLogger(stdout_logger, logging.INFO, sys.__stdout__)
        sys.stderr = StreamToLogger(stderr_logger, logging.ERROR, sys.__stderr__)

    _LOGGING_INITIALIZED = True
    app_logger = logging.getLogger(app_name)
    app_logger.info("==================================================")
    app_logger.info(f"Logging initialized successfully. Log folder: {LOG_DIR}")
    app_logger.info("==================================================")
    return app_logger


def get_logger(name="TRADE"):
    """Get or create named logger instance"""
    if not _LOGGING_INITIALIZED:
        setup_logging(name)
    return logging.getLogger(name)


def get_log_dir():
    """Get absolute path to Log folder"""
    os.makedirs(LOG_DIR, exist_ok=True)
    return LOG_DIR
