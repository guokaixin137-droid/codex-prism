"""Opt-in, per-user login sync. Never run a build or flash from a login job."""
from pathlib import Path
import os
import plistlib
import re
import shutil
import subprocess
import sys
import time

from prism_locale import tr


LABEL = "io.github.guokaixin137-droid.codex-prism.sync"
UNIT = "codex-prism-sync.service"
MARKER = "# Managed by Codex Prism · " + LABEL


def _checked(value):
    text = str(value)
    if any(ord(c) < 32 or ord(c) == 127 for c in text):
        raise ValueError(tr("路径不能包含控制字符", "Paths cannot contain control characters"))
    return text


def _quote(value):
    # systemd specifiers apply even in quotes. The ':' command prefix below
    # turns off $-substitution, and no shell is involved on either platform.
    return '"' + _checked(value).replace("\\", "\\\\").replace('"', '\\"').replace("%", "%%") + '"'


def config_path():
    if sys.platform == "darwin":
        return Path.home() / "Library/LaunchAgents" / (LABEL + ".plist")
    config = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config")
    if not config.is_absolute():
        raise ValueError(tr("XDG_CONFIG_HOME 必须是绝对路径", "XDG_CONFIG_HOME must be absolute"))
    return config / "systemd/user" / UNIT


def configuration(python, bridge, port):
    if not python.is_absolute() or not bridge.is_absolute():
        raise ValueError(tr("需要绝对路径", "Expected absolute paths"))
    args = [_checked(python), "-E", "-B", _checked(bridge)]
    if port:
        pattern = r"/dev/cu\.usbmodem[\w.-]+" if sys.platform == "darwin" else r"/dev/ttyACM\d+"
        if not re.fullmatch(pattern, port):
            raise ValueError(tr("请使用原生 USB 串口路径", "Use a native USB serial port path"))
        args += ["--port", port]
    # Do not save the caller's shell environment, credentials, language or TZ.
    env = {"CODEX_PRISM_LOGIN": "1"}
    home = Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex").expanduser()
    env["CODEX_HOME"] = _checked(home.absolute())
    if sys.platform == "darwin":
        return plistlib.dumps({
            "Label": LABEL, "ProgramArguments": args, "EnvironmentVariables": env,
            "RunAtLoad": True, "KeepAlive": True, "ThrottleInterval": 15,
            "ProcessType": "Background", "Umask": 0o077,
        })
    lines = [MARKER, "[Unit]", "Description=Codex Prism USB sync",
             "", "[Service]", "Type=simple", "UMask=0077"]
    lines.extend("Environment=" + _quote(k + "=" + v) for k, v in env.items())
    lines.extend(["ExecStart=:/usr/bin/env " + " ".join(map(_quote, args)),
                  "Restart=on-failure", "RestartSec=15", "", "[Install]",
                  "WantedBy=default.target", ""])
    return "\n".join(lines).encode("utf-8")


def _existing(path):
    if path.is_symlink() or (path.exists() and not path.is_file()):
        raise RuntimeError(tr("自启路径已被占用", "Login configuration path is already in use"))
    if not path.exists():
        return None
    data = path.read_bytes()
    managed = data.startswith((MARKER + "\n").encode())
    if sys.platform == "darwin":
        try:
            item = plistlib.loads(data)
            managed = (item.get("Label") == LABEL and
                       item.get("EnvironmentVariables", {}).get("CODEX_PRISM_LOGIN") == "1")
        except (ValueError, AttributeError, plistlib.InvalidFileException):
            managed = False
    if not managed:
        raise RuntimeError(tr("同名配置不属于本工具，已停止", "Refusing to replace an unrelated login job"))
    return data


def _call(*command, probe=False):
    result = subprocess.run(list(map(str, command)), capture_output=True, text=True, timeout=25)
    if result.returncode and not probe:
        raise RuntimeError(tr("自启管理失败", "Login service manager failed") +
                           " · " + (result.stderr.strip() or str(result.returncode)))
    return result


