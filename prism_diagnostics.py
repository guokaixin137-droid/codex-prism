"""Bounded, private USB diagnostics. Never serialize wire data or exception text."""
from datetime import datetime, timezone
import errno
import json
import os
from pathlib import Path
import subprocess
import time

from prism_local import check_private_file, ensure_private_directory


MAX_BYTES = 256 * 1024
GAP_MS = 15_000
REPEAT_MS = 60_000
STAGES = {"discover", "open", "ready", "collect", "send", "ack"}


class LinkError(ConnectionError):
    """Separate a fixed diagnostic category from the localized console message."""
    def __init__(self, category, message):
        self.category = category
        super().__init__(message)


def _category(exc):
    if isinstance(exc, LinkError) and exc.category in (
            "no_device", "multiple_devices", "invalid_port", "open_failed", "busy", "legacy", "missed_ack"):
        return exc.category
    if isinstance(exc, (TimeoutError, subprocess.TimeoutExpired)):
        return "timeout"
    if isinstance(exc, PermissionError) or isinstance(exc.__cause__, PermissionError):
        return "access_denied"
    if isinstance(exc, OSError):
        if exc.errno == errno.EBUSY:
            return "busy"
        if exc.errno in (errno.ENODEV, errno.ENXIO, errno.EIO, errno.EPIPE):
            return "disconnected"
    return "disconnected" if isinstance(exc, ConnectionError) else "io_error"


def _append(raw):
    base = Path.home() / ".codex-prism"
    folder = base / "logs"
    ensure_private_directory(base)
    ensure_private_directory(folder)
    path = folder / "sync.jsonl"
    try:
        check_private_file(path)
    except FileNotFoundError:
        pass
    else:
        if path.stat().st_size + len(raw) > MAX_BYTES:
            archive = folder / "sync.jsonl.1"
            try:
                check_private_file(archive)
            except FileNotFoundError:
                pass
            path.replace(archive)
    flags = os.O_WRONLY | os.O_APPEND | os.O_CREAT
    flags |= getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_BINARY", 0)
    with os.fdopen(os.open(path, flags, 0o600), "ab") as stream:
        check_private_file(path)
        if os.path.samestat(os.fstat(stream.fileno()), path.lstat()):
            stream.write(raw)


def _clock():
    return time.monotonic_ns(), time.time_ns()


def _elapsed(start, end):
    # Some monotonic clocks pause during sleep. Clock adjustments can also
    # produce long wall time gaps, so never diagnose sleep from timing alone.
    return max(end[0] - start[0], end[1] - start[1], 0) // 1_000_000


class SyncDiagnostics:
    """One instance per bridge run, across port changes and reconnects."""
    def __init__(self):
        self.stage = "collect"
        self.started = self.last_ack = self.reported_at = _clock()
        self.failures = 0
        self.previous = None
        self.reported_gap = False

    def _record(self, event, reason, now):
        try:
            timestamp = datetime.fromtimestamp(now[1] / 1e9, timezone.utc)
            record = dict(utc=timestamp.isoformat(timespec="milliseconds"), event=event,
                          stage=self.stage, reason=reason, failures=self.failures,
                          elapsed_ms=_elapsed(self.started, now), gap_ms=_elapsed(self.last_ack, now))
            _append((json.dumps(record, separators=(",", ":")) + "\n").encode("ascii"))
        except Exception:
            # Logging must not interrupt sync on full disks, invalid permissions
            # or unavailable platform ACL APIs.
            pass

    def start(self, stage):
        now = _clock()
        if self.stage != "retry" and _elapsed(self.started, now) >= GAP_MS:
            self._record("gap", "long_step", now)
            self.reported_gap = True
        self.stage, self.started = stage if stage in STAGES else "unknown", now

    def failed(self, exc):
        now = _clock()
        self.failures += 1
        reason = _category(exc)
        key = (self.stage, reason)
        if self.previous != key or _elapsed(self.reported_at, now) >= REPEAT_MS:
            self._record("error", reason, now)
            self.previous, self.reported_at = key, now
        self.stage = "retry"

    def acked(self):
        now = _clock()
        if self.failures:
            self._record("recovered", "ack", now)
        elif not self.reported_gap and _elapsed(self.last_ack, now) >= GAP_MS:
            self._record("gap", "late_ack", now)
        self.last_ack = self.started = now
        self.previous = None
        self.failures = 0
        self.reported_gap = False
