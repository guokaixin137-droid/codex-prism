"""Exercise the local lifecycle parser only on generated data."""
import json
from pathlib import Path
import sqlite3
import tempfile
import time
import unittest
from unittest.mock import patch

from prism_tasks import PrismTasks


class TaskTests(unittest.TestCase):
    def setUp(self):
        sandbox = tempfile.TemporaryDirectory()
        self.addCleanup(sandbox.cleanup)
        self.root = Path(sandbox.name)
        self.folder = self.root / "sessions"
        self.folder.mkdir()
        self.db = sqlite3.connect(self.root / "state_5.sqlite")
        self.addCleanup(self.db.close)
        self.db.executescript("""
            CREATE TABLE threads (
                id TEXT PRIMARY KEY, rollout_path TEXT, archived INTEGER DEFAULT 0,
                thread_source TEXT, agent_path TEXT, source TEXT, created_at INTEGER,
                updated_at INTEGER, updated_at_ms INTEGER, recency_at_ms INTEGER
            );
            CREATE TABLE thread_spawn_edges (
                parent_thread_id TEXT, child_thread_id TEXT, status TEXT
            );
        """)
        self.reader = PrismTasks(root=self.root, parent_id="parent")
        self.add("parent", parent=None)

    def event(self, key, kind, **payload):
        self.record(key, "event_msg", kind, **payload)

    def record(self, key, envelope, kind, **payload):
        entry = {"type": envelope, "payload": {"type": kind, **payload}}
        with (self.folder / (key + ".jsonl")).open("a") as f:
            f.write(json.dumps(entry) + "\n")

    def add(self, key, parent="parent", age=0, source=None):
        now = int(time.time()) - age
        path = self.folder / (key + ".jsonl")
        self.db.execute("""
            INSERT INTO threads (id, rollout_path, thread_source, created_at, updated_at)
            VALUES (?,?,?,?,?)
        """, (key, str(path), source or ("subagent" if parent else "user"), now, now))
        if parent:
            self.db.execute("INSERT INTO thread_spawn_edges VALUES (?,?,'open')", (parent, key))
        self.db.commit()
        self.event(key, "task_started", turn_id="first")

    def test_home_relative_codex_directory_is_shared_by_collectors(self):
        from prism_tokens import PrismTokens
        from prism_quota import PrismQuota
        with patch.dict("os.environ", HOME=str(self.root), USERPROFILE=str(self.root), CODEX_HOME="~/fixture"):
            for reader in (PrismTasks, PrismTokens, PrismQuota):
                self.assertEqual(reader().root, self.root.resolve() / "fixture")

    def test_symlinked_index_is_rejected(self):
        other = self.root / "other"
        other.mkdir()
        try:
            (other / "state_5.sqlite").symlink_to(self.root / "state_5.sqlite")
        except OSError as exc:
            if getattr(exc, "winerror", None) == 1314:
                self.skipTest("Windows developer mode required to create symlinks")
            raise
        self.assertFalse(PrismTasks(other).snapshot("chats")["ok"])

    def test_one_chat_stays_single_even_with_attached_and_untagged_agents(self):
        self.add("child-marked-user", source="user")
        self.add("attached", parent=None)
        self.db.execute("ALTER TABLE threads ADD COLUMN attached_thread_parent_id TEXT")
        self.db.execute("UPDATE threads SET attached_thread_parent_id='parent' WHERE id='attached'")
        self.db.commit()
        self.assertEqual(len(self.reader.snapshot("chats")["tasks"]), 1)
        self.add("independent", parent=None)
        self.assertEqual(len(self.reader.snapshot("chats")["tasks"]), 2)
        self.event("independent", "task_complete")
        self.assertEqual(len(self.reader.snapshot("chats")["tasks"]), 1)
        self.event("parent", "task_complete")
        self.assertFalse(self.reader.snapshot("chats")["tasks"])

    def test_identity_is_shared_only_for_top_level_chats(self):
        self.add("same-command", parent=None)
        self.add("subtask")
        second = PrismTasks(root=self.root, parent_id="parent")
        def placements(reader):
            tasks = reader.snapshot("chats")["tasks"]
            return {t["id"]: (t["slot"], t["color"]) for t in tasks}
        original = placements(self.reader)
        self.assertEqual(list(original.values()), [(6,0), (2,1)])
        self.add("older", parent=None, age=300)
        self.event("parent", "exec_approval_request", call_id="approval")
        expanded = placements(second)
        self.assertEqual(len(expanded), 3)
        self.assertEqual(list(expanded)[1:], list(original))
        self.assertEqual(placements(self.reader), expanded)
        self.event("older", "task_complete", turn_id="first")
        self.assertEqual(placements(second), original)
        self.assertEqual(placements(PrismTasks(root=self.root)), original)
        child = self.reader.snapshot("children")["tasks"][0]
        self.assertNotIn("slot", child)
        self.assertNotIn("color", child)
        self.assertIn(self.root.resolve(), self.reader.slots.path.parents)

    def test_real_counts_and_stable_ids(self):
        self.add("other", parent=None)
        self.add("unrelated", parent="other")
        self.add("expired")
        self.event("expired", "task_complete")
        self.add("nested", parent="expired")
        self.db.execute("INSERT INTO thread_spawn_edges VALUES ('parent','parent','open')")
        self.add("child-1")
        self.db.execute("INSERT INTO thread_spawn_edges VALUES ('parent','child-1','open')")
        self.db.commit()
        old = set()
        for count in (2, 3, 4):
            self.add("child-" + str(count))
            frame = self.reader.snapshot()
            self.assertTrue(frame["ok"])
            self.assertEqual(frame["parent"], "working")
            ids = {node["id"] for node in frame["tasks"]}
            self.assertEqual(len(ids), count)
            self.assertLessEqual(old, ids)
            old = ids
            self.assertEqual(len(frame["tasks"]), count)
            self.assertNotIn("child-", json.dumps(frame))
            self.assertNotIn(str(self.root), json.dumps(frame))
        self.event("child-4", "exec_approval_request", call_id="pending")
        waiting = self.reader.snapshot()["tasks"]
        self.assertEqual(sum(t["state"] == "waiting" for t in waiting), 1)
        self.event("child-4", "task_complete")
        self.event("child-3", "turn_aborted")
        self.event("child-2", "task_failed")
        frame = self.reader.snapshot()
        self.assertEqual(len(frame["tasks"]), 1)
        self.assertCountEqual(frame["ended"].values(), ["done", "stopped", "error"])
        self.assertEqual(set(frame["ended"]), old - {frame["tasks"][0]["id"]})
        self.assertEqual(self.reader.snapshot()["ended"], {})
        self.event("child-3", "task_started", turn_id="second")
        self.event("child-3", "task_complete", turn_id="first")
        self.assertEqual(len(self.reader.snapshot()["tasks"]), 2)

    def test_chats_are_scoped_and_not_truncated(self):
        for idx in range(3):
            self.add("chat" + str(idx), parent=None)
        self.add("old", parent=None, age=90000)
        self.add("guard", parent=None, source="guardian_review")
        self.add("archived", parent=None)
        self.db.execute("UPDATE threads SET archived=1 WHERE id='archived'")
        self.add("subagent")
        self.assertEqual(len(self.reader.snapshot("chats")["tasks"]), 4)
        self.assertEqual(len(self.reader.snapshot()["tasks"]), 1)
        self.event("parent", "turn_completed")
        frame = self.reader.snapshot("chats")
        self.assertEqual(len(frame["tasks"]), 3)
        self.assertEqual(list(frame["ended"].values()), ["done"])
        self.assertEqual(self.reader.snapshot()["ended"], {})

    def test_partial_line_and_unavailable_state(self):
        self.add("test")
        log = self.folder / "test.jsonl"
        with log.open("a") as f:
            f.write('{"type":"event_msg","payload":{"type":"task_complete"}}')
        self.assertEqual(len(self.reader.snapshot()["tasks"]), 1)
        with log.open("a") as f:
            f.write("\n")
        self.assertEqual(list(self.reader.snapshot()["ended"].values()), ["done"])
        log.unlink()
        frame = self.reader.snapshot()
        self.assertEqual(frame["unknown"], 1)
        self.assertEqual(frame["tasks"], [])
        self.assertFalse(self.reader.snapshot("invalid")["ok"])
        self.assertFalse(PrismTasks(root=self.root, parent_id="missing").snapshot()["ok"])
        missing = self.root / "absent"
        self.assertFalse(PrismTasks(root=missing).snapshot()["ok"])
        self.assertFalse(missing.exists())

    def test_closed_edge_requires_terminal_event(self):
        self.add("closed")
        self.add("archived")
        self.add("interrupted")
        self.assertEqual(len(self.reader.snapshot()["tasks"]), 3)
        self.event("closed", "task_complete")
        self.event("archived", "turn_aborted")
        self.db.execute("UPDATE thread_spawn_edges SET status='closed' WHERE child_thread_id!='archived'")
        self.db.execute("UPDATE threads SET archived=1 WHERE id='archived'")
        self.db.commit()
        frame = self.reader.snapshot()
        self.assertEqual(frame["tasks"], [])
        self.assertCountEqual(frame["ended"].values(), ["done", "stopped"])

    def test_fallback_to_older_index(self):
        self.add("visible", parent=None, source="cli")
        self.db.executescript("""
          ALTER TABLE threads RENAME TO original;
          CREATE TABLE threads AS SELECT id,rollout_path,thread_source,updated_at FROM original;
        """)
        self.assertEqual(len(self.reader.snapshot("chats")["tasks"]), 2)

    def test_same_node_changes_activity_without_mutating_history(self):
        self.add("worker")
        def read():
            return self.reader.snapshot()["tasks"][0]
        initial = read()
        self.assertEqual(initial["activity"], "working")
        for i, (expected, cmd) in enumerate([
            ("search", "rg 'pytest' private_file.py"),
            ("coding", "echo hello > private_file.py"),
            ("testing", "python3 -B -m unittest -v"),
        ]):
            call = "private-call-" + str(i)
            self.record("worker", "response_item", "custom_tool_call",
                        name="exec", call_id=call,
                        input="await tools.exec_command({cmd:" + json.dumps(cmd) + "})")
            active = read()
            self.assertEqual(active, dict(initial, activity=expected, recent=False))
            self.record("worker", "response_item", "custom_tool_call_output",
                        call_id=call, output="private content")
            self.assertEqual(read(), dict(active, recent=True))
        with patch("prism_activity.time.time", return_value=time.time()+11):
            self.assertEqual(read(), initial)
        self.event("worker", "task_started", turn_id="next")
        self.assertEqual(read(), initial)

    def test_parallel_activities_and_waiting(self):
        for key in ("writer", "lookup", "suite", "doc"):
            self.add(key)
        self.event("writer", "item_started", item={"type":"FileChange", "id":"a",
                                                   "changes":{"secret.py":{}}})
        self.event("lookup", "item_started", item={"type":"Extension", "id":"b", "kind":"web.search"})
        self.event("suite", "exec_command_begin", command=["zsh","-lc","cd src && npm test"], call_id="c")
        self.event("doc", "item_started", item={"type":"FileChange","id":"d",
                                                "changes":[{"path":"secret.md"}]})
        tasks = self.reader.snapshot()["tasks"]
        self.assertCountEqual([t["activity"] for t in tasks], ["coding", "search", "testing", "docs"])
        self.assertFalse(any(t["recent"] for t in tasks))
        self.assertNotIn("secret", json.dumps(tasks))
        self.event("suite", "exec_approval_request", call_id="c")
        waiting = [t for t in self.reader.snapshot()["tasks"] if t["state"]=="waiting"]
        self.assertEqual([t["activity"] for t in waiting], ["waiting"])
        self.event("suite", "exec_approval_response", call_id="c")
        self.event("suite", "exec_command_end", call_id="c")
        task = next(t for t in self.reader.snapshot()["tasks"] if t["id"]==waiting[0]["id"])
        self.assertEqual((task["activity"], task["recent"]), ("testing", True))
        self.event("suite", "task_complete")
        self.assertEqual(len(self.reader.snapshot()["tasks"]), 3)

    def test_real_item_envelopes_and_scope_isolation(self):
        # Raw classifications remain available for the children scope.
        self.add("raw")
        def current():
            return self.reader.snapshot("children")["tasks"][0]
        for item, expected in [
            ({"type":"CommandExecution","command":["/bin/zsh","-lc","pytest -q"]}, "testing"),
            ({"type":"McpToolCall","tool":"github.fetch_file"}, "search"),
            ({"type":"FileChange","changes":{"secret.md":{}}}, "docs"),
            ({"type":"SubAgentActivity"}, "collab"),
            ({"type":"CommandExecution","parsed_cmd":[{"type":"read"}]}, "search"),
        ]:
            self.event("raw", "item_completed", item=item, turn_id="first")
            task = current()
            self.assertEqual((task["activity"], task["recent"]), (expected,True))
        self.event("raw","item_completed",turn_id="older",item={"type":"FileChange"})
        self.event("raw","item_completed",thread_id="other",item={"type":"FileChange"})
        self.assertEqual(current()["activity"], "search")
        self.record("raw","response_item","function_call",name="exec_command",
                    arguments=json.dumps({"cmd":"npm run test"}),call_id="active")
        self.record("raw","response_item","function_call",name="apply_patch",call_id="other")
        self.assertEqual(current()["activity"], "coding")
        self.record("raw","response_item","function_call_output",call_id="other")
        self.assertEqual(current()["activity"], "testing")
        self.event("raw", "task_started", turn_id="next")
        self.assertEqual(current()["activity"], "working")

    def test_chats_smooth_only_generic_changes(self):
        def action():
            return self.reader.snapshot("chats")["tasks"][0]["activity"]
        def item(kind, **details):
            self.event("parent", "item_completed", item={"type":kind, **details})
        item("Reasoning")
        self.assertEqual(action(), "thinking")
        item("CommandExecution", command="rg test")
        self.assertEqual(action(), "thinking")
        self.assertEqual(action(), "working")
        item("FileChange", changes={"source.py": {}})
        self.assertEqual(action(), "coding")
        item("McpToolCall", tool="generic")
        self.assertEqual(action(), "coding")
        item("CommandExecution", command="pytest")
        self.assertEqual(action(), "testing")
        self.event("parent", "item_started", item={"type":"Reasoning"})
        self.assertEqual(action(), "testing")
        self.assertEqual(action(), "thinking")
        self.event("parent", "apply_patch_approval_request", call_id="p")
        self.assertEqual(action(), "waiting")
        self.event("parent", "apply_patch_approval_response", call_id="p")
        self.assertEqual(action(), "thinking")
        self.event("parent", "task_started", turn_id="next")
        self.assertEqual(action(), "working")
        for name in ("SubAgentActivity", "WebSearch", "McpToolCall", "FileChange"):
            item(name, changes={"README.md": {}})
            self.assertEqual(action(), "working")

    def test_command_survives_followup_and_wrapper(self):
        self.event("parent", "exec_command_begin", call_id="suite", command="pytest")
        def action():
            return self.reader.snapshot("chats")["tasks"][0]["activity"]
        self.assertEqual(action(), "testing")
        self.event("parent", "user_message", turn_id="first")
        self.event("parent", "task_started", turn_id="first")
        self.record("parent", "response_item", "function_call", name="tool", call_id="generic")
        self.assertEqual(action(), "testing")
        self.assertEqual(action(), "testing")
        self.record("parent", "response_item", "function_call_output", call_id="generic")
        self.event("parent", "exec_command_end", call_id="suite")
        self.assertEqual(action(), "testing")
        self.assertEqual(action(), "testing")

    def test_quick_turns_are_reported_once_and_ignore_old_events(self):
        def ended():
            return list(self.reader.snapshot("chats")["ended"].values())
        self.event("parent", "task_complete", turn_id="first")
        self.assertEqual(ended(), [])  # cold start
        for turn, kind, final in (("two","turn_completed","done"),
                                  ("three","task_failed","error"),
                                  ("four","turn_aborted","stopped")):
            self.event("parent", "turn_started", turn_id=turn)
            self.event("parent", kind, turn_id=turn)
            self.assertEqual(ended(), [final])
            self.assertEqual(ended(), [])
            self.event("parent", "exec_approval_response", turn_id=turn)
            self.event("parent", "task_started", turn_id=turn)
            self.assertEqual(self.reader.snapshot("chats")["tasks"], [])
        self.event("parent", "task_started", turn_id="five")
        self.event("parent", "task_complete", turn_id="five")
        self.event("parent", "task_started", turn_id="six")
        self.event("parent", "task_started", turn_id="five")
        self.event("parent", "turn_aborted", turn_id="five")
        frame = self.reader.snapshot("chats")
        self.assertEqual(frame["ended"], {})
        self.assertEqual(len(frame["tasks"]), 1)
        self.event("parent", "task_complete", turn_id="six")
        self.assertEqual(ended(), ["done"])

    def test_new_short_chat_and_unknown_are_distinct(self):
        self.reader.snapshot("chats")
        self.add("new", parent=None)
        self.event("new", "task_complete", turn_id="first")
        self.add("old", parent=None, age=600)
        self.event("old", "task_complete", turn_id="first")
        frame = self.reader.snapshot("chats")
        self.assertEqual(list(frame["ended"].values()), ["done"])
        log = self.folder / "parent.jsonl"
        log.rename(self.folder / "missing")
        frame = self.reader.snapshot("chats")
        self.assertEqual(frame["unknown"], 1)
        self.assertEqual(frame["ended"], {})
        log.write_text((self.folder / "missing").read_text())
        self.event("parent", "task_complete", turn_id="first")
        self.assertEqual(self.reader.snapshot("chats")["ended"], {})


if __name__ == "__main__":
    unittest.main()
