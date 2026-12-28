"""Opt-in, visible Task Scheduler login task for the current Windows user."""
import argparse
import hashlib
import os
from pathlib import Path
import re
import subprocess
import sys
import time
import uuid

from prism_locale import tr


TASK_CREATE = 2
INTERACTIVE_TOKEN = 3
LOGON_TRIGGER = 9
EXEC_ACTION = 0
IGNORE_NEW = 2
FILE_NOT_FOUND = 0x80070002
SOURCE = "io.github.guokaixin137-droid.codex-prism.sync"


def _connect():
    import win32api
    import win32con
    import win32security
    from win32com.client import Dispatch

    token = win32security.OpenProcessToken(win32api.GetCurrentProcess(), win32con.TOKEN_QUERY)
    try:
        user, _ = win32security.GetTokenInformation(token, win32security.TokenUser)
        sid = win32security.ConvertSidToStringSid(user)
    finally:
        token.Close()
    scheduler = Dispatch("Schedule.Service")
    scheduler.Connect()
    return scheduler, sid


def _same_user(account, sid):
    if account == sid:
        return True
    if not account or account.startswith("S-"):
        return False
    # Scheduler may return DOMAIN\name instead of the original SID.
    import win32security
    user, _, _ = win32security.LookupAccountName(None, account)
    return win32security.ConvertSidToStringSid(user) == sid


def _command(python, bridge, port):
    if not python.is_absolute() or not bridge.is_absolute():
        raise ValueError(tr("需要绝对路径", "Expected absolute paths"))
    if port is not None and not re.fullmatch(r"COM[1-9][0-9]*", port, re.ASCII | re.IGNORECASE):
        raise ValueError(tr("请输入 Windows 串口名，例如 COM10", "Use a Windows port name such as COM10"))
    exe = python.with_name("pythonw.exe")
    entry = bridge.with_name("prism_windows_startup.py")
    home = Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex").expanduser().absolute()
    # ExecAction expands environment and task variables even without a shell.
    for path in (exe, entry, home):
        if re.search(r'[\x00-\x1f\x7f"]|%[^%]+%|\$\(', str(path)):
            raise ValueError(tr("请使用不含变量或非法字符的路径", "Use literal paths without variables or invalid characters"))
    if not all(p.is_file() for p in (exe, bridge, entry)):
        raise RuntimeError(tr("请检查项目目录和 .venv 中的 pythonw.exe",
                              "Check the source directory and pythonw.exe in .venv"))
    # Path is an executable field. Arguments use Windows argv quoting, never cmd.exe.
    args = ["-E", "-B", str(entry), "--home", str(home)]
    if port:
        args.extend(["--port", port.upper()])
    return str(exe), subprocess.list2cmdline(args)


def _signature(sid, path, args):
    # Bind the ownership marker to the actual action so a manually repurposed
    # task cannot be started, stopped or deleted by this installer.
    digest = hashlib.sha256("\0".join((sid, path, args)).encode("utf-8")).hexdigest()
    return SOURCE + "/" + digest


def _definition(scheduler, sid, command):
    definition = scheduler.NewTask(0)
    info = definition.RegistrationInfo
    info.Description = "Codex Prism USB sync for this user. Waits for a connected prism."
    info.Source = _signature(sid, *command)
    principal = definition.Principal
    principal.UserId = sid
    principal.LogonType = INTERACTIVE_TOKEN
    principal.RunLevel = 0  # TASK_RUNLEVEL_LUA
    trigger = definition.Triggers.Create(LOGON_TRIGGER)
    trigger.UserId = sid
    trigger.Enabled = True
    settings = definition.Settings
    settings.Hidden = False
    settings.Enabled = True
    settings.AllowDemandStart = True
    settings.DisallowStartIfOnBatteries = False
    settings.StopIfGoingOnBatteries = False
    settings.MultipleInstances = IGNORE_NEW
    settings.ExecutionTimeLimit = "PT0S"  # No default three-day cutoff.
    action = definition.Actions.Create(EXEC_ACTION)
    action.Id = "CodexPrismSync_" + uuid.uuid4().hex
    action.Path, action.Arguments = command
    return definition, action.Id


def _owned(task, sid):
    d = task.Definition
    if (d.Actions.Count == d.Triggers.Count == 1 and d.Principal.LogonType == INTERACTIVE_TOKEN
            and d.Principal.RunLevel == 0 and _same_user(d.Principal.UserId, sid)):
        action, trigger = d.Actions.Item(1), d.Triggers.Item(1)
        if (action.Type == EXEC_ACTION and trigger.Type == LOGON_TRIGGER
                and _same_user(trigger.UserId, sid) and not action.WorkingDirectory
                and re.fullmatch(r"CodexPrismSync_[0-9a-f]{32}", action.Id or "")
                and d.RegistrationInfo.Source == _signature(sid, action.Path, action.Arguments)):
            return action.Id, (action.Path, action.Arguments)
    raise RuntimeError(tr("同名计划任务不属于本工具或已被修改，已停止",
                          "Refusing to change an unrelated or modified scheduled task"))


