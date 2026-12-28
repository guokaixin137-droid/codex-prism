"""Nonblocking local Codex usage for the prism and the local preview."""
from bisect import bisect_left
from datetime import datetime, timedelta, timezone
import errno
import hashlib
import json
import os
from pathlib import Path
import select
import subprocess
import sys
import tempfile
import threading
import time


POLL = 5
MAX_AGE = 180
FIRST_SCAN_TIMEOUT = 120
UPDATE_TIMEOUT = 20
STOP_GRACE = 1
MAX_REPLY = 2048
HERE = Path(__file__).resolve()
if __name__ == "__main__" and sys.flags.isolated:
    # The -I worker can import project code only from beside this script.
    sys.path.insert(0, str(HERE.parent))
from prism_local import (WINDOWS, check_private_file, codex_root,
                         ensure_private_directory, local_time)

if WINDOWS:
    import msvcrt
else:
    import fcntl
LOCALTIME = Path("/etc/localtime")
LOADING = {"ok": False, "loading": True, "stale": False}
ERROR = {"ok": False, "loading": False, "stale": False, "error": "暂时无法读取本机 Token 记录"}


def _dates(end, count):
    return [(end - timedelta(days=i)).isoformat() for i in reversed(range(count))]


def _levels(values):
    positive = sorted(n for n in values if n)
    # Equal daily totals must have equal brightness. Empty days stay dark.
    def level(n):
        if not n:
            return "0"
        if positive[0] == positive[-1]:
            return "7"
        return str(1 + 6 * bisect_left(positive, n) // (len(positive) - 1))

    return "".join(map(level, values))


def _breakdown(week, inputs, outputs):
    # A missing count is unknown, even on a zero-total day. A complete
    # usage scan already supplies explicit zeros for inactive days.
    def counts(items):
        if not isinstance(items, list) or len(items) != len(week):
            return [None] * len(week)
        return [n if type(n) is int and 0 <= n <= total else None
                for n, total in zip(items, week)]

    inputs, outputs = counts(inputs), counts(outputs)
    for i, total in enumerate(week):
        if (inputs[i] is not None and outputs[i] is not None
                and inputs[i] + outputs[i] != total):
            inputs[i] = outputs[i] = None
    return inputs, outputs


def _project(report, now):
    if report.get("available") is not True:
        return ERROR
    dates = _dates(local_time(now).date(), 365)
    daily = report["statistics"]["history"]["days"]
    totals = [daily[day]["total"] for day in dates]
    if any(type(n) is not int or n < 0 for n in totals):
        return ERROR
    # Use the same deduplicated local calendar days as the totals. Input
    # already includes cached tokens and output includes reasoning tokens.
    recent = [daily[day] for day in dates[-7:]]
    week = totals[-7:]
    inputs, outputs = _breakdown(week, [row.get("input") for row in recent],
                                 [row.get("output") for row in recent])
    return {"ok": True, "days": dates[-7:], "week": week,
            "inputs": inputs, "outputs": outputs,
            "levels": _levels(totals), "asof": int(now.timestamp()), "stale": False}


def _runtime():
    return sys.executable


def _worker(root):
    from prism_usage import UsageIndex
    try:
        if hasattr(os, "nice"):
            os.nice(10)
    except OSError:
        pass
    reader = UsageIndex(root)
    for _ in sys.stdin:
        try:
            now = datetime.now(timezone.utc)
            sample = _project(reader.collect(now=now), now)
        except Exception:
            sample = ERROR
        print(json.dumps(sample, separators=(",", ":")), flush=True)


def _clean(sample, now):
    # Reconstruct only the numeric wire contract even when reusing a cache
    # written by another running process. Never carry yesterday into today.
    if not isinstance(sample, dict) or sample.get("ok") is not True:
        return ERROR.copy()
    stamp, week, levels = (sample.get(k) for k in ("asof", "week", "levels"))
    if (type(stamp) is not int or not isinstance(week, list) or len(week) != 7
            or any(type(n) is not int or n < 0 or n >= 2**53 for n in week)
            or not isinstance(levels, str) or len(levels) != 365 or set(levels) - set("01234567")):
        return ERROR.copy()
    days = _dates(local_time(datetime.fromtimestamp(now, timezone.utc)).date(), 7)
    if sample.get("days") != days or not -5 <= now - stamp < MAX_AGE:
        return LOADING.copy()
    inputs, outputs = _breakdown(week, sample.get("inputs"), sample.get("outputs"))
    return {"ok": True, "asof": stamp, "days": days, "week": week.copy(),
            "inputs": inputs, "outputs": outputs,
            "levels": levels, "stale": now - stamp >= 3 * POLL}


def _cache_dir(root):
    # Processes using the same Codex home can have different local calendars.
    # A UTC offset alone cannot distinguish zones with different DST rules.
    if WINDOWS:
        system_zone = str(local_time(datetime.now(timezone.utc)).tzinfo)
    else:
        try:
            info = LOCALTIME.stat()
            system_zone = (info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns)
        except OSError:
            system_zone = (time.tzname, time.timezone, time.altzone)
    zone = (os.environ.get("TZ"), os.environ.get("TZDIR"), system_zone)
    key = hashlib.sha256(os.fsencode(root) + b"\0" + repr(zone).encode()).hexdigest()[:20]
    user = "win" if WINDOWS else os.getuid()
    folder = Path(tempfile.gettempdir()) / f"codex-prism-tokens-{user}-{key}-v4"
    ensure_private_directory(folder)
    return folder


def _read(path):
    try:
        check_private_file(path)
        with path.open("rb") as f:
            return _clean(json.loads(f.read(MAX_REPLY)), time.time())
    except (ValueError, OSError, RecursionError):
        return LOADING


def _publish(path, sample):
    # Reader processes see only full generations. No per-thread data on disk.
    with tempfile.NamedTemporaryFile(dir=path.parent, mode="w", encoding="utf-8", delete=False) as f:
        json.dump(sample, f)
    try:
        # A concurrent Windows reader can briefly hold the old file open.
        for attempt in range(5):
            try:
                os.replace(f.name, path)
                return
            except PermissionError:
                if not WINDOWS or attempt == 4:
                    raise
                time.sleep(.02)
    finally:
        Path(f.name).unlink(missing_ok=True)


def _try_lock(lock):
    if WINDOWS:
        # A byte-range lock may extend beyond the end of an empty file.
        # Closing this handle releases the lock even if the worker times out.
        lock.seek(0)
        try:
            msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
        except OSError as exc:
            if exc.errno in (errno.EACCES, errno.EAGAIN, errno.EDEADLK):
                raise BlockingIOError from exc
            raise
    else:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)


