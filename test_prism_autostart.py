"""Test per-user jobs in a private temporary home with a simulated manager."""
import os
from pathlib import Path
import plistlib
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

import prism_autostart as login
import prism_windows_startup as windows


class StartupTests(unittest.TestCase):
    def setUp(self):
        home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch("sys.platform", "linux"))
        self.enterContext(patch.dict(os.environ, HOME=str(home), USERPROFILE=str(home), XDG_CONFIG_HOME=str(home / ".config"),
                                     CODEX_HOME=str(home / '中文 %h " $X'), CODEX_PRISM_LANG="en",
                                     PRIVATE_VALUE="do-not-persist"))
        self.enterContext(patch("os.getuid", return_value=1000, create=True))
        if os.name == "nt":
            self.enterContext(patch("os.fchmod", create=True))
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
        if os.name != "nt":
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
        self.assertIn(str(self.python).replace("\\", "\\\\").replace("%", "%%") + '"', unit)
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
        if os.name == "nt":
            # A native symlink would need developer mode on some test hosts.
            with patch.object(type(path), "is_symlink", return_value=True), self.assertRaises(RuntimeError):
                self.manage("enable")
        else:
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


class SchedulerError(Exception):
    hresult = 0x80070005


class SchedulerIdentityTests(unittest.TestCase):
    def test_scheduler_uses_the_process_identity_without_credentials(self):
        token, scheduler = Mock(), Mock()
        dispatch = Mock(return_value=scheduler)
        security = SimpleNamespace(
            OpenProcessToken=Mock(return_value=token), TokenUser=1,
            GetTokenInformation=Mock(return_value=("user", 0)),
            ConvertSidToStringSid=Mock(return_value="S-1-5-21-1000"),
        )
        modules = {"win32api": SimpleNamespace(GetCurrentProcess=lambda: 7),
                   "win32con": SimpleNamespace(TOKEN_QUERY=8), "win32security": security,
                   "win32com.client": SimpleNamespace(Dispatch=dispatch)}
        with patch.dict(sys.modules, modules):
            self.assertEqual(windows._connect(), (scheduler, "S-1-5-21-1000"))
        security.OpenProcessToken.assert_called_once_with(7, 8)
        token.Close.assert_called_once_with()
        dispatch.assert_called_once_with("Schedule.Service")
        scheduler.Connect.assert_called_once_with()


class Collection:
    def __init__(self):
        self.Count = 0

    def Create(self, kind):
        self.Count += 1
        self.item = SimpleNamespace(Type=kind, WorkingDirectory="")
        return self.item

    def Item(self, index):
        assert index == 1
        return self.item


class Scheduler:
    """Only a create-only, single, user task. Never contacts Windows."""
    def __init__(self):
        self.task = self.registration = None
        self.running = self.fail_run = self.fail_create = self.deny = self.stuck = False
        self.starts = self.stops = self.deletes = 0

    def GetFolder(self, folder):
        assert folder == "\\"
        return self

    def GetTask(self, name):
        if self.deny:
            raise SchedulerError()
        if self.task is None:
            exc = SchedulerError()
            exc.excepinfo = (0, None, None, None, 0, -2147024894)
            raise exc
        assert name == self.registration[0]
        return self.task

    def NewTask(self, flags):
        assert flags == 0
        return SimpleNamespace(Principal=SimpleNamespace(), RegistrationInfo=SimpleNamespace(),
                               Settings=SimpleNamespace(), Triggers=Collection(), Actions=Collection())

    def RegisterTaskDefinition(self, name, definition, flags, user, password, logon):
        assert self.task is None and flags == 2
        self.registration = (name, user, password, logon)
        self.task = SimpleNamespace(Definition=definition, Run=self.run, Stop=self.stop, Enabled=True,
                                    GetInstances=lambda flags: SimpleNamespace(Count=int(self.running)))
        if self.fail_create:
            raise SchedulerError()
        return self.task

    def run(self, params):
        assert params is None and self.task.Enabled and not self.running
        self.starts += 1
        self.running = not self.fail_run

    def stop(self, flags):
        assert flags == 0
        self.stops += 1
        self.running = self.stuck

    def DeleteTask(self, name, flags):
        assert flags == 0 and not self.running and self.task and not self.task.Enabled
        assert name == self.registration[0]
        self.deletes += 1
        self.task = None


