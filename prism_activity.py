"""Local tool metadata → a short activity code. Never evaluate recorded input."""
from datetime import datetime
import json
import re
import time

from prism_actions import classify_command, classify_changes, classify_patch

# Fast actions often start and finish between two 2-second polls.
RECENT_SECONDS = 10
MAX_TAIL = 2 * 1024 * 1024
_TOOL = re.compile(r"\btools\.(\w+)\s*\(")
_CMD = re.compile(r"""\s*\{\s*['"]?cmd['"]?\s*:\s*""")
_TEXT = re.compile(r"""([\x60'"])((?:\\.|(?!\1)[^\\])*)\1""", re.S)
_SEARCH = re.compile(r"(?:^|[._/])(?:search|find|grep|read|list|fetch|open_file|web_search)(?:[._/]|$)")


def _records(stream, start, end):
    """Read complete records up to the dashboard cursor, with bounded memory."""
    stream.seek(start)
    remaining = end - start
    oversized = False
    while remaining > 0:
        line = stream.readline(min(MAX_TAIL, remaining))
        if not line:
            break
        remaining -= len(line)
        if not line.endswith(b'\n'):
            oversized = True
        elif oversized:
            # Drop the rest of a single oversized record, not its neighbours.
            oversized = False
        else:
            yield line


def _args(raw):
    if isinstance(raw, str):
        try:
            raw = json.loads(raw)
        except (ValueError, RecursionError):
            return {}
    return raw if isinstance(raw, dict) else {}


def _wrapped(text):
    """Recognize explicit tool calls in a Codex exec wrapper, never run the JS."""
    match = _TOOL.search(text)
    if not match:
        return 'tool'
    name = match[1]
    if name not in ('exec_command', 'apply_patch'):
        return _call(name, {})
    at = match.end()
    if name == 'exec_command':
        arg = _CMD.match(text, at)
        if not arg:
            return 'tool'
        at = arg.end()
    arg = _TEXT.match(text, at, at+65536)
    if not arg:
        return 'coding' if name == 'apply_patch' else 'tool'
    value = arg[2].replace(r'\n', '\n')
    return classify_patch(value) if name == 'apply_patch' else classify_command(value)


def _call(name, args, raw=''):
    name = str(name).lower()
    short = name.rsplit('.', 1)[-1].rsplit('__', 1)[-1]
    if short == 'exec' and raw:
        return _wrapped(raw)
    if short in ('apply_patch', 'patch'):
        return classify_patch(raw or args.get('patch') or args.get('input') or '')
    if short in ('write_file', 'edit_file', 'edit', 'write', 'multiedit'):
        return classify_changes([str(args.get('path') or args.get('file_path') or '')])
    if short in ('exec_command', 'shell', 'shell_command', 'bash', 'exec'):
        return classify_command(args.get('cmd') or args.get('command'))
    if short in ('run_tests', 'test', 'run_test', 'test_runner'):
        return 'testing'
    if short in ('spawn_agent', 'wait_agent', 'followup_task', 'send_message', 'list_agents'):
        return 'collab'
    if name in ('web.run', 'web__run', 'web_search') or _SEARCH.search(name):
        return 'search'
    return 'tool'


def _item(item):
    kind = item.get('type')
    if kind == 'CommandExecution':
        result = classify_command(item.get('command'))
        parsed = item.get('parsed_cmd')
        if result == 'tool' and isinstance(parsed, list) and any(
            isinstance(p, dict) and p.get('type') in ('search', 'read', 'list_files') for p in parsed
        ):
            return 'search'
        return result
    if kind == 'FileChange':
        changes = item.get('changes')
        paths = list(changes) if isinstance(changes, dict) else [
            c.get('path') for c in changes or [] if isinstance(c, dict)]
        return classify_changes([s for s in paths if isinstance(s, str)])
    if kind == 'McpToolCall':
        return _call(item.get('tool'), _args(item.get('arguments')))
    if kind == 'WebSearch' or (kind == 'Extension' and item.get('kind') == 'web.search'):
        return 'search'
    if kind == 'SubAgentActivity':
        return 'collab'
    if kind == 'Reasoning':
        return 'thinking'
    return None


def _timestamp(event, payload, fallback):
    ms = payload.get('completed_at_ms') or payload.get('started_at_ms')
    if type(ms) in (int, float):
        return ms / 1000
    stamp = event.get('timestamp')
    if isinstance(stamp, str):
        try:
            return datetime.fromisoformat(stamp.replace('Z', '+00:00')).timestamp()
        except (ValueError, OverflowError, OSError):
            pass
    return fallback


