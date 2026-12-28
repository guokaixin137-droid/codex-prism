"""Independent collector checks. Every database and log is a temporary fixture."""
import json
import os
from pathlib import Path
import sqlite3
import tempfile
import time
import unittest
from unittest.mock import patch

from prism_rollouts import Lifecycle, MAX_TAIL, open_rollout, resolve_rollout
from prism_tasks import PrismTasks


def record(kind, **fields):
    payload = dict(type=kind, **fields)
    return (json.dumps(dict(type="event_msg", payload=payload)) + "\n").encode()


class RolloutTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.active = self.root / "sessions"
        self.archive = self.root / "archived_sessions"
        self.active.mkdir()
        self.path = self.active / "sample.jsonl"
        self.reader = Lifecycle()

    def resolve(self, filename):
        return resolve_rollout(filename, (self.active, self.archive))

    def test_boundaries_and_relative_names(self):
        self.path.touch()
        for value in (self.path, self.path.name, "sessions/sample.jsonl"):
            self.assertEqual(self.resolve(value), self.path)
        self.archive.mkdir()
        compressed = self.archive / "sample.jsonl.zst"
        compressed.touch()
        self.assertEqual(self.resolve("archived_sessions/sample.jsonl"), compressed)
        self.assertEqual(self.resolve(compressed), compressed)
        outside = self.root / "outside.jsonl"
        outside.touch()
        for bad in (outside, "../outside.jsonl", self.path.parent, None, b"sample.jsonl", "bad\0.jsonl"):
            self.assertIsNone(self.resolve(bad))
        for wrong in ("wrong.txt", "wrong.db"):
            (self.active / wrong).touch()
            self.assertIsNone(self.resolve(wrong))

    def test_symlinks_cannot_redirect_session_reader(self):
        outside = self.root / "external"
        outside.mkdir()
        (outside / "a.jsonl").touch()
        try:
            self.archive.symlink_to(outside, target_is_directory=True)
        except OSError as exc:
            if getattr(exc, "winerror", None) == 1314:
                self.skipTest("Windows developer mode required to create symlinks")
            raise
        self.path.symlink_to(outside / "a.jsonl")
        (self.active / "alias").symlink_to(outside, target_is_directory=True)
        for name in ("archived_sessions/a.jsonl", self.path, "sessions/alias/a.jsonl"):
            self.assertIsNone(self.resolve(name))

    def test_new_inode_rescans_and_duplicate_start_does_not_reopen(self):
        start = record("task_started", turn_id="a")
        self.path.write_bytes(start + record("task_complete", turn_id="a") + start)
        self.assertEqual(self.reader.state(self.path, "thread"), "done")
        other = self.active / "new.jsonl"
        other.write_bytes(start + record("error", will_retry=True))
        other.replace(self.path)
        self.assertEqual(self.reader.state(self.path, "thread"), "working")
        with self.path.open("ab") as out:
            out.write(record("task_complete", thread_id="another"))
            out.write(record("turn_failed", turn_id="stale"))
            out.write(record("turn_aborted", turn_id="a"))
        self.assertEqual(self.reader.state(self.path, "thread"), "stopped")

    def test_partial_oversize_and_invalid_records(self):
        start = record("turn_started", turn_id="a")
        self.path.write_bytes(start + b"{" + b"x" * MAX_TAIL)
        self.assertEqual(self.reader.state(self.path, "thread"), "working")
        self.assertEqual(self.reader.cursors[self.path].end, len(start))
        with self.path.open("ab") as out:
            out.write(record("turn_completed", turn_id="a"))
            out.write(b'{"event_msg":\x80}\n')
            out.write(record("task_failed", turn_id="a")[:-1])
        self.assertEqual(self.reader.state(self.path, "thread"), "working")
        with self.path.open("ab") as out:
            out.write(b"\n")
        self.assertEqual(self.reader.state(self.path, "thread"), "error")

    def test_archived_zstandard_framed_jsonl(self):
        try:
            from compression import zstd
            compress = zstd.compress
        except ImportError:
            try:
                import zstandard
            except ImportError:
                self.skipTest("Zstandard is optional for uncompressed logs")
            compress = zstandard.ZstdCompressor().compress
        self.archive.mkdir()
        file = self.archive / "chat.jsonl.zst"
        begin = record("turn_started", turn_id="a")
        end = record("turn_completed", turn_id="a")
        file.write_bytes(compress(begin) + compress(end))
        with open_rollout(file) as source:
            self.assertEqual(source.readline(), begin)
            self.assertEqual(source.readline(), end)
        self.assertEqual(self.reader.state(file, "thread"), "done")

    def test_configured_home_ms_only_index_and_private_output(self):
        self.path.write_bytes(record("turn_started", turn_id="private-turn"))
        db = self.root / "state_5.sqlite"
        conn = sqlite3.connect(db)
        try:
            conn.execute("CREATE TABLE threads (id TEXT,rollout_path TEXT,updated_at_ms INTEGER)")
            conn.execute("INSERT INTO threads VALUES (?,?,?)",
                         ("private-id", "sessions/sample.jsonl", time.time_ns() // 1000000))
            conn.commit()
        finally:
            conn.close()
        before = db.read_bytes()
        with patch.dict(os.environ, CODEX_HOME=str(self.root), CODEX_THREAD_ID="private-id"):
            report = PrismTasks().snapshot("chats")
        self.assertTrue(report["ok"])
        self.assertEqual(report["parent"], "working")
        self.assertEqual(len(report["tasks"]), 1)
        self.assertNotIn("private-", json.dumps(report))
        self.assertEqual(db.read_bytes(), before)
