"""Persistent eight-way positions and colours for anonymized chat IDs."""
from contextlib import closing
import os
from pathlib import Path
import sqlite3
import stat
import time
from typing import NamedTuple


SIZE = 8
HISTORY = 512
# Clockwise from twelve o'clock. A first solo chat gets the left position
# so that a second participant can join opposite it without moving it.
LAYOUT = {1: (6,), 2: (6, 2), 3: (0, 5, 3), 4: (7, 1, 3, 5)}
SPREAD = (0, 4, 2, 6, 1, 5, 3, 7)


class Seat(NamedTuple):
    page: int
    slot: int
    color: int
    active: bool
    changed: int


def _distance(a, b):
    return min((a-b) % SIZE, (b-a) % SIZE)


def _place(ids, page, history, field):
    """Reserve existing positions first, independently for each dimension."""
    chosen = {}
    free = set(range(SIZE))
    for key in ids:
        if key in history:
            value = getattr(history[key], field)
            if value in free:
                chosen[key] = value
                free.remove(value)
    used, last = {}, set()
    for seat in history.values():
        if seat.page != page:
            continue
        value = getattr(seat, field)
        used[value] = max(used.get(value, 0), seat.changed)
        if seat.active:
            last.add(value)
    if not chosen and not used:
        defaults = LAYOUT.get(len(ids), SPREAD) if field == "slot" else range(SIZE)
        return dict(zip(ids, defaults))

    def rank(value):
        # When a chat is replaced, avoid reusing its visual identity if
        # possible. Among other free sites maximize the closest angular gap.
        gap = min((_distance(value, n) for n in chosen.values()), default=0)
        if field == "color":
            return value in last, used.get(value, 0), value
        return value in last, value in used, -gap, used.get(value, 0), SPREAD.index(value)

    for key in ids:
        if key not in chosen:
            chosen[key] = min(free, key=rank)
            free.remove(chosen[key])
    return chosen


def _assign(ids, old, now):
    def priority(key):
        seat = old.get(key)
        if seat is None:
            return 3, 0
        # A page boundary may move when an older conversation resumes.
        # Keep the current page's residents ahead of arrivals and returnees.
        return (0 if seat.active and seat.page == page else 1 if seat.active else 2,
                -seat.changed)

    result = {}
    for offset in range(0, len(ids), SIZE):
        page = offset // SIZE
        group = sorted(ids[offset:offset+SIZE], key=priority)
        slots = _place(group, page, old, "slot")
        colors = _place(group, page, old, "color")
        for key in group:
            seat = Seat(page, slots[key], colors[key], True, now)
            previous = old.get(key)
            result[key] = previous if previous and previous[:-1] == seat[:-1] else seat
    dormant = [(k, v._replace(active=False, changed=now) if v.active else v)
               for k, v in old.items() if k not in result]
    dormant.sort(key=lambda item: -item[1].changed)
    result.update(dormant[:HISTORY])
    return result


class ChatSlots:
    """Serialize updates across USB and browser processes. No titles or paths."""

    def __init__(self, directory):
        self.path = Path(directory) / "slots-v1.sqlite3"
        self.seats = {}
        self.parallel = {}

    def load_parallel(self):
        """Only hashed keys for turns actually observed together, shared by both viewers."""
        try:
            if self.path.is_file():
                with closing(self._open()) as db:
                    self.parallel = {key: (turn, bool(done)) for key, turn, done in
                                     db.execute("SELECT id,turn,done FROM parallel_turns")}
        except (OSError, sqlite3.Error):
            pass  # Includes first run on a pre-receipt cache.
        return self.parallel

    def _open(self):
        folder = self.path.parent
        folder.mkdir(mode=0o700, parents=True, exist_ok=True)
        info = folder.lstat()
        if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o077:
            raise PermissionError("Private cache directory required")
        try:
            fd = os.open(self.path, os.O_RDWR | os.O_CREAT | os.O_EXCL, 0o600)
        except FileExistsError:
            pass
        else:
            os.close(fd)
        info = self.path.lstat()
        if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid()
                or info.st_mode & 0o077 or info.st_nlink != 1):
            raise PermissionError("Private cache file required")
        return sqlite3.connect(self.path, timeout=0.35, isolation_level=None)

    def _shared(self, ids, now, parallel):
        with closing(self._open()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            db.execute("""CREATE TABLE IF NOT EXISTS seats(
                id TEXT PRIMARY KEY, page INTEGER NOT NULL,
                slot INTEGER CHECK(slot BETWEEN 0 AND 7),
                color INTEGER CHECK(color BETWEEN 0 AND 7),
                active INTEGER NOT NULL, changed INTEGER NOT NULL)""")
            saved = {key: Seat(*row) for key, *row in db.execute(
                "SELECT id,page,slot,color,active,changed FROM seats")}
            current = _assign(ids, saved or self.seats, now)
            # Do not let a slow poll roll back another process's newer layout.
            if any(s.changed > now for s in saved.values()):
                return current
            if parallel is not None:
                db.execute("""CREATE TABLE IF NOT EXISTS parallel_turns(
                    id TEXT PRIMARY KEY, turn TEXT NOT NULL, done INTEGER NOT NULL,
                    changed INTEGER NOT NULL)""")
                prior = {key: (turn, bool(done), changed) for key, turn, done, changed in
                         db.execute("SELECT id,turn,done,changed FROM parallel_turns")}
                if any(v[2] > now for v in prior.values()):
                    return current
                db.executemany("DELETE FROM parallel_turns WHERE id=?",
                               ((k,) for k in prior.keys()-parallel.keys()))
                db.executemany("INSERT OR REPLACE INTO parallel_turns VALUES (?,?,?,?)",
                               ((k, *v, now) for k, v in parallel.items()
                                if k not in prior or prior[k][:2] != v))
            if current != saved:
                db.executemany("DELETE FROM seats WHERE id=?",
                               ((k,) for k in saved.keys() - current.keys()))
                db.executemany("INSERT OR REPLACE INTO seats VALUES (?,?,?,?,?,?)",
                               ((k, *v) for k, v in current.items() if saved.get(k) != v))
            return current

    def apply(self, tasks, observed_ns=None, parallel=None):
        ids = [task["id"] for task in tasks]
        now = time.time_ns() if observed_ns is None else observed_ns
        if parallel is not None:
            self.parallel = parallel
        try:
            self.seats = self._shared(ids, now, parallel)
        except (OSError, sqlite3.Error):
            # A read-only, missing or busy cache must not hide live work.
            self.seats = _assign(ids, self.seats, now)
        for task in tasks:
            seat = self.seats[task["id"]]
            task.update(slot=seat.slot, color=seat.color)
