#!/usr/bin/env python3
"""Local, source-first Codex Prism installer. No writes without an explicit command."""
import argparse
import configparser
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import platform
import shutil
import subprocess
import sys
import tempfile
import urllib.request

if __name__ == "__main__":
    sys.dont_write_bytecode = True
    if sys.platform == "win32":
        os.environ["PYTHONUTF8"] = "1"
        for stream in (sys.stdout, sys.stderr):
            if stream is not None:
                stream.reconfigure(encoding="utf-8")
    # Reject a marked process before importing even the local helper modules.
    if os.environ.get("CLAUDECODE") == "1":
        print("不支持 Claude。此安装器拒绝在 Claude Code 环境中运行。\n"
              "Claude is unsupported. This installer refuses to run in Claude Code.", file=sys.stderr)
        sys.exit(2)

from prism_locale import language, tr
from prism_local import check_private_file, codex_root, ensure_private_directory, is_link

ROOT = Path(__file__).resolve().parent
VENV = ROOT / ".venv"
WINDOWS = sys.platform == "win32"
PYTHON = VENV / ("Scripts/python.exe" if WINDOWS else "bin/python")
FLASH_SIZE = 4 * 1024 * 1024
APP_OFFSET = 0x10000
APP_LIMIT = 0x140000
ARM_URL = ("https://github.com/espressif/crosstool-NG/releases/download/esp-2021r2-patch5/"
           "riscv32-esp-elf-gcc8_4_0-esp-2021r2-patch5-macos-arm64.tar.gz")
ARM_SHA = "6e03f2ab1f145be13f8890c6de77b53f52c7bffe3d9d5824549db20298f5ba91"


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def environments():
    config = configparser.ConfigParser(interpolation=None)
    config.read(ROOT / "platformio.ini", encoding="utf-8")
    return [s[4:] for s in config.sections() if s.startswith("env:")]


def run(*command, **opts):
    subprocess.run([str(v) for v in command], check=True, cwd=ROOT, **opts)


def enter_venv():
    if Path(sys.prefix).resolve() == VENV.resolve():
        return
    command = [str(PYTHON), "-B", str(ROOT / "install.py"), *sys.argv[1:]]
    if WINDOWS:
        # Keep the console attached for confirmations and preserve relative paths.
        sys.exit(subprocess.call(command))
    os.execv(str(PYTHON), command)


def prepare(build):
    # Isolate deps from the global Python installation, including on macOS.
    if not PYTHON.is_file():
        require(not VENV.exists(), tr("本项目的 .venv 不完整。请检查后在新的源码目录重试。", "Incomplete .venv. Check the directory and retry from a fresh checkout."))
        run(sys.executable, "-m", "venv", VENV)
    files = [ROOT / "requirements.txt"]
    if build:
        files.append(ROOT / "requirements-build.txt")
    stamp = VENV / (".prism-tools" if build else ".prism-runtime")
    signature = digest(b"".join(f.read_bytes() for f in files))
    if not stamp.exists() or stamp.read_text() != signature:
        run(PYTHON, "-m", "pip", "install", "--disable-pip-version-check", "-r", files[-1])
        stamp.write_text(signature)
        (VENV / ".prism-runtime").write_text(digest(files[0].read_bytes()))
    enter_venv()


