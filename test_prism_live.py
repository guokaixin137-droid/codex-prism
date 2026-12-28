import unittest
from unittest.mock import Mock, patch

from prism_live import HomeFeed, _snapshot


class PreviewTests(unittest.TestCase):
    def test_beacon_matches_first_waiting_slot_even_off_first_page(self):
        rows = [{"state": "working"}] * 8 + [
            dict(state="waiting", id="private", slot=5, color=0, title="secret"),
            dict(state="waiting", id="other", slot=7, color=3)]
        stats = {"chats": lambda: dict(ok=True, tasks=rows),
                 "tokens": lambda: dict(ok=False, loading=True)}
        self.assertEqual(_snapshot("tokens", stats),
                         dict(ok=False, loading=True, waiting=True, waitSlot=5, waitColor=0))
        rows[8]["state"] = "done"
        self.assertEqual(_snapshot("tokens", stats),
                         dict(ok=False, loading=True, waiting=True, waitSlot=7, waitColor=3))
        rows[9]["color"] = True
        self.assertEqual(_snapshot("tokens", stats), dict(ok=False, loading=True, waiting=True))

    @patch("prism_live.time.monotonic", return_value=15)
    def test_other_tabs_share_only_waiting_indicator(self, clock):
        reader = Mock()
        sample = {"ok": True, "tasks": [{"id": str(i), "state": "working"} for i in range(64)]
                  + [{"id": "private", "state": "waiting", "title": "secret"}],
                  "ended": {"other": "done"}}
        reader.snapshot.return_value = sample
        week = {"windowMinutes": 10080, "remainingPercent": 10}
        quota = {"ok": True, "windows": [{"windowMinutes": 300}, week]}
        tokens = {"ok": True, "week": [0] * 7}
        stats = {"chats": HomeFeed(reader).snapshot, "quota": lambda: quota, "tokens": lambda: tokens}
        self.assertEqual(_snapshot("quota", stats), {"ok": True, "windows": [week], "waiting": True})
        self.assertEqual(_snapshot("tokens", stats), dict(tokens, waiting=True))
        self.assertNotIn("waiting", tokens)
        home = _snapshot("chats", stats)
        self.assertEqual(home["tasks"], sample["tasks"])
        self.assertEqual(home["notice"]["outcomes"], sample["ended"])
        self.assertNotIn("waiting", home)
        reader.snapshot.assert_called_once_with("chats")

    def test_waiting_and_main_data_can_fail_independently(self):
        stats = {"chats": lambda: {"ok": True, "tasks": [{"state": "waiting"}]},
                 "quota": Mock(side_effect=OSError("private")),
                 "tokens": lambda: {"ok": False, "loading": True}}
        self.assertEqual(_snapshot("quota", stats),
                         {"ok": False, "error": "暂时无法确认状态", "waiting": True})
        self.assertEqual(_snapshot("tokens", stats), {"ok": False, "loading": True, "waiting": True})
        stats["tokens"] = lambda: None
        self.assertTrue(_snapshot("tokens", stats)["waiting"])
        stats["tokens"] = lambda: {"ok": True, "week": [0]*7}
        for chats in (Mock(side_effect=OSError("private")), lambda: {"ok": False},
                      lambda: {"ok": True, "tasks": [{"state": "working"}]}):
            stats["chats"] = chats
            self.assertEqual(_snapshot("tokens", stats),
                             {"ok": True, "week": [0]*7, "waiting": False})

    @patch("prism_live.time.monotonic")
    def test_unread_rows_are_persistent_and_reading_does_not_emit_a_result(self, clock):
        reader = Mock()
        feed = HomeFeed(reader)
        a = {"id": "a", "state": "working", "slot": 6, "color": 3}
        b = {"id": "b", "state": "working", "slot": 2, "color": 1}
        unread = dict(b, state="done", activity="done", recent=False)
        for now, tasks in [(1, [a, b]), (3, [a, unread]), (8, [unread]), (12, [])]:
            clock.return_value = now
            reader.snapshot.return_value = {"ok": True, "tasks": tasks, "ended": {}}
            sample = feed.snapshot()
            self.assertEqual(sample["tasks"], tasks)
            self.assertNotIn("notice", sample)
            self.assertFalse(_snapshot("tokens", {"tokens": lambda: {"ok": True},
                                                  "chats": feed.snapshot})["waiting"])

    @patch("prism_live.time.monotonic")
    def test_viewers_share_one_observation_and_a_single_event(self, clock):
        reader = Mock()
        feed = HomeFeed(reader)
        idle = {"ok": True, "tasks": [], "ended": {}}
        reader.snapshot.side_effect = [dict(idle, ended={"x": "done"}), idle, idle]
        clock.return_value = 15
        first = feed.snapshot()["notice"]
        clock.return_value = 15.4
        again = feed.snapshot()["notice"]
        self.assertEqual(reader.snapshot.call_count, 1)
        self.assertEqual(first["sequence"], again["sequence"])
        self.assertLess(again["remainingMs"], first["remainingMs"])
        clock.return_value = 17
        self.assertEqual(feed.snapshot()["notice"]["sequence"], first["sequence"])
        clock.return_value = 19
        self.assertNotIn("notice", feed.snapshot())

    @patch("prism_live.time.monotonic")
    def test_new_task_dismisses_result_and_cancellation_is_quiet(self, clock):
        reader = Mock()
        feed = HomeFeed(reader)
        reader.snapshot.side_effect = [
            {"ok": True, "tasks": [], "ended": {"x": "error"}},
            {"ok": True, "tasks": [{"id": "y"}]},
            {"ok": True, "tasks": [], "ended": {"y": "stopped"}},
        ]
        clock.return_value = 100
        self.assertEqual(feed.snapshot()["notice"]["outcomes"], {"x": "error"})
        for now in (101, 102):
            clock.return_value = now
            self.assertNotIn("notice", feed.snapshot())
