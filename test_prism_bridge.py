"""Protocol and discovery tests using synthetic data and mock I/O only."""
from contextlib import nullcontext
from datetime import timedelta, timezone
import os
import time
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

import prism_bridge as bridge


def snapshot(*actions, parent="done"):
    return dict(ok=True, parent=parent, tasks=[
        dict(id="private", state="working", activity=kind) for kind in actions])


def chats(ids, waiting=(), **ended):
    return dict(ok=True, ended=ended, tasks=[
        dict(id=key, state="waiting" if key in waiting else "working", activity="coding",
             slot=i % 8, color=i % 8, title="secret") for i, key in enumerate(ids)])


def device(path, vendor=0x303a, product=0x1001):
    return f'''+-o Device  <class IOUSBHostDevice>
  |   "idVendor" = {vendor}
  |   "idProduct" = {product}
  +-o IOUSBHostInterface@1  <class IOUSBHostInterface>
  | +-o IOSerialBSDClient  <class IOSerialBSDClient>
  |       "IOCalloutDevice" = "{path}"
'''.encode()


class BridgeTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch("prism_bridge.SyncDiagnostics"))
        # Keep locale detection out of the ioreg and POSIX I/O mocks.
        self.enterContext(patch.dict(os.environ, CODEX_PRISM_LANG="en"))

    def use_utc_plus_eight(self):
        zone = timezone(timedelta(hours=8))
        self.enterContext(patch("prism_bridge.local_time", side_effect=lambda t: t.astimezone(zone)))

    @unittest.skipUnless(hasattr(time, "tzset"), "Requires POSIX TZ rules")
    def test_local_clock_uses_each_instants_utc_offset(self):
        self.addCleanup(time.tzset)
        self.enterContext(patch.dict(os.environ, TZ="EST5EDT,M3.2.0,M11.1.0"))
        time.tzset()
        self.assertEqual(bridge._stamp("2026-03-08T06:59:00Z", "%H%M"), "0159")
        self.assertEqual(bridge._stamp("2026-03-08T07:01:00Z", "%H%M"), "0301")
        self.assertEqual(bridge._stamp("2027-01-01T01:00:00Z", "%m%d%H%M"), "12312000")
        self.assertEqual(bridge._stamp("2026-11-01T05:30:00Z", "%H%M"), "0130")
        self.assertEqual(bridge._stamp("2026-11-01T06:30:00Z", "%H%M"), "0130")

    def make_feed(self, *polls):
        with patch("prism_bridge.PrismTasks"), patch("prism_bridge.PrismQuota"), \
                patch("prism_bridge.PrismTokens"):
            feed = bridge.Feed()
        feed.chats.snapshot.side_effect = polls
        feed.quota.snapshot.return_value = {}
        feed.tokens.snapshot.return_value = {}
        feed.sequence = bridge.MAX_SEQ - 1
        return feed

    def test_p6_unread_node_keeps_seat_and_retires_silently(self):
        initial = chats("abc", "b")
        held = chats("abc", "b")
        held["tasks"][0].update(state="done", activity="done", recent=False)
        after = dict(held, tasks=held["tasks"][1:])
        alone = dict(held, tasks=held["tasks"][:1])
        feed = self.make_feed(initial, held, held, after, alone, chats(""))
        for expected in (b"3 CWC AJS 1", b"3 DWC AJS 1", b"3 DWC AJS 1", b"2 WC JS 1",
                         b"1 D A 0", b"0 - - 0"):
            self.assertEqual(feed.read(p6=True), b"P6 0 - " + expected + b" - -1 0 - - X\n")
            feed.ack()

    def test_p6_only_transmits_held_nodes_to_capable_boards(self):
        held = chats("ab")
        held["tasks"][0].update(state="done", activity="done")
        feed = self.make_feed(*([held]*5))
        self.assertEqual(feed.read(), b"P2 1 C -1 0 - - X\n")
        self.assertEqual(feed.read(p3=True), b"P3 0 - 1 C -1 0 - - X\n")
        self.assertEqual(feed.read(p4=True), b"P4 0 - 1 C J -1 0 - - X\n")
        self.assertEqual(feed.read(p5=True), b"P5 0 - 1 C J 0 - -1 0 - - X\n")
        feed.ack()
        self.assertEqual(feed.read(p6=True), b"P6 0 - 2 DC AJ 0 - -1 0 - - X\n")

    def test_p6_simultaneous_hold_error_read_and_reconnect(self):
        held = chats("abc")
        held["tasks"][0].update(state="done", activity="done")
        error = dict(held, tasks=held["tasks"][:2], ended={"c": "error"}, ended_sequence=3)
        feed = self.make_feed(held, error, error, dict(held, tasks=held["tasks"][1:2]))
        feed.read(p6=True)
        feed.ack()
        self.assertEqual(feed.read(p6=True), b"P6 2147483647 E 2 DC AJ 0 --E -1 0 - - X\n")
        feed.reset_link()
        self.assertEqual(feed.read(p6=True), b"P6 0 - 2 DC AJ 0 - -1 0 - - X\n")
        feed.ack()
        self.assertEqual(feed.read(p6=True), b"P6 0 - 1 C J 0 - -1 0 - - X\n")

    def test_consecutive_turns_not_confused_with_repeat_observations(self):
        first = dict(chats("", a="done"), ended_sequence=52)
        second = dict(first, ended_sequence=53)
        for protocol in ("p5", "p6", "p7", "p8"):
            feed = self.make_feed(first, second, second)
            for event in ((b"2147483647", b"D"), (b"1", b"D"), (b"0", b"-")):
                self.assertEqual(tuple(feed.read(**{protocol: True}).split()[1:3]), event)
                feed.ack()

    def test_missing_ack_after_equal_length_replacement_suppresses_wrong_marker(self):
        for protocol in ("p5", "p6", "p7", "p8"):
            # A,B acknowledged, B,C received on board but its ACK lost.
            # B's completion must never display on cancelled C's slot.
            feed = self.make_feed(chats("ab"), chats("bc", a="stopped"),
                                  chats("de", b="done", c="stopped"), chats("d", e="error"))
            read = lambda: feed.read(**{protocol: True}).split()
            read()
            feed.ack()
            read()
            first = read()
            self.assertEqual((first[2], first[7]), (b"D", b"-"))
            feed.ack()
            second = read()
            self.assertEqual((second[2], second[7]), (b"E", b"-E"))

    def test_p5_mask_uses_previous_ack_and_only_confirmed_results(self):
        change = chats("efb", "f", a="done", c="error", d="stopped", unknown="done")
        feed = self.make_feed(chats("abcde"), change, change, chats("eb", f="stopped"),
                              chats("b", transient="done"), {}, chats(""))
        self.assertEqual(feed.read(p5=True), b"P5 0 - 5 CCCCC AJSbk 0 - -1 0 - - X\n")
        feed.ack()
        self.assertEqual(feed.read(p5=True), b"P5 2147483647 E 3 CWC AJS 1 D-E-- -1 0 - - X\n")
        feed.ack()
        self.assertEqual(feed.read(p5=True), b"P5 0 - 3 CWC AJS 1 - -1 0 - - X\n")
        feed.ack()
        self.assertEqual(feed.read(p5=True), b"P5 0 - 2 CC AJ 0 - -1 0 - - X\n")
        feed.ack()
        # A whole turn between two polls has no known position.
        self.assertEqual(feed.read(p5=True), b"P5 1 D 1 C A 0 - -1 0 - - X\n")
        feed.ack()
        self.assertEqual(feed.read(p5=True), b"P5 0 - -1 - - 0 - -1 0 - - X\n")
        self.assertEqual(feed.read(p5=True), b"P5 0 - 0 - - 0 - -1 0 - - X\n")

    def test_p5_ack_retry_uses_stable_mask_and_new_live_state(self):
        feed = self.make_feed(chats("abc"), chats("abc", "b"), chats("da", b="done"),
                              chats("eda", "e"), chats("ed", a="error"), chats("ed"))
        with patch("prism_bridge.time.monotonic", side_effect=[100, 101, 102, 104, 106, 110]):
            feed.read(p5=True)
            feed.ack()
            feed.read(p5=True)  # action changed, but the positions are unambiguous
            self.assertEqual(feed.read(p5=True), b"P5 2147483647 D 2 CC AJ 0 -D- -1 0 - - X\n")
            self.assertEqual(feed.read(p5=True), b"P5 2147483647 D 3 WCC AJS 1 -D- -1 0 - - X\n")
            feed.ack()
            self.assertEqual(feed.read(p5=True), b"P5 1 E 2 CC AJ 0 --E -1 0 - - X\n")
            self.assertEqual(feed.read(p5=True), b"P5 0 - 2 CC AJ 0 - -1 0 - - X\n")

    def test_p5_reconnect_resets_layout_and_pending_result(self):
        feed = self.make_feed(chats("abc"), chats("bc", a="error"), chats("c", b="done"),
                              chats("", c="done"))
        feed.read(p5=True)
        feed.ack()
        self.assertEqual(feed.read(p5=True).split()[7], b"E--")
        feed.reset_link()
        self.assertEqual(feed.read(p5=True), b"P5 0 - 1 C A 0 - -1 0 - - X\n")
        feed.ack()
        self.assertEqual(feed.read(p5=True), b"P5 1 D 0 - - 0 D -1 0 - - X\n")

    def test_p4_preserves_chat_order_and_badges_without_ids(self):
        chats = snapshot("coding", "thinking", "testing")
        for task, (slot, color) in zip(chats["tasks"], [(0, 0), (5, 1), (3, 2)]):
            task.update(slot=slot, color=color, title="do not transmit")
        chats["tasks"].insert(1, dict(state="done", id="hidden"))
        remaining = dict(chats, tasks=chats["tasks"][2:], ended={"private": "done"})
        feed = self.make_feed(chats, remaining, snapshot(), {}, chats, chats)
        self.assertEqual(feed.read(p4=True), b"P4 0 - 3 CHT Apa -1 0 - - X\n")
        self.assertEqual(feed.read(p4=True), b"P4 2147483647 D 2 HT pa -1 0 - - X\n")
        feed.ack()
        self.assertEqual(feed.read(p4=True), b"P4 0 - 0 - - -1 0 - - X\n")
        self.assertEqual(feed.read(p4=True), b"P4 0 - -1 - - -1 0 - - X\n")
        self.assertEqual(feed.read(p3=True), b"P3 0 - 3 CHT -1 0 - - X\n")
        self.assertEqual(feed.read(), b"P2 3 CHT -1 0 - - X\n")

    def test_p4_pages_cover_full_alphabet(self):
        chats = snapshot(*(["working"] * 65))
        expected = []
        for i, task in enumerate(chats["tasks"]):
            slot, color = i % 8, (i // 8 + i) % 8
            task.update(slot=slot, color=color)
            expected.append(bridge.BADGES[slot * 8 + color])
        fields = self.make_feed(chats).read(p4=True).decode("ascii").split()
        self.assertEqual(fields[3:6], ["65", "R" * 64, "".join(expected[:64])])
        self.assertCountEqual(fields[5], "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_")

    def test_p3_actions_new_results_and_ack(self):
        tasks = snapshot("working", "thinking", "coding", "testing", "search", "tool")
        tasks["tasks"][-1]["state"] = "waiting"
        done = dict(tasks, ended={"private": "done"})
        error = dict(tasks, ended={"private": "done", "other": "error"})
        feed = self.make_feed(tasks, done, tasks, error, dict(tasks, ended={"a": "stopped"}),
                              {"ok": False, "ended": {"a": "done"}}, done)
        suffix = b"6 RHCTRW -1 0 - - X\n"
        self.assertEqual(feed.read(True), b"P3 0 - " + suffix)
        self.assertEqual(feed.read(True), b"P3 2147483647 D " + suffix)
        feed.ack()
        self.assertEqual(feed.read(True), b"P3 0 - " + suffix)
        self.assertEqual(feed.read(True), b"P3 1 E " + suffix)
        feed.ack()
        self.assertEqual(feed.read(True), b"P3 0 - " + suffix)
        self.assertEqual(feed.read(True), b"P3 0 - -1 - -1 0 - - X\n")
        self.assertEqual(feed.read(), b"P2 6 RHCTSW -1 0 - - X\n")

    def test_p3_retry_expires_even_without_ack(self):
        feed = self.make_feed(dict(snapshot(), ended={"private": "done"}),
                              snapshot("testing"), snapshot("working"))
        with patch("prism_bridge.time.monotonic", side_effect=[100, 102, 104]):
            self.assertEqual(feed.read(True), b"P3 2147483647 D 0 - -1 0 - - X\n")
            self.assertEqual(feed.read(True), b"P3 2147483647 D 1 T -1 0 - - X\n")
            self.assertEqual(feed.read(True), b"P3 0 - 1 R -1 0 - - X\n")

    def test_full_packets_fit_board_and_keep_quota_and_tokens(self):
        tasks = dict(snapshot(*(["testing"] * 999)), ended={"private": "done"})
        feed = self.make_feed(tasks)
        quota = dict(ok=True, status="stale", observedAt="2026-12-27T23:08:02Z", windows=[
            dict(windowMinutes=10080, status="observed", remainingPercent=100,
                 resetsAt="2027-01-04T09:56:37+08:00")])
        tokens = dict(ok=True, days=["2026-12-"+str(d) for d in range(25, 32)],
                      week=[2**53 - 1] * 7, levels="7" * 365, stale=True)
        feed.quota.snapshot.return_value = quota
        feed.tokens.snapshot.return_value = tokens
        data = feed.read(p3=True)
        self.assertLess(len(data), 768)
        self.assertEqual(data, b"P3 2147483647 D " + bridge.frame(tasks, quota, tokens)[3:])
        feed.chats.snapshot.side_effect = [tasks]
        feed.sequence = bridge.MAX_SEQ - 1
        p4 = feed.read(p4=True)
        self.assertLess(len(p4), 768)
        self.assertEqual(p4.split()[:5], [b"P4", b"2147483647", b"D", b"999", b"T"*64])
        self.assertEqual(len(p4.split()[5]), 64)
        self.assertEqual(p4.split()[6:], data.split()[5:])
        old = ["old"+str(i) for i in range(65)]
        new = ["new"+str(i) for i in range(999)]
        feed.chats.snapshot.side_effect = [chats(old), chats(new, [new[65]], **dict.fromkeys(old, "done"))]
        feed.sequence = bridge.MAX_SEQ - 1
        feed.read(p5=True)
        feed.ack()
        p5 = feed.read(p5=True)
        self.assertLess(len(p5), 768)
        self.assertEqual(p5.split()[:5], [b"P5", b"2147483647", b"D", b"999", b"C"*64])
        self.assertEqual(p5.split()[6:8], [b"1", b"D"*64])
        self.assertEqual(p5.split()[8:], data.split()[5:])
        held = chats(new, [new[65]], **dict.fromkeys(old, "error"))
        for t in held["tasks"][:64]:
            t.update(state="done", activity="done")
        feed.chats.snapshot.side_effect = [chats(old), held]
        feed.sequence = bridge.MAX_SEQ - 1
        feed.read(p6=True)
        feed.ack()
        p6 = feed.read(p6=True)
        self.assertLess(len(p6), 768)
        self.assertEqual(p6.split()[:5], [b"P6", b"2147483647", b"E", b"999", b"D"*64])
        self.assertEqual(p6.split()[6:8], [b"1", b"E"*64])
        self.assertEqual(p6.split()[8:], data.split()[5:])
        feed.chats.snapshot.side_effect = [chats(old), held]
        feed.sequence = bridge.MAX_SEQ - 1
        feed.read(p7=True)
        feed.ack()
        with patch("prism_bridge.time.time", return_value=bridge.datetime.fromisoformat(
                "2026-12-28T09:56:37+08:00").timestamp()):
            p7 = feed.read(p7=True)
        self.assertLess(len(p7), 768)
        self.assertEqual(p7.split()[1:4], p6.split()[1:4])
        self.assertEqual(p7.split()[4], b"D"*63+b"W")
        self.assertEqual(p7.split()[5:12], p6.split()[5:12])
        self.assertEqual(p7.split()[12:14], [b"604800", b"12"])
        self.assertEqual(p7.split()[14:], p6.split()[12:])
        # P8 replaces the heatmap with two groups of seven 16-digit counts.
        # All 64 seats and 64 previous-position errors must still fit.
        feed.chats.snapshot.side_effect = [chats(old), held]
        feed.sequence = bridge.MAX_SEQ - 1
        tokens.pop("levels")
        tokens.update(inputs=[2**52] * 7, outputs=[2**52 - 1] * 7)
        feed.read(p8=True)
        feed.ack()
        with patch("prism_bridge.time.time", return_value=bridge.datetime.fromisoformat(
                "2026-12-28T09:56:37+08:00").timestamp()):
            p8 = feed.read(p8=True)
        self.assertLess(len(p8), 768)
        self.assertEqual(p8.split()[:23], [b"P8"] + p7.split()[1:-1])
        self.assertEqual(p8.split()[23:], [b"4503599627370496"]*7 + [b"4503599627370495"]*7)
        self.assertEqual(feed.sent_ids, tuple(new[:63] + [new[65]]))

    def test_p8_token_details_keep_zeros_and_unknowns_in_day_order(self):
        days = [str(bridge.date(2026, 12, 27)+bridge.timedelta(days=i)) for i in range(7)]
        tokens = dict(ok=True, days=days, week=list(range(7)), stale=True)
        prefix = "1 1 27282930310102 0 1 2 3 4 5 6 "
        self.assertEqual(bridge._tokens(tokens, True, True), prefix + " ".join(["-"] * 14))
        tokens.update(inputs=[0, 1, 0, None, True, 2**53, 3], outputs=[0, 0, 2, 1, 4, -1, 2],
                      levels="ignored", title="private")
        self.assertEqual(bridge._tokens(tokens, True, True), prefix + "0 1 0 - - - - 0 0 2 1 4 - -")
        self.assertEqual(bridge._tokens(tokens, True), "0 X")
        self.assertEqual(bridge._tokens(dict(tokens, week=[2**53]*7), True, True), "0 X")
        self.assertEqual(bridge._tokens(dict(tokens, days=days[::-1]), True, True), "0 X")
        self.assertEqual(bridge._tokens({"loading": True}, True, True), "0 L")

    def test_countdown_uses_live_clock_and_final_month_across_new_year(self):
        self.use_utc_plus_eight()
        quota = dict(ok=True, status="stale", observedAt="2026-12-27T23:08:02Z", windows=[
            dict(windowMinutes=10080, status="observed", remainingPercent=30,
                 resetsAt="2027-01-01T00:00:01Z")])
        epoch = bridge.datetime.fromisoformat("2027-01-01T00:00:00+00:00").timestamp()
        with patch("prism_bridge.time.time", return_value=epoch+.4):
            self.assertEqual(bridge._weekly(quota, True), "30 1 01010800 0708 1")
        with patch("prism_bridge.time.time", return_value=epoch+30):
            self.assertTrue(bridge._weekly(quota, True).endswith(" -1"))
        quota["windows"][0]["resetsAt"] = None
        self.assertEqual(bridge._weekly(quota, True), "30 1 - 0708 -1")
        days = [str(bridge.date(2026, 12, 27)+bridge.timedelta(days=i)) for i in range(7)]
        tokens = dict(ok=True, days=days, week=[0]*7, levels="0"*365)
        self.assertTrue(bridge._tokens(tokens, True).startswith("1 0 27282930310102 "))
        self.assertEqual(bridge._tokens({"loading": True}, True), "0 L")

    def test_actions_quotas_and_privacy(self):
        self.use_utc_plus_eight()
        chats = snapshot("coding", "search", "testing", "docs", "thinking",
                         "collab", "tool", "unrecognized")
        chats["tasks"][0]["state"] = "waiting"
        quota = dict(ok=True, status="stale", observedAt="2026-12-27T23:08:02Z", windows=[
            dict(windowMinutes=10080, status="observed", remainingPercent=72.5,
                 resetsAt="2027-01-04T09:56:37+08:00"),
            dict(windowMinutes=300, status="awaiting_reset_refresh", remainingPercent=81)])
        self.assertEqual(bridge.frame(chats, quota, {}), b"P2 8 WSTDHAUR 73 1 01040956 0708 X\n")
        self.assertEqual(bridge.frame({}, {}, {}), b"P2 -1 - -1 0 - - X\n")
        self.assertEqual(bridge.frame(snapshot(), snapshot(parent="working"), {}),
                         b"P2 0 - -1 0 - - X\n")

    def test_paging_and_limits(self):
        chats = snapshot(*(["coding"]*8 + ["testing"]))
        q = dict(ok=True, status="observed", windows=[
            dict(windowMinutes=w, status="observed", remainingPercent=p)
            for w,p in [(300,0), (10080,100)]])
        self.assertEqual(bridge.frame(chats, q, {}), b"P2 9 CCCCCCCCT 100 0 - - X\n")
        self.assertTrue(bridge.frame(snapshot(*(["search"]*1000)), {}, {}).startswith(b"P2 999 "+b"S"*64+b" "))

    def test_token_days_order_and_privacy(self):
        tokens = dict(ok=True, days=["2026-12-"+str(d) for d in range(26,32)]+["2027-01-01"],
                      week=[0,1,2,3,4,5,12345678900], levels="1"*365, extra="private")
        result = bridge.frame(snapshot("coding"), {}, tokens)
        self.assertEqual(result, b"P2 1 C -1 0 - - 0 26272829303101 0 1 2 3 4 5 12345678900 "+b"1"*365+b"\n")
        self.assertLess(len(result),768)
        self.assertEqual(bridge._tokens(dict(tokens,levels="8"*365)), "X")
        self.assertEqual(bridge._tokens(dict(tokens,days=tokens["days"][::-1])), "X")
        self.assertEqual(bridge._tokens(dict(tokens,week=[-1]*7)), "X")
        self.assertEqual(bridge._tokens(dict(ok=False,loading=True)), "L")

    @patch("prism_bridge.sys.platform", "darwin")
    @patch("prism_bridge.subprocess.check_output")
    def test_discovery_refuses_ambiguous_or_unrelated_ports(self, ioreg):
        port = "/dev/cu.usbmodem101"
        tree = device(port) + device("/dev/cu.usbmodem11", product=1) + device("/dev/cu.Bluetooth")
        ioreg.return_value = tree
        self.assertEqual(bridge.discover(None), port)
        ioreg.return_value = tree + device("/dev/cu.usbmodem999")
        with self.assertRaises(ConnectionError):
            bridge.discover(None)
        self.assertEqual(bridge.discover(port), port)
        with self.assertRaises(ConnectionError):
            bridge.discover("/dev/cu.usbmodem11")

    def simulate(self, chunks, feed=None, once=True):
        sent = bytearray()
        def write(_, data):
            sent.extend(data[:3])
            return len(data[:3])
        def ready(r, w, *_):
            return r, w, []
        if feed is None:
            feed = Mock()
            feed.read.return_value = b"P2 0 - -1 0 - - X\n"
        with patch("prism_bridge.discover", return_value="mock"), \
             patch("prism_bridge.serial_port", return_value=nullcontext(5)), \
             patch("prism_bridge.Feed", return_value=feed), \
             patch("prism_bridge.select.select", side_effect=ready), \
             patch("prism_bridge.os.read", side_effect=chunks), \
             patch("prism_bridge.os.write", side_effect=write), patch("builtins.print"):
            try:
                return bridge.run(once=once), bytes(sent)
            except KeyboardInterrupt:
                return None, bytes(sent)

    def test_p3_dual_greeting_and_missing_ack(self):
        hello = bridge.READY3 + b"\r\n" + bridge.READY + b"\r\n"
        feed = self.make_feed(dict(snapshot(), ended={"a": "done"}), snapshot("coding"),
                              snapshot("thinking"))
        chunks = [hello, hello[:7], hello[7:], b"P3 OK\n", bridge.READY3+b"\n",
                  bridge.READY+b"\n", b"P3 OK\r\n", KeyboardInterrupt]
        status, sent = self.simulate(chunks, feed, once=False)
        self.assertIsNone(status)
        self.assertEqual(sent, b"P3 2147483647 D 0 - -1 0 - - X\n"
                               b"P3 2147483647 D 1 C -1 0 - - X\n"
                               b"P3 0 - 1 H -1 0 - - X\n")
        self.assertEqual(self.simulate([hello, b"P2 OK\n", b""], self.make_feed(snapshot()))[0], 1)
        self.assertEqual(self.simulate([hello, b"P3 OK\n"], self.make_feed(snapshot())),
                         (0, b"P3 0 - 0 - -1 0 - - X\n"))

    def test_p4_negotiation_split_and_coalesced_compatibility_lines(self):
        compat = bridge.READY3 + b"\r\n" + bridge.READY + b"\r\n"
        hello = bridge.READY4 + b"\r\n" + compat
        tasks = snapshot("coding")
        tasks["tasks"][0].update(slot=7, color=7)
        feed = self.make_feed(dict(tasks, ended={"a": "error"}), tasks, tasks)
        chunks = [hello, hello[:8], hello[8:], b"P4 OK\n", bridge.READY4+b"\n",
                  compat, b"P4 OK\r\n", KeyboardInterrupt]
        retry = b"P4 2147483647 E 1 C _ -1 0 - - X\n"
        self.assertEqual(self.simulate(chunks, feed, once=False),
                         (None, 2 * retry + b"P4 0 - 1 C _ -1 0 - - X\n"))
        self.assertEqual(self.simulate([hello, b"P3 OK\n", b""], self.make_feed(tasks))[0], 1)
        # Connect between the P4 and P3 lines, upgrade at the next full poll.
        chunks = [compat, b"P3 OK\n", hello, b"P4 OK\n", KeyboardInterrupt]
        self.assertEqual(self.simulate(chunks, self.make_feed(tasks, tasks), once=False),
                         (None, b"P3 0 - 1 C -1 0 - - X\nP4 0 - 1 C _ -1 0 - - X\n"))
        # Existing P2 and P3 callers can still explicitly select their greeting.
        for expected in (bridge.READY, bridge.READY3, bridge.READY4):
            with patch("prism_bridge.select.select", return_value=([5], [], [])), \
                    patch("prism_bridge.os.read", return_value=hello):
                self.assertEqual(bridge.wait_line(5, expected), expected)

    def test_p5_handshake_and_no_ack(self):
        hello = b"\r\n".join(bridge.GREETINGS[bridge.GREETINGS.index(bridge.READY5):]) + b"\r\n"
        feed = self.make_feed(chats("abc"), chats("ac", b="error"), chats("a", "a"))
        chunks = [hello, b"P5 OK\n", hello, hello[:10], hello[10:], b"P5 OK\n", KeyboardInterrupt]
        self.assertEqual(self.simulate(chunks, feed, once=False),
                         (None, b"P5 0 - 3 CCC AJS 0 - -1 0 - - X\n"
                                b"P5 2147483647 E 2 CC AJ 0 -E- -1 0 - - X\n"
                                b"P5 2147483647 E 1 W A 1 -E- -1 0 - - X\n"))
        self.assertEqual(self.simulate([hello, b"P4 OK\n", b""], self.make_feed(chats("")))[0], 1)

    def test_p6_greeting_ignores_lower_versions_and_retries_ack(self):
        hello = b"\r\n".join(bridge.GREETINGS[bridge.GREETINGS.index(bridge.READY6):]) + b"\r\n"
        held = chats("ab", "b")
        held["tasks"][0].update(state="done", activity="done")
        chunks = [hello, hello[:9], hello[9:], b"P6 OK\r\n", KeyboardInterrupt]
        self.assertEqual(self.simulate(chunks, self.make_feed(held, held), once=False),
                         (None, 2*b"P6 0 - 2 DW AJ 1 - -1 0 - - X\n"))
        self.assertEqual(self.simulate([hello, b"P5 OK\n", b""], self.make_feed(held))[0], 1)

    def test_p7_prefers_freshest_protocol_and_rejects_older_ack(self):
        hello = b"\r\n".join(bridge.GREETINGS[bridge.GREETINGS.index(bridge.READY7):]) + b"\r\n"
        group = chats("abcdefghi", "i")
        self.assertEqual(self.simulate([hello[:8], hello[8:], b"P7 OK\n"], self.make_feed(group)),
                         (0, b"P7 0 - 9 CCCCCCCCW AJSbkt2_A 1 - -1 0 - - -1 0 X\n"))
        self.assertEqual(self.simulate([hello,b"P6 OK\n",b""], self.make_feed(group))[0], 1)

    def test_p8_handshake_upgrade_and_ack(self):
        compat = b"\r\n".join(bridge.GREETINGS[bridge.GREETINGS.index(bridge.READY7):]) + b"\r\n"
        hello = b"CODEXPRISM/8 READY\r\n" + compat
        held = chats("ab", "b")
        held["tasks"][0].update(state="done", activity="done")
        after = dict(held, tasks=held["tasks"][1:])
        chunks = [compat, b"P7 OK\n", hello[:12], hello[12:], b"P8 OK\n",
                  hello, b"P8 OK\r\n", KeyboardInterrupt]
        self.assertEqual(self.simulate(chunks, self.make_feed(held, held, after), once=False),
                         (None, b"P7 0 - 2 DW AJ 1 - -1 0 - - -1 0 X\n"
                                b"P8 0 - 2 DW AJ 1 - -1 0 - - -1 0 X\n"
                                b"P8 0 - 1 W J 1 - -1 0 - - -1 0 X\n"))
        self.assertEqual(self.simulate([hello, b"P7 OK\n", b""], self.make_feed(held))[0], 1)

    def test_split_ready_partial_writes_and_ack(self):
        self.assertEqual(self.simulate([b"start\nCODEXPRI", b"SM/2 READY\r\n",
                                        b"status\nP2 O", b"K\n"]),
                         (0, b"P2 0 - -1 0 - - X\n"))
        status, data = self.simulate([bridge.READY+b"\n", b""])
        self.assertEqual(status, 1)
        self.assertTrue(data)

    def test_old_wrong_or_partial_greeting_never_writes(self):
        for chunk in (b"CyberAquarium frames=314\n", b"prefix CODEXPRISM/1 READY\n",
                      b"CODEXPRISM/1 READY\n", b"prefix CODEXPRISM/2 READY\n", bridge.READY, b""):
            self.assertEqual(self.simulate([chunk, b""]), (1, b""))

    def test_reconnect_requires_new_ready(self):
        links = [nullcontext(1), nullcontext(2), nullcontext(3)]
        events = [None, None, OSError("unplug"), OSError("old-board"), None, None, KeyboardInterrupt]
        with patch("prism_bridge.discover", return_value="mock"), \
             patch("prism_bridge.serial_port", side_effect=links), \
             patch("prism_bridge.Feed"), patch("prism_bridge.wait_line", side_effect=events), \
             patch("prism_bridge.send") as send, patch("prism_bridge.time.sleep"), \
             patch("builtins.print"), self.assertRaises(KeyboardInterrupt):
            bridge.run()
        self.assertEqual([call.args[0] for call in send.call_args_list], [1, 3])


class WindowsSerialTests(unittest.TestCase):
    """Exercise the COM path without opening ports or requiring Windows drivers."""

    @staticmethod
    def port(name, vid=0x303A, pid=0x1001):
        return SimpleNamespace(device=name, vid=vid, pid=pid)

    def setUp(self):
        self.enterContext(patch("prism_bridge.SyncDiagnostics"))
        self.ports = Mock(return_value=[self.port("COM12")])
        self.serial = Mock()
        self.enterContext(patch.dict("sys.modules", {
            "serial": SimpleNamespace(Serial=self.serial),
            "serial.tools.list_ports": SimpleNamespace(comports=self.ports),
        }))
        self.enterContext(patch("prism_bridge.sys.platform", "win32"))
        self.enterContext(patch("prism_bridge.select.select", side_effect=AssertionError("COM is not a socket")))
        self.sleep = self.enterContext(patch("prism_bridge.time.sleep"))
        self.output = self.enterContext(patch("builtins.print"))
        self.feed = self.enterContext(patch("prism_bridge.Feed")).return_value
        self.feed.read.return_value = b"P8 0 - 0 - - 0 - -1 0 - - -1 0 X\n"

    @staticmethod
    def link(*chunks):
        usb = Mock(in_waiting=1024)
        usb.read.side_effect = chunks
        usb.sent = bytearray()

        def write(data):
            usb.sent.extend(data[:5])
            return min(5, len(data))
        usb.write.side_effect = write
        return usb

    def test_discovery_filters_devices_normalizes_case_and_requires_selection(self):
        self.ports.return_value = [
            self.port("coM12"), self.port("COM3", vid=0x1A86), self.port("COM5", pid=1),
            self.port("COM7", vid=None, pid=None), self.port("LPT1"), self.port("COM0"),
            self.port("COM04"), self.port("COM3:"), self.port("/dev/ttyACM0"), self.port(None),
        ]
        self.assertEqual(bridge.discover(None), "COM12")
        self.ports.return_value.append(self.port("COM1"))
        with self.assertRaisesRegex(ConnectionError, "--port"):
            bridge.discover(None)
        self.assertEqual(bridge.discover("com12"), "COM12")
        self.assertEqual(bridge.discover("cOm1"), "COM1")
        for name in ("COM3", "COM5", "COM7", "COM2"):
            with self.subTest(name=name), self.assertRaises(ConnectionError):
                bridge.discover(name)
        self.serial.assert_not_called()

    def test_rejects_device_paths_and_invalid_names_before_opening(self):
        for name in ("COM", "COM0", "COM01", "COM１", "COM9:", r"\\.\COM12",
                     "COM12\n", "socket://localhost:80", "LPT9", ""):
            with self.subTest(name=name), self.assertRaises(ConnectionError):
                with bridge.serial_port(name):
                    self.fail("invalid port opened")
        self.serial.assert_not_called()

    def test_invalid_port_exits_without_reconnect_in_both_languages(self):
        for lang, hint in (("zh", "串口名"), ("en", "port name")):
            with patch.dict(os.environ, CODEX_PRISM_LANG=lang):
                self.assertEqual(bridge.run("COM1:"), 1)
                self.assertIn(hint, str(self.output.call_args.args[0]))
        self.ports.assert_not_called()
        self.sleep.assert_not_called()

    def test_split_greeting_and_ack_partial_writes_and_empty_reads(self):
        link = self.link(b"", b"boot\nCODEXPR", b"", b"ISM/8 READY\r\nCODEXPRISM/7 READY\n",
                         b"P8 ", b"", b"OK\r\n")
        self.serial.return_value = link
        self.assertEqual(bridge.run("com12", once=True), 0)
        self.serial.assert_called_once_with("COM12", 115200, timeout=0.1, write_timeout=1, exclusive=True)
        self.assertTrue(self.feed.read.call_args.kwargs["p8"])
        self.assertEqual(link.sent, self.feed.read.return_value)
        self.feed.ack.assert_called_once()
        link.close.assert_called_once()
        self.output.assert_any_call("P8 OK", flush=True)

    def test_old_firmware_wrong_greeting_or_timeout_never_sends(self):
        for line in (b"CyberAquarium frames=1\nCODEXPRISM/8 READY\n",
                     b"prefix CODEXPRISM/8 READY\n", bridge.READY8, b""):
            with self.subTest(line=line), patch("prism_bridge.time.monotonic", side_effect=[0, 1, 8]):
                link = self.link(line)
                self.serial.return_value = link
                self.assertEqual(bridge.run(once=True), 1)
                link.write.assert_not_called()
                link.close.assert_called_once()
        self.feed.read.assert_not_called()

    def test_busy_port_and_write_failure_do_not_acknowledge(self):
        self.serial.side_effect = PermissionError("port busy")
        self.assertEqual(bridge.run(once=True), 1)
        self.feed.read.assert_not_called()
        self.serial.side_effect = None
        for failure in (0, TimeoutError("write timeout")):
            link = self.link(bridge.READY8 + b"\n")
            link.write.side_effect = [failure]
            self.serial.return_value = link
            self.assertEqual(bridge.run(once=True), 1)
            link.close.assert_called_once()
        self.feed.ack.assert_not_called()
        self.sleep.assert_not_called()

    def test_reconnect_requires_fresh_greeting_and_matching_ack(self):
        first = self.link(bridge.READY8 + b"\n", b"P7 OK\n", OSError("unplug"))
        other = self.link(b"P8 OK\n", b"CyberAquarium\n")
        final = self.link(bridge.READY8 + b"\n", b"P8 OK\n", KeyboardInterrupt)
        self.serial.side_effect = [first, other, final]
        self.ports.side_effect = [[self.port("COM12")], [], [self.port("COM12")], [self.port("COM103")]]
        with self.assertRaises(KeyboardInterrupt):
            bridge.run()
        self.assertEqual([c.args[0] for c in self.serial.call_args_list], ["COM12", "COM12", "COM103"])
        self.assertEqual(self.feed.reset_link.call_count, 3)
        self.assertEqual(self.sleep.call_count, 3)
        self.assertEqual(first.sent, self.feed.read.return_value)
        other.write.assert_not_called()
        self.assertEqual(final.sent, self.feed.read.return_value)
        self.feed.ack.assert_called_once()
        for link in (first, other, final):
            link.close.assert_called_once()