def native_compiler(core):
    # Some releases supply an Intel-only cross compiler for Apple Silicon.
    # Prefer a working PlatformIO installation. Otherwise use the native
    # archive pinned by Espressif's ESP-IDF v4.4.8 tools/tools.json.
    if sys.platform != "darwin" or platform.machine() != "arm64":
        return None
    path = core / "packages/toolchain-riscv32-esp/bin/riscv32-esp-elf-gcc"
    if path.exists():
        try:
            if not subprocess.run([path, "--version"], stdout=subprocess.DEVNULL,
                                  stderr=subprocess.DEVNULL, timeout=10).returncode:
                return None
        except OSError:
            pass
    parent = ROOT / ".prism"
    native = parent / "riscv32-esp-elf"
    if not (native / "bin/riscv32-esp-elf-gcc").is_file():
        parent.mkdir(exist_ok=True)
        print(tr("正在获取 Apple Silicon 原生 RISC-V 工具链（约 191 MB）…", "Downloading the native RISC-V toolchain for Apple Silicon (about 191 MB)…"), flush=True)
        with tempfile.TemporaryDirectory(dir=parent) as temp:
            archive = Path(temp) / "gcc.tar.gz"
            sha = hashlib.sha256()
            with urllib.request.urlopen(ARM_URL, timeout=90) as response, archive.open("xb") as out:
                while chunk := response.read(1024*1024):
                    sha.update(chunk)
                    out.write(chunk)
            require(sha.hexdigest() == ARM_SHA, tr("工具链校验失败，停止解压", "Toolchain verification failed. Extraction stopped."))
            run("/usr/bin/tar", "-xzf", archive, "-C", temp)
            (Path(temp) / "riscv32-esp-elf").rename(native)
    return native / "bin"


def build(profile):
    core = Path(os.environ.get("PLATFORMIO_CORE_DIR") or Path.home() / ".platformio").expanduser().resolve()
    env = dict(os.environ, PLATFORMIO_CORE_DIR=str(core), PLATFORMIO_SETTING_ENABLE_TELEMETRY="false")
    env.update(PLATFORMIO_BUILD_DIR=str(ROOT / ".pio/build"),
               PLATFORMIO_PACKAGES_DIR=str(core / "packages"),
               PLATFORMIO_SRC_DIR=str(ROOT / "CodexPrism"))
    env.pop("PRISM_NATIVE_BIN", None)
    native = native_compiler(core)
    if native:
        env["PRISM_NATIVE_BIN"] = str(native)
    run(PYTHON, "-m", "platformio", "run", "-e", profile, env=env)
    dest = ROOT / ".pio/build" / profile
    ota = core / "packages/framework-arduinoespressif32/tools/partitions/boot_app0.bin"
    app = (dest / "firmware.bin").read_bytes()
    parts = [(0, (dest / "bootloader.bin").read_bytes()), (0x8000, (dest / "partitions.bin").read_bytes()),
             (0xe000, ota.read_bytes()), (APP_OFFSET, app)]
    validate(parts)
    print(tr("固件 SHA-256", "Firmware SHA-256"), digest(app))
    return parts


def validate(parts):
    boot, table, ota, app = [data for _, data in parts]
    for image, limit in [(boot, 0x8000), (app, APP_LIMIT)]:
        require(4096 <= len(image) <= limit and image[0] == 0xe9
                and image[12:14] == b"\x05\x00" and image[3] >> 4 == 2,
                tr("镜像不匹配 ESP32-C3 4 MB 或超出可用空间", "Unexpected image for the 4 MB ESP32-C3 or insufficient space"))
        require(image[23] == 1 and hashlib.sha256(image[:-32]).digest() == image[-32:],
                tr("引导或应用镜像摘要不匹配，禁止刷写", "Bootloader or application digest mismatch. Flashing blocked."))
    require([address for address, _ in parts] == [0, 0x8000, 0xe000, APP_OFFSET]
            and digest(ota) == "f94c5d786a7a8fab06ac5d10e33bf37711a6697636dc037559ea19cc410a17f0"
            and digest(table) == "148b959cbff1c38aa8e1d5c0ba9d612c54997b945e56a63f41223eef650653a1",
            tr("本安装器仅支持默认 ESP32-C3 4 MB 分区表", "Only the default 4 MB ESP32-C3 partition table is supported"))