def _state():
    """Return (enabled, running). An inaccessible manager is not a stopped job."""
    path = config_path()
    conflict = tr("同名服务来自其他位置，请先检查。", "A service with the same name exists elsewhere.")
    if sys.platform == "darwin":
        result = _call("/bin/launchctl", "print", f"gui/{os.getuid()}/{LABEL}", probe=True)
        if result.returncode == 113:  # launchctl service not found
            return False, False
        if not result.returncode:
            source = re.search(r"^\s*path = (.+)$", result.stdout, re.MULTILINE)
            if not source or Path(source.group(1)).resolve() != path.resolve():
                raise RuntimeError(conflict)
            return True, bool(re.search(r"^\s*state = running$", result.stdout, re.MULTILINE))
    else:
        result = _call("systemctl", "--user", "show", UNIT,
                       "--property=LoadState,UnitFileState,ActiveState,FragmentPath", probe=True)
        props = dict(line.split("=", 1) for line in result.stdout.splitlines() if "=" in line)
        if result.returncode in (0, 4) and props.get("LoadState") == "not-found":
            return False, False
        if result.returncode == 0 and props.get("LoadState") == "loaded":
            if Path(props.get("FragmentPath", "")).resolve() != path.resolve():
                raise RuntimeError(conflict)
            return props.get("UnitFileState") == "enabled", props.get("ActiveState") == "active"
    raise RuntimeError(tr("无法查询用户自启服务，请检查当前登录会话。",
                          "Cannot query the user service manager. Check your login session."))


def _start(path, loaded):
    if sys.platform == "darwin":
        domain = f"gui/{os.getuid()}"
        if loaded:
            _call("/bin/launchctl", "kickstart", domain + "/" + LABEL)
        else:
            _call("/bin/launchctl", "bootstrap", domain, path)
    else:
        _call("systemctl", "--user", "daemon-reload")
        _call("systemctl", "--user", "enable", "--now", UNIT)


def _remove(path, data):
    enabled, running = _state()
    if sys.platform == "darwin":
        if enabled:
            _call("/bin/launchctl", "bootout", f"gui/{os.getuid()}/{LABEL}")
    else:
        # Also remove any link left behind by a partially successful enable.
        _call("systemctl", "--user", "disable", "--now", UNIT)
    if any(_state()) or _existing(path) != data:
        raise RuntimeError(tr("服务仍在运行或配置已变化，已保留配置文件。",
                              "The job is still active or the file changed. Configuration retained."))
    path.unlink()
    if sys.platform == "linux":
        _call("systemctl", "--user", "daemon-reload")


def manage(operation, python, bridge, port=None):
    if sys.platform == "win32":
        from prism_windows_startup import manage_windows
        return manage_windows(operation, python, bridge, port)
    path = config_path()
    existing = _existing(path)
    if sys.platform == "linux" and not shutil.which("systemctl"):
        raise RuntimeError(tr("需要 systemd 用户服务。可手动运行 sync。",
                              "A systemd user manager is required. Use sync manually."))
    enabled, running = _state()
    if existing is None and (enabled or running):
        raise RuntimeError(tr("已有同名服务但缺少本工具的配置，请先检查。",
                              "A service exists without a managed configuration. Check it first."))
    if operation in ("status", "disable") and existing is None:
        print(tr("未配置登录自动同步。", "Login sync is not configured."))
        return 0
    if operation == "disable":
        _remove(path, existing)
        print(tr("已停用登录自动同步。", "Login sync disabled."))
        return 0
    if operation == "enable":
        data = configuration(python, bridge, port)
        if existing is not None and existing != data:
            raise RuntimeError(tr("配置已变化。先执行 autostart disable，再重新启用。",
                                  "Configuration changed. Run autostart disable before enabling again."))
        if existing is None:
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open("xb") as stream:
                os.fchmod(stream.fileno(), 0o600)
                stream.write(data)
        if not (enabled and running):
            try:
                _start(path, enabled)
                for delay in (0.45, 0.55, 1.0):
                    time.sleep(delay)
                    enabled, running = _state()
                    if enabled and running:
                        break
                if not (enabled and running):
                    raise RuntimeError(tr("自启进程未运行，请检查项目目录权限和 .venv。",
                                          "Sync did not start. Check project permissions and .venv."))
            except (OSError, RuntimeError, subprocess.SubprocessError):
                if existing is None:
                    _remove(path, data)
                raise
    print(tr("用户登录自动同步", "Login sync"), "·",
          tr("已加载", "enabled") if enabled else tr("未加载", "not loaded"), "·",
          tr("进程运行中", "running") if running else tr("进程未运行", "not running"))
    print(tr("配置文件", "Configuration"), path)
    if operation == "enable":
        print(tr("会在后台等待棱镜接入。请保留项目目录和 .venv。升级固件前先停用自启。",
                 "The service waits for the prism. Keep the project and .venv in place. "
                 "Disable login sync before flashing."))
    return 0 if enabled and running else 1
