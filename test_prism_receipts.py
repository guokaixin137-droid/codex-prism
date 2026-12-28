"""Parallel completion and read receipts, using only synthetic Codex data."""
import json
from pathlib import Path
import subprocess
import sys
import time
import unittest

import test_prism_tasks
from prism_tasks import PrismTasks, _opaque


class ReceiptTests(unittest.TestCase):
    def setUp(self):
        # Reuse the isolated thread index and rollout helpers, not its tests.
        fixture = test_prism_tasks.TaskTests()
        self.addCleanup(fixture.doCleanups)
        fixture.setUp()
        self.root, self.db, self.reader = fixture.root, fixture.db, fixture.reader
        self.event = fixture.event
        self.add = fixture.add
        self.revision = 0
        self.db.executescript("""
            CREATE TABLE thread_read_receipts (
                thread_id TEXT PRIMARY KEY NOT NULL,
                first_unread_turn TEXT,
                revision TEXT NOT NULL,
                last_published_turn TEXT
            );
        """)

    def receipt(self, key, first_unread, published="first"):
        self.revision += 1
        self.db.execute("INSERT OR REPLACE INTO thread_read_receipts VALUES (?,?,?,?)",
                        (key, first_unread, str(self.revision), published))
        self.db.commit()

    def poll(self, reader=None):
        frame = (reader or self.reader).snapshot("chats")
        self.assertTrue(frame["ok"], frame)
        return frame

    def other_process(self):
        raw = subprocess.check_output([
            sys.executable, "-B", "-c",
            "import json,sys; from prism_tasks import PrismTasks; "
            "print(json.dumps(PrismTasks(root=sys.argv[1],parent_id='parent').snapshot('chats')))",
            str(self.root)], cwd=Path(__file__).parent, timeout=10)
        frame = json.loads(raw)
        self.assertTrue(frame["ok"], frame)
        return frame

    def group(self, *others):
        for key in others:
            self.add(key, parent=None)
        tasks = self.poll()["tasks"]
        self.assertEqual(len(tasks), 1 + len(others))
        return tasks

    def check(self, frame, before, done=(), removed=()):
        held = {_opaque(name) for name in done}
        gone = {_opaque(name) for name in removed}
        def layout(tasks):
            return [(t["id"], t["slot"], t["color"]) for t in tasks]
        self.assertEqual(layout(frame["tasks"]), layout([t for t in before if t["id"] not in gone]))
        self.assertEqual(frame["ended"], {})
        self.assertEqual({t["id"] for t in frame["tasks"] if t["state"] == "done"}, held)
        for task in frame["tasks"]:
            if task["id"] in held:
                self.assertEqual(task["activity"], "done")
                self.assertIs(task["recent"], False)
            else:
                self.assertIn(task["state"], ("working", "waiting"))

    def test_two_chats_release_only_on_matching_read(self):
        before = self.group("peer")
        self.event("parent", "task_complete", turn_id="first")
        # An earlier unread turn is a lower bound, not an exact match.
        self.receipt("parent", "older")
        self.check(self.poll(), before, done=["parent"])
        self.receipt("peer", None)
        self.check(self.poll(), before, done=["parent"])
        self.receipt("parent", None)
        for _ in range(2):
            self.check(self.poll(), before, removed=["parent"])

    def test_three_chats_keep_slots_and_waiting_until_read(self):
        before = self.group("one", "two")
        self.event("parent", "exec_approval_request", call_id="approval")
        self.event("one", "turn_completed", turn_id="first")
        self.receipt("one", "first")
        frame = self.poll()
        self.check(frame, before, done=["one"])
        self.assertEqual(sum(t["state"] == "waiting" for t in frame["tasks"]), 1)
        self.receipt("one", None)
        self.check(self.poll(), before, removed=["one"])

    def test_missing_or_stale_read_cannot_clear_new_completion(self):
        before = self.group("peer")
        self.event("peer", "task_completed", turn_id="first")
        self.check(self.poll(), before, done=["peer"])
        for published in (None, "older"):
            self.receipt("peer", None, published)
            self.check(self.poll(), before, done=["peer"])
        self.receipt("peer", "first")
        self.check(self.poll(), before, done=["peer"])
        self.receipt("peer", None)
        self.check(self.poll(), before, removed=["peer"])

    def test_last_unread_checkmark_survives_restart_and_other_process(self):
        before = self.group("peer")
        for key in ("parent", "peer"):
            self.event(key, "task_complete", turn_id="first")
            self.receipt(key, "first")
        self.check(self.poll(), before, done=["parent", "peer"])
        self.check(self.other_process(), before, done=["parent", "peer"])
        self.receipt("parent", None)
        self.check(self.other_process(), before, done=["peer"], removed=["parent"])
        self.check(self.poll(), before, done=["peer"], removed=["parent"])
        restarted = PrismTasks(root=self.root, parent_id="parent")
        self.check(self.poll(restarted), before, done=["peer"], removed=["parent"])
        self.receipt("peer", None)
        for frame in (self.poll(restarted), self.poll(), self.other_process()):
            self.check(frame, before, removed=["parent", "peer"])

    def test_first_reader_after_parallel_finish_can_be_another_process(self):
        before = self.group("peer")
        self.event("peer", "task_complete", turn_id="first")
        self.receipt("peer", "first")
        self.check(self.other_process(), before, done=["peer"])
        self.check(self.poll(), before, done=["peer"])
        self.receipt("peer", None)
        self.check(self.other_process(), before, removed=["peer"])
        self.check(self.poll(), before, removed=["peer"])

    def test_log_rotation_waits_for_explicit_completion_then_holds(self):
        before = self.group("peer")
        self.event("peer", "task_complete", turn_id="first")
        self.receipt("peer", "first")
        path = self.root / "sessions" / "peer.jsonl"
        temporary = path.rename(path.with_suffix(".moving"))
        frame = self.poll()
        self.assertEqual(frame["unknown"], 1)
        self.check(frame, before, removed=["peer"])
        temporary.rename(path)
        self.check(self.other_process(), before, done=["peer"])
        self.check(self.poll(), before, done=["peer"])
        path.rename(temporary)
        self.check(self.poll(), before, done=["peer"])
        self.receipt("peer", None)
        self.check(self.poll(), before, removed=["peer"])

    def test_same_synthetic_ids_in_another_profile_cannot_import_checks(self):
        before = self.group("peer")
        self.event("peer", "task_complete", turn_id="first")
        self.receipt("peer", "first")
        self.check(self.poll(), before, done=["peer"])
        other = ReceiptTests()
        self.addCleanup(other.doCleanups)
        other.setUp()
        other.add("peer", parent=None)
        other.event("peer", "task_complete", turn_id="first")
        other.receipt("peer", "first")
        self.assertEqual([t["id"] for t in other.poll()["tasks"]], [_opaque("parent")])
        self.check(self.poll(), before, done=["peer"])

    def test_new_turn_supersedes_unread_mark_in_place(self):
        before = self.group("peer")
        self.event("peer", "task_complete", turn_id="first")
        self.receipt("peer", "first")
        self.check(self.poll(), before, done=["peer"])
        self.event("peer", "turn_started", turn_id="next")
        self.event("peer", "exec_command_begin", command="pytest", call_id="tests", turn_id="next")
        frame = self.poll()
        self.check(frame, before)
        task = next(t for t in frame["tasks"] if t["id"] == _opaque("peer"))
        self.assertEqual(task["activity"], "testing")
        self.receipt("peer", None, "first")
        self.event("peer", "task_complete", turn_id="next")
        self.check(self.poll(), before, done=["peer"])
        self.receipt("peer", None, "next")
        self.check(self.poll(), before, removed=["peer"])

    def test_new_solo_turn_does_not_inherit_previous_group(self):
        before = self.group("peer")
        self.event("peer", "task_complete", turn_id="first")
        self.receipt("peer", "first")
        self.check(self.poll(), before, done=["peer"])
        self.receipt("peer", None)
        self.check(self.poll(), before, removed=["peer"])
        self.event("parent", "task_complete", turn_id="first")
        self.event("parent", "turn_started", turn_id="solo")
        self.check(self.poll(), before, removed=["peer"])
        self.event("parent", "task_complete", turn_id="solo")
        self.receipt("parent", "solo", "solo")
        frame = self.poll()
        self.assertEqual(frame["tasks"], [])
        self.assertEqual(frame["ended"], {_opaque("parent"): "done"})
        self.assertEqual(self.poll()["ended"], {})

    def test_remaining_parallel_turn_still_qualifies_after_peer_read(self):
        before = self.group("peer")
        self.event("peer", "task_complete", turn_id="first")
        self.receipt("peer", "first")
        self.check(self.poll(), before, done=["peer"])
        self.receipt("peer", None)
        self.check(self.poll(), before, removed=["peer"])
        self.check(self.other_process(), before, removed=["peer"])
        self.event("parent", "turn_completed", turn_id="first")
        self.receipt("parent", "first")
        self.check(self.other_process(), before, done=["parent"], removed=["peer"])
        self.check(self.poll(), before, done=["parent"], removed=["peer"])
        self.receipt("parent", None)
        self.check(self.poll(), before, removed=["parent", "peer"])

    def test_unread_mark_alone_does_not_turn_new_solo_work_into_parallel(self):
        before = self.group("peer")
        self.event("peer", "task_complete", turn_id="first")
        self.receipt("peer", "first")
        self.event("parent", "turn_aborted", turn_id="first")
        self.assertEqual(self.poll()["ended"], {_opaque("parent"): "stopped"})
        self.check(self.poll(), before, done=["peer"], removed=["parent"])
        self.event("parent", "turn_started", turn_id="independent")
        self.check(self.poll(), before, done=["peer"])
        self.event("parent", "turn_completed", turn_id="independent")
        self.receipt("parent", "independent", "independent")
        self.assertEqual(self.poll()["ended"], {_opaque("parent"): "done"})
        self.check(self.poll(), before, done=["peer"], removed=["parent"])

    def test_cold_history_and_solo_unread_do_not_create_nodes(self):
        self.add("historical", parent=None, age=300)
        self.event("historical", "task_complete", turn_id="first")
        self.receipt("historical", "first")
        self.assertEqual([t["id"] for t in self.poll()["tasks"]], [_opaque("parent")])
        self.event("parent", "task_complete", turn_id="first")
        self.receipt("parent", "first")
        frame = self.poll()
        self.assertEqual(frame["tasks"], [])
        self.assertEqual(frame["ended"], {_opaque("parent"): "done"})
        self.check(self.other_process(), [])

    def test_failed_and_cancelled_peers_never_linger(self):
        before = self.group("failure", "cancel")
        self.event("failure", "turn_completed", status="failed", turn_id="first")
        self.event("cancel", "turn_aborted", turn_id="first")
        for key in ("failure", "cancel"):
            self.receipt(key, "first")
        frame = self.poll()
        self.assertEqual([t["id"] for t in frame["tasks"]], [_opaque("parent")])
        self.assertEqual(frame["ended"], {_opaque("failure"): "error", _opaque("cancel"): "stopped"})
        self.check(self.poll(), before, removed=["failure", "cancel"])

    def test_already_read_at_completion_is_not_held(self):
        before = self.group("peer")
        self.event("peer", "task_complete", turn_id="first")
        self.receipt("peer", None)
        frame = self.poll()
        self.assertEqual([t["id"] for t in frame["tasks"]], [_opaque("parent")])
        self.assertIn(frame["ended"], ({}, {_opaque("peer"): "done"}))
        self.check(self.poll(), before, removed=["peer"])

    def test_held_chat_survives_24_hour_cutoff_but_releases_on_read(self):
        before = self.group("peer")
        self.event("peer", "task_complete", turn_id="first")
        self.receipt("peer", "first")
        self.check(self.poll(), before, done=["peer"])
        old = int(time.time()) - 25*3600
        self.db.execute("""UPDATE threads SET updated_at=?, updated_at_ms=?, recency_at_ms=?
                           WHERE id='peer'""", (old, old*1000, old*1000))
        self.db.commit()
        self.check(self.poll(), before, done=["peer"])
        self.check(self.other_process(), before, done=["peer"])
        self.receipt("peer", None)
        self.check(self.poll(), before, removed=["peer"])

    def test_without_receipts_table_legacy_one_shot_result(self):
        self.db.execute("DROP TABLE thread_read_receipts")
        self.db.commit()
        before = self.group("peer")
        self.event("peer", "task_complete", turn_id="first")
        frame = self.poll()
        self.assertEqual([t["id"] for t in frame["tasks"]], [_opaque("parent")])
        self.assertEqual(frame["ended"], {_opaque("peer"): "done"})
        self.check(self.poll(), before, removed=["peer"])


if __name__ == "__main__":
    unittest.main()
