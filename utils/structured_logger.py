import logging
import json
import os
import threading
from datetime import datetime

# Institutional Buffered Logger
class StructuredLogger:
    _lock = threading.Lock()
    
    @staticmethod
    def log_training_event(symbol, tf, event, reason=None, result=None, metrics=None, details=None):
        """
        Log a training scheduler event with high-performance buffering logic.
        Ensures auditability for the ML autonomous loop.
        """
        log_dir = os.getenv("DATA_DIR", r"D:\DATA")
        os.makedirs(log_dir, exist_ok=True)
        log_path = os.path.join(log_dir, 'training_events.json')
        
        entry = {
            'timestamp': datetime.now().isoformat(),
            'symbol': symbol,
            'timeframe': tf,
            'event': event,
            'reason': reason,
            'result': result,
            'metrics': metrics,
            'details': details,
        }
        
        with StructuredLogger._lock:
            try:
                with open(log_path, 'a', encoding='utf-8') as f:
                    f.write(json.dumps(entry, default=str) + '\n')
            except Exception as e:
                print(f"[ERROR] StructuredLogger failed: {e}")

class JsonFormatter(logging.Formatter):
    def format(self, record):
        payload = {
            'name': record.name,
            'level': record.levelname,
            'msg': record.getMessage(),
            'time': self.formatTime(record, self.datefmt),
        }
        if record.exc_info:
            payload['exc'] = self.formatException(record.exc_info)
        return json.dumps(payload)

def get_logger(name: str, level: int = logging.INFO):
    logger = logging.getLogger(name)
    if not logger.handlers:
        handler = logging.StreamHandler()
        fmt = JsonFormatter()
        handler.setFormatter(fmt)
        logger.addHandler(handler)
    logger.setLevel(level)
    return logger

# Convenience export
log_training_event = StructuredLogger.log_training_event
