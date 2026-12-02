"""Offline isolation guard and Windows hardware telemetry helpers for Phase 3 ASR benchmarking."""

from __future__ import annotations

import os
import socket
import time
import wave
from pathlib import Path
from typing import Callable

import psutil


class OfflineGuard:
    """Blocks all outbound sockets after model initialization and audits zero network calls."""

    def __init__(self) -> None:
        self.blocked_attempts: list[str] = []
        self._orig_socket = socket.socket
        self._orig_create_conn = socket.create_connection
        self._active = False

    def enable(self) -> None:
        if self._active:
            return
        os.environ["HF_HUB_OFFLINE"] = "1"
        os.environ["CACTUS_TELEMETRY"] = "0"
        os.environ["TRANSFORMERS_OFFLINE"] = "1"
        guard = self

        class BlockedSocket(socket.socket):
            def connect(self, address):  # type: ignore[override]
                guard.blocked_attempts.append(f"connect:{address}")
                raise OSError(f"OFFLINE_GUARD blocked outbound socket connect({address})")

            def connect_ex(self, address):  # type: ignore[override]
                guard.blocked_attempts.append(f"connect_ex:{address}")
                raise OSError(f"OFFLINE_GUARD blocked outbound socket connect_ex({address})")

        def blocked_create_connection(address, *args, **kwargs):
            guard.blocked_attempts.append(f"create_connection:{address}")
            raise OSError(f"OFFLINE_GUARD blocked outbound create_connection({address})")

        socket.socket = BlockedSocket  # type: ignore[misc]
        socket.create_connection = blocked_create_connection  # type: ignore[assignment]
        self._active = True

    def disable(self) -> None:
        if not self._active:
            return
        socket.socket = self._orig_socket  # type: ignore[misc]
        socket.create_connection = self._orig_create_conn
        self._active = False


def folder_size_mb(path: Path) -> float:
    if path.is_file():
        return path.stat().st_size / (1024 * 1024)
    total = sum(f.stat().st_size for f in path.rglob("*") if f.is_file())
    return total / (1024 * 1024)


def wav_duration_sec(path: str | Path) -> float:
    with wave.open(str(path), "rb") as wf:
        return wf.getnframes() / float(wf.getframerate())


def measure_call(fn: Callable[[], object]) -> tuple[object, float, float, float]:
    """Run fn(), returning (result, wall_ms, cpu_sys_pct, peak_wset_mb)."""
    proc = psutil.Process()
    c0 = proc.cpu_times()
    t0 = time.perf_counter()
    res = fn()
    dt = max(1e-6, time.perf_counter() - t0)
    c1 = proc.cpu_times()
    cpu_sec = (c1.user - c0.user) + (c1.system - c0.system)
    n_logical = psutil.cpu_count(logical=True) or 4
    cpu_sys_pct = 100.0 * cpu_sec / (dt * n_logical)
    mem = proc.memory_info()
    peak_mb = getattr(mem, "peak_wset", mem.rss) / (1024 * 1024)
    return res, dt * 1000.0, cpu_sys_pct, peak_mb
