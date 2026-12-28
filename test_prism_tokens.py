import json
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
import os
from pathlib import Path
import signal
import sqlite3
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import Mock, patch

import prism_tokens as tokens
from prism_usage import UsageIndex


@contextmanager
def local_zone(zone):
    if tokens.WINDOWS:
        from zoneinfo import ZoneInfo
        name = {"UTC0": "UTC", "EST5": "Etc/GMT+5", "NPT-5:45": "Asia/Kathmandu",
                "EST5EDT,M3.2.0/2,M11.1.0/2": "America/New_York"}.get(zone, zone)
        with patch.dict(os.environ, TZ=name), patch("prism_local._windows_zone", return_value=ZoneInfo(name)):
            yield
        return
    # POSIX rules work without an installed IANA database. Child collectors
    # inherit the test zone, and the parent restores its previous zone on exit.
    try:
        with patch.dict(os.environ, TZ=zone):
            time.tzset()
            yield
    finally:
        time.tzset()


def worker_zone():
    # Real subprocesses use the wall clock. Keep their test day far from midnight.
    hours = datetime.now(timezone.utc).hour - 12
    return f"Etc/GMT{hours:+d}" if tokens.WINDOWS else f"UTC{hours:+d}"


class PrismTokensTest(unittest.TestCase):
    def setUp(self):
        self.enterContext(local_zone("UTC0"))
        self.now = datetime(2026, 12, 28, 12, tzinfo=timezone.utc)
        days = tokens._dates(self.now.date(), 365)
        history = {key: {"total": i, "input": i // 2, "output": i - i // 2}
                   for i, key in enumerate(days)}
        self.report = {"available": True, "recentChats": [{"title": "private"}],
                       "statistics": {"history": {"days": history}}}
        self.sample = tokens._project(self.report, self.now)

    def test_only_requested_aggregates(self):
        self.assertEqual(self.sample["days"], [f"2026-12-{i}" for i in range(22, 29)])
        self.assertEqual(self.sample["week"], list(range(358, 365)))
        self.assertEqual(self.sample["inputs"], [179, 179, 180, 180, 181, 181, 182])
        self.assertEqual(self.sample["outputs"], [179, 180, 180, 181, 181, 182, 182])
        levels = self.sample["levels"]
        self.assertEqual(len(levels), 365)
        self.assertEqual(set(levels), set("01234567"))
        self.assertEqual(levels, "".join(sorted(levels)))
        self.assertNotIn("private", json.dumps(self.sample))
        self.assertEqual(tokens._levels([0, 10, 10, 20]), "0117")
        self.assertEqual(tokens._levels([0] * 365), "0" * 365)
        self.assertFalse(tokens._project({"available": False}, self.now)["ok"])

    def test_breakdown_never_infers_missing_counts_from_total(self):
        history = self.report["statistics"]["history"]["days"]
        rows = [{"total": 0, "input": 0, "output": 0, "records": 0},
                {"total": 0}, {"total": 3, "input": 3},
                {"total": 9, "output": 0}, {"total": 4, "input": 0, "output": 4},
                {"total": 9, "input": 7, "output": 4}, {"total": 8, "input": 8, "output": 0}]
        history.update(zip(self.sample["days"], rows))
        result = tokens._project(self.report, self.now)
        self.assertEqual(result["week"], [0, 0, 3, 9, 4, 9, 8])
        self.assertEqual(result["inputs"], [0, None, 3, None, 0, None, 8])
        self.assertEqual(result["outputs"], [0, None, None, 0, 4, None, 0])
        self.assertEqual(tokens._clean(result, self.now.timestamp()), result)

    def test_legacy_and_damaged_cache_preserve_only_known_counts(self):
        ts = self.now.timestamp()
        legacy = {k: v for k, v in self.sample.items() if k not in ("inputs", "outputs")}
        result = tokens._clean(legacy, ts + 16)
        self.assertEqual(result["week"], self.sample["week"])
        self.assertTrue(result["stale"])
        self.assertEqual(result["inputs"], [None] * 7)
        self.assertEqual(result["outputs"], [None] * 7)
        self.assertEqual(tokens._clean(legacy, ts + tokens.MAX_AGE), tokens.LOADING)
        for bad in ([0] * 6, [0] * 8, "private", [True, -1, 1.2, "0", None, 365, 2**53]):
            result = tokens._clean(dict(self.sample, inputs=bad), ts)
            self.assertEqual(result["inputs"], [None] * 7)
            self.assertEqual(result["outputs"], self.sample["outputs"])
        result = tokens._clean(dict(self.sample, outputs=[0] * 7), ts)
        self.assertEqual(result["inputs"], [None] * 7)
        self.assertEqual(result["outputs"], [None] * 7)

    def test_invalid_stale_and_cross_midnight(self):
        ts = self.now.timestamp()
        for key, bad in (("week", [True] * 7), ("week", [-1] * 7),
                         ("week", [1] * 6), ("days", ["bad"] * 7),
                         ("levels", "9" * 365), ("levels", "1" * 364)):
            self.assertFalse(tokens._clean(dict(self.sample, **{key: bad}), ts)["ok"])
        self.assertTrue(tokens._clean(self.sample, ts + 16)["stale"])
        self.assertFalse(tokens._clean(self.sample, ts + 180)["ok"])
        late = datetime(2026, 12, 28, 23, 59, 59, tzinfo=timezone.utc)
        self.assertFalse(tokens._clean(tokens._project(self.report, late), late.timestamp() + 2)["ok"])

    def test_cache_expires_at_local_midnight_with_fractional_offset(self):
        with local_zone("NPT-5:45"):
            late = datetime(2026, 12, 28, 18, 14, 59, tzinfo=timezone.utc)
            sample = tokens._project(self.report, late)
            self.assertEqual(tokens._clean(sample, late.timestamp()), sample)
            self.assertEqual(tokens._clean(sample, late.timestamp() + 1), tokens.LOADING)

    def test_shared_redacted_cache(self):
        with tempfile.TemporaryDirectory() as temp, patch.object(tokens.tempfile, "gettempdir", return_value=temp):
            folder = tokens._cache_dir(Path(temp))
            self.assertTrue(folder.name.endswith("-v4"))
            path = folder / "tokens.json"
            self.assertTrue(tokens._read(path)["loading"])
            tokens._publish(path, dict(self.sample, extra="private"))
            if tokens.WINDOWS:
                tokens.check_private_file(path)
            else:
                self.assertEqual(folder.stat().st_mode & 0o777, 0o700)
                self.assertEqual(path.stat().st_mode & 0o777, 0o600)
            with patch.object(tokens.time, "time", return_value=self.now.timestamp()):
                self.assertEqual(tokens._read(path), self.sample)

    def test_cache_key_separates_distinct_calendars_even_with_shared_winter_offset(self):
        with tempfile.TemporaryDirectory() as temp, patch.object(tokens.tempfile, "gettempdir", return_value=temp):
            root = Path(temp)
            with local_zone("EST5"):
                fixed = tokens._cache_dir(root)
                tokens._publish(fixed / "tokens.json", self.sample)
            with local_zone("EST5EDT,M3.2.0/2,M11.1.0/2"):
                seasonal = tokens._cache_dir(root)
                self.assertNotEqual(fixed, seasonal)
                self.assertTrue(tokens._read(seasonal / "tokens.json")["loading"])
                self.assertNotEqual(seasonal, tokens._cache_dir(root / "other"))
            with local_zone("EST5"):
                self.assertEqual(fixed, tokens._cache_dir(root))

    @unittest.skipIf(tokens.WINDOWS, "Only Unix uses /etc/localtime")
    def test_cache_key_tracks_system_zone_file_without_tz_override(self):
        with tempfile.TemporaryDirectory() as temp, patch.object(tokens.tempfile, "gettempdir", return_value=temp):
            root = Path(temp)
            setting = root / "localtime"
            with patch.dict(os.environ), patch.object(tokens, "LOCALTIME", setting):
                os.environ.pop("TZ", None)
                setting.write_bytes(b"first-zone")
                first = tokens._cache_dir(root)
                self.assertEqual(tokens._cache_dir(root), first)
                replacement = root / "replacement"
                replacement.write_bytes(b"other-zone")
                replacement.replace(setting)
                self.assertNotEqual(tokens._cache_dir(root), first)

    def test_shared_background_monitor_returns_copies(self):
        with tempfile.TemporaryDirectory() as temp, patch.object(tokens, "_Monitor") as monitor, \
                patch.object(tokens.PrismTokens, "_monitors", {}), \
                patch.object(tokens.time, "time", return_value=self.now.timestamp()):
            a, b = tokens.PrismTokens(temp), tokens.PrismTokens(temp)
            monitor.return_value.latest = tokens.LOADING
            self.assertTrue(a.snapshot()["loading"])
            monitor.return_value.latest = self.sample
            other = b.snapshot()
            for field in ("week", "inputs", "outputs"):
                other[field][-1] = 0
            self.assertEqual(a.snapshot(), self.sample)
            monitor.assert_called_once()

    def test_reply_requires_complete_bounded_line(self):
        for raw, error in ((b'{"ok":true}', EOFError),
                           (b"x"*tokens.MAX_REPLY, ValueError),
                           (b'{}\n{"ok":', ValueError)):
            rd, wr = os.pipe()
            with os.fdopen(rd, "rb") as pipe:
                with os.fdopen(wr, "wb") as output:
                    output.write(raw)
                with self.assertRaises(error):
                    tokens._reply(pipe, time.monotonic()+2)

    def test_partial_output_never_extends_deadline(self):
        with patch.object(tokens, "WINDOWS", False), patch.object(tokens, "time") as clock, \
                patch.object(tokens.select, "select", return_value=([7], [], [])) as ready, \
                patch.object(tokens.os, "read", side_effect=[b'{"ok":', b"true}"]):
            clock.monotonic.side_effect = [50, 50.75, 51]
            with self.assertRaises(TimeoutError):
                tokens._reply(Mock(fileno=lambda: 7), 51)
            self.assertEqual([c.args[3] for c in ready.call_args_list], [1, .25])

    def test_fragmented_complete_reply(self):
        with patch.object(tokens, "WINDOWS", False), \
                patch.object(tokens.select, "select", return_value=([7], [], [])), \
                patch.object(tokens.os, "read", side_effect=[b'{"ok":', b"true}", b"\n"]):
            self.assertEqual(tokens._reply(Mock(fileno=lambda: 7), time.monotonic()+2), {"ok": True})

    def test_windows_pipe_uses_available_bytes_and_a_fixed_deadline(self):
        with patch.object(tokens, "WINDOWS", True), patch.object(tokens, "time") as clock, \
                patch.object(tokens, "_pending", side_effect=[0, 6, 7, 0]), \
                patch.object(tokens.os, "read", side_effect=[b'{"ok":', b"true}\r\n"]):
            clock.monotonic.side_effect = [50, 50.1, 50.2, 50.3, 51]
            self.assertEqual(tokens._reply(Mock(fileno=lambda: 7), 51), {"ok": True})
            with self.assertRaises(TimeoutError):
                tokens._reply(Mock(fileno=lambda: 7), 51)

    def test_only_one_writer_can_hold_the_cache_lock(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "collector.lock"
            with path.open("a+b") as second:
                with path.open("a+b") as first:
                    tokens._try_lock(first)
                    with self.assertRaises(BlockingIOError):
                        tokens._try_lock(second)
                tokens._try_lock(second)

    def test_windows_lock_conflict_is_retryable(self):
        api = Mock(LK_NBLCK=2)
        handle = Mock(fileno=lambda: 7)
        with patch.object(tokens, "WINDOWS", True), patch.object(tokens, "msvcrt", api, create=True):
            tokens._try_lock(handle)
            handle.seek.assert_called_once_with(0)
            api.locking.assert_called_once_with(7, 2, 1)
            api.locking.side_effect = PermissionError(tokens.errno.EACCES, "locked")
            with self.assertRaises(BlockingIOError):
                tokens._try_lock(handle)

    def test_timeout_reaps_worker_releases_lock_and_retries(self):
        # Run two isolated Python children against a temporary directory.
        # First ignore SIGTERM and hang. Then produce one good sample and
        # hang with a partial reply on the incremental scan.
        scripts = iter([
            "import signal,sys,time;signal.signal(signal.SIGTERM,signal.SIG_IGN);"
            "sys.stdin.readline();time.sleep(4)",
            "import sys,time;sys.stdin.readline();"
            f"print({json.dumps(self.sample)!r},flush=True);"
            "sys.stdin.readline();print('{',end='',flush=True);time.sleep(4)"
        ])
        popen = subprocess.Popen
        children, waits, limits = [], [], []
        reply = tokens._reply

        def launch(_, **kwargs):
            child = popen([sys.executable, "-I", "-B", "-c", next(scripts)], **kwargs)
            children.append(child)
            return child

        def observe(pipe, deadline):
            limits.append(deadline-time.monotonic())
            return reply(pipe, deadline)

        with tempfile.TemporaryDirectory() as temp:
            folder = Path(temp)
            monitor = object.__new__(tokens._Monitor)
            monitor.root, monitor.latest = folder, tokens.LOADING
            clock = Mock(wraps=time)
            clock.time.return_value = self.now.timestamp()

            def advance(delay):
                if tokens.WINDOWS and delay <= .02:
                    return time.sleep(delay)
                if delay != tokens.POLL:
                    # The successful worker has produced its first result.
                    self.assertEqual(monitor.latest, self.sample)
                    clock.time.return_value += 20
                    return
                self.assertIsNotNone(children[-1].returncode)
                self.assertTrue(children[-1].stdin.closed and children[-1].stdout.closed)
                with (folder / "collector.lock").open("a+b") as lock:
                    tokens._try_lock(lock)
                waits.append(monitor.latest)

            clock.sleep.side_effect = advance
            with patch.object(tokens, "time", clock), \
                    patch.object(tokens, "_cache_dir", side_effect=[folder, folder, StopIteration]), \
                    patch.object(tokens, "_runtime", return_value=sys.executable), \
                    patch.object(tokens, "FIRST_SCAN_TIMEOUT", .8), \
                    patch.object(tokens, "UPDATE_TIMEOUT", .15), \
                    patch.object(tokens, "STOP_GRACE", .2), \
                    patch.object(tokens, "_reply", side_effect=observe), \
                    patch.object(tokens.subprocess, "Popen", side_effect=launch), \
                    self.assertRaises(StopIteration):
                monitor._follow()
            self.assertEqual(len(children), 2)
            if tokens.WINDOWS:
                self.assertTrue(all(c.returncode != 0 for c in children))
            else:
                self.assertEqual(children[0].returncode, -signal.SIGKILL)
                self.assertEqual(children[1].returncode, -signal.SIGTERM)
            self.assertEqual(len(limits), 3)
            for actual, expected in zip(limits, [.8, .8, .15]):
                self.assertAlmostEqual(actual, expected, delta=.05)
            self.assertEqual(waits, [tokens.ERROR, dict(self.sample, stale=True)])
            self.assertEqual(json.loads((folder / "tokens.json").read_bytes()), self.sample)

    def test_standalone_collector_incremental_and_compressed(self):
        # Feed only synthetic events to the isolated worker. A duplicate
        # response in a compressed mirror must not increase the current day.
        with local_zone(worker_zone()), tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / "sessions").mkdir()
            now = datetime.now(timezone.utc)
            yesterday = now - timedelta(days=1)

            def record(when, key, amount):
                event = {"type": "token_usage_record", "timestamp": when.isoformat(),
                         "payload": {"response_id": key, "usage": {"input_tokens": amount,
                                     "output_tokens": 5, "cached_input_tokens": amount,
                                     "reasoning_output_tokens": 5}}}
                return (json.dumps(event) + "\n").encode()

            db = sqlite3.connect(root / "state_5.sqlite")
            db.execute("CREATE TABLE threads(id TEXT, rollout_path TEXT, updated_at INTEGER)")
            files = []
            for n in range(2):
                thread = f"11111111-1111-1111-1111-{n:012}"
                name = root / "sessions" / f"rollout-test-{thread}.jsonl"
                files.append(name)
                db.execute("INSERT INTO threads VALUES (?,?,?)", (thread, str(name), int(now.timestamp())))
            db.commit()
            db.close()
            first = record(now, "r1", 100)
            files[0].write_bytes(first)
            packed = subprocess.run([tokens._runtime(), "-I", "-B", "-c",
                                     "import sys\ntry:\n from compression import zstd\n"
                                     "except ImportError:\n import zstandard as zstd\n"
                                     "sys.stdout.buffer.write(zstd.compress(sys.stdin.buffer.read()))"],
                                    input=first + record(yesterday, "r2", 30), capture_output=True)
            if packed.returncode:
                self.skipTest("Cannot generate Zstandard test data")
            Path(str(files[1]) + ".zst").write_bytes(packed.stdout)
            command = [tokens._runtime(), "-I", "-B", str(tokens.HERE), "--worker", temp]
            with subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE) as proc:
                for expected, incoming, outgoing in ((105, 100, 5), (120, 110, 10)):
                    proc.stdin.write(b"read\n")
                    proc.stdin.flush()
                    result = json.loads(proc.stdout.readline())
                    self.assertEqual(result["week"][-2:], [35, expected])
                    self.assertEqual(result["inputs"], [0] * 5 + [30, incoming])
                    self.assertEqual(result["outputs"], [0] * 5 + [5, outgoing])
                    with files[0].open("ab") as file:
                        file.write(record(now, "r3", 10))
                proc.stdin.close()
                self.assertEqual(proc.wait(timeout=5), 0)



class UsageIndexTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(local_zone("UTC0"))
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name).resolve()
        self.log = self.root / "sessions" / "sample.jsonl"
        self.log.parent.mkdir()
        self.index = UsageIndex(self.root)
        self.now = datetime(2026, 2, 2, 0, 30, tzinfo=timezone.utc)

    def sample(self, now=None):
        now = now or self.now
        return tokens._project(self.index.collect(now), now)

    def record(self, data, when=None):
        row = {"type": "event_msg", "timestamp": (when or self.now).isoformat(), "payload": data}
        with self.log.open("a") as file:
            file.write(json.dumps(row) + "\n")

    def count(self, incoming, outgoing, when=None, last=None):
        info = {"total_token_usage": {"input_tokens": incoming, "output_tokens": outgoing},
                "last_token_usage": last}
        self.record({"type": "token_count", "info": info}, when)

    def test_legacy_counters_refresh_reset_and_midnight(self):
        before = self.now - timedelta(hours=1)
        self.count(21, 4, before)
        self.count(21, 4, self.now)
        self.count(32, 7, self.now)
        self.count(4, 1, self.now)
        self.count(12, 4, self.now, {"input_tokens": 8, "output_tokens": 3})
        self.count(12, 4, self.now, {"input_tokens": 8, "output_tokens": 3})
        snapshot = self.sample()
        self.assertEqual(snapshot["week"][-2:], [25, 30])
        self.assertEqual(snapshot["inputs"][-2:], [21, 23])
        self.assertEqual(snapshot["outputs"][-2:], [4, 7])
        self.assertEqual(self.sample(self.now + timedelta(days=1))["week"][-3:], [25, 30, 0])

    def test_spring_forward_uses_offset_at_each_event_on_a_23_hour_day(self):
        with local_zone("EST5EDT,M3.2.0/2,M11.1.0/2"):
            for stamp, count in (("2026-03-08T04:59:59Z", 1), ("2026-03-08T05:00:00Z", 2),
                                 ("2026-03-09T03:59:59Z", 4), ("2026-03-09T04:00:00Z", 8)):
                self.record({"type": "token_usage_record", "usage": {"total_tokens": count}},
                            datetime.fromisoformat(stamp))
            now = datetime(2026, 3, 9, 4, tzinfo=timezone.utc)
            previous = self.sample(now - timedelta(seconds=1))
            self.assertEqual(previous["days"][-2:], ["2026-03-07", "2026-03-08"])
            self.assertEqual(previous["week"][-2:], [1, 6])
            self.assertEqual(tokens._clean(previous, now.timestamp()), tokens.LOADING)
            self.assertEqual(self.sample(now)["week"][-3:], [1, 6, 8])

    def test_fall_back_counts_both_occurrences_of_the_same_local_hour(self):
        with local_zone("EST5EDT,M3.2.0/2,M11.1.0/2"):
            for stamp in ("2026-11-01T03:59:59Z", "2026-11-01T04:00:00Z",
                          "2026-11-01T01:30:00-04:00", "2026-11-01T01:30:00-05:00",
                          "2026-11-01T06:30:00Z",  # UTC duplicate of the second 01:30
                          "2026-11-02T04:59:59Z", "2026-11-02T05:00:00Z"):
                self.record({"type": "token_usage_record",
                             "usage": {"input_tokens": 3, "output_tokens": 2}},
                            datetime.fromisoformat(stamp))
            sample = self.sample(datetime(2026, 11, 2, 5, tzinfo=timezone.utc))
            self.assertEqual(sample["days"][-3:], ["2026-10-31", "2026-11-01", "2026-11-02"])
            self.assertEqual(sample["week"][-3:], [5, 20, 5])
            self.assertEqual(sample["inputs"][-3:], [3, 12, 3])
            self.assertEqual(sample["outputs"][-3:], [2, 8, 2])

    def test_rollout_migration_preserves_earlier_days_and_deduplicates_mirrors(self):
        self.count(6, 1, self.now - timedelta(days=1))
        self.count(15, 4)
        row = {"type": "token_usage_record", "response_id": "private-id",
               "usage": {"input_tokens": 9, "cached_input_tokens": 8, "output_tokens": 3,
                         "reasoning_output_tokens": 3}}
        self.record(row)
        self.record(row)
        archive = self.root / "archived_sessions"
        archive.mkdir()
        (archive / "copy.jsonl").write_bytes(self.log.read_bytes())
        self.assertEqual(self.sample()["week"][-2:], [7, 12])
        self.assertNotIn("private-id", repr(self.index.logs))
        self.log.unlink()
        self.assertEqual(self.sample()["week"][-2:], [7, 12])

    def test_reuse_offsets_append_complete_lines_only_and_recover_from_truncation(self):
        self.count(30, 4)
        self.assertEqual(self.sample()["week"][-1], 34)
        with patch("prism_usage.open_rollout", side_effect=AssertionError("reread")):
            self.assertEqual(self.sample()["week"][-1], 34)
        self.count(40, 8)
        self.log.write_bytes(self.log.read_bytes()[:-1])
        self.assertEqual(self.sample()["week"][-1], 34)
        with self.log.open("ab") as f:
            f.write(b"\n")
        self.assertEqual(self.sample()["week"][-1], 48)
        self.log.write_bytes(b"")
        self.assertEqual(self.sample()["week"], [0] * 7)

    def test_missing_files_bad_rows_symlinks_and_unknown_counts(self):
        self.assertEqual(self.sample()["week"], [0] * 7)
        self.log.write_bytes(b'{"token_count":"broken"\n')
        self.record({"type": "token_usage_record", "usage": {"input_tokens": True}})
        self.record({"type": "token_usage_record", "usage": {"total_tokens": 6}})
        self.assertEqual(self.sample()["week"][-1], 6)
        self.assertIsNone(self.sample()["inputs"][-1])
        self.assertIsNone(self.sample()["outputs"][-1])
        target = self.root / "not-a-rollout.jsonl"
        self.log.rename(target)
        try:
            self.log.symlink_to(target)
        except OSError as exc:
            if getattr(exc, "winerror", None) != 1314:
                raise
        self.assertEqual(self.sample()["week"], [0] * 7)
        self.assertFalse((self.root / "absent").exists())
        with self.assertRaises(FileNotFoundError):
            UsageIndex(self.root / "absent").collect(self.now)
        self.assertFalse((self.root / "absent").exists())

    def test_isolated_worker_uses_only_its_explicit_root(self):
        self.enterContext(local_zone(worker_zone()))
        self.count(30, 12, datetime.now(timezone.utc))
        result = subprocess.run([sys.executable, "-I", "-B", str(tokens.HERE), "--worker",
                                 str(self.root)], cwd=self.root, input=b"read\n", timeout=5,
                                check=True, capture_output=True)
        self.assertEqual(json.loads(result.stdout)["week"][-1], 42)
        self.assertFalse(result.stderr)

if __name__ == "__main__":
    unittest.main()
