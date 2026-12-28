"""Synthetic rollouts for overlapping per-turn requests."""
import io
import json
import unittest
from unittest.mock import Mock, patch

import test_prism_tasks
from prism_activity import MAX_TAIL
from prism_requests import RequestActivity
from prism_tasks import PrismTasks


class RequestTests(unittest.TestCase):
    def setUp(self):
        self.f = test_prism_tasks.TaskTests()
        self.addCleanup(self.f.doCleanups)
        self.f.setUp()
        self.reader = self.f.reader

    def emit(self, kind, call=None, turn="first", **kwargs):
        self.f.event("parent", kind, turn_id=turn, call_id=call, **kwargs)

    def pad(self, size, key="parent"):
        with (self.f.folder / (key + ".jsonl")).open("ab") as stream:
            while size > 0:
                count = min(size, 64 * 1024)
                stream.write(b"{}" + b" " * (count - 3) + b"\n" if count >= 3 else b"\n" * count)
                size -= count

    def check(self, waiting, reader=None):
        result = (reader or self.reader).snapshot("chats")
        state = "waiting" if waiting else "working"
        self.assertEqual(result["parent"], state)
        task, = result["tasks"]
        self.assertEqual(task["state"], state)
        self.assertEqual(task["activity"], state)
        self.assertFalse(task["recent"])
        self.assertNotIn("private", json.dumps(result))

    def test_one_response_does_not_clear_other_request(self):
        self.emit("request_user_input", "private-q", questions=["private"])
        self.emit("exec_approval_request", "private-a")
        self.check(True)
        self.emit("exec_approval_response", "private-a")
        self.check(True)
        self.check(True, PrismTasks(root=self.f.root, parent_id="parent"))
        self.assertEqual(self.reader.snapshot("children")["parent"], "waiting")
        self.emit("request_user_input_response", "private-q")
        self.check(False)

    def test_repeated_unrelated_and_ambiguous_answers(self):
        self.emit("exec_approval_request", "a")
        self.emit("exec_approval_request", "b")
        self.emit("apply_patch_approval_request", "c")
        self.emit("exec_approval_response")
        self.emit("apply_patch_approval_response", "a")
        self.emit("exec_approval_response", "unknown")
        self.emit("exec_approval_response", "b")
        self.emit("exec_approval_response", "b")
        self.emit("exec_approval_response", "a", turn="old")
        self.emit("exec_approval_response", "a", thread_id="other")
        self.emit("apply_patch_approval_response", "c")
        self.check(True)
        self.emit("exec_approval_response", "a")
        self.check(False)

    def test_plain_user_reply_cannot_answer_approvals(self):
        self.emit("exec_approval_request", "a")
        self.emit("apply_patch_approval_request", "b")
        self.emit("request_user_input", "q")
        self.emit("user_message")
        self.emit("item_completed", item={"type": "UserMessage"})
        self.f.record("parent", "response_item", "message", role="user")
        self.check(True)
        self.emit("exec_approval_response", "a")
        self.check(True)
        self.emit("apply_patch_approval_response")
        self.check(False)

    def test_async_delivery_is_not_a_user_answer(self):
        for call, suffix in (("one", "_async"), ("two", "")):
            self.f.record("parent", "response_item", "function_call",
                          name="functions.request_user_input" + suffix, call_id=call)
        self.emit("exec_approval_request", "a")
        for call in ("one", "two"):
            self.f.record("parent", "response_item", "function_call_output",
                          output="private", call_id=call)
        self.emit("exec_approval_response", "a")
        self.check(True)
        self.emit("user_message")
        self.check(False)

    def test_two_questions_and_duplicate_start(self):
        self.emit("request_user_input", "q1")
        self.emit("request_user_input", "q2")
        self.emit("turn_started")
        self.emit("request_user_input_response", "q1")
        self.check(True)
        self.emit("request_user_input_response", "q2")
        self.check(False)

    def test_async_reply_copies_only_clear_the_matching_question(self):
        def reply(call):
            ids = [json.dumps(["request_user_input_async", call, i]) for i in range(2)]
            data = [{"questionItemId": key, "answer": "private"} for key in ids]
            return "<send_user_message_question_reply>\n" + json.dumps(data) + (
                "\n</send_user_message_question_reply>")
        for call in ("q1", "q2"):
            self.f.record("parent", "response_item", "function_call",
                          name="functions.request_user_input_async", call_id=call)
            self.f.record("parent", "response_item", "function_call_output", call_id=call)
        self.check(True)
        body = reply("q1")
        self.emit("user_message", message=body)
        self.check(True)
        self.assertEqual(set(self.reader.activity["parent"].requests), {("question", "q2")})
        self.emit("item_completed", item={"type": "UserMessage",
                                          "content": [{"type": "text", "text": body}]})
        self.emit("item_completed", item={"type": "UserMessage"})
        self.emit("item_completed", item={"type": "UserMessage", "call_id": "q1",
                                          "content": "private"})
        self.f.record("parent", "response_item", "message", role="user",
                      content=[{"type": "input_text", "text": body}])
        self.emit("user_message", message=reply("unknown"))
        self.emit("user_message", "wrong", message=reply("q2"))
        self.emit("user_message", message="<send_user_message_question_reply>invalid")
        self.check(True)
        self.check(True, PrismTasks(root=self.f.root, parent_id="parent"))
        self.f.record("parent", "response_item", "message", role="user",
                      content=[{"type": "input_text", "text": reply("q2")}])
        self.check(False)
        self.emit("request_user_input", "next")
        self.emit("user_message")
        self.check(False)

    def test_system_marker_is_not_a_user_reply(self):
        self.emit("request_user_input", "q")
        self.emit("exec_approval_request", "a")
        self.f.record("parent", "response_item", "message", role="user",
                      content=[{"text": "  <turn_aborted>"}])
        self.emit("exec_approval_response", "a")
        self.check(True)
        self.f.record("parent", "response_item", "message", role="user")
        self.check(False)

    def test_same_ids_in_another_chat_are_independent(self):
        self.f.add("peer", parent=None)
        for key in ("parent", "peer"):
            self.f.event(key, "exec_approval_request", call_id="a")
            self.f.event(key, "request_user_input", call_id="q")
        self.emit("exec_approval_response", "a")
        self.f.event("peer", "request_user_input_response", call_id="q")
        self.assertEqual([t["state"] for t in self.reader.snapshot("chats")["tasks"]],
                         ["waiting", "waiting"])
        self.emit("request_user_input_response", "q")
        self.assertEqual([t["state"] for t in self.reader.snapshot("chats")["tasks"]],
                         ["working", "waiting"])

    def test_terminal_and_new_turn_reset(self):
        for index, (kind, value) in enumerate((("task_complete", "done"),
                                               ("turn_aborted", "stopped"),
                                               ("turn_failed", "error"))):
            turn = str(index)
            self.emit("task_started", turn=turn)
            self.emit("exec_approval_request", "a", turn)
            self.emit("request_user_input", "q", turn)
            self.emit("exec_approval_response", "a", turn)
            self.check(True)
            self.emit(kind, turn=turn)
            result = self.reader.snapshot("chats")
            self.assertEqual(result["tasks"], [])
            self.assertEqual(list(result["ended"].values()), [value])
            self.assertFalse(self.reader.activity)
        self.emit("task_started", turn="next")
        self.emit("exec_approval_request", "a", "next")
        self.check(True)
        self.emit("task_started", turn="last")
        self.check(False)

    def test_incremental_and_partial_record(self):
        self.emit("request_user_input", "q")
        self.emit("exec_approval_request", "a")
        self.check(True)
        tracker = self.reader.activity["parent"]
        with patch.object(tracker, "_observe", wraps=tracker._observe) as observe:
            self.check(True)
            self.assertEqual(observe.call_count, 0)
            self.emit("exec_approval_response", "a")
            path = self.f.folder / "parent.jsonl"
            with path.open("a") as stream:
                stream.write(json.dumps({"type": "event_msg", "payload": {
                    "type": "request_user_input_response", "call_id": "q"}}))
            self.check(True)
            self.assertEqual(observe.call_count, 1)
            with path.open("a") as stream:
                stream.write("\n")
            self.check(False)
            self.assertEqual(observe.call_count, 2)

    def test_long_active_history_scanned_once_including_tail_cut(self):
        self.f.add("historical", parent=None)
        self.pad(MAX_TAIL + 1024, "historical")
        self.f.event("historical", "task_complete")
        self.emit("request_user_input", "q")
        self.emit("exec_approval_request", "a")
        self.emit("exec_approval_response", "a")
        path = self.f.folder / "parent.jsonl"
        # The first bytes in the normal action tail are midway through the
        # remaining question. The prefix has to finish reading this line.
        self.pad(MAX_TAIL + 1024)
        self.emit("request_user_input_response", "q")
        self.emit("apply_patch_approval_request", "p")
        start = path.stat().st_size
        self.emit("request_user_input", "next")
        self.emit("apply_patch_approval_response", "p")
        self.pad(MAX_TAIL - (path.stat().st_size - start) + 12)
        with patch.object(RequestActivity, "_scan", autospec=True,
                          side_effect=RequestActivity._scan) as scan:
            self.check(True)
            self.check(True)
            with path.open("ab") as stream:
                stream.write(b"{}")
            self.check(True)
            with path.open("ab") as stream:
                stream.write(b"\n")
            self.emit("request_user_input_response", "next")
            self.check(False)
            self.assertEqual(scan.call_count, 1)

    def test_large_append_processes_only_the_new_gap(self):
        self.emit("request_user_input", "q")
        self.emit("exec_approval_request", "a")
        self.emit("exec_approval_response", "a")
        self.check(True)
        tracker = self.reader.activity["parent"]
        with patch.object(tracker, "_track", wraps=tracker._track) as track:
            self.emit("request_user_input_response", "q")
            self.f.record("parent", "response_item", "function_call",
                          name="request_user_input_async", call_id="next")
            self.f.record("parent", "response_item", "function_call_output", call_id="next")
            self.emit("exec_approval_request", "b")
            self.emit("exec_approval_response", "b")
            self.pad(MAX_TAIL + 1024)
            self.check(True)
            self.assertEqual(track.call_count, 5)
            self.emit("request_user_input_response", "next")
            self.check(False)
            self.assertEqual(track.call_count, 6)

    def test_compressed_stream_only_reopened_if_changed(self):
        self.emit("request_user_input", "q")
        self.emit("exec_approval_request", "a")
        self.emit("exec_approval_response", "a")
        plain = self.f.folder / "parent.jsonl"
        path = plain.with_suffix(".jsonl.zst")
        opener = Mock(side_effect=lambda _: io.BytesIO(plain.read_bytes()))
        tracker = RequestActivity(opener)
        cursor = (10, 200, 100, "working", {}, "first")
        for _ in range(2):
            self.assertEqual(tracker.read(path, "parent", cursor), ("waiting", False))
        self.assertEqual(opener.call_count, 1)
        self.emit("request_user_input_response", "q")
        self.assertEqual(tracker.read(path, "parent", (10, 220, 200, *cursor[3:])),
                         ("working", False))
        self.assertEqual(opener.call_count, 2)
