"""Track overlapping approvals and questions for confirmed active turns."""

import json
import re

from prism_activity import Activity, MAX_TAIL


REQUESTS = {"exec_approval_request": "exec", "apply_patch_approval_request": "patch",
            "request_user_input": "question"}
ANSWERS = {"exec_approval_response": "exec", "apply_patch_approval_response": "patch",
           "request_user_input_response": "question"}
_EVENT = re.compile(rb'"(?:(?:task|turn)_(?:started|complete|failed|aborted)|exec_approval_|'
                    rb'apply_patch_approval_|request_user_input|user_message|UserMessage|error")')
_REPLY_START = "<send_user_message_question_reply>"
_REPLY_END = "</send_user_message_question_reply>"


class RequestActivity(Activity):
    """Keep a per-turn set because the dashboard clears all waits on one answer."""

    def __init__(self, open_rollout):
        super().__init__()
        self.open_rollout = open_rollout
        self.requests = {}
        self.request_started = False
        self.tagged_reply = False

    def read(self, path, thread, cursor):
        if not cursor:
            return "working", False
        inode, end, modified = cursor[:3]
        turn = cursor[5]
        stamp = (inode, end, modified, turn)
        old = self.cursor
        compressed = path.suffix == ".zst"
        if (old and not compressed and old[:2] == stamp[:2] and old[3] == turn
                and old[2] != modified and path.stat().st_size > end):
            # A partial append changed mtime but no complete record was added.
            self.cursor = old = stamp
        if old != stamp:
            append = old and not compressed and old[0] == inode and old[1] < end
            start = old[1] if append else 0
            if not append or old[3] != turn:
                self.requests.clear()
                self.request_started = False
            if compressed:
                with self.open_rollout(path) as stream:
                    self._scan(stream, thread, turn)
                self.cursor = stamp
            elif end - start > MAX_TAIL and not (append and old[3] == turn):
                # Only cold starts have a skipped prefix. During a live turn
                # Activity already streams every new record through _observe.
                with path.open("rb") as stream:
                    stream.seek(start)
                    self._scan(stream, thread, turn, end - MAX_TAIL - start)
        activity = super().read(path, thread, cursor)
        return ("waiting", False) if self.requests else activity

    def _scan(self, stream, thread, turn, through=None):
        """Only requests need history beyond the bounded activity tail."""
        offset = 0
        while through is None or offset <= through:
            line = stream.readline(MAX_TAIL)
            if not line:
                break
            offset += len(line)
            if not line.endswith(b"\n"):
                # Match the dashboard's record limit. Never retain oversized lines.
                while line and not line.endswith(b"\n"):
                    line = stream.readline(MAX_TAIL)
                    offset += len(line)
                continue
            if b'"event_msg"' in line:
                if not _EVENT.search(line):
                    continue
            elif b'"response_item"' in line:
                if b"request_user_input" not in line:
                    if not any(key[0] == "question" for key in self.requests):
                        continue
                    if b'"function_call_output"' not in line and b'"user"' not in line:
                        continue
            else:
                continue
            try:
                event = json.loads(line)
                if isinstance(event, dict):
                    self._track(event, thread, turn)
            except (ValueError, TypeError, AttributeError, RecursionError, OverflowError):
                continue

    def _answer(self, group, call):
        if call or (group, "") in self.requests:
            self.requests.pop((group, call), None)
            return
        # Older logs and ordinary user replies may omit the correlation ID.
        # Only resolve a unique request of this kind, never another approval.
        candidates = [key for key in self.requests if key[0] == group]
        if len(candidates) == 1:
            self.requests.pop(candidates[0])

    def _question_reply(self, item, call):
        # Async replies can be repeated in three envelopes. Match each copy
        # to its original tool call, never to the last remaining question.
        call = call or str(item.get("call_id") or "")
        content = item.get("content") or item.get("message") or item.get("text")
        parts = content if isinstance(content, list) else [content]
        tagged = False
        for part in parts:
            text = part.get("text") if isinstance(part, dict) else part
            if not isinstance(text, str) or not text.lstrip().startswith(_REPLY_START):
                continue
            tagged = True
            text = text.strip()
            if not text.endswith(_REPLY_END):
                continue
            try:
                replies = json.loads(text.removeprefix(_REPLY_START).removesuffix(_REPLY_END))
            except (ValueError, RecursionError):
                continue
            for reply in replies if isinstance(replies, list) else ():
                if not isinstance(reply, dict):
                    continue
                try:
                    tool, target, index = json.loads(reply.get("questionItemId"))
                except (TypeError, ValueError, RecursionError):
                    continue
                if (tool in ("request_user_input_async", "request_user_input")
                        and isinstance(target, str) and target and type(index) is int and index >= 0
                        and (not call or target == call)):
                    self._answer("question", target)
        # Some duplicate UserMessage markers omit both content and call ID.
        # A new question or an actual plain-text reply restores the fallback.
        if tagged:
            self.tagged_reply = True
        elif call or content or not self.tagged_reply:
            self._answer("question", call)

    def _observe(self, event, thread, turn, fallback):
        if not self._track(event, thread, turn):
            super()._observe(event, thread, turn, fallback)

    def _track(self, event, thread, turn):
        """Return True for question tools that must not become generic actions."""
        p = event.get("payload")
        if not isinstance(p, dict) or p.get("thread_id") not in (None, thread):
            return
        event_turn = p.get("turn_id") or event.get("turn_id")
        if turn and event_turn not in (None, turn):
            return
        kind = p.get("type")
        call = str(p.get("call_id") or "")
        if event.get("type") == "event_msg":
            if kind in ("task_started", "turn_started"):
                if not self.request_started or not event_turn:
                    self.requests.clear()
                    self.request_started = True
            elif kind in ("task_complete", "task_completed", "turn_completed", "turn_aborted",
                          "task_failed", "turn_failed", "error"):
                self.requests.clear()
            elif kind in REQUESTS:
                if REQUESTS[kind] == "question":
                    self.tagged_reply = False
                self.requests.setdefault((REQUESTS[kind], call), "event")
            elif kind in ANSWERS:
                self._answer(ANSWERS[kind], call)
            elif kind == "user_message" or (
                    kind == "item_completed" and isinstance(p.get("item"), dict)
                    and p["item"].get("type") == "UserMessage"):
                self._question_reply(p["item"] if kind == "item_completed" else p, call)
        elif event.get("type") == "response_item":
            key = ("question", call)
            if kind == "function_call":
                name = str(p.get("name") or "").rsplit(".", 1)[-1]
                if name in ("request_user_input", "request_user_input_async"):
                    self.tagged_reply = False
                    self.requests[key] = name
                    return True
            elif kind == "function_call_output" and key in self.requests:
                # Async tool completion only acknowledges delivery of the question.
                if self.requests[key] == "request_user_input":
                    self.requests.pop(key)
                return True
            elif kind == "message" and p.get("role") == "user":
                # The dashboard skips this system marker even though it has role=user.
                if any(isinstance(part, dict) and
                       str(part.get("text", "")).lstrip().startswith("<turn_aborted>")
                       for part in (p.get("content") or [])):
                    return True
                self._question_reply(p, call)
