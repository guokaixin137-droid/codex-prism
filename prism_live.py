"""Local-only desktop viewer. Run with python3 -B prism_live.py."""
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
from pathlib import Path
import secrets
import sys
import time
import webbrowser

from prism_locale import tr
from prism_tasks import PrismTasks
from prism_quota import PrismQuota
from prism_tokens import PrismTokens


HERE = Path(__file__).resolve().parent


class HomeFeed:
    """Share a brief result across viewers without replaying a stale finish."""
    def __init__(self, reader):
        self.reader = reader
        self.visible = set()
        self.sequence = 0
        self.outcomes = {}
        self.until = 0
        self.sample = None
        self.sample_at = 0

    def snapshot(self):
        # Multiple open viewers must not turn two near-simultaneous requests
        # into two confirmations of the same fleeting action.
        fresh = self.sample is None or time.monotonic() - self.sample_at >= 1
        if fresh:
            self.sample = self.reader.snapshot("chats")
            self.sample_at = time.monotonic()
        sample = self.sample
        if not sample.get("ok"):
            self.visible.clear()
            self.outcomes.clear()
            return sample
        now = time.monotonic()
        # Unread completions are persistent rows, not timed result events.
        # Reading one simply removes its seat from the next snapshot.
        visible = {t["id"] for t in sample["tasks"]}
        ended = sample.get("ended", {}) if fresh else {}
        if ended:
            # One event per observed transition. A cancellation also retires
            # any older result, but must never produce a success animation.
            self.outcomes = {key: state for key, state in ended.items()
                             if state in ("done", "error") and key not in visible}
            self.sequence += 1
            self.until = now + 3.6
        elif visible != self.visible or now >= self.until:
            self.outcomes.clear()
        self.visible = visible
        if not self.outcomes:
            return sample
        notice = {"sequence": self.sequence, "remainingMs": int((self.until-now)*1000),
                  "outcomes": self.outcomes.copy()}
        return {**sample, "notice": notice}


def _snapshot(route, stats):
    try:
        data = stats[route]()
        if route == "quota" and data.get("ok"):
            data = {**data, "windows": [w for w in data.get("windows", [])
                                        if w.get("windowMinutes") == 10080]}
    except Exception:
        data = None
    if not isinstance(data, dict):
        data = {"ok": False, "error": "暂时无法确认状态"}
    if route == "chats":
        return data
    # Only the indicator and its two visual coordinates cross tabs. A bad
    # chat sample must never mask an otherwise usable quota or planet.
    try:
        chats = stats["chats"]()
        target = next((task for task in chats["tasks"] if task.get("state") == "waiting"),
                      None) if chats.get("ok") else None
    except Exception:
        target = None
    hint = {"waiting": target is not None}
    if target and all(type(target.get(k)) is int and 0 <= target[k] < 8
                      for k in ("slot", "color")):
        hint.update(waitSlot=target["slot"], waitColor=target["color"])
    return {**data, **hint}


def preview_html():
    html = (HERE / "prism_live.html").read_text(encoding="utf-8")
    return html.replace('<html lang="zh-CN">', tr('<html lang="zh-CN">', '<html lang="en">'), 1).encode()


def make_server():
    feed = HomeFeed(PrismTasks())
    quota = PrismQuota()
    tokens = PrismTokens()
    # Start the background history scan while the first page is showing.
    tokens.snapshot()
    stats = {"quota": quota.snapshot, "tokens": tokens.snapshot, "chats": feed.snapshot}
    prefix = "/" + secrets.token_urlsafe(18) + "/"
    resources = {
        "": ("text/html", preview_html()),
        "scene.js": ("text/javascript", (HERE / "prism_scene.js").read_bytes()),
        "live.js": ("text/javascript", (HERE / "prism_live.js").read_bytes()),
    }

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_GET(self):
            if (self.headers.get("Host") != self.server.address
                    or not self.path.startswith(prefix)):
                self.send_error(404)
                return
            route = self.path[len(prefix):]
            if route in resources:
                mime, body = resources[route]
            elif route in stats and self.headers.get("X-Prism-View") == "1":
                mime = "application/json"
                body = json.dumps(_snapshot(route, stats), ensure_ascii=False).encode()
            else:
                self.send_error(404)
                return
            self.server.last_view = time.monotonic()
            self.send_response(200)
            self.send_header("Content-Type", mime + "; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Cross-Origin-Resource-Policy", "same-origin")
            self.send_header("Content-Security-Policy", "default-src 'none'; "
                             "connect-src 'self'; script-src 'self'; style-src 'unsafe-inline'; "
                             "img-src data:; frame-ancestors 'none'; base-uri 'none'")
            self.end_headers()
            try:
                self.wfile.write(body)
            except (BrokenPipeError, ConnectionResetError):
                pass

    class LocalServer(HTTPServer):
        def get_request(self):
            sock, addr = super().get_request()
            sock.settimeout(3)
            return sock, addr

    server = LocalServer(("127.0.0.1", 0), Handler)
    server.address = "127.0.0.1:" + str(server.server_port)
    server.url = "http://" + server.address + prefix
    server.timeout = 1
    server.last_view = time.monotonic()
    return server


if __name__ == "__main__":
    with make_server() as server:
        print(server.url, flush=True)
        if "--no-open" not in sys.argv:
            webbrowser.open(server.url)
        print(tr("本机只读预览已开启。按 Control+C 退出，关闭预览页两分钟后会自动退出。",
                 "Local read-only preview is running. Press Ctrl+C to stop. "
                 "The server stops two minutes after the last page closes."), flush=True)
        try:
            while time.monotonic() - server.last_view < 120:
                server.handle_request()
        except KeyboardInterrupt:
            pass