class WindowsLoginTests(unittest.TestCase):
    def setUp(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory())) / "棱镜 O'Brien & $tools"
        self.python = root / ".venv/Scripts/python.exe"
        self.bridge = root / "prism_bridge.py"
        self.entry = root / "prism_windows_startup.py"
        self.python.parent.mkdir(parents=True)
        for item in (self.python, self.python.with_name("pythonw.exe"), self.bridge, self.entry):
            item.touch()
        self.home = root / "本地 Codex"
        self.enterContext(patch.dict(os.environ, CODEX_PRISM_LANG="en", CODEX_HOME=str(self.home),
                                     PRIVATE_VALUE="do-not-persist"))
        self.enterContext(patch("sys.platform", "win32"))
        self.enterContext(patch("builtins.print"))
        self.enterContext(patch("time.sleep"))
        self.manager = Scheduler()
        self.sid = "S-1-5-21-111-222-333-1001"
        self.enterContext(patch.object(windows, "_connect", return_value=(self.manager, self.sid)))

    def manage(self, operation, port=None):
        return login.manage(operation, self.python, self.bridge, port)

    def test_current_user_logon_and_run_now(self):
        m = self.manager
        self.assertEqual(self.manage("status"), 0)
        self.assertIsNone(m.task)
        self.assertEqual(self.manage("enable", "com10"), 0)
        self.assertEqual(m.registration, (f"Codex Prism Sync ({self.sid})", self.sid, None, 3))
        d = m.task.Definition
        self.assertEqual((d.Principal.UserId, d.Principal.LogonType, d.Principal.RunLevel), (self.sid, 3, 0))
        trigger = d.Triggers.Item(1)
        self.assertEqual((trigger.UserId, trigger.Type, trigger.Enabled), (self.sid, 9, True))
        self.assertFalse(d.Settings.Hidden)
        self.assertEqual(d.Settings.MultipleInstances, 2)
        self.assertEqual(d.Settings.ExecutionTimeLimit, "PT0S")
        self.assertFalse(d.Settings.StopIfGoingOnBatteries)
        action = d.Actions.Item(1)
        self.assertEqual(action.Type, 0)
        self.assertEqual(action.Path, str(self.python.with_name("pythonw.exe")))
        self.assertEqual(action.Arguments, subprocess.list2cmdline(
            ["-E", "-B", str(self.entry), "--home", str(self.home), "--port", "COM10"]))
        self.assertNotIn("install.py", action.Arguments)
        self.assertNotIn("do-not-persist", action.Arguments)
        self.assertEqual(self.manage("enable", "COM10"), 0)
        self.assertEqual(m.starts, 1)
        self.assertEqual(self.manage("status"), 0)
        with self.assertRaisesRegex(RuntimeError, "disable"):
            self.manage("enable", "COM11")
        with patch.dict(os.environ, CODEX_HOME=str(self.home.parent)), self.assertRaisesRegex(RuntimeError, "disable"):
            self.manage("enable", "COM10")
        self.assertEqual(m.starts, 1)
        m.running = False
        self.assertEqual(self.manage("status"), 1)
        self.assertEqual(self.manage("enable", "COM10"), 0)
        self.assertEqual(m.starts, 2)
        self.assertEqual(self.manage("disable"), 0)
        self.assertEqual(self.manage("disable"), 0)
        self.assertEqual((m.stops, m.deletes), (1, 1))

    def test_sync_entry_only_passes_home_and_port_to_collector(self):
        run = Mock(return_value=23)
        with patch.dict(sys.modules, prism_bridge=SimpleNamespace(run=run)), \
                patch.object(sys, "argv", [str(self.entry), "--home", str(self.home), "--port", "COM11"]), \
                patch.dict(os.environ, CODEX_HOME="unused"):
            self.assertEqual(windows._sync(), 23)
            self.assertEqual(os.environ["CODEX_HOME"], str(self.home))
            self.assertEqual(os.environ["CODEX_PRISM_LOGIN"], "1")
        run.assert_called_once_with("COM11")

    def test_invalid_input_cannot_become_a_task(self):
        for port in ("--once", "COM0", "COM1\n", "COM2 --once", "COM１０", "/dev/ttyACM0"):
            with self.subTest(port=port), self.assertRaises(ValueError):
                self.manage("enable", port)
        for value in ('invalid" --port COM1', "unsafe\nname", "%USERPROFILE%", "$(Arg0)"):
            with self.subTest(home=value), patch.dict(os.environ, CODEX_HOME=value), self.assertRaises(ValueError):
                self.manage("enable")
        self.assertIsNone(self.manager.task)

    def test_unrelated_or_altered_tasks_and_failed_queries_are_preserved(self):
        m = self.manager
        m.deny = True
        with self.assertRaises(RuntimeError):
            self.manage("enable")
        self.assertIsNone(m.registration)
        m.deny = False
        self.manage("enable")
        self.assertNotIn("--port", m.task.Definition.Actions.Item(1).Arguments)
        action = m.task.Definition.Actions.Item(1)
        with patch.object(action, "Arguments", "--other"):
            for operation in ("status", "enable", "disable"):
                with self.assertRaises(RuntimeError):
                    self.manage(operation)
        with patch.object(m.task.Definition.RegistrationInfo, "Source", "other"), self.assertRaises(RuntimeError):
            self.manage("disable")
        self.assertTrue(m.running)
        self.assertEqual((m.stops, m.deletes), (0, 0))

    def test_partial_registration_and_failed_start_are_rolled_back(self):
        m = self.manager
        for flag in ("fail_create", "fail_run"):
            with patch.object(m, flag, True), self.assertRaises(RuntimeError):
                self.manage("enable")
            self.assertIsNone(m.task)
        self.assertEqual(m.deletes, 2)
        self.manage("enable")
        m.task.Enabled = m.running = False
        m.fail_run = True
        with self.assertRaises(RuntimeError):
            self.manage("enable")
        self.assertIsNotNone(m.task)
        self.assertFalse(m.task.Enabled)

    def test_still_running_task_is_not_deleted(self):
        self.manage("enable")
        self.manager.stuck = True
        with self.assertRaises(RuntimeError):
            self.manage("disable")
        self.assertEqual(self.manager.deletes, 0)
        self.assertIsNotNone(self.manager.task)

    def test_rollback_leaves_a_concurrent_registration_alone(self):
        def install_other_task(params):
            self.manager.task.Definition.Actions.Item(1).Id = "CodexPrismSync_" + "0"*32
            raise SchedulerError()
        with patch.object(self.manager, "run", side_effect=install_other_task), self.assertRaises(RuntimeError):
            self.manage("enable")
        self.assertTrue(self.manager.task.Enabled)
        self.assertEqual(self.manager.deletes, 0)
