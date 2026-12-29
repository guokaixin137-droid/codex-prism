"""macOS/Linux/Windows → Codex Prism. Only the board's periodic READY line solicits data."""
import argparse
from contextlib import contextmanager
from datetime import date, datetime, timedelta
import math
import os
import re
import secrets
import shutil
import select
import subprocess
import sys
import time

from prism_diagnostics import LinkError, SyncDiagnostics
from prism_local import local_time
from prism_locale import tr
from prism_quota import PrismQuota
from prism_tasks import PrismTasks
from prism_tokens import PrismTokens, _breakdown


READY = b"CODEXPRISM/2 READY"
ACK = b"P2 OK"
READY3 = b"CODEXPRISM/3 READY"
ACK3 = b"P3 OK"
READY4 = b"CODEXPRISM/4 READY"
ACK4 = b"P4 OK"
READY5 = b"CODEXPRISM/5 READY"
ACK5 = b"P5 OK"
READY6 = b"CODEXPRISM/6 READY"
ACK6 = b"P6 OK"
READY7 = b"CODEXPRISM/7 READY"
ACK7 = b"P7 OK"
READY8 = b"CODEXPRISM/8 READY"
ACK8 = b"P8 OK"
REPLIES = {READY8: ACK8, READY7: ACK7, READY6: ACK6, READY5: ACK5,
           READY4: ACK4, READY3: ACK3, READY: ACK}
GREETINGS = tuple(REPLIES)
RESULTS = {"done": "D", "error": "E"}
BADGES = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_"
EVENT_TTL = 4
MAX_SEQ = 2147483647
ACTIONS = dict(coding="C", search="S", testing="T", docs="D", thinking="H",
               collab="A", tool="U", working="R", waiting="W")
ACTIONS3 = dict(coding="C", testing="T", thinking="H", working="R", waiting="W")


def _badges(tasks):
    encoded = []
    for offset in range(0, len(tasks), 8):
        group = tasks[offset:offset+8]
        # The allocator already reserves distinct slots and colours per page.
        # Use local ordinals if an older reader doesn't supply them.
        def indices(name):
            values = [t.get(name) for t in group]
            if all(type(v) is int and 0 <= v < 8 for v in values) and len(set(values)) == len(group):
                return values
            return range(len(group))
        encoded.extend(BADGES[slot * 8 + color]
                       for slot, color in zip(indices("slot"), indices("color")))
    return "".join(encoded) or "-"


def _nodes(snapshot, include_done=False):
    if not snapshot.get("ok"):
        return None
    states = ("working", "waiting", "done") if include_done else ("working", "waiting")
    return [t for t in snapshot["tasks"] if t.get("state") in states]


def _tasks(nodes, actions=ACTIONS, badges=False):
    if nodes is None:
        return "-1 - -" if badges else "-1 -"
    visible = nodes[:64]
    codes = ["D" if t["state"] == "done" else
             "W" if t["state"] == "waiting" else actions.get(t.get("activity"), "R")
             for t in visible]
    fields = f"{min(len(nodes), 999)} {''.join(codes) or '-'}"
    return fields + " " + _badges(visible) if badges else fields


def _stamp(raw, pattern):
    try:
        stamp = datetime.fromisoformat(raw.replace("Z", "+00:00"))
        return local_time(stamp).strftime(pattern) if stamp.tzinfo else "-"
    except (ValueError, AttributeError, TypeError, OverflowError):
        return "-"


def _weekly(snapshot, countdown=False):
    for w in snapshot.get("windows", []) if snapshot.get("ok") else ():
        value = w.get("remainingPercent")
        if (w.get("windowMinutes") == 10080 and w.get("status") == "observed"
                and type(value) in (float, int) and 0 <= value <= 100):
            reset = _stamp(w.get("resetsAt"), "%m%d%H%M")
            updated = _stamp(snapshot.get("observedAt"), "%H%M")
            stale = int(snapshot.get("status") == "stale")
            summary = f"{int(value + 0.5)} {stale} {reset} {updated}"
            if not countdown:
                return summary
            # The C3 has no network clock. Send seconds from the current host
            # clock, never from the potentially stale observation timestamp.
            seconds = -1
            if reset != "-":
                deadline = datetime.fromisoformat(w["resetsAt"].replace("Z", "+00:00"))
                remaining = math.ceil(deadline.timestamp() - time.time())
                if 0 <= remaining <= 999999:
                    seconds = remaining
            return f"{summary} {seconds}"
    return "-1 0 - - -1" if countdown else "-1 0 - -"


