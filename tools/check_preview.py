"""Verify all three live tabs over loopback with a synthetic Codex profile."""
from contextlib import closing
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import time
from urllib.error import HTTPError
from urllib.request import build_opener, ProxyHandler, Request


def fixture(home):
    folder = home / "sessions"
    folder.mkdir(parents=True)
    log = folder / "sample.jsonl"
    now = datetime.now(timezone.utc)
    stamp = int(now.timestamp())
    with closing(sqlite3.connect(home / "state_5.sqlite")) as db, db:
        db.execute("""CREATE TABLE threads (
            id TEXT PRIMARY KEY, rollout_path TEXT, archived INTEGER DEFAULT 0,
            thread_source TEXT, agent_path TEXT, source TEXT, created_at INTEGER,
            updated_at INTEGER, updated_at_ms INTEGER, recency_at_ms INTEGER)""")
        db.execute("CREATE TABLE thread_spawn_edges (parent_thread_id TEXT, child_thread_id TEXT, status TEXT)")
        db.execute("INSERT INTO threads (id, rollout_path, thread_source, created_at, updated_at) "
                   "VALUES ('private-chat-id', ?, 'user', ?, ?)", (str(log), stamp, stamp))
    events = [
        {"type": "task_started", "turn_id": "private-turn-id"},
        {"type": "token_count", "info": {"last_token_usage": {"input_tokens": 40, "output_tokens": 2}},
         "rate_limits": {"limit_id": "codex", "secondary": {"used_percent": 34, "window_minutes": 10080,
                                                          "resets_at": stamp + 3600}}},
    ]
    log.write_bytes(b"".join(json.dumps(dict(timestamp=now.isoformat(), type="event_msg", payload=p)).encode()
                             + b"\r\n" for p in events))


def check(home, lang):
    env = dict(os.environ, CODEX_HOME=str(home), CODEX_PRISM_LANG=lang, PYTHONUTF8="1")
    script = Path(__file__).resolve().parents[1] / "prism_live.py"
    client = build_opener(ProxyHandler({}))
    with subprocess.Popen([sys.executable, "-B", str(script), "--no-open"],
                          stdout=subprocess.PIPE, env=env) as proc:
        try:
            url = proc.stdout.readline().decode().strip()
            assert url.startswith("http://127.0.0.1:")
            with client.open(url, timeout=5) as page:
                assert ('lang="zh-CN"' if lang == "zh" else 'lang="en"') in page.read().decode()
            try:
                client.open(url + "chats", timeout=5).close()
                raise AssertionError("Missing header accepted")
            except HTTPError as exc:
                exc.close()
                assert exc.code == 404

            def snapshot(route):
                req = Request(url + route, headers={"X-Prism-View": "1"})
                with client.open(req, timeout=5) as response:
                    body = response.read()
                    assert b"private-" not in body and b"sample.jsonl" not in body
                    return json.loads(body)

            assert len(snapshot("chats")["tasks"]) == 1
            assert snapshot("quota")["windows"][0]["remainingPercent"] == 66
            limit = time.monotonic() + 15
            tokens = snapshot("tokens")
            while tokens.get("loading") and time.monotonic() < limit:
                time.sleep(.1)
                tokens = snapshot("tokens")
            assert tokens["ok"] and sum(tokens["week"]) == 42
            assert sum(tokens["inputs"]) == 40 and sum(tokens["outputs"]) == 2
            print(lang, "loopback preview, chat, weekly quota and token worker passed")
        finally:
            if proc.poll() is None:
                proc.terminate()
            proc.wait(timeout=10)


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as root:
        home = Path(root) / "棱镜 #1% test"
        fixture(home)
        for lang in ("en", "zh"):
            check(home, lang)
