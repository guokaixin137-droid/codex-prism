"""Read local Codex rollouts. Keep lifecycle metadata only, never prompt text."""
from contextlib import contextmanager
from io import BufferedReader
import json
from pathlib import Path
from typing import NamedTuple, Optional

from prism_activity import MAX_TAIL
from prism_local import WINDOWS, disk_path, file_id, is_link, windows_log_name

_FOLDERS = ("sessions", "archived_sessions")
_STARTS = {"task_started", "turn_started"}
_ENDS = {
    "task_complete": "done", "task_completed": "done", "turn_completed": "done",
    "turn_complete": "done", "task_failed": "error", "turn_failed": "error",
    "error": "error", "turn_aborted": "stopped", "task_aborted": "stopped",
    "turn_cancelled": "stopped", "task_cancelled": "stopped",
}


def resolve_rollout(filename, roots):
    """Validate a thread-index path against the two Codex session directories.

    Accept absolute paths, paths relative to CODEX_HOME or a session directory,
    and compressed replacements for indexed JSONL files. Never search elsewhere.
    """
    if not isinstance(filename, (str, Path)) or not filename:
        return None
    if WINDOWS:
        filename = windows_log_name(filename)
        if not filename:
            return None
    path = Path(filename)
    if ".." in path.parts or path.suffix not in (".jsonl", ".zst"):
        return None
    if path.is_absolute() and not WINDOWS:
        # Normalize OS aliases such as /var -> /private/var, leaving the
        # session directory and its contents untrusted until checked below.
        for parent in path.parents:
            if parent.name in _FOLDERS:
                try:
                    path = parent.parent.resolve() / path.relative_to(parent.parent)
                except (OSError, RuntimeError, ValueError):
                    return None
                break
    for directory in roots:
        directory = Path(directory)
        if directory.name not in _FOLDERS or is_link(directory):
            continue
        if WINDOWS:
            directory = Path(windows_log_name(directory))
        else:
            directory = directory.resolve()
        if path.is_absolute():
            if not path.is_relative_to(directory):
                continue
            candidate = path
        elif path.parts[0] in _FOLDERS:
            if path.parts[0] != directory.name:
                continue
            candidate = directory.parent / path
        else:
            candidate = directory / path
        choices = [candidate]
        if candidate.suffix == ".jsonl":
            choices.append(candidate.with_suffix(".jsonl.zst"))
        for choice in choices:
            # Reject both linked files and intermediate directory links.
            try:
                if WINDOWS:
                    # Check parents before resolving to avoid following a junction.
                    relative = choice.relative_to(directory)
                    if any(is_link(disk_path(directory / item))
                           for item in (*reversed(relative.parents), relative)):
                        continue
                    choice = disk_path(choice)
                if choice.resolve(strict=True) == choice and choice.is_file():
                    return choice
            except (OSError, RuntimeError, ValueError):
                continue
    return None


@contextmanager
def open_rollout(path):
    """Yield a binary stream for an already validated path. JSONL is seekable."""
    path = Path(path)
    if path.suffix != ".zst":
        with path.open("rb") as stream:
            yield stream
        return
    try:
        from compression import zstd
    except ImportError:
        try:
            import zstandard
        except ImportError as exc:
            raise OSError("Install zstandard to read compressed Codex logs") from exc
        try:
            with path.open("rb") as data:
                raw = zstandard.ZstdDecompressor().stream_reader(data, read_across_frames=True)
                with BufferedReader(raw) as stream:
                    yield stream
        except zstandard.ZstdError as exc:
            raise OSError("Unreadable compressed Codex log") from exc
    else:
        try:
            with zstd.open(path, "rb") as stream:
                yield stream
        except (EOFError, zstd.ZstdError) as exc:
            raise OSError("Unreadable compressed Codex log") from exc


class _Cursor(NamedTuple):
    inode: object
    end: int                # Last complete record, never a partial append.
    modified: int
    state: str
    seen: set
    turn: Optional[str]
    size: int
    thread: str


def _advance(state, turn, seen, thread, line):
    if b'"event_msg"' not in line:
        return state, turn
    try:
        event = json.loads(line)
    except (ValueError, RecursionError):
        return state, turn
    if not isinstance(event, dict) or event.get("type") != "event_msg":
        return state, turn
    data = event.get("payload")
    if not isinstance(data, dict) or (data.get("thread_id") or event.get("thread_id")) not in (thread, None):
        return state, turn
    kind = data.get("type")
    target = data.get("turn_id") or event.get("turn_id") or None
    if not isinstance(kind, str) or (target is not None and not isinstance(target, str)):
        return state, turn
    if kind in _STARTS:
        # A late copy of an old started event must not resurrect a closed turn.
        if target:
            if target in seen:
                return state, turn
            seen.add(target)
        return "working", target
    if kind not in _ENDS or (turn and target and target != turn):
        return state, turn
    if kind == "error" and data.get("will_retry"):
        return state, turn
    status = str(data.get("status", "")).lower()
    outcome = _ENDS[kind]
    if status in ("failed", "error"):
        outcome = "error"
    elif status in ("interrupted", "aborted", "canceled", "cancelled", "stopped"):
        outcome = "stopped"
    if target:
        seen.add(target)
    return outcome, turn or target


class Lifecycle:
    """Incremental, per-file task state. RequestActivity handles pending questions."""

    def __init__(self):
        self.cursors = {}

    def state(self, path, thread):
        stat = path.stat()
        inode, size, mtime = file_id(stat), stat.st_size, stat.st_mtime_ns
        previous = self.cursors.get(path)
        same = previous and previous.thread == thread and previous.inode == inode
        if same and previous.size == size and previous.modified == mtime:
            return previous.state
        compressed = path.suffix == ".zst"
        state, turn, seen, end = "unknown", None, set(), 0
        if same and not compressed and previous.size < size:
            state, turn, seen, end = previous.state, previous.turn, previous.seen, previous.end

        with open_rollout(path) as stream:
            if end:
                stream.seek(end)
            # Hold the upper bound at the initial stat, even if Codex is writing.
            offset = end
            oversized = False
            while compressed or offset < size:
                line = stream.readline(MAX_TAIL if compressed else min(size - offset, MAX_TAIL))
                if not line:
                    break
                offset += len(line)
                if not line.endswith(b"\n"):
                    oversized = True
                    continue
                end = offset
                if oversized:
                    oversized = False
                    continue
                state, turn = _advance(state, turn, seen, thread, line)
        self.cursors[path] = _Cursor(inode, end, mtime, state, seen, turn, size, thread)
        return state