def _tokens(snapshot, month=False, details=False):
    missing = "0 " if month else ""
    if not snapshot.get("ok"):
        return missing + ("L" if snapshot.get("loading") else "X")
    try:
        week = snapshot["week"]
        days = [date.fromisoformat(d) for d in snapshot["days"]]
        if (len(week) != 7 or len(days) != 7
                or any(type(n) is not int or not 0 <= n < 2**53 for n in week)
                or any(b-a != timedelta(days=1) for a, b in zip(days, days[1:]))):
            return missing + "X"
        if details:
            inputs, outputs = _breakdown(week, snapshot.get("inputs"), snapshot.get("outputs"))
            tail = " ".join("-" if n is None else str(n) for n in inputs + outputs)
        else:
            tail = snapshot["levels"]
            if not re.fullmatch("[0-7]{365}", tail):
                return missing + "X"
    except (TypeError, ValueError, KeyError):
        return missing + "X"
    dates = "".join(d.strftime("%d") for d in days)
    stale = int(bool(snapshot.get("stale")))
    prefix = f"{days[-1].month} " if month else ""
    return f"{prefix}{stale} {dates} {' '.join(map(str, week))} {tail}"


def _surface_waits(nodes):
    """Beyond the 64-node wire limit, reserve tail seats for hidden waits."""
    if not nodes or len(nodes) <= 64:
        return nodes
    pending = [i for i in range(64, len(nodes)) if nodes[i]["state"] == "waiting"]
    seats = [i for i in range(64) if nodes[i]["state"] != "waiting"]
    size = min(len(seats), len(pending))
    if not size:
        return nodes
    shown = nodes.copy()
    for i, j in zip(seats[-size:], pending):
        # Reuse the vacancy's coordinates so neighbouring badges don't move.
        shown[i] = dict(nodes[j], slot=nodes[i].get("slot"), color=nodes[i].get("color"))
        shown[j] = nodes[i]
    return shown


def frame(chats, quota, tokens):
    """Transmit only activity codes, weekly quota and aggregated Token usage."""
    return f"P2 {_tasks(_nodes(chats))} {_weekly(quota)} {_tokens(tokens)}\n".encode("ascii")