class Activity:
    """Track pending calls and the last short action for one live rollout."""

    def __init__(self):
        self.cursor = None
        self.pending = {}
        self.recent = None
        self.started = False

    def _remember(self, kind, at):
        if not kind or (self.recent and at < self.recent[1]):
            return
        self.recent = (kind, at)

    def _observe(self, event, thread, turn, fallback):
        p = event.get('payload')
        if not isinstance(p, dict) or p.get('thread_id') not in (None, thread):
            return
        kind = p.get('type')
        event_turn = p.get('turn_id') or event.get('turn_id')
        if turn and event_turn not in (None, turn):
            return
        if kind in ('task_started', 'turn_started'):
            # A replayed start or a follow-up message in this turn must
            # not cancel an in-flight command. New turns reset in read().
            if self.started and event_turn:
                return
            self.started = True
            self.pending.clear()
            self.recent = None
            return
        if kind == 'user_message' or (kind == 'message' and p.get('role') == 'user'):
            if not turn:
                self.pending.clear()
            self.recent = None
            return
        at = _timestamp(event, p, fallback)
        call = p.get('call_id')
        if event.get('type') == 'response_item':
            if kind in ('function_call', 'custom_tool_call', 'local_shell_call'):
                raw = p.get('input')
                if kind == 'local_shell_call':
                    code = classify_command(_args(p.get('action')).get('command'))
                else:
                    code = _call(p.get('name'), _args(p.get('arguments')),
                                 raw if isinstance(raw, str) else '')
                if call:
                    self.pending[call] = code
                else:
                    self._remember(code, at)
            elif kind in ('function_call_output', 'custom_tool_call_output'):
                code = self.pending.pop(call, None)
                # Prefer the concrete command/file event over the enclosing exec.
                if code and not (self.recent and self.recent[1] >= at-1 and code == 'tool'):
                    self._remember(code, at)
            elif kind == 'web_search_call':
                self._remember('search', at)
            return
        if event.get('type') != 'event_msg':
            return
        if kind in ('item_started', 'item_completed'):
            item = p.get('item')
            if not isinstance(item, dict):
                return
            code = _item(item)
            if not code:
                return
            key = item.get('id') or code
            if kind == 'item_started':
                self.pending[key] = code
            else:
                self.pending.pop(key, None)
                # A reasoning item is often recorded immediately after a tool finishes.
                if (code == 'thinking' and self.recent and self.recent[0] != 'thinking'
                        and at-self.recent[1] < 4):
                    return
                self._remember(code, at)
        elif kind in ('exec_command_begin', 'exec_command_end', 'patch_apply_begin',
                      'patch_apply_end', 'web_search_begin', 'web_search_end',
                      'mcp_tool_call_begin', 'mcp_tool_call_end'):
            group, phase = kind.rsplit('_', 1)
            key = call or group
            if phase == 'end' and key in self.pending:
                self._remember(self.pending.pop(key), at)
                return
            if group == 'exec_command':
                code = classify_command(p.get('command'))
            elif group == 'patch_apply':
                code = _item(dict(type='FileChange', changes=p.get('changes')))
            elif group == 'web_search':
                code = 'search'
            else:
                code = _item(dict(_args(p.get('invocation')), type='McpToolCall'))
            if phase == 'begin':
                self.pending[key] = code
            else:
                self._remember(code, at)

    def read(self, path, thread, cursor):
        # Match the dashboard's byte boundary, avoiding partial lines and racing appends.
        if not cursor or path.suffix != '.jsonl':
            return 'working', False
        inode, end, mtime = cursor[:3]
        turn = cursor[5]
        stamp = (inode, end, mtime, turn)
        if stamp != self.cursor:
            old = self.cursor
            append = old and old[0] == inode and old[3] == turn and old[1] < end
            if append:
                # A burst of tool output can exceed MAX_TAIL in a single poll.
                # Preserve pending calls and process all new begin/end events.
                start = old[1]
            else:
                self.pending.clear()
                self.recent = None
                self.started = False
                start = max(0, end - MAX_TAIL)
            if start < end:
                with path.open('rb') as stream:
                    records = _records(stream, start, end)
                    if start and not append:
                        next(records, None)  # cold tail starts inside a record
                    for line in records:
                        if b'"event_msg"' not in line and b'"response_item"' not in line:
                            continue
                        try:
                            event = json.loads(line)
                            if isinstance(event, dict):
                                self._observe(event, thread, turn, mtime/1e9)
                        except (ValueError, TypeError, AttributeError, RecursionError, OverflowError):
                            continue
            self.cursor = stamp
        if self.pending:
            return next(reversed(self.pending.values())), False
        if self.recent and -2 <= time.time()-self.recent[1] < RECENT_SECONDS:
            return self.recent[0], True
        return 'working', False