def _lookup(folder, name):
    try:
        return folder.GetTask(name)
    except Exception as exc:
        # IDispatch can wrap a Win32 HRESULT in EXCEPINFO.
        info = getattr(exc, "excepinfo", None)
        code = info[5] if info and info[5] else getattr(exc, "hresult", 0)
        if (code & 0xffffffff) == FILE_NOT_FOUND:
            return None
        raise


def _running(task):
    return task.GetInstances(0).Count > 0


def _remove(folder, name, sid, expected):
    task = _lookup(folder, name)
    if task is None:
        return
    if _owned(task, sid) != expected:
        raise RuntimeError(tr("计划任务已变化，已保留", "The scheduled task changed. It was left in place."))
    task.Enabled = False
    if _running(task):
        task.Stop(0)
        for _ in range(20):
            time.sleep(.15)
            if not _running(task):
                break
    current = _lookup(folder, name)
    if current is None:
        return
    if _owned(current, sid) != expected or current.Enabled or _running(current):
        raise RuntimeError(tr("任务仍在运行或已变化，已保留", "The job is still running or changed. Task retained."))
    folder.DeleteTask(name, 0)


def _manage(operation, python, bridge, port):
    command = _command(python, bridge, port) if operation == "enable" else None
    scheduler, sid = _connect()
    folder = scheduler.GetFolder("\\")
    name = f"Codex Prism Sync ({sid})"
    task = _lookup(folder, name)
    existing = _owned(task, sid) if task is not None else None
    if not existing and operation != "enable":
        print(tr("未配置登录自动同步。", "Login sync is not configured."))
        return 0
    if operation == "disable":
        _remove(folder, name, sid, existing)
        print(tr("已停用登录自动同步。", "Login sync disabled."))
        return 0
    if operation == "enable":
        if existing and existing[1] != command:
            raise RuntimeError(tr("配置已变化。先执行 autostart disable，再重新启用。",
                                  "Configuration changed. Run autostart disable before enabling again."))
        disabled = bool(existing) and not task.Enabled
        if not existing:
            definition, action_id = _definition(scheduler, sid, command)
        try:
            if not existing:
                # CREATE, never CREATE_OR_UPDATE. No credentials or elevation.
                task = folder.RegisterTaskDefinition(name, definition, TASK_CREATE, sid, None, INTERACTIVE_TOKEN)
            elif disabled:
                task.Enabled = True
            if not _running(task):
                task.Run(None)
                for delay in (.5, .5, 1, 1, 1):
                    time.sleep(delay)
                    if _running(task):
                        break
            enabled, running = task.Enabled, _running(task)
            if not (enabled and running):
                raise RuntimeError(tr("自启进程未运行，请检查项目目录和 .venv。",
                                      "Sync did not start. Check the source directory and .venv."))
        except (Exception, KeyboardInterrupt):
            if not existing:
                # Match this attempt's random action ID even if registration
                # failed after creating the task, or another writer raced us.
                _remove(folder, name, sid, (action_id, command))
            elif disabled:
                task.Enabled = False
            raise
    else:
        enabled, running = task.Enabled, _running(task)
    print(tr("用户登录自动同步", "Login sync"), "·",
          tr("已启用", "enabled") if enabled else tr("已禁用", "disabled"), "·",
          tr("进程运行中", "running") if running else tr("进程未运行", "not running"))
    print(tr("计划任务", "Scheduled task"), name)
    if operation == "enable":
        print(tr("后台将等待棱镜接入。请保留项目和 .venv，刷写前先停用自启。",
                 "Waiting for the prism. Keep the project and .venv in place. Disable login sync before flashing."))
    return 0 if enabled and running else 1


def manage_windows(operation, python, bridge, port):
    try:
        return _manage(operation, python, bridge, port)
    except ImportError as exc:
        raise RuntimeError(tr("请检查 .venv 中的 pywin32。", "Check the pywin32 installation in .venv.")) from exc
    except Exception as exc:
        if not hasattr(exc, "hresult") and not hasattr(exc, "winerror"):
            raise
        raise RuntimeError(tr("无法管理 Windows 计划任务。请检查当前用户权限，或手动运行 sync。",
                              "Task Scheduler failed. Check user permissions or run sync manually.")) from exc


def _sync():
    parser = argparse.ArgumentParser(allow_abbrev=False)
    parser.add_argument("--home", required=True)
    parser.add_argument("--port")
    args = parser.parse_args()
    os.environ["CODEX_HOME"] = args.home
    os.environ["CODEX_PRISM_LOGIN"] = "1"
    from prism_bridge import run
    return run(args.port)


if __name__ == "__main__":
    sys.exit(_sync())
