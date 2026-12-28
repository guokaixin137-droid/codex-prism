"""Synthetic paths, clocks and files only. No real user profile is opened."""
from contextlib import closing
from datetime import datetime
from pathlib import Path
import sqlite3
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch
from zoneinfo import ZoneInfo

import prism_local as local
from prism_rollouts import resolve_rollout


class LocalTests(unittest.TestCase):
    def test_windows_paths_reject_remote_devices_streams_and_traversal(self):
        native = r"C:\资料 Folder\.codex\sessions\rollout #1%.jsonl"
        self.assertEqual(local.windows_log_name(native), native)
        self.assertEqual(local.windows_log_name("\\\\?\\" + native), native)
        self.assertEqual(local.windows_log_name(native.replace("\\", "/")), native)
        for name in (r"\\?\UNC\host\share\log.jsonl", r"\\host\share\log.jsonl",
                     r"\\.\pipe\log.jsonl", r"\rooted.jsonl", r"C:relative.jsonl",
                     r"sessions\..\private.jsonl", r"sessions\log:alt.jsonl",
                     r"sessions\NUL.jsonl", "bad\0name.jsonl", r"\\?\GLOBALROOT\log.jsonl"):
            self.assertIsNone(local.windows_log_name(name), name)

    def test_index_unicode_spaces_and_read_only_query(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp) / "本地记录 #1% test"
            root.mkdir()
            db = root / "state_5.sqlite"
            with closing(sqlite3.connect(db)) as writer:
                writer.execute("CREATE TABLE events (id INTEGER)")
            with closing(local.database(db)) as reader:
                self.assertEqual(reader.execute("SELECT count(*) FROM events").fetchone(), (0,))
                with self.assertRaises(sqlite3.OperationalError):
                    reader.execute("INSERT INTO events VALUES (1)")
            with self.assertRaises(OSError):
                local.database(root / "missing.sqlite")
            self.assertFalse((root / "missing.sqlite").exists())

    def test_private_storage_refuses_hard_links(self):
        with tempfile.TemporaryDirectory() as temp:
            folder = Path(temp) / "私有 cache"
            local.ensure_private_directory(folder)
            local.ensure_private_directory(folder)
            path = folder / "value"
            with path.open("xb") as stream:
                if not local.WINDOWS:
                    path.chmod(0o600)
                local.check_private_file(path)
                stream.write(b"value")
            (folder / "other").hardlink_to(path)
            with self.assertRaises(PermissionError):
                local.check_private_file(path)

    @patch.object(local, "WINDOWS", True)
    def test_windows_dst_uses_offset_at_instant(self):
        with patch.object(local, "_windows_zone", return_value=ZoneInfo("America/New_York")):
            for utc, wall in (("2026-03-08T06:59:59Z", "01:59:59 -0500"),
                              ("2026-03-08T07:00:00Z", "03:00:00 -0400"),
                              ("2026-11-01T05:30:00Z", "01:30:00 -0400"),
                              ("2026-11-01T06:30:00Z", "01:30:00 -0500")):
                self.assertEqual(local.local_time(datetime.fromisoformat(utc)).strftime("%H:%M:%S %z"), wall)

    @patch.object(local, "WINDOWS", True)
    def test_windows_rotation_and_junction(self):
        info = Mock(st_dev=1, st_ino=2, st_birthtime_ns=3, st_ctime_ns=4)
        key = local.file_id(info)
        info.st_ctime_ns += 1
        self.assertEqual(local.file_id(info), key)
        info.st_birthtime_ns += 1
        self.assertNotEqual(local.file_id(info), key)
        self.assertTrue(local.is_link(Mock(lstat=lambda: Mock(st_file_attributes=0x410))))

    def test_windows_cache_requires_single_inheritable_ace_for_current_user(self):
        sid = "S-1-5-21-1-2-3-1000"
        sec = Mock(DACL_SECURITY_INFORMATION=4, OWNER_SECURITY_INFORMATION=1,
                   ACCESS_ALLOWED_ACE_TYPE=0, ConvertSidToStringSid=lambda value: value)
        desc = sec.GetNamedSecurityInfo.return_value
        desc.GetSecurityDescriptorOwner.return_value = sid
        acl = desc.GetSecurityDescriptorDacl.return_value
        acl.GetAceCount.return_value = 1
        acl.GetAce.return_value = ((0, 3), 0x1f01ff, sid)
        modules = {"win32security": sec, "pywintypes": Mock(error=OSError), "win32file": Mock()}
        with patch.dict(sys.modules, modules), patch.object(local, "_user_sid", return_value=sid), \
                patch.object(local, "is_link", return_value=False):
            local._windows_private("fake", create=True)
            sec.ConvertStringSecurityDescriptorToSecurityDescriptor.assert_called_once_with(
                f"O:{sid}D:P(A;OICI;FA;;;{sid})", 1)
            for flags, who in ((0, sid), (3, "S-1-1-0")):
                acl.GetAce.return_value = ((0, flags), 0x1f01ff, who)
                with self.assertRaises(PermissionError):
                    local._windows_private("fake", create=True)

    @unittest.skipUnless(local.WINDOWS, "Requires a Windows filesystem")
    def test_native_long_drive_path_matches_the_unprefixed_log_index(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp).resolve()
            sessions = root / "sessions"
            native = sessions.joinpath(*(["nested folder 显示"] * 20), "sample.jsonl")
            extended = local.disk_path(native)
            self.assertTrue(str(extended).startswith("\\\\?\\"))
            extended.parent.mkdir(parents=True)
            extended.write_bytes(b'{}\r\n')
            for value in (str(native), str(extended)):
                self.assertEqual(resolve_rollout(value, (sessions,)), extended)


if __name__ == "__main__":
    unittest.main()
