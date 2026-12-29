"""Synthetic USB events in a disposable profile. No user data or devices."""
from contextlib import nullcontext
from datetime import datetime, timezone
import errno
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

import prism_bridge as bridge
import prism_diagnostics as diag


class SyncLogTests(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.object(Path, "home", return_value=self.home))
        self.path = self.home / ".codex-prism/logs/sync.jsonl"
        self.archive = self.path.with_suffix(".jsonl.1")
        self.ns = 1_700_000_000_000_000_000
        self.wall = self.ns
        self.enterContext(patch.object(diag, "_clock", side_effect=lambda: (self.ns, self.wall)))
        self.log = diag.SyncDiagnostics()

    def advance(self, ms, sleep=False):
        if not sleep:
            self.ns += ms * 1_000_000
        self.wall += ms * 1_000_000

    def rows(self):
        return [json.loads(line) for line in self.path.read_bytes().splitlines()]

    def test_healthy_polls_create_nothing_and_gaps_preserve_phase(self):
        for _ in range(10):
            self.log.start("ready")
            self.advance(2_000)
            self.log.acked()
        self.assertFalse(self.path.parent.exists())
        self.log.start("collect")
        self.advance(15_000)
        self.log.start("send")
        self.log.start("ack")
        self.log.acked()
        self.log.start("ready")
        self.advance(16_000, sleep=True)
        self.log.start("collect")
        self.log.acked()
        self.log.start("ack")
        self.advance(14_999)
        self.log.acked()
        self.log.start("ready")
        self.advance(10_000)
        self.log.start("ack")
        self.advance(5_000)
        self.log.acked()
        self.assertEqual([(r["stage"], r["reason"], r["gap_ms"]) for r in self.rows()], [
            ("collect", "long_step", 15000), ("ready", "long_step", 16000), ("ack", "late_ack", 15000)])

    def test_repeat_throttle_recovery_and_private_files(self):
        for _ in range(21):
            self.log.start("discover")
            self.log.failed(diag.LinkError("no_device", "sensitive"))
            self.advance(3_000)
        self.log.start("open")
        self.log.failed(PermissionError("sensitive"))
        self.log.start("ack")
        self.log.acked()
        self.log.acked()
        self.log.start("open")
        self.log.failed(PermissionError("sensitive"))
        self.assertEqual([(r["event"], r["reason"], r["failures"]) for r in self.rows()], [
            ("error", "no_device", 1), ("error", "no_device", 21), ("error", "access_denied", 22),
            ("recovered", "ack", 22), ("error", "access_denied", 1)])
        self.assertEqual(self.rows()[3]["gap_ms"], 63_000)
        self.assertEqual(datetime.fromisoformat(self.rows()[0]["utc"]).tzinfo, timezone.utc)
        self.assertNotIn(b"sensitive", self.path.read_bytes())
        diag.check_private_file(self.path)
        if os.name != "nt":
            self.assertEqual(self.path.stat().st_mode & 0o777, 0o600)
            self.assertEqual(self.path.parent.stat().st_mode & 0o777, 0o700)

    def test_unrecognized_values_and_localized_messages_are_never_serialized(self):
        self.log.start("sensitive-name")
        self.log.failed(diag.LinkError("sensitive-category", "sensitive-message"))
        self.assertNotIn(b"sensitive", self.path.read_bytes())
        self.log.start("open")
        with patch.object(bridge.shutil, "which", return_value="lsof"), \
                patch.object(bridge.subprocess, "run", return_value=Mock(stdout=b"process-id")), \
                patch.object(bridge.sys, "platform", "darwin"), patch.dict(os.environ, CODEX_PRISM_LANG="zh"), \
                self.assertRaises(ConnectionError) as caught:
            bridge.check_port("sensitive-port")
        self.log.failed(caught.exception)
        self.assertEqual(self.rows()[-1]["reason"], "busy")
        self.assertNotIn(b"sensitive", self.path.read_bytes())

    def test_rotation_preserves_whole_lines_and_rejects_linked_files(self):
        with patch.object(diag, "MAX_BYTES", 400):
            for _ in range(18):
                self.log.start("ready")
                self.log.failed(TimeoutError())
                self.log.start("ack")
                self.log.acked()
        for path in (self.path, self.archive):
            self.assertLessEqual(path.stat().st_size, 400)
            diag.check_private_file(path)
            for row in path.read_bytes().splitlines():
                self.assertIn(json.loads(row)["event"], ("error", "recovered"))
        original = self.path.read_bytes()
        (self.home / "alias").hardlink_to(self.path)
        self.log.failed(ConnectionError())
        self.assertEqual(self.path.read_bytes(), original)

    def simulate(self, replies, devices=None):
        feed = Mock()
        feed.read.return_value = b"P8 sensitive-usage"
        with patch.object(bridge, "discover", side_effect=devices, return_value="private-port"), \
                patch.object(bridge, "serial_port", return_value=nullcontext(0)), \
                patch.object(bridge, "Feed", return_value=feed), patch.object(bridge, "send"), \
                patch.object(bridge, "wait_line", side_effect=[*replies, KeyboardInterrupt]), \
                patch.object(bridge.time, "sleep"), patch("builtins.print"), self.assertRaises(KeyboardInterrupt):
            bridge.run()
        return feed

    def test_retries_and_real_ack_only_recovery(self):
        feed = self.simulate([bridge.READY8, bridge.READY8, bridge.READY8, bridge.READY8,
                              TimeoutError("sensitive-error"), bridge.READY8, TimeoutError("sensitive-ack"),
                              bridge.READY8, OSError(errno.EIO, "sensitive-unplug"),
                              bridge.READY8, bridge.ACK8])
        self.assertEqual(feed.reset_link.call_count, 4)
        feed.ack.assert_called_once()
        self.assertEqual([(r["stage"], r["reason"], r["failures"]) for r in self.rows()], [
            ("ack", "missed_ack", 1), ("ready", "timeout", 4), ("ack", "timeout", 5),
            ("ack", "disconnected", 6), ("ack", "ack", 6)])
        self.assertNotIn(b"sensitive", self.path.read_bytes())
        self.assertNotIn(b"private-port", self.path.read_bytes())
        self.assertTrue(all(set(row) == {"utc", "event", "stage", "reason", "failures",
                                         "elapsed_ms", "gap_ms"} for row in self.rows()))

    def test_unwritable_logs_cannot_interrupt_sync(self):
        with patch.object(diag, "_append", side_effect=OSError("full")) as append:
            feed = self.simulate([bridge.READY8, bridge.ACK8], [ConnectionError(), "private-port"])
        feed.ack.assert_called_once()
        self.assertEqual(append.call_count, 2)
        self.assertFalse(self.path.exists())