class Feed:
    def __init__(self):
        self.chats = PrismTasks()
        self.quota = PrismQuota()
        self.tokens = PrismTokens()
        self.tokens.snapshot()
        # Vary the first id across bridge restarts while the board stays on.
        self.sequence = secrets.randbelow(MAX_SEQ)
        self.reset_link(reconnecting=False)

    def reset_link(self, reconnecting=True):
        # On reconnect, the board may have restarted or have a different
        # layout. Ignore completions which happened during the gap.
        self.reconnecting = reconnecting
        self.pending = None
        self.acked_ids = self.sent_ids = ()
        self.uncertain_layout = False
        self.last_results = {}

    def ack(self):
        self.acked_ids = self.sent_ids
        self.uncertain_layout = False
        self.pending = None

    def read(self, p3=False, p4=False, p5=False, p6=False, p7=False, p8=False):
        chats = self.chats.snapshot("chats")
        quota, tokens = self.quota.snapshot(), self.tokens.snapshot()
        versions = (True, p3, p4, p5, p6, p7, p8)
        version = max(v for v, enabled in enumerate(versions, start=2) if enabled)
        positioned = version >= 5
        if not positioned:
            self.acked_ids = self.sent_ids = ()
            self.uncertain_layout = False
            self.last_results = {}
        if version == 2:
            self.pending = None
            if chats.get("ok"):
                self.reconnecting = False
            return frame(chats, quota, tokens)
        # P6 keeps a completed, unread chat in its assigned slot. It is a
        # snapshot node, not a pending result, and vanishes silently on read.
        nodes = _nodes(chats, include_done=version >= 6)
        if version >= 7:
            nodes = _surface_waits(nodes)
        # 'ended' contains this poll's confirmed transitions only. Never infer
        # completion from a smaller task list or a missing snapshot.
        ended = chats.get("ended", {}) if nodes is not None and not self.reconnecting else {}
        if nodes is not None:
            self.reconnecting = False
        mask = "-"
        if positioned:
            # Keep opaque ids on this machine. Match *old* visible positions,
            # not new array indices, slot numbers or recycled colours.
            ids = tuple(t.get("id") for t in nodes or ())
            # Without an ACK the board could have either list, even if the
            # two have the same length. Don't guess positions for new events.
            self.uncertain_layout |= self.sent_ids != self.acked_ids
            self.sent_ids = ids[:64]
            current = set(ids)
            # Two consecutive short turns in the same chat can both finish
            # between polls. Only suppress a repeated observation of one turn.
            observation = chats.get("ended_sequence")
            confirmed = {key: (observation, state) for key, state in ended.items()
                         if key and key not in current and state in RESULTS}
            ended = {key: event[1] for key, event in confirmed.items()
                     if self.last_results.get(key) != event}
            self.last_results = confirmed
            positions = "".join(RESULTS.get(ended.get(key), "-") for key in self.acked_ids)
            if not self.uncertain_layout and positions.strip("-"):
                mask = positions
            if nodes is None:
                self.pending = None
        now = time.monotonic()
        outcomes = ended.values()
        result = "E" if "error" in outcomes else "D" if "done" in outcomes else None
        if result:
            self.sequence = self.sequence % MAX_SEQ + 1
            self.pending = (now + EVENT_TTL, self.sequence, result, mask)
        if self.pending and now >= self.pending[0]:
            self.pending = None
        seq, result, mask = self.pending[1:] if self.pending else (0, "-", "-")
        fields = _tasks(nodes, ACTIONS3, badges=version >= 4)
        if positioned:
            waiting = any(t["state"] == "waiting" for t in nodes or ())
            fields += f" {int(waiting)} {mask}"
        weekly = _weekly(quota, countdown=version >= 7)
        usage = _tokens(tokens, month=version >= 7, details=version >= 8)
        return f"P{version} {seq} {result} {fields} {weekly} {usage}\n".encode("ascii")


def prism_ports(nodes, target=False):
    """Only consider USB serial descendants of Espressif's native JTAG/CDC device."""
    ports = set()
    for node in nodes:
        match = target
        if "idVendor" in node and "idProduct" in node:
            match = (node["idVendor"], node["idProduct"]) == (0x303A, 0x1001)
        path = node.get("IOCalloutDevice", "")
        if match and re.fullmatch(r"/dev/cu\.usbmodem[\w.-]+", path):
            ports.add(path)
        ports.update(prism_ports(node.get("IORegistryEntryChildren", []), match))
    return ports


def _registry_nodes(tree):
    # ioreg -a can fail to open /dev/stdout when stdout is a pipe. Rebuild
    # just the identity fields from its text tree, keeping sibling devices apart.
    roots, stack = [], []
    for line in tree.decode("utf-8", errors="replace").splitlines():
        header = re.match(r"^([ |]*)\+-o ", line)
        if header:
            depth = len(header[1])
            while stack and stack[-1][0] >= depth:
                stack.pop()
            children = stack[-1][1]["IORegistryEntryChildren"] if stack else roots
            node = {"IORegistryEntryChildren": []}
            children.append(node)
            stack.append((depth, node))
        elif stack:
            field = re.fullmatch(r'[ |]*"(idVendor|idProduct|IOCalloutDevice)" = (.+)', line)
            if field:
                key, value = field.groups()
                if key == "IOCalloutDevice":
                    stack[-1][1][key] = value.strip('"')
                elif value.isdecimal():
                    stack[-1][1][key] = int(value)
    return roots


_COM_PORT = re.compile(r"COM[1-9][0-9]*", re.ASCII | re.IGNORECASE)


def discover(requested):
    if sys.platform == "win32" or sys.platform.startswith("linux"):
        from serial.tools.list_ports import comports
        native = (p.device for p in comports() if (p.vid, p.pid) == (0x303A, 0x1001))
        if sys.platform == "win32":
            if requested is not None:
                check_port(requested)
                requested = requested.upper()
            ports = {name.upper() for name in native if name and _COM_PORT.fullmatch(name)}
        else:
            ports = {name for name in native if name and re.fullmatch(r"/dev/ttyACM\d+", name)}
        return choose_port(ports, requested)
    tree = subprocess.check_output(["/usr/sbin/ioreg", "-r", "-l", "-w", "0", "-c", "IOUSBHostDevice"],
                                   timeout=5)
    return choose_port(prism_ports(_registry_nodes(tree)), requested)