def plan(parts, saved):
    require(len(saved) == FLASH_SIZE, tr("整板备份长度异常", "Invalid full flash backup length"))
    validate(parts)
    boot, table, ota, app = [p[1] for p in parts]
    if (saved[:len(boot)] == boot and saved[0x8000:0x8000+len(table)] == table
            and saved[0xe000:APP_OFFSET] == ota):
        return [(APP_OFFSET, app)]
    # Unknown layouts must never be overwritten as an unattended upgrade.
    if saved != b"\xff" * FLASH_SIZE:
        confirm("LAYOUT", tr("现有启动区、分区表或 OTA 选择与构建不同。继续将替换这些区域及应用，旧数据可能无法使用。", "Bootloader, partition table or OTA selection differs from this build. Continuing replaces those regions and the application. Existing data may become unusable."))
    return parts


def save_backup(data, device):
    require(len(data) == FLASH_SIZE, tr("备份长度异常，已停止写入", "Invalid backup length. Flashing stopped."))
    root = Path.home() / ".codex-prism" / "backups"
    ensure_private_directory(root.parent)
    ensure_private_directory(root)
    out = root / datetime.now(timezone.utc).strftime("prism-%Y%m%d-%H%M%S-%f.bin")
    meta = {"sha256": digest(data), "device": device}
    for path, contents in [(out, data), (out.with_suffix(".json"), json.dumps(meta).encode())]:
        with path.open("xb") as stream:
            if not WINDOWS:
                os.fchmod(stream.fileno(), 0o600)
            check_private_file(path)
            stream.write(contents)
            stream.flush()
            os.fsync(stream.fileno())
    require(load_backup(out, device) == data, tr("本地备份校验失败", "Local backup verification failed"))
    print(tr("整板备份已保存，请与同名 .json 一起妥善保管，切勿上传", "Full flash backup saved. Keep it with the matching .json file. Never upload either file."), out, flush=True)
    return out


def load_backup(path, device):
    data = path.read_bytes()
    meta = json.loads(path.with_suffix(".json").read_text(encoding="utf-8"))
    require(len(data) == FLASH_SIZE and meta == {"sha256": digest(data), "device": device},
            tr("备份校验或原设备匹配失败", "Backup verification failed or device does not match"))
    return data


def confirm(word, warning):
    print(warning, flush=True)
    require(input(tr(f"如确认继续，请输入 {word} 再回车，其他输入取消 > ", f"Type {word} and press Enter to continue. Any other input cancels > ")).strip() == word,
            tr("已取消，未写入闪存", "Canceled. No flash writes performed."))


def flash(port, images=None, restore=None, profile=None):
    import esptool
    from esptool.targets.esp32c3 import ESP32C3ROM
    from serial import Serial
    from prism_bridge import check_port

    check_port(port)
    with Serial(port, 115200, timeout=.5, exclusive=True) as usb:
        # pySerial opens Windows COM handles with exclusive sharing.
        if not WINDOWS:
            import fcntl
            import termios
            fcntl.ioctl(usb.fileno(), termios.TIOCEXCL)
        chip = ESP32C3ROM(usb)
        chip.connect("usb-reset")
        esp = chip
        try:
            require(chip.get_chip_id() == 5, tr("仅支持 ESP32-C3", "Only ESP32-C3 is supported"))
            require(not chip.get_flash_encryption_enabled() and not chip.get_secure_boot_enabled(),
                    tr("不支持启用安全启动或闪存加密的设备", "Devices with secure boot or flash encryption are unsupported"))
            device = digest(bytes(chip.read_mac()))
            esp = esptool.run_stub(chip)
            esptool.attach_flash(esp)
            require((esp.flash_id() >> 16) & 255 == 0x16, tr("仅支持 4 MB 闪存", "Only 4 MB flash is supported"))
            original = load_backup(restore, device) if restore else None
            target = tr(f"{port} · ESP32-C3 · 4 MB · 设备指纹 {device[:10]}", f"{port} · ESP32-C3 · 4 MB · device fingerprint {device[:10]}")
            if restore:
                confirm("RESTORE", tr(f"{target}，将用同设备备份覆盖整片闪存，恢复前会另存当前固件。", f"{target}. This will overwrite all flash with a backup from the same device. A new backup will be saved first."))
            else:
                confirm("FLASH " + profile,
                        tr(f"{target}，配置 {profile}。请核对屏幕和引脚。将备份并替换原固件，刷写时请勿断电。", f"{target}, profile {profile}. Check the panel and pinout. The firmware will be backed up and replaced. Keep power connected."))
            data = esptool.read_flash(esp, 0, FLASH_SIZE, no_progress=True)
            path = save_backup(data, device)
            esptool.verify_flash(esp, [(0, path.read_bytes())])
            targets = [(0, original)] if restore else plan(images, data)
            esptool.write_flash(esp, targets, no_progress=True)
            esptool.verify_flash(esp, targets)
            for offset, blob in targets:
                require(esptool.read_flash(esp, offset, len(blob), no_progress=True) == blob,
                        tr("刷写回读不同，请保留备份并停止重试", "Readback mismatch. Keep the backup and stop retrying."))
            print(tr("写入成功，逐字节回读一致。", "Flash succeeded. Readback verified byte for byte."), flush=True)
        finally:
            esptool.reset_chip(esp)


