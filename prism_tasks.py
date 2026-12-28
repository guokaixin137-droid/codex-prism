"""Read-only Codex lifecycle data for the prism. No host service or device."""

import contextlib
import hashlib
import os
from pathlib import Path
import sqlite3
import sys
import threading
import time

from prism_requests import RequestActivity
from prism_slots import ChatSlots
from prism_rollouts import Lifecycle, resolve_rollout, open_rollout


ACTIVE = {"working", "waiting"}
TERMINAL = {"done", "error", "stopped"}
CHAT_WINDOW_HOURS = 24


def _opaque(thread):
    return hashlib.sha256(("prism-v1:" + thread).encode()).hexdigest()[:20]


class PrismTasks:
    """Keep a single instance across polls to reuse lifecycle cursors.

    children: direct child agents of this conversation, excluding the parent.
    chats: top-level conversations with activity in the last 24 hours. No
    artificial three-row limit. Only a positive lifecycle event means active.
    """

    def __init__(self, root=None, parent_id=None):
        self.root = Path(root or os.environ.get("CODEX_HOME") or Path.home() / ".codex").expanduser().resolve()
        self.db = self.root / "state_5.sqlite"
        self.roots = (self.root / "sessions", self.root / "archived_sessions")
        self.parent_id = parent_id or os.environ.get("CODEX_THREAD_ID")
        self.reader = Lifecycle()
        self.previous = {}
        self.activity = {}
        self.display = {}
        self.chat_turns = {}
        if sys.platform == "darwin":
            cache = Path.home() / "Library/Caches/CodexPrism"
        else:
            cache = Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache") / "codex-prism"
        if self.root != (Path.home() / ".codex").resolve():
            cache = self.root / ".prism-cache"
        self.slots = ChatSlots(cache)
        self.receipts = None
        self.ended_sequence = 0
        self.checked_at = None
        self.lock = threading.Lock()

    def _rows(self, scope):
        if self.db.is_symlink() or not self.db.is_file():
            raise OSError("Codex thread index unavailable")
        with contextlib.closing(sqlite3.connect(
            self.db.as_uri() + "?mode=ro", uri=True, timeout=1
        )) as db:
            db.execute("PRAGMA query_only = ON")
            columns = {r[1] for r in db.execute("PRAGMA table_info(threads)")}
            filters = []
            if "archived" in columns:
                filters.append("archived=0")
            if "thread_source" in columns:
                filters.append("COALESCE(thread_source,'') != 'guardian_review'")
            order = "created_at, id" if "created_at" in columns else "id"
            if scope == "children":
                # The edge stays open after an agent completes. Fetch lifecycle
                # data for each child before deciding if it is still active.
                visible = " AND ".join(filters) or "1"
                rows = db.execute(f"""
                    SELECT id, rollout_path, NULL FROM threads
                    WHERE id = ? OR (
                        {visible}
                        AND id IN (
                            SELECT child_thread_id FROM thread_spawn_edges
                            WHERE parent_thread_id = ? AND status = 'open'
                        )
                    )
                    ORDER BY {order}
                """, (self.parent_id, self.parent_id)).fetchall()
                if not any(row[0] == self.parent_id for row in rows):
                    return None
                return rows
            # Keep only top-level user conversations. Deliberately never
            # retrieve titles, messages, previews, accounts, or project paths.
            cutoff = int((time.time() - CHAT_WINDOW_HOURS * 3600) * 1000)
            if "agent_path" in columns:
                filters.append("COALESCE(agent_path,'') IN ('','/root')")
            if "source" in columns:
                filters.extend(("COALESCE(source,'') NOT LIKE '%subagent%'",
                                "COALESCE(source,'') NOT LIKE '%sub_agent%'"))
            if "thread_source" in columns:
                filters.append("COALESCE(thread_source,'') != 'subagent'")
            if "attached_thread_parent_id" in columns:
                filters.append("COALESCE(attached_thread_parent_id,'') = ''")
            # Some child records were created without a source tag. They
            # remain linked to their parent, even after the edge closes.
            if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='thread_spawn_edges'").fetchone():
                filters.append("""NOT EXISTS (SELECT 1 FROM thread_spawn_edges e
                               WHERE e.child_thread_id=threads.id AND e.parent_thread_id!=threads.id)""")
            times = [f"COALESCE({c},0)" for c in ("recency_at_ms", "updated_at_ms") if c in columns]
            if "updated_at" in columns:
                times.append("COALESCE(updated_at*1000,0)")
            if not times:
                raise sqlite3.DatabaseError("Missing Codex thread timestamps")
            recent = "MAX(" + ",".join(times + ["0"]) + ") >= ?"
            self.receipts = None
            join = extra = ""
            receipt_cols = {r[1] for r in db.execute("PRAGMA table_info(thread_read_receipts)")}
            if {"thread_id", "last_published_turn", "first_unread_turn"} <= receipt_cols:
                self.receipts = {}
                join = " LEFT JOIN thread_read_receipts AS r ON r.thread_id=threads.id"
                extra = ",r.last_published_turn,r.first_unread_turn IS NOT NULL"
                tracked = self.slots.load_parallel()
                if tracked:
                    # Keep an existing node across midnight and the 24 h cutoff.
                    # Do not pull unrelated historic unread threads into Home.
                    db.create_function("tracked", 1, lambda k: int(_opaque(k) in tracked))
                    recent = "(" + recent + " OR tracked(threads.id))"
            filters.append(recent)
            created = "created_at" if "created_at" in columns else "NULL"
            rows = db.execute(f"SELECT id, rollout_path, {created}{extra} FROM threads{join} WHERE "
                              + " AND ".join(filters) + " ORDER BY " + order, (cutoff,)).fetchall()
            if self.receipts is not None:
                self.receipts = {r[0]: r[3:] for r in rows}
            return [r[:3] for r in rows]

    def _state(self, thread, filename, seen):
        path = None
        try:
            path = resolve_rollout(filename, self.roots)
            if not path:
                return "unknown", None
            seen.add(path)
            return self.reader.state(path, thread), path
        except (OSError, ValueError, TypeError, AttributeError, RuntimeError):
            self.reader.cursors.pop(path, None)
            return "unknown", None

    def _activity(self, key, path, state, chats):
        try:
            if path:
                tracker = self.activity.get(key)
                if tracker is None:
                    tracker = self.activity[key] = RequestActivity(open_rollout)
                result = tracker.read(path, key, self.reader.cursors.get(path))
                if state == "waiting" or result[0] == "waiting":
                    return "waiting", False
                # An enclosing generic call can outlive or overlap its command.
                if chats:
                    for action in reversed(tracker.pending.values()):
                        if action in ("coding", "testing"):
                            return action, False
                return result
        except (OSError, ValueError, TypeError, RuntimeError):
            self.activity.pop(key, None)
        # Activity detail is optional. A missing record must never hide a live task.
        return state, False

    def _display(self, key, turn, action, recent):
        """Hold an isolated low-specificity observation for one more sample."""
        if action not in ("thinking", "coding", "testing", "waiting"):
            action = "working"
        previous = self.display.get(key)
        if previous and previous[0] == turn and action in ("thinking", "working"):
            _, shown, candidate = previous
            if shown not in (action, "waiting") and candidate is None:
                self.display[key] = turn, shown, action
                return shown, True
        self.display[key] = turn, action, None
        return action, recent

    def _new_terminal(self, key, created, cursor):
        """A complete turn can fit between polls. Ignore the initial backlog."""
        if self.checked_at is None or not cursor or not cursor[5]:
            return False
        inode, end, modified = cursor[:3]
        previous = self.chat_turns.get(key)
        if previous:
            return (inode == previous[0] and end > previous[1]
                    and cursor[5] != previous[2])
        # Newly created top-level chat, not an old thread reappearing in
        # the index. created_at uses seconds, the file stamp nanoseconds.
        return (key not in self.chat_turns and isinstance(created, (int, float))
                and created >= self.checked_at // 1_000_000_000
                and modified >= self.checked_at)

    def snapshot(self, scope="children"):
        if scope not in ("children", "chats"):
            return {"ok": False, "error": "请选择当前子任务或并行会话"}
        with self.lock:
            checked_at = time.time_ns()
            try:
                rows = self._rows(scope)
            except (sqlite3.Error, OSError):
                return {"ok": False, "error": "暂时无法读取本机 Codex 索引"}
            if rows is None:
                return {"ok": False, "error": "索引中未找到当前主对话"}
            parent = "unknown"
            tasks, ended, seen = [], {}, set()
            chats = scope == "chats"
            turns, tracked, live = {}, {}, {}
            receipts = self.receipts if chats else None
            active_before = self.previous.get(scope, {})
            active_now = {}
            observed = set()
            unknown = 0
            for key, filename, created in rows:
                state, path = self._state(key, filename, seen)
                if state in ACTIVE:
                    observed.add(key)
                    action, recent = self._activity(key, path, state, chats)
                    if action == "waiting":
                        state = "waiting"
                if key == self.parent_id:
                    parent = state
                    if scope == "children":
                        continue
                identifier = _opaque(key)
                cursor = self.reader.cursors.get(path)
                turn = cursor[5] if cursor else None
                if chats:
                    turns[key] = (cursor[0], cursor[1], turn) if cursor and state != "unknown" else None
                prior = self.slots.parallel.get(identifier) if receipts is not None else None
                turn_key = _opaque("turn:" + turn) if receipts is not None and isinstance(turn, str) and turn else None
                if prior:
                    published, unread = receipts[key]
                    # Completion comes from the lifecycle. A read receipt only
                    # releases the check when it covers this exact turn.
                    completed = state == "done" and turn_key == prior[0]
                    unavailable = state == "unknown" and prior[1]
                    published_key = _opaque("turn:" + published) if published else None
                    still_pending = published_key != prior[0] or unread
                    if (completed or unavailable) and still_pending:
                        tracked[identifier] = (prior[0], True)
                        tasks.append({"id": identifier, "state": "done", "activity": "done",
                                      "recent": False})
                        continue
                    # A missing rollout can race publication of the receipt.
                    # Keep the turn eligible, but wait for a real completion.
                    if state == "unknown" and still_pending:
                        tracked[identifier] = prior
                if state in ACTIVE:
                    if chats:
                        action, recent = self._display(key, turn, action, recent)
                    tasks.append({"id": identifier, "state": state, "activity": action,
                                  "recent": recent})
                    active_now[identifier] = (key, filename)
                    if turn_key:
                        live[identifier] = (turn_key, False)
                        # This turn may outlive every peer that started with it.
                        if prior and turn_key == prior[0]:
                            tracked[identifier] = live[identifier]
                elif state in TERMINAL:
                    if identifier in active_before or (chats and self._new_terminal(key, created, cursor)):
                        ended[identifier] = state
                else:
                    unknown += 1
            # An edge can close or the thread can be archived between polls.
            # Only a recorded terminal event can produce a completion notice.
            indexed = {row[0] for row in rows}
            for identifier, (key, filename) in active_before.items():
                if key not in indexed:
                    final, _ = self._state(key, filename, seen)
                    if final in TERMINAL:
                        ended[identifier] = final
            self.previous[scope] = active_now
            if chats:
                # An old unread mark alone cannot make a new solo turn parallel.
                if len(active_now) > 1:
                    tracked.update(live)
                self.slots.apply(tasks, checked_at, tracked if receipts is not None else None)
                self.chat_turns, self.checked_at = turns, checked_at
                self.display = {k: self.display[k] for k, _ in active_now.values()}
                if ended:
                    self.ended_sequence += 1
            self.activity = {key: self.activity[key] for key in observed if key in self.activity}
            self.reader.cursors = {p: c for p, c in self.reader.cursors.items() if p in seen}
            if chats and unknown and unknown==len(rows) and not ended:
                return {"ok": False, "tasks": [], "ended": {}, "unknown": unknown,
                        "error": "暂时无法确认聊天状态"}
            return {"ok": True, "tasks": tasks, "parent": parent,
                    "unknown": unknown, "ended": ended, "ended_sequence": self.ended_sequence}