def choose_port(ports, requested):
    if requested:
        ports.intersection_update([requested])
    if not ports:
        raise LinkError("no_device", tr("未找到指定的 ESP32-C3 USB 串口", "No matching native ESP32-C3 USB port found"))
    if len(ports) != 1:
        raise LinkError("multiple_devices", tr("找到多个 ESP 串口，请用 --port 指定棱镜", "Multiple ESP devices found. Select the prism with --port"))
    return ports.pop()


def check_port(port):
    if sys.platform == "win32":
        # The Windows serial driver enforces exclusive access when opened.
        if not isinstance(port, str) or not _COM_PORT.fullmatch(port):
            raise LinkError("invalid_port", tr("请输入 Windows 串口名，例如 COM12", "Use a Windows port name such as COM12"))
        return
    lsof = shutil.which("lsof")
    if lsof:
        aliases = [port.replace("/cu.", "/tty.")] if "/cu." in port else []
        busy = subprocess.run([lsof, "-t", port, *aliases], capture_output=True, timeout=5)
        if busy.stdout:
            raise LinkError("busy", tr("串口正在使用，请先停用自启或关闭其他串口程序", "Serial port in use. Disable login sync or close the other serial program first"))


@contextmanager
def serial_port(port):
    check_port(port)
    if sys.platform == "win32":
        from serial import Serial
        try:
            # pySerial expands COM10+ to Win32 device paths internally.
            usb = Serial(port.upper(), 115200, timeout=0.1, write_timeout=1, exclusive=True)
        except OSError as exc:
            raise LinkError("open_failed", tr(f"无法打开 {port}，请检查连接并关闭占用串口的程序",
                                              f"Cannot open {port}. Check the cable and close other serial programs")) from exc
        try:
            yield usb
        finally:
            usb.close()
        return

    import fcntl
    import termios
    fd = os.open(port, os.O_RDWR | os.O_NOCTTY | os.O_NONBLOCK | os.O_NOFOLLOW)
    try:
        fcntl.ioctl(fd, termios.TIOCEXCL)
        attrs = termios.tcgetattr(fd)
        attrs[:6] = [0, 0, termios.CS8 | termios.CREAD | termios.CLOCAL, 0,
                     termios.B115200, termios.B115200]
        attrs[6][termios.VMIN], attrs[6][termios.VTIME] = 1, 0
        termios.tcsetattr(fd, termios.TCSAFLUSH, attrs)
        yield fd
    except termios.error as exc:
        raise ConnectionError(str(exc)) from exc
    finally:
        os.close(fd)


def wait_line(fd, expected):
    choices = (expected,) if isinstance(expected, bytes) else expected
    deadline = time.monotonic() + 7
    buf = b""
    while time.monotonic() < deadline:
        if isinstance(fd, int):
            if not select.select([fd], [], [], max(0, deadline-time.monotonic()))[0]:
                break
            chunk = os.read(fd, 1024)
            if not chunk:
                raise ConnectionError(tr("棱镜已断开", "Prism disconnected"))
        else:
            # Windows select() only handles sockets. A short serial timeout
            # can be empty between fragments of one READY or ACK line.
            chunk = fd.read(min(1024, fd.in_waiting or 1))
            if not chunk:
                continue
        *lines, buf = (buf + chunk).split(b"\n")
        if any(b"CyberAquarium" in line for line in lines):
            raise LinkError("legacy", tr("检测到鱼缸旧固件，未发送数据", "Legacy aquarium firmware detected. No data sent"))
        for line in choices:
            if line in lines or line+b"\r" in lines:
                return line
        if len(buf) > 1024:
            buf = b"!"  # discard this line through its next newline
    if choices[0] in GREETINGS:
        raise TimeoutError(tr("未收到棱镜 READY，未发送数据", "No READY greeting from the prism. No data sent"))
    raise TimeoutError(tr("已发送，未收到 ", "Sent but no reply matching ") + choices[0].decode("ascii"))


