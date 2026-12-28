"""Quota tests use temporary, synthetic Codex records."""
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

from prism_quota import PrismQuota


class QuotaTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.log = self.root / "sessions" / "data.jsonl"
        self.log.parent.mkdir()
        self.log.touch()
        db = sqlite3.connect(self.root / "state_5.sqlite")
        db.execute("CREATE TABLE threads (rollout_path TEXT, updated_at INTEGER)")
        db.execute("INSERT INTO threads VALUES (?,1)", (str(self.log),))
        db.commit()
        db.close()
        self.now = datetime(2026, 12, 28, tzinfo=timezone.utc)
        self.reader = PrismQuota(root=self.root)

    def append(self, seconds=0, limit_id="codex", weekly=False, remaining=61.2,
               weekly_used=70, path=None):
        limits = {
            "limit_id": limit_id,
            "test_private": "do-not-export",
            "primary": {"used_percent": 100 - remaining, "window_minutes": 300,
                        "resets_at": int(self.now.timestamp()) + 600}
        }
        if weekly:
            limits["secondary"] = {"used_percent": weekly_used, "window_minutes": 10080,
                                   "resets_at": int(self.now.timestamp()) + 6000}
        with (path or self.log).open("a") as f:
            event = {"type": "event_msg", "timestamp": (self.now+timedelta(seconds=seconds)).isoformat(),
                     "payload": {"type": "token_count", "rate_limits": limits}}
            f.write(json.dumps(event) + "\n")

    def test_available_stale_and_expiry(self):
        self.append(weekly=True)
        snapshot = self.reader.snapshot
        frame = snapshot(self.now)
        self.assertTrue(frame["ok"])
        self.assertEqual(frame["status"], "observed")
        self.assertEqual([w["remainingPercent"] for w in frame["windows"]], [61.2, 30])
        self.assertNotIn("do-not-export", json.dumps(frame))
        old = snapshot(self.now + timedelta(seconds=601))
        self.assertEqual(old["status"], "stale")
        self.assertIsNone(old["windows"][0]["remainingPercent"])
        self.assertEqual(old["windows"][0]["status"], "awaiting_reset_refresh")
        self.assertEqual(old["windows"][1]["remainingPercent"], 30)

    def test_selection_and_cache_invalidation(self):
        self.append(limit_id="other")
        self.append(seconds=300)
        self.assertEqual(self.reader.snapshot(self.now),
                         {"ok": True, "observedAt": None, "status": "unavailable", "windows": []})
        self.append(seconds=-5, remaining=4)
        self.append(seconds=-10, remaining=0)
        self.assertEqual(self.reader.snapshot(self.now)["windows"][0]["remainingPercent"], 4)
        self.append(remaining=0)
        current = self.reader.snapshot(self.now)
        self.assertEqual(len(current["windows"]), 1)
        self.assertEqual(current["windows"][0]["remainingPercent"], 0)

    def test_short_update_does_not_erase_or_refresh_week(self):
        self.append(weekly=True)
        self.append(seconds=310, remaining=4)
        snapshot = self.reader.snapshot(self.now + timedelta(seconds=310))
        self.assertEqual([w["remainingPercent"] for w in snapshot["windows"]], [4, 30])
        self.assertEqual(snapshot["observedAt"], self.now.isoformat())
        self.assertEqual(snapshot["status"], "stale")
        self.append(seconds=320, weekly=True, weekly_used=100)
        updated = self.now + timedelta(seconds=320)
        snapshot = self.reader.snapshot(updated)
        self.assertEqual(snapshot["observedAt"], updated.isoformat())
        self.assertEqual(snapshot["status"], "observed")
        self.assertEqual(snapshot["windows"][1]["remainingPercent"], 0)
        expired = self.reader.snapshot(self.now + timedelta(seconds=6000))
        self.assertIsNone(expired["windows"][1]["remainingPercent"])
        self.assertEqual(expired["windows"][1]["status"], "awaiting_reset_refresh")

    def test_week_selection_across_files_ignores_incomplete_samples(self):
        other = self.log.with_name("other.jsonl")
        db = sqlite3.connect(self.root / "state_5.sqlite")
        self.addCleanup(db.close)
        db.execute("INSERT INTO threads VALUES (?,2)", (str(other),))
        db.commit()
        self.append(weekly=True)
        self.append(seconds=20, weekly=True, weekly_used=12, path=other)
        self.append(seconds=25, weekly=True, weekly_used="bad")
        self.append(seconds=28, weekly=True, weekly_used=101)
        self.append(seconds=30, remaining=9)
        snapshot = self.reader.snapshot(self.now + timedelta(seconds=31))
        self.assertEqual([w["remainingPercent"] for w in snapshot["windows"]], [9, 88])
        self.assertEqual(snapshot["observedAt"], (self.now + timedelta(seconds=20)).isoformat())

    def test_clock_catches_up_without_a_file_change(self):
        self.append(seconds=18, weekly=True, weekly_used=55)
        self.append(seconds=8, weekly=True)
        self.assertFalse(self.reader.snapshot(self.now)["windows"])
        self.assertEqual(self.reader.snapshot(self.now + timedelta(seconds=10))
                         ["windows"][1]["remainingPercent"], 30)
        self.assertEqual(self.reader.snapshot(self.now + timedelta(seconds=20))
                         ["windows"][1]["remainingPercent"], 45)
        self.assertFalse(self.reader.snapshot(self.now)["windows"])

    @patch("prism_quota.TAIL_BYTES", 1024)
    def test_append_can_shift_weekly_observation_out_of_tail(self):
        self.append(weekly=True)
        self.assertEqual(self.reader.snapshot(self.now)["windows"][1]["remainingPercent"], 30)
        with self.log.open("a") as f:
            f.write("x" * 1600 + "\n")
        self.append(seconds=1, remaining=6)
        self.assertEqual([w["remainingPercent"] for w in self.reader.snapshot(self.now)["windows"]],
                         [6, 30])
        self.log.write_text("")
        self.append(seconds=2, remaining=1)
        self.assertEqual([w["remainingPercent"] for w in self.reader.snapshot(self.now)["windows"]],
                         [1])

    def test_safely_handles_unknown_resets_and_invalid_observations(self):
        epoch = self.now.isoformat().replace("+00:00", "Z")
        event = {"type": "event_msg", "timestamp": epoch,
                 "payload": {"type": "token_count", "rate_limits": {
                     "primary": {"window_minutes": 10080, "used_percent": 1.75}}}}
        with self.log.open("a") as f:
            f.write(json.dumps(event) + "\n")
            for value in (True, "0", 101, -1, None):
                event["payload"]["rate_limits"]["primary"]["used_percent"] = value
                f.write(json.dumps(event) + "\n")
        current = self.reader.snapshot(self.now)["windows"]
        self.assertEqual(len(current), 1)
        self.assertEqual(current[0]["remainingPercent"], 98.25)
        self.assertIsNone(current[0]["resetsAt"])
        expired = self.reader.snapshot(self.now + timedelta(days=7))["windows"]
        self.assertIsNone(expired[0]["remainingPercent"])

    def test_rejects_outside_paths_and_linked_indexes(self):
        self.append(weekly=True)
        outside = self.root / "outside.jsonl"
        self.log.rename(outside)
        try:
            self.log.symlink_to(outside)
        except OSError as exc:
            if getattr(exc, "winerror", None) == 1314:
                self.skipTest("Windows developer mode required to create symlinks")
            raise
        self.assertEqual(self.reader.snapshot(self.now)["windows"], [])
        index = self.root / "state_5.sqlite"
        other = self.root / "outside.sqlite"
        index.rename(other)
        index.symlink_to(other)
        self.assertFalse(self.reader.snapshot(self.now)["ok"])

    def test_missing_db_is_not_created(self):
        self.assertFalse(PrismQuota(self.root / "missing").snapshot()["ok"])
        self.assertFalse((self.root / "missing").exists())


if __name__ == "__main__":
    unittest.main()