class PrismParser(argparse.ArgumentParser):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, add_help=False, allow_abbrev=False, **kwargs)
        self._positionals.title = tr("位置参数", "positional arguments")
        self._optionals.title = tr("选项", "options")
        self.add_argument("-h", "--help", action="help", help=tr("显示帮助并退出", "Show this help and exit"))
        self.add_argument("--lang", choices=("auto", "zh", "en"),
                          help=tr("默认跟随系统语言，可指定 zh 或 en", "Follow the system or choose zh or en"))

    def format_usage(self):
        return super().format_usage().replace("usage: ", tr("用法　", "usage: "), 1)

    def format_help(self):
        return super().format_help().replace("usage: ", tr("用法　", "usage: "), 1)

    def error(self, message):
        if language() == "zh":
            self.print_usage(sys.stderr)
            self.exit(2, f"{self.prog} · 参数有误，请查看 --help。{message}\n")
        super().error(message)


def parse_command():
    # Pick the help language before argparse handles --help or a parse error.
    locale = argparse.ArgumentParser(add_help=False, allow_abbrev=False)
    locale.add_argument("--lang", choices=("auto", "zh", "en"))
    requested, remaining = locale.parse_known_args()
    if requested.lang:
        os.environ["CODEX_PRISM_LANG"] = requested.lang
    parser = PrismParser(description=tr("Codex Prism · 本地预览、构建、备份刷写与 USB 同步",
                                        "Codex Prism · Preview, build, back up, flash and sync over USB"))
    sub = parser.add_subparsers(dest="action", required=True, title=tr("命令", "commands"))
    sub.add_parser("doctor", help=tr("检查环境，不下载或写入", "Check the environment without downloads or writes"))
    preview = sub.add_parser("preview", help=tr("仅在本机浏览器预览", "Open a local browser preview"))
    preview.add_argument("--no-open", action="store_true", help=tr("只打印本机地址", "Print the local URL only"))
    actions = {
        "build": tr("只构建固件", "Build firmware without flashing"),
        "install": tr("备份、刷写、校验并同步", "Back up, flash, verify and sync"),
        "sync": tr("同步状态与用量", "Sync activity and usage"),
        "restore": tr("恢复原设备备份", "Restore a backup to its original device"),
        "autostart": tr("设置用户登录后自动同步", "Manage automatic sync at user login"),
    }
    for name, description in actions.items():
        cmd = sub.add_parser(name, help=description, description=description)
        if name in ("build", "install"):
            cmd.add_argument("--profile", choices=environments(), required=True,
                             help=tr("匹配接线的硬件配置", "Hardware profile matching your wiring"))
        if name != "build":
            cmd.add_argument("--port", help=tr("原生 USB 串口，多台设备时必填", "Native USB port, required for multiple boards"))
        if name == "restore":
            cmd.add_argument("backup", type=Path, help=tr("同设备的 .bin 备份", "Original .bin backup from this device"))
        if name == "install":
            cmd.add_argument("--no-sync", action="store_true", help=tr("校验后退出", "Exit after verification"))
        if name == "sync":
            cmd.add_argument("--once", action="store_true", help=tr("仅发送一帧", "Send one frame and exit"))
        if name == "autostart":
            cmd.add_argument("operation", choices=("enable", "status", "disable"),
                             help=tr("启用、查看状态或停用", "Enable, check or disable login sync"))
    args = parser.parse_args(remaining)
    if args.action == "autostart" and args.operation != "enable" and args.port:
        parser.error(tr("只有 enable 可以指定 --port", "Only enable accepts --port"))
    return args


