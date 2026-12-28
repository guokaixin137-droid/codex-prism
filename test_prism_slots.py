"""Generated chat IDs and temporary private SQLite files only."""
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import sqlite3
import stat
import subprocess
import sys
import tempfile
import unittest

from prism_slots import ChatSlots
from prism_tasks import _opaque


def layout(cache, names, now=None):
    tasks = [{"id": _opaque(name), "activity": "working"} for name in names]
    cache.apply(tasks, now)
    assert [t["id"] for t in tasks] == [_opaque(name) for name in names]
    return {name: (t["slot"], t["color"]) for name, t in zip(names, tasks)}


class SlotTests(unittest.TestCase):
    def setUp(self):
        sandbox = tempfile.TemporaryDirectory()
        self.addCleanup(sandbox.cleanup)
        self.folder = Path(sandbox.name) / "cache"
        self.cache = ChatSlots(self.folder)

    def test_cold_start_directions(self):
        for size, expected in [(2,[6,2]), (3,[0,5,3]), (4,[7,1,3,5])]:
            entries = layout(ChatSlots(self.folder / str(size)), "abcd"[:size])
            self.assertEqual([v[0] for v in entries.values()], expected)
            self.assertEqual([v[1] for v in entries.values()], list(range(size)))

    def test_old_chat_rejoins_and_busy_peers_never_move(self):
        original = layout(self.cache, "abc")
        self.assertEqual(layout(self.cache, "cba"), original)
        layout(self.cache, "bc")
        self.assertEqual(layout(self.cache, "abc"), original)
        layout(self.cache, "bc")  # leave a dormant seat free for the return
        replaced = layout(self.cache, "bcd")
        for name in "bc":
            self.assertEqual(replaced[name], original[name])
        for i in (0,1):
            self.assertNotEqual(replaced["d"][i], original["a"][i])
        layout(self.cache, "")
        self.assertEqual(layout(ChatSlots(self.folder), "abc"), original)
        self.assertEqual(layout(self.cache, "abcd"), {**original, **replaced})

    def test_paging_retains_residents_and_handles_collisions(self):
        names = list("abcdefghijklmnopq")
        first = layout(self.cache, names)
        for group in (["x"] + names, names[1:], names[::-1], names):
            current = layout(self.cache, group)
            for start in range(0, len(group), 8):
                for i in (0, 1):
                    values = [current[k][i] for k in group[start:start+8]]
                    self.assertEqual(len(set(values)), len(values))
                    self.assertTrue(all(type(v) is int and 0 <= v < 8 for v in values))
            for key in set(first).intersection(current):
                if names.index(key)//8 == group.index(key)//8:
                    self.assertEqual(first[key], current[key])
            first, names = current, group

    def test_private_storage_unchanged_on_poll_and_stale_observation(self):
        initial = layout(self.cache, ["private-thread", "peer"], 100)
        if sys.platform == "win32":
            from prism_local import check_private_file
            check_private_file(self.cache.path)
        else:
            self.assertEqual(stat.S_IMODE(self.folder.stat().st_mode), 0o700)
            self.assertEqual(stat.S_IMODE(self.cache.path.stat().st_mode), 0o600)
        saved = self.cache.path.read_bytes()
        self.assertNotIn(b"private-thread", saved)
        layout(self.cache, initial, 200)
        layout(ChatSlots(self.folder), ["old"], 50)
        self.assertEqual(self.cache.path.read_bytes(), saved)
        self.assertEqual(layout(ChatSlots(self.folder), initial, 300), initial)

    def test_unavailable_cache_keeps_in_memory_positions(self):
        self.folder.write_text("not-a-directory")
        original = layout(self.cache, "abc")
        self.assertEqual(layout(self.cache, "cba"), original)
        self.folder.unlink()
        self.assertEqual(layout(self.cache, "cba"), original)
        self.assertEqual(layout(ChatSlots(self.folder), "abc"), original)
        db = sqlite3.connect(self.cache.path)
        try:
            db.execute("BEGIN IMMEDIATE")
            self.assertEqual(layout(self.cache, "bca"), original)
        finally:
            db.close()

    def test_simultaneous_processes_use_same_persisted_positions(self):
        # Independent Python runtimes start at once, like the bridge and viewer.
        # Reverse the order to ensure alignment comes from shared state.
        def worker(names):
            result = subprocess.check_output([
                sys.executable, "-B", "-c",
                "from test_prism_slots import *; "
                "print(json.dumps(layout(ChatSlots(sys.argv[1]), sys.argv[2])))",
                str(self.folder), names], cwd=Path(__file__).parent, timeout=10)
            return json.loads(result)
        with ThreadPoolExecutor(max_workers=4) as pool:
            rows = list(pool.map(worker, ["abc", "bca", "acb", "cba"]))
        for values in rows:
            self.assertEqual(values, rows[0])
        self.assertEqual(worker("cab"), rows[0])


if __name__ == "__main__":
    unittest.main()
