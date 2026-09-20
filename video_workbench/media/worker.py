"""Bounded native-worker execution; output never enters public diagnostics."""

from __future__ import annotations

from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
import math
import os
from pathlib import Path
import shutil
import signal
import subprocess
import sys
import threading
import time

from .errors import media_error

OUTPUT_LIMIT = 64 * 1024
_SLOTS = threading.BoundedSemaphore(2)
_RENDER_SLOT = threading.BoundedSemaphore(1)
_BOOTSTRAP = Path(__file__).with_name("worker_process.py")


@dataclass(frozen=True)
class Execution:
    job_id: str
    cancelled: threading.Event
    defer_cleanup: bool = True


_EXECUTION = ContextVar("workbench_media_execution", default=None)
_DEADLINE = ContextVar("workbench_media_deadline", default=None)


@contextmanager
def work_budget(seconds):
    """Share one wall deadline across nested native and Python work."""
    if type(seconds) not in (int, float) or not math.isfinite(seconds) or not 0 < seconds <= 120:
        raise WorkerLimitError
    deadline = time.monotonic() + seconds
    parent = _DEADLINE.get()
    token = _DEADLINE.set(min(parent, deadline) if parent is not None else deadline)
    try:
        check_cancelled()
        yield
    finally:
        _DEADLINE.reset(token)


@contextmanager
def execution_scope(job_id: str, cancelled: threading.Event):
    token = _EXECUTION.set(Execution(job_id, cancelled))
    try:
        check_cancelled()
        yield
    finally:
        _EXECUTION.reset(token)


def current_execution():
    return _EXECUTION.get()


def check_cancelled():
    execution = current_execution()
    if execution is not None and execution.cancelled.is_set():
        raise media_error("job_cancelled", "worker", "本地媒体任务已取消。")
    deadline = _DEADLINE.get()
    if deadline is not None and time.monotonic() >= deadline:
        raise media_error("probe_timeout", "worker", "媒体校验已超过总时限。")


class WorkerLimitError(Exception):
    pass


def run_media(
    command: list[str], *, cwd: Path, timeout: float, kind: str = "probe",
    stdout_sink=None, stdout_limit=None,
) -> subprocess.CompletedProcess:
    if kind not in {"probe", "decode", "render"} or (
        type(timeout) not in (int, float) or not math.isfinite(timeout)
        or not 0 < timeout <= (120 if kind in {"decode", "render"} else 10)
    ):
        raise WorkerLimitError
    if stdout_sink is not None and (
        not callable(getattr(stdout_sink, "write", None))
        or type(stdout_limit) is not int or not 0 < stdout_limit <= 512 * 1024 * 1024
    ) or stdout_sink is None and stdout_limit is not None:
        raise WorkerLimitError
    check_cancelled()
    executable = shutil.which(command[0])
    if not executable or getattr(sys, "frozen", False):
        # A packaged launcher requires WB-4 verification. Never invoke a
        # desktop executable as if it were a Python interpreter.
        raise FileNotFoundError
    slots = _SLOTS if kind in {"probe", "decode"} else _RENDER_SLOT
    if not slots.acquire(blocking=False):
        raise WorkerLimitError
    process = None
    readers = []
    buffers = [bytearray(), bytearray()]
    overflow = threading.Event()
    sink_error = threading.Event()
    try:
        kwargs = {"start_new_session": True} if os.name != "nt" else {
            "creationflags": subprocess.CREATE_NO_WINDOW,
        }
        process = subprocess.Popen(
            [sys.executable, "-I", str(_BOOTSTRAP), kind, executable, *command[1:]],
            cwd=cwd, stdin=subprocess.PIPE,
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, **kwargs,
        )

        def drain(pipe, buffer, sink=None):
            written = 0
            try:
                while chunk := pipe.read(4096):
                    if sink is not None:
                        written += len(chunk)
                        if written > stdout_limit:
                            overflow.set()
                            return
                        try:
                            if sink.write(chunk) != len(chunk):
                                sink_error.set()
                                return
                        except (OSError, ValueError):
                            sink_error.set()
                            return
                        continue
                    room = OUTPUT_LIMIT - len(buffer)
                    buffer.extend(chunk[:room])
                    if len(chunk) > room:
                        overflow.set()
            finally:
                pipe.close()

        for index, (pipe, buffer) in enumerate(zip((process.stdout, process.stderr), buffers)):
            sink = stdout_sink if index == 0 else None
            reader = threading.Thread(target=drain, args=(pipe, buffer, sink), daemon=True)
            reader.start()
            readers.append(reader)
        deadline = time.monotonic() + timeout
        shared_deadline = _DEADLINE.get()
        if shared_deadline is not None:
            deadline = min(deadline, shared_deadline)
        while process.poll() is None:
            check_cancelled()
            if overflow.wait(0.01) or sink_error.is_set():
                raise WorkerLimitError
            if time.monotonic() >= deadline:
                raise subprocess.TimeoutExpired(command[0], timeout)
        for reader in readers:
            reader.join(timeout=max(0, deadline - time.monotonic()))
        if any(reader.is_alive() for reader in readers):
            raise subprocess.TimeoutExpired(command[0], timeout)
        if overflow.is_set() or sink_error.is_set() or process.returncode == 125:
            raise WorkerLimitError
        check_cancelled()
        return subprocess.CompletedProcess(
            command[0], process.returncode,
            buffers[0].decode("utf-8", errors="replace"),
            buffers[1].decode("utf-8", errors="replace"),
        )
    finally:
        if process is not None:
            if process.stdin is not None:
                process.stdin.close()
            if os.name != "nt":
                try:
                    os.killpg(process.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
            elif process.poll() is None:
                process.kill()
            process.wait()
            for reader in readers:
                reader.join(timeout=1)
        slots.release()
