"""Test per-user jobs in a private temporary home with a simulated manager."""
import os
from pathlib import Path
import plistlib
import subprocess
import tempfile
import unittest
from unittest.mock import patch

import prism_autostart as login


class StartupTests(unittest.TestCase):
    def setUp(self):
        home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.dict(os.environ, HOME=str(home), XDG_CONFIG_HOME=str(home / ".config"),
                                     CODEX_HOME=str(home / '中文 %h " $X'), CODEX_PRISM_LANG="en",
                                     PRIVATE_VALUE="do-not-persist"))
        self.enterContext(patch("shutil.which", return_value="/usr/bin/systemctl"))
        self.enterContext(patch("prism_autostart.time.sleep"))
        self.enterContext(patch("builtins.print"))
        self.run_mock = self.enterContext(patch("prism_autostart.subprocess.run", side_effect=self.manager))
        self.root = home / "中文 directory %n $foo"
        self.python = self.root / ".venv/bin/python"
        self.bridge = self.root / "prism_bridge.py"
        self.starts = self.stops = 0
        self.enabled = self.running = self.fail_start = self.deny = False

    def manager(self, command, **kwargs):
        self.assertFalse(kwargs.get("shell"))
        def result(code=0, stdout=""):
            return subprocess.CompletedProcess(command, code, stdout, "denied" if code else "")
        path = login.config_path()
        if command[0] == "/bin/launchctl":
            operation = command[1]
            if operation == "print":
                if self.deny:
                    return result(1)
                if not self.enabled:
                    return result(113)
                return result(0, f"path = {path}\nstate = " + ("running" if self.running else "waiting"))
            if operation == "bootout":
                self.stops += 1
                self.enabled = self.running = False
                return result()
            self.assertIn(operation, ("bootstrap", "kickstart"))
        else:
            self.assertEqual(command[:2], ["systemctl", "--user"])
            operation = command[2]
            if operation == "show":
                if self.deny:
                    return result(1)
                if not path.exists():
                    return result(4, "LoadState=not-found")
                enabled = "enabled" if self.enabled else "disabled"
                active = "active" if self.running else "inactive"
                return result(0, f"FragmentPath={path}\nLoadState=loaded\n"
                                 f"UnitFileState={enabled}\nActiveState={active}")
            if operation == "daemon-reload":
                return result()
            self.assertEqual(command[3:], ["--now", login.UNIT])
            if operation == "disable":
                self.stops += 1
                self.enabled = self.running = False
                return result()
            self.assertEqual(operation, "enable")
        self.starts += 1
        self.enabled = True
        self.running = not self.fail_start
        return result(int(self.fail_start))

    def manage(self, action, port=None):
        return login.manage(action, self.python, self.bridge, port)

    def round_trip(self, port):
        path = login.config_path()
        self.assertEqual(self.manage("status"), 0)
        self.assertFalse(path.exists())
        self.assertEqual(self.manage("enable", port), 0)
        self.assertEqual(path.stat().st_mode & 0o777, 0o600)
        data = path.read_bytes()
        for value in (b"install.py", b"do-not-persist", b"CODEX_PRISM_LANG", b"CLAUDECODE"):
            self.assertNotIn(value, data)
        self.assertEqual(self.manage("enable", port), 0)
        self.assertEqual(self.starts, 1)
        with self.assertRaises(RuntimeError):
            self.manage("enable", port + "2")
        self.assertEqual(self.manage("status"), 0)
        self.running = False
        self.assertEqual(self.manage("status"), 1)
        self.assertEqual(self.manage("enable", port), 0)
        self.assertEqual(self.starts, 2)
        self.assertEqual(self.manage("disable"), 0)
        self.assertFalse(path.exists())
        self.assertEqual(self.manage("disable"), 0)
        self.assertEqual(self.stops, 1)
        return data

    @patch("sys.platform", "darwin")
    def test_macos_agent(self):
        job = plistlib.loads(self.round_trip("/dev/cu.usbmodem123"))
        self.assertTrue(job["KeepAlive"])
        self.assertTrue(job["RunAtLoad"])
        self.assertEqual(job["EnvironmentVariables"]["CODEX_HOME"], os.environ["CODEX_HOME"])
        self.assertEqual(job["ProgramArguments"], [str(self.python), "-E", "-B", str(self.bridge),
                                                  "--port", "/dev/cu.usbmodem123"])

    @patch("sys.platform", "linux")
    def test_systemd_user_unit(self):
        unit = self.round_trip("/dev/ttyACM1").decode()
        self.assertIn("ExecStart=:/usr/bin/env ", unit)
        self.assertIn('%%n $foo/.venv/bin/python"', unit)
        self.assertIn(r'%%h \" $X', unit)
        self.assertIn('"--port" "/dev/ttyACM1"', unit)
        self.assertIn("WantedBy=default.target", unit)

    @patch("sys.platform", "linux")
    def test_failed_enable_rolls_back_partial_registration(self):
        self.fail_start = True
        with self.assertRaises(RuntimeError):
            self.manage("enable")
        self.assertFalse(login.config_path().exists())
        self.assertFalse(self.enabled)
        self.assertEqual(self.stops, 1)

    @patch("sys.platform", "darwin")
    def test_probe_failure_must_not_unlink_a_live_job(self):
        self.manage("enable")
        self.deny = True
        with self.assertRaises(RuntimeError):
            self.manage("disable")
        self.assertTrue(login.config_path().is_file())
        self.assertTrue(self.running)

    def test_unrelated_files_and_symlinks_are_preserved(self):
        path = login.config_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"unrelated")
        with self.assertRaises(RuntimeError):
            self.manage("disable")
        self.assertEqual(path.read_bytes(), b"unrelated")
        path.unlink()
        path.symlink_to(path.parent / "absent")
        with self.assertRaises(RuntimeError):
            self.manage("enable")
        self.assertTrue(path.is_symlink())
        self.run_mock.assert_not_called()

    def test_invalid_port_does_not_create_a_job(self):
        for port in ("--help", "/dev/ttyACM1\nother", "/dev/ttyUSB0"):
            with self.assertRaises(ValueError):
                self.manage("enable", port)
        self.assertFalse(login.config_path().exists())