def _pending(fd):
    # select() accepts sockets only on Windows. Peek without consuming any
    # bytes, so the same absolute deadline applies to incomplete replies.
    import pywintypes
    import win32pipe
    try:
        return win32pipe.PeekNamedPipe(msvcrt.get_osfhandle(fd), 0)[1]
    except pywintypes.error as exc:
        raise EOFError("Token 采集器提前退出") from exc


def _reply(pipe, deadline):
    # One request produces one newline-terminated JSON object. A readable
    # pipe can still hold just part of the line, so never use readline here.
    raw = bytearray()
    fd = pipe.fileno()
    while len(raw) < MAX_REPLY:
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise TimeoutError("Token 采集超时")
        limit = MAX_REPLY - len(raw)
        if WINDOWS:
            limit = min(limit, _pending(fd))
            if not limit:
                time.sleep(min(remaining, .02))
                continue
        elif not select.select([fd], [], [], remaining)[0]:
            raise TimeoutError("Token 采集超时")
        chunk = os.read(fd, limit)
        if not chunk:
            raise EOFError("Token 采集器提前退出")
        raw.extend(chunk)
        if b"\n" in chunk:
            if not raw.endswith(b"\n"):
                raise ValueError("Token 采集器返回了额外数据")
            return json.loads(raw)
    raise ValueError("Token 采集结果过长")


def _stop_worker(proc):
    # Popen.__exit__ can wait indefinitely, holding the shared collector
    # lock. Bound both the graceful stop and the forced cleanup.
    try:
        if proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(timeout=STOP_GRACE)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait(timeout=STOP_GRACE)
    finally:
        proc.stdin.close()
        proc.stdout.close()


class _Monitor:
    def __init__(self, root):
        self.root, self.latest = root, LOADING
        threading.Thread(target=self._follow, name="prism-tokens", daemon=True).start()

    def _follow(self):
        while True:
            try:
                folder = _cache_dir(self.root)
                path = folder / "tokens.json"
                with (folder / "collector.lock").open("a+b") as lock:
                    # The USB bridge and browser are independent processes.
                    # Only one needs to hold a year's worth of event cursors.
                    while True:
                        self.latest = _read(path)
                        try:
                            _try_lock(lock)
                            break
                        except BlockingIOError:
                            time.sleep(1)
                    self._produce(path)
            except (OSError, EOFError, ValueError, RecursionError, subprocess.SubprocessError):
                # Recheck age and date without refreshing the original stamp.
                # The lock has been released before sleeping or retrying.
                previous = _clean(self.latest, time.time())
                self.latest = previous if previous.get("ok") else ERROR
                time.sleep(POLL)

    def _produce(self, path):
        command = [_runtime(), "-I", "-B", str(HERE), "--worker", str(self.root)]
        proc = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                stderr=subprocess.DEVNULL, bufsize=0,
                                creationflags=subprocess.CREATE_NO_WINDOW if WINDOWS else 0)
        timeout = FIRST_SCAN_TIMEOUT
        try:
            while True:
                start = time.monotonic()
                proc.stdin.write(b"read\n")
                sample = _reply(proc.stdout, start + timeout)
                timeout = UPDATE_TIMEOUT
                self.latest = _clean(sample, time.time())
                _publish(path, self.latest)
                time.sleep(max(0.2, POLL - (time.monotonic() - start)))
        finally:
            _stop_worker(proc)


class PrismTokens:
    _monitors = {}
    _lock = threading.Lock()

    def __init__(self, root=None):
        self.root = codex_root(root)

    def snapshot(self):
        with self._lock:
            if self.root not in self._monitors:
                self._monitors[self.root] = _Monitor(self.root)
            sample = self._monitors[self.root].latest
        return LOADING.copy() if sample.get("loading") else _clean(sample, time.time())


if __name__ == "__main__" and sys.argv[1:2] == ["--worker"] and len(sys.argv) == 3:
    _worker(Path(sys.argv[2]))
