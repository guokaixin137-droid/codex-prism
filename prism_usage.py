"""Single-pass Codex usage index. Retain only counters and local event keys."""
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
import hashlib
import json
import os
from pathlib import Path

from prism_rollouts import open_rollout, resolve_rollout
from prism_local import WINDOWS, disk_path, file_id, is_link, local_time

MAX_RECORD = 2 * 1024 * 1024
ZERO = (0, 0, 0)


def timestamp(raw):
    if not isinstance(raw, str):
        return None
    try:
        when = datetime.fromisoformat(raw.replace("Z", "+00:00"))
        if when.tzinfo is None:
            return None
        local_time(when)  # also reject values outside the local calendar
        return when.astimezone(timezone.utc)
    except (OSError, OverflowError, ValueError):
        return None


def _numbers(obj):
    if not isinstance(obj, dict):
        return None

    def count(key):
        n = obj.get(key)
        return n if type(n) is int and 0 <= n < 2**53 else None

    incoming, outgoing = count("input_tokens"), count("output_tokens")
    # Cached input and reasoning output are subsets of these two counters.
    if incoming is not None and outgoing is not None:
        return incoming + outgoing, incoming, outgoing
    total = count("total_tokens")
    if total is not None:
        return total, incoming, outgoing
    return None


def _records(stream):
    """Leave an incomplete final line for the next poll, even for a large append."""
    skip = False
    consumed = 0
    while True:
        line = stream.readline(MAX_RECORD)
        if not line:
            return
        consumed += len(line)
        if not line.endswith(b"\n"):
            skip = True
            continue
        if skip or (b'"token_usage_record"' not in line and b'"token_count"' not in line):
            event = None
        else:
            try:
                event = json.loads(line)
            except (ValueError, RecursionError):
                event = None
        yield consumed, event
        skip = False
        consumed = 0


@dataclass
class _Log:
    stamp: tuple = ()
    offset: int = 0
    previous: tuple = ZERO
    # A rollout can contain both response records and the older token_count
    # summaries. Prefer explicit response IDs on days with both formats.
    responses: dict = field(default_factory=dict)
    summaries: dict = field(default_factory=dict)

    def observe(self, event):
        if not isinstance(event, dict):
            return
        payload = event.get("payload")
        when = timestamp(event.get("timestamp"))
        if not when or not isinstance(payload, dict):
            return
        kind = event.get("type")
        if kind == "event_msg":
            kind = payload.get("type")
        if kind == "token_usage_record":
            usage = _numbers(payload.get("usage"))
            bucket = self.responses
        elif kind == "token_count":
            info = payload.get("info")
            if not isinstance(info, dict):
                return
            usage = _numbers(info.get("last_token_usage"))
            total = _numbers(info.get("total_token_usage"))
            if total:
                previous, self.previous = self.previous, total
                # A rate-limit refresh can repeat the preceding totals.
                if previous == total or total[0] == 0:
                    return
                if not usage or not usage[0]:
                    usage = tuple(a - b if a is not None and b is not None else None
                                  for a, b in zip(total, previous))
                    if any(n is not None and n < 0 for n in usage):
                        usage = total  # a fresh counter after a reset
            bucket = self.summaries
        else:
            return
        if not usage or usage[0] <= 0:
            return
        response = payload.get("response_id")
        if isinstance(response, str) and response:
            key = ("response", response)
        else:
            # Forked sessions can replay prior records with the original time.
            key = ("event", when, usage)
        digest = hashlib.blake2s(repr(key).encode(), digest_size=16).digest()
        # Apply the system's offset at this instant, including historical DST.
        # The deduplication key above stays in UTC through repeated local hours.
        bucket.setdefault(digest, (local_time(when).date().isoformat(), usage))

    def records(self):
        yield from self.responses.items()
        response_days = {day for day, _ in self.responses.values()}
        for key, row in self.summaries.items():
            if row[0] not in response_days:
                yield key, row


class UsageIndex:
    """Cache file cursors in the worker. Rebuild totals after deletions or rotations."""

    def __init__(self, root):
        self.roots = tuple(Path(root) / folder for folder in ("sessions", "archived_sessions"))
        self.logs = {}
        self.days = None
        self.today = None

    def _paths(self):
        available = False
        def fail(error):
            raise error

        for folder in self.roots:
            folder = disk_path(folder, always=True)
            if is_link(folder) or not folder.is_dir():
                continue
            available = True
            for directory, subdirs, files in os.walk(folder, onerror=fail):
                if WINDOWS:
                    subdirs[:] = [d for d in subdirs if not is_link(Path(directory) / d)]
                for filename in files:
                    if filename.endswith((".jsonl", ".jsonl.zst")):
                        path = resolve_rollout(str(Path(directory) / filename), self.roots)
                        if path:
                            yield path
        if not available:
            raise FileNotFoundError("Codex sessions unavailable")

    def _update(self, path):
        info = path.stat()
        stamp = (info.st_dev, file_id(info), info.st_size, info.st_mtime_ns)
        log = self.logs.get(path)
        if log and log.stamp == stamp:
            return False
        # Compressed streams are not seekable. Re-read them only on change.
        if not (log and path.suffix == ".jsonl" and log.stamp[:2] == stamp[:2]
                and log.stamp[2] < info.st_size):
            log = _Log()
        with open_rollout(path) as stream:
            if log.offset:
                stream.seek(log.offset)
            for length, event in _records(stream):
                if event:
                    log.observe(event)
                log.offset += length
        log.stamp = stamp
        self.logs[path] = log
        return True

    def collect(self, now):
        paths = set(self._paths())
        today = local_time(now).date()
        if self.today != today:
            self.days = None
        for path in self.logs.keys() - paths:
            del self.logs[path]
            self.days = None
        for path in sorted(paths):
            if self._update(path):
                self.days = None
        if self.days is None:
            days = {(today - timedelta(days=n)).isoformat(): dict(total=0, input=0, output=0)
                    for n in range(365)}
            seen = set()
            for log in self.logs.values():
                for key, (day, usage) in log.records():
                    if key in seen or day not in days:
                        continue
                    seen.add(key)
                    row = days[day]
                    for name, n in zip(("total", "input", "output"), usage):
                        row[name] = None if row[name] is None or n is None else row[name] + n
            self.days, self.today = days, today
        return {"available": True, "statistics": {"history": {"days": self.days}}}
