"""Rate limits from the most recent indexed Codex event logs."""
from contextlib import closing
from datetime import datetime, timezone, timedelta
import json
import os
from pathlib import Path
import sqlite3
import threading
from typing import NamedTuple, Optional

from prism_rollouts import resolve_rollout
from prism_usage import timestamp


def _normalize(observation, now):
    if not observation:
        return {"status": "unavailable", "observedAt": None, "windows": []}
    at, limits = observation
    windows = []
    for name, entry in limits.items():
        minutes = entry["window_minutes"]
        raw_reset = entry.get("resets_at")
        try:
            reset = datetime.fromtimestamp(raw_reset, timezone.utc) if raw_reset is not None else None
        except (OverflowError, OSError, ValueError):
            reset = None
        expired = now >= (reset or at + timedelta(minutes=minutes))
        windows.append({
            "label": "week" if minutes == WEEK_MINUTES else name,
            "windowMinutes": minutes,
            "remainingPercent": None if expired else round(100 - entry["used_percent"], 2),
            "resetsAt": reset.isoformat() if reset else None,
            "status": "awaiting_reset_refresh" if expired else "observed",
        })
    return {"status": "stale" if now - at > timedelta(minutes=5) else "observed",
            "observedAt": at.isoformat(), "windows": windows}


WINDOW_KEYS = ("label", "windowMinutes", "remainingPercent", "resetsAt", "status")
WEEK_MINUTES = 7 * 24 * 60
TAIL_BYTES = 2 * 1024 * 1024


class _Tail(NamedTuple):
    stamp: tuple
    latest: Optional[tuple]
    weekly: Optional[tuple]
    future: Optional[datetime]


def _latest(path, cutoff):
    """Track the latest event and weekly observation independently."""
    with path.open("rb") as stream:
        # Include the preceding byte so an event starting exactly at the
        # tail boundary is kept, while a partial first record is skipped.
        start = max(0, os.fstat(stream.fileno()).st_size - TAIL_BYTES - 1)
        stream.seek(start)
        raw = stream.read(TAIL_BYTES + 1)
    lines = raw.split(b"\n")
    latest = weekly = future = None
    for line in lines[int(bool(start)):-1]:
        if b'"token_count"' not in line or b'"rate_limits"' not in line:
            continue
        try:
            event = json.loads(line)
        except (ValueError, UnicodeError, RecursionError):
            continue
        if not isinstance(event, dict) or event.get("type") != "event_msg":
            continue
        data = event.get("payload")
        if not isinstance(data, dict) or data.get("type") != "token_count":
            continue
        rates = data.get("rate_limits")
        if not isinstance(rates, dict) or rates.get("limit_id", "codex") != "codex":
            continue
        at = timestamp(event.get("timestamp"))
        if not at:
            continue
        if at > cutoff:
            # Even an otherwise unchanged file can become eligible later.
            if future is None or at < future:
                future = at
            continue
        clean = {}
        for name in ("primary", "secondary"):
            window = rates.get(name)
            if isinstance(window, dict) and window:
                entry = {k: window[k] for k in ("window_minutes", "used_percent", "resets_at")
                         if type(window.get(k)) is int or
                         (k == "used_percent" and type(window.get(k)) is float)}
                if not (0 < entry.get("window_minutes", 0) <= 365 * 1440
                        and 0 <= entry.get("used_percent", -1) <= 100):
                    continue
                clean[name] = entry
                if (entry["window_minutes"] == WEEK_MINUTES
                        and (weekly is None or at >= weekly[0])):
                    weekly = (at, {name: entry})
        if any(clean.values()) and (latest is None or at >= latest[0]):
            latest = (at, clean)
    return latest, weekly, future


def _cached_tail(path, old, cutoff):
    info = path.stat()
    stamp = (info.st_ino, info.st_size, info.st_mtime_ns)
    if (old and old.stamp == stamp and (old.future is None or cutoff < old.future)
            and all(not item or item[0] <= cutoff for item in (old.latest, old.weekly))):
        return old
    latest, weekly, future = _latest(path, cutoff)
    # An append can push the weekly observation out of the bounded tail.
    # Carry it forward only for the same growing or unchanged file.
    if (old and old.weekly and old.stamp[0] == info.st_ino and info.st_size > TAIL_BYTES
            and (old.stamp == stamp or old.stamp[1] < info.st_size)
            and old.weekly[0] <= cutoff and (not weekly or old.weekly[0] > weekly[0])):
        weekly = old.weekly
    return _Tail(stamp, latest, weekly, future)


class PrismQuota:
    def __init__(self, root=None):
        self.root = Path(root or os.environ.get("CODEX_HOME") or Path.home() / ".codex").expanduser().resolve()
        self.roots = tuple(self.root / folder for folder in ("sessions", "archived_sessions"))
        self.cache = {}
        self.lock = threading.Lock()

    def snapshot(self, now=None):
        with self.lock:
            try:
                return self._snapshot(now or datetime.now(timezone.utc))
            except (sqlite3.Error, OSError, ValueError, OverflowError, TypeError):
                return {"ok": False, "error": "暂时无法读取本机额度记录"}

    def _snapshot(self, now):
        db = self.root / "state_5.sqlite"
        if db.is_symlink() or not db.is_file():
            raise OSError("Codex thread index unavailable")
        with closing(sqlite3.connect(db.as_uri()+"?mode=ro", uri=True, timeout=1)) as con:
            files = con.execute("SELECT rollout_path FROM threads WHERE rollout_path IS NOT NULL "
                                "ORDER BY updated_at DESC LIMIT 32").fetchall()
        cache, best, weekly = {}, None, None
        cutoff = now + timedelta(seconds=5)
        for (filename,) in files:
            try:
                path = resolve_rollout(filename, self.roots)
                if not path or path in cache or path.suffix != ".jsonl":
                    continue
                tail = _cached_tail(path, self.cache.get(path), cutoff)
                cache[path] = tail
                if tail.latest and (not best or tail.latest[0] > best[0]):
                    best = tail.latest
                if tail.weekly and (not weekly or tail.weekly[0] > weekly[0]):
                    weekly = tail.weekly
            except (OSError, ValueError, RuntimeError):
                continue
        self.cache = cache
        result = _normalize(best, now)
        if weekly:
            # Normalise every poll so expiry and staleness follow the
            # weekly clock, even when a fresher short window is present.
            windows = result["windows"]
            short = [w for w in windows if w["windowMinutes"] != WEEK_MINUTES]
            result = _normalize(weekly, now)
            if windows and windows[0]["windowMinutes"] == WEEK_MINUTES:
                result["windows"].extend(short)
            else:
                result["windows"] = short + result["windows"]
        return {"ok": True, "status": result["status"], "observedAt": result.get("observedAt"),
                "windows": [{k: w[k] for k in WINDOW_KEYS} for w in result["windows"]]}
