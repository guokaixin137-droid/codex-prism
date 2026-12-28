"""Nonblocking local Codex usage for the prism and the local preview."""
from bisect import bisect_left
from datetime import datetime, timedelta, timezone
import fcntl
import hashlib
import json
import os
from pathlib import Path
import select
import stat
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
    dates = _dates(now.astimezone().date(), 365)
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
    # The isolated child only imports project code from beside this script.
    # Never import modules out of CODEX_HOME or the shell's working directory.
    if sys.flags.isolated:
        sys.path.insert(0, str(HERE.parent))
    from prism_usage import UsageIndex
    try:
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
    days = _dates(datetime.fromtimestamp(now).date(), 7)
    if sample.get("days") != days or not -5 <= now - stamp < MAX_AGE:
        return LOADING.copy()
    inputs, outputs = _breakdown(week, sample.get("inputs"), sample.get("outputs"))
    return {"ok": True, "asof": stamp, "days": days, "week": week.copy(),
            "inputs": inputs, "outputs": outputs,
            "levels": levels, "stale": now - stamp >= 3 * POLL}


def _cache_dir(root):
    # Processes using the same Codex home can have different local calendars.
    # A UTC offset alone cannot distinguish zones with different DST rules.
    try:
        info = LOCALTIME.stat()
        system_zone = (info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns)
    except OSError:
        system_zone = (time.tzname, time.timezone, time.altzone)
    zone = (os.environ.get("TZ"), os.environ.get("TZDIR"), system_zone)
    key = hashlib.sha256(os.fsencode(root) + b"\0" + repr(zone).encode()).hexdigest()[:20]
    folder = Path(tempfile.gettempdir()) / f"codex-prism-tokens-{os.getuid()}-{key}-v4"
    folder.mkdir(mode=0o700, exist_ok=True)
    s = folder.lstat()
    if not stat.S_ISDIR(s.st_mode) or s.st_uid != os.getuid() or s.st_mode & 0o077:
        raise OSError("Insecure cache directory")
    return folder


def _read(path):
    try:
        with path.open("rb") as f:
            return _clean(json.loads(f.read(MAX_REPLY)), time.time())
    except (ValueError, OSError, RecursionError):
        return LOADING


def _publish(path, sample):
    # Reader processes see only full generations. No per-thread data on disk.
    with tempfile.NamedTemporaryFile(dir=path.parent, mode="w", delete=False) as f:
        json.dump(sample, f)
    os.replace(f.name, path)


def _reply(pipe, deadline):
    # One request produces one newline-terminated JSON object. A readable
    # pipe can still hold just part of the line, so never use readline here.
    raw = bytearray()
    fd = pipe.fileno()
    while len(raw) < MAX_REPLY:
        remaining = deadline - time.monotonic()
        if remaining <= 0 or not select.select([fd], [], [], remaining)[0]:
            raise TimeoutError("Token 采集超时")
        chunk = os.read(fd, MAX_REPLY - len(raw))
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
                with (folder / "collector.lock").open("a") as lock:
                    # The USB bridge and browser are independent processes.
                    # Only one needs to hold a year's worth of event cursors.
                    while True:
                        self.latest = _read(path)
                        try:
                            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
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
                                stderr=subprocess.DEVNULL, bufsize=0)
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
        self.root = Path(root or os.environ.get("CODEX_HOME") or Path.home() / ".codex").expanduser().resolve()

    def snapshot(self):
        with self._lock:
            if self.root not in self._monitors:
                self._monitors[self.root] = _Monitor(self.root)
            sample = self._monitors[self.root].latest
        return LOADING.copy() if sample.get("loading") else _clean(sample, time.time())


if __name__ == "__main__" and sys.argv[1:2] == ["--worker"] and len(sys.argv) == 3:
    _worker(Path(sys.argv[2]))