def send(fd, data):
    while data:
        if isinstance(fd, int):
            if not select.select([], [fd], [], 1)[1]:
                raise TimeoutError(tr("发送超时", "Timed out sending a frame"))
            count = os.write(fd, data)
        else:
            count = fd.write(data)
        if not count:
            raise ConnectionError(tr("棱镜已断开", "Prism disconnected"))
        data = data[count:]


def run(port=None, once=False):
    diagnostics = SyncDiagnostics()
    if sys.platform == "win32" and port is not None:
        # Reconnecting can find an unplugged board, never a malformed name.
        try:
            diagnostics.start("open")
            check_port(port)
        except ConnectionError as exc:
            diagnostics.failed(exc)
            print(exc, file=sys.stderr, flush=True)
            return 1
    previous = None
    diagnostics.start("collect")
    feed = Feed()
    if os.environ.get("CODEX_PRISM_LOGIN") == "1":
        print(tr("登录同步已启动，等待棱镜接入。", "Login sync started. Waiting for the prism."), flush=True)
    else:
        print(tr("正在寻找 Codex 棱镜。保持窗口打开以同步，按 Control+C 停止。", "Looking for Codex Prism. Keep this window open to sync. Press Ctrl+C to stop."), flush=True)
    while True:
        try:
            diagnostics.start("discover")
            device = discover(port)
            diagnostics.start("open")
            with serial_port(device) as fd:
                # Boards advertise newest first, then older versions. Never
                # answer a lower compatibility line in the same poll.
                diagnostics.start("ready")
                ready = wait_line(fd, GREETINGS)
                missed = 0
                while True:
                    ack = REPLIES.get(ready, ACK)
                    diagnostics.start("collect")
                    data = feed.read(p3=ready == READY3, p4=ready == READY4,
                                     p5=ready == READY5, p6=ready == READY6,
                                     p7=ready == READY7, p8=ready == READY8)
                    diagnostics.start("send")
                    send(fd, data)
                    diagnostics.start("ack")
                    if once:
                        print(data.decode("ascii").strip().split(" ", 7)[:7], flush=True)
                    if ack != ACK:
                        if wait_line(fd, ack if once else (ack, ready)) == ready:
                            # A new poll arrived without the ACK. Reuse the
                            # event id, but always send the freshest state.
                            missed += 1
                            if missed >= 3:
                                raise LinkError("missed_ack", tr("连续三次未收到 ", "Three consecutive polls without ") + ack.decode("ascii"))
                            diagnostics.failed(LinkError("missed_ack", ""))
                            continue
                        missed = 0
                        feed.ack()
                    else:
                        wait_line(fd, ACK)
                    diagnostics.acked()
                    if once:
                        print(ack.decode("ascii"), flush=True)
                        return 0
                    if previous != device:
                        print(tr(f"已连接 {device}，正在同步 Home、Token 用量和周额度。", f"Connected to {device}. Syncing Home, tokens and weekly quota."), flush=True)
                        previous = device
                    # Allow upgrades if the port first opened midway through
                    # a poll, without falling back until the next connection.
                    choices = GREETINGS[:GREETINGS.index(ready)+1] if ready in REPLIES else GREETINGS
                    diagnostics.start("ready")
                    ready = wait_line(fd, choices)
        except (OSError, subprocess.SubprocessError) as exc:
            diagnostics.failed(exc)
            feed.reset_link()
            reason = str(exc)
            if previous != reason:
                print(reason + ("" if once else tr("，等待重新连接。", ". Waiting to reconnect.")), flush=True)
                previous = reason
            if once:
                return 1
            time.sleep(3)


if __name__ == "__main__":
    args = argparse.ArgumentParser(description=tr("通过 USB 同步 Codex 工作状态、周额度和 Token 用量", "Sync Codex activity, weekly quota and token usage over USB"))
    args.add_argument("--port", help=tr("指定 ESP32-C3 串口，例如 COM12 或 /dev/ttyACM0", "ESP32-C3 serial port, e.g. COM12 or /dev/ttyACM0"))
    args.add_argument("--once", action="store_true", help=tr("收到握手后仅发送一帧", "Send a single frame after the handshake"))
    options = args.parse_args()
    try:
        sys.exit(run(options.port, options.once))
    except KeyboardInterrupt:
        pass
