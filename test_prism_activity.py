"""Incremental activity tracking across log bursts, using synthetic JSONL."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from prism_activity import MAX_TAIL
from prism_requests import RequestActivity


class ActiveBurstTests(unittest.TestCase):
    def setUp(self):
        root = tempfile.TemporaryDirectory()
        self.addCleanup(root.cleanup)
        self.path = Path(root.name) / 'fixture.jsonl'
        self.tracker = RequestActivity(None)
        self.emit("exec_command_begin", "test1", command=["pytest"])

    def emit(self, kind, call, **extra):
        obj = dict(type="event_msg", payload=dict(type=kind, call_id=call, turn_id="t", **extra))
        with self.path.open("ab") as out:
            out.write(json.dumps(obj).encode() + b"\n")

    def burst(self):
        with self.path.open("ab") as out:
            out.write(b'{}\n' * 32)
            out.write(b'{"output":"' + b'x' * (MAX_TAIL + 1024) + b'"}\n')

    def read(self, end=None):
        size = self.path.stat().st_size
        return self.tracker.read(self.path, "chat", (17, end or size, size, "working", {}, "t"))

    def test_running_command_survives_more_than_two_megabytes(self):
        self.assertEqual(self.read(), ("testing", False))
        self.burst()
        self.assertEqual(self.read(), ("testing", False))
        self.emit("exec_command_end", "test1")
        self.assertEqual(self.read(), ("working", False))
        self.assertFalse(self.tracker.pending)

    def test_end_in_gap_and_next_begin_are_seen_once(self):
        self.read()
        self.emit("exec_command_end", "test1")
        self.emit("exec_command_begin", "test2", command=["node", "--test"])
        self.burst()
        self.emit("request_user_input", "q")
        with patch.object(self.tracker, "_track", wraps=self.tracker._track) as track:
            self.assertEqual(self.read(), ("waiting", False))
            self.assertEqual(track.call_count, 3)
        self.assertEqual(self.tracker.pending, {"test2": "testing"})
        self.emit("request_user_input_response", "q")
        self.assertEqual(self.read(), ("testing", False))

    def test_cursor_does_not_consume_concurrent_append(self):
        self.read()
        self.burst()
        boundary = self.path.stat().st_size
        self.emit("exec_command_end", "test1")
        self.assertEqual(self.read(boundary), ("testing", False))
        self.assertEqual(self.read(), ("working", False))