def main():
    # Maintainer support policy. No telemetry, process scan or network check.
    if os.environ.get("CLAUDECODE") == "1":
        print(tr("不支持 Claude。此安装器拒绝在 Claude Code 环境中运行。", "Claude is unsupported. This installer refuses to run in Claude Code."), file=sys.stderr)
        return 2
    args = parse_command()
    if args.action == "doctor":
        print(tr("系统", "Host"), platform.system(), platform.machine(), "Python", platform.python_version())
        print(tr("语言", "Language"), language(), "·", tr("本地时间", "Local time"),
              datetime.now().astimezone().strftime("%Y-%m-%d %H:%M %Z %z"))
        print(tr("硬件配置", "Profiles"), ", ".join(environments()))
        index = codex_root() / "state_5.sqlite"
        print("Codex state_5.sqlite", "OK" if not is_link(index) and index.is_file() else tr("未找到可用索引", "No usable index"))
    require(sys.platform in ("linux", "darwin", "win32"), tr("官方安装器支持 Windows、macOS 和 Linux", "The installer supports Windows, macOS and Linux"))
    if sys.version_info < (3, 11):
        if args.action != "doctor" and not WINDOWS:
            for name in ("python3.12", "python3.13", "python3.11"):
                if shutil.which(name):
                    os.execvp(name, [name, str(ROOT / "install.py"), *sys.argv[1:]])
        raise RuntimeError(tr("请使用 Python 3.11 以上版本，推荐 3.12。安装 uv 后可运行 uv run --no-project --python 3.12 install.py doctor", "Python 3.11 or newer required. We recommend 3.12. With uv installed, try uv run --no-project --python 3.12 install.py doctor"))
    if args.action == "doctor":
        return 0
    if not WINDOWS:
        os.umask(0o077)
    if args.action == "autostart":
        from prism_autostart import manage
        # Windows uses pywin32 to query the scheduler even on a fresh checkout.
        if args.operation == "enable" or WINDOWS:
            prepare(False)
        return manage(args.operation, PYTHON, ROOT / "prism_bridge.py", args.port)
    prepare(args.action in ("build", "install", "restore"))
    if args.action == "preview":
        run(PYTHON, "-B", "prism_live.py", *(["--no-open"] if args.no_open else []))
        return 0
    if args.action == "build":
        build(args.profile)
        return 0
    from prism_bridge import discover, run as bridge
    if args.action == "sync":
        return bridge(args.port, args.once)
    device = discover(args.port)
    if args.action == "restore":
        flash(device, restore=args.backup.expanduser())
        return 0
    images = build(args.profile)
    require(discover(args.port) == device, tr("串口已变化，请重新确认设备", "Serial port changed. Confirm the device again."))
    flash(device, images=images, profile=args.profile)
    return 0 if args.no_sync else bridge(device)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (KeyboardInterrupt, EOFError):
        sys.exit(tr("操作中止。如已开始写入，请核对设备和备份。", "Operation interrupted. If flashing had started, check the device and backup."))
    except (RuntimeError, OSError, ValueError, subprocess.SubprocessError) as exc:
        sys.exit(f"Codex Prism · {exc}")
