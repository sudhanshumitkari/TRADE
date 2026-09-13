"""
Python <-> C++ Engine Bridge.
Provides IPC/Subprocess and native binding execution interface between the PyQt5 GUI
and the high-performance C++20 Historical Engine binary.
"""

import os
import sys
import json
import subprocess
import threading
from typing import List, Dict, Callable, Optional, Any
from datetime import datetime

class CppEngineBridge:
    """
    Bridge connecting Python/PyQt with the compiled C++ Historical Engine executable.
    Streams structured JSON progress and telemetry through stdout/stderr IPC.
    """
    def __init__(self, base_dir: str = None):
        if base_dir is None:
            base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        self.base_dir = base_dir
        
        # Check standard CMake Release/Debug subfolders and root build folder
        candidates = [
            os.path.join(base_dir, "cpp", "build", "Release", "historical_engine_cli.exe"),
            os.path.join(base_dir, "cpp", "build", "historical_engine_cli.exe"),
            os.path.join(base_dir, "cpp", "build", "Debug", "historical_engine_cli.exe"),
        ]
        self.exe_path = next((c for c in candidates if os.path.exists(c)), candidates[0])
        self.process = None
        self._is_running = False

    def is_compiled(self) -> bool:
        # Re-check candidate paths in case build just completed
        candidates = [
            os.path.join(self.base_dir, "cpp", "build", "Release", "historical_engine_cli.exe"),
            os.path.join(self.base_dir, "cpp", "build", "historical_engine_cli.exe"),
            os.path.join(self.base_dir, "cpp", "build", "Debug", "historical_engine_cli.exe"),
        ]
        for c in candidates:
            if os.path.exists(c):
                self.exe_path = c
                return True
        return False

    def run_engine(
        self,
        instruments: List[Dict[str, str]],
        num_workers: int = 6,
        log_callback: Optional[Callable[[str, str], None]] = None,
        progress_callback: Optional[Callable[[int, int, Dict[str, Any]], None]] = None
    ) -> bool:
        if not self.is_compiled():
            if log_callback:
                log_callback(f"C++ binary not found at {self.exe_path}, using native DuckDB engine.", "WARNING")
            return False

        try:
            self._is_running = True
            cmd = [self.exe_path]
            self.process = subprocess.Popen(
                cmd,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                cwd=self.base_dir,
                bufsize=1
            )

            for line in self.process.stdout:
                line_str = line.strip()
                if not line_str:
                    continue

                if line_str.startswith("[") and "]" in line_str:
                    parts = line_str.split("]", 1)
                    lvl = parts[0].replace("[", "").strip()
                    msg = parts[1].strip() if len(parts) > 1 else line_str
                    if log_callback:
                        log_callback(msg, lvl)
                else:
                    if log_callback:
                        log_callback(line_str, "INFO")

            self.process.wait()
            self._is_running = False
            return self.process.returncode == 0
        except Exception as e:
            if log_callback:
                log_callback(f"Error running C++ engine: {e}", "ERROR")
            self._is_running = False
            return False

    def stop(self):
        if self.process and self._is_running:
            try:
                self.process.terminate()
                self._is_running = False
            except Exception:
                pass

