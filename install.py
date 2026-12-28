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

ROOT = Path(__file__).resolve().parent
VENV = ROOT / ".venv"
PYTHON = VENV / "bin/python"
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


def prepare(build):
    # Isolate deps from the global Python installation, including on macOS.
    if not PYTHON.is_file():
        require(not VENV.exists(), "本项目的 .venv 不完整。请检查后在新的源码目录重试。")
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
    if Path(sys.prefix).resolve() != VENV.resolve():
        os.execv(str(PYTHON), [str(PYTHON), "-B", str(ROOT / "install.py"), *sys.argv[1:]])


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
        print("正在获取 Apple Silicon 原生 RISC-V 工具链（约 191 MB）…", flush=True)
        with tempfile.TemporaryDirectory(dir=parent) as temp:
            archive = Path(temp) / "gcc.tar.gz"
            sha = hashlib.sha256()
            with urllib.request.urlopen(ARM_URL, timeout=90) as response, archive.open("xb") as out:
                while chunk := response.read(1024*1024):
                    sha.update(chunk)
                    out.write(chunk)
            require(sha.hexdigest() == ARM_SHA, "工具链校验失败，停止解压")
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
    print("固件 SHA-256", digest(app))
    return parts


def validate(parts):
    boot, table, ota, app = [data for _, data in parts]
    for image, limit in [(boot, 0x8000), (app, APP_LIMIT)]:
        require(4096 <= len(image) <= limit and image[0] == 0xe9
                and image[12:14] == b"\x05\x00" and image[3] >> 4 == 2,
                "镜像不匹配 ESP32-C3 4 MB 或超出可用空间")
        require(image[23] == 1 and hashlib.sha256(image[:-32]).digest() == image[-32:],
                "引导或应用镜像摘要不匹配，禁止刷写")
    require([address for address, _ in parts] == [0, 0x8000, 0xe000, APP_OFFSET]
            and digest(ota) == "f94c5d786a7a8fab06ac5d10e33bf37711a6697636dc037559ea19cc410a17f0"
            and digest(table) == "148b959cbff1c38aa8e1d5c0ba9d612c54997b945e56a63f41223eef650653a1",
            "本安装器仅支持默认 ESP32-C3 4 MB 分区表")


def plan(parts, saved):
    require(len(saved) == FLASH_SIZE, "整板备份长度异常")
    validate(parts)
    boot, table, ota, app = [p[1] for p in parts]
    if (saved[:len(boot)] == boot and saved[0x8000:0x8000+len(table)] == table
            and saved[0xe000:APP_OFFSET] == ota):
        return [(APP_OFFSET, app)]
    # Unknown layouts must never be overwritten as an unattended upgrade.
    if saved != b"\xff" * FLASH_SIZE:
        confirm("LAYOUT", "现有启动区、分区表或 OTA 选择与构建不同。继续将替换这些区域及应用，旧数据可能无法使用。")
    return parts


def save_backup(data, device):
    require(len(data) == FLASH_SIZE, "备份长度异常，已停止写入")
    root = Path.home() / ".codex-prism/backups"
    root.mkdir(parents=True, mode=0o700, exist_ok=True)
    out = root / datetime.now(timezone.utc).strftime("prism-%Y%m%d-%H%M%S-%f.bin")
    with out.open("xb") as stream:
        os.fchmod(stream.fileno(), 0o600)
        stream.write(data)
        stream.flush()
        os.fsync(stream.fileno())
    meta = {"sha256": digest(data), "device": device}
    with out.with_suffix(".json").open("x") as stream:
        os.fchmod(stream.fileno(), 0o600)
        json.dump(meta, stream)
    require(load_backup(out, device) == data, "本地备份校验失败")
    print("整板备份已保存，请与同名 .json 一起妥善保管，切勿上传", out, flush=True)
    return out


def load_backup(path, device):
    data = path.read_bytes()
    meta = json.loads(path.with_suffix(".json").read_text())
    require(len(data) == FLASH_SIZE and meta == {"sha256": digest(data), "device": device},
            "备份校验或原设备匹配失败")
    return data


def confirm(word, warning):
    print(warning, flush=True)
    require(input(f"如确认继续，请输入 {word} 再回车，其他输入取消 > ").strip() == word,
            "已取消，未写入闪存")


def flash(port, images=None, restore=None, profile=None):
    import fcntl
    import termios
    import esptool
    from esptool.targets.esp32c3 import ESP32C3ROM
    from serial import Serial
    from prism_bridge import check_port

    check_port(port)
    with Serial(port, 115200, timeout=.5, exclusive=True) as usb:
        fcntl.ioctl(usb.fileno(), termios.TIOCEXCL)
        chip = ESP32C3ROM(usb)
        chip.connect("usb-reset")
        esp = chip
        try:
            require(chip.get_chip_id() == 5, "仅支持 ESP32-C3")
            require(not chip.get_flash_encryption_enabled() and not chip.get_secure_boot_enabled(),
                    "不支持启用安全启动或闪存加密的设备")
            device = digest(bytes(chip.read_mac()))
            esp = esptool.run_stub(chip)
            esptool.attach_flash(esp)
            require((esp.flash_id() >> 16) & 255 == 0x16, "仅支持 4 MB 闪存")
            original = load_backup(restore, device) if restore else None
            target = f"{port} · ESP32-C3 · 4 MB · 设备指纹 {device[:10]}"
            if restore:
                confirm("RESTORE", f"{target}，将用同设备备份覆盖整片闪存，恢复前会另存当前固件。")
            else:
                confirm("FLASH " + profile,
                        f"{target}，配置 {profile}。请核对屏幕和引脚。将备份并替换原固件，刷写时请勿断电。")
            data = esptool.read_flash(esp, 0, FLASH_SIZE, no_progress=True)
            path = save_backup(data, device)
            esptool.verify_flash(esp, [(0, path.read_bytes())])
            targets = [(0, original)] if restore else plan(images, data)
            esptool.write_flash(esp, targets, no_progress=True)
            esptool.verify_flash(esp, targets)
            for offset, blob in targets:
                require(esptool.read_flash(esp, offset, len(blob), no_progress=True) == blob,
                        "刷写回读不同，请保留备份并停止重试")
            print("写入成功，逐字节回读一致。", flush=True)
        finally:
            esptool.reset_chip(esp)


def main():
    # Maintainer support policy. No telemetry, process scan or network check.
    if os.environ.get("CLAUDECODE") == "1":
        print("不支持 Claude。此安装器拒绝在 Claude Code 环境中运行。", file=sys.stderr)
        return 2
    parser = argparse.ArgumentParser(description="Codex Prism · 本地预览、构建、备份刷写与 USB 同步")
    sub = parser.add_subparsers(dest="action", required=True)
    sub.add_parser("doctor", help="检查环境，不下载或写入")
    sub.add_parser("preview", help="仅在本机浏览器预览").add_argument("--no-open", action="store_true")
    for name in ("build", "install", "sync", "restore"):
        cmd = sub.add_parser(name)
        if name in ("build", "install"):
            cmd.add_argument("--profile", choices=environments(), required=True)
        if name != "build":
            cmd.add_argument("--port", help="原生 USB 串口，多台设备时必填")
        if name == "restore":
            cmd.add_argument("backup", type=Path, help="先前由安装器为同一设备创建的 .bin")
        if name == "install":
            cmd.add_argument("--no-sync", action="store_true", help="写入并校验后退出")
        if name == "sync":
            cmd.add_argument("--once", action="store_true")
    args = parser.parse_args()
    if args.action == "doctor":
        print("Host", platform.system(), platform.machine(), "Python", platform.python_version())
        print("Profiles", ", ".join(environments()))
        root = Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex").expanduser()
        index = root / "state_5.sqlite"
        print("Codex state_5.sqlite", "OK" if index.is_file() and not index.is_symlink() else "未找到可用索引")
    require(sys.platform in ("linux", "darwin"), "官方安装器目前支持 macOS 和 Linux")
    if sys.version_info < (3, 11):
        if args.action != "doctor":
            for name in ("python3.12", "python3.13", "python3.11"):
                if shutil.which(name):
                    os.execvp(name, [name, str(ROOT / "install.py"), *sys.argv[1:]])
        raise RuntimeError("请使用 Python 3.11 以上版本，推荐 3.12。安装 uv 后可运行 uv run --no-project --python 3.12 install.py doctor")
    if args.action == "doctor":
        return 0
    os.umask(0o077)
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
    require(discover(args.port) == device, "串口已变化，请重新确认设备")
    flash(device, images=images, profile=args.profile)
    return 0 if args.no_sync else bridge(device)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (KeyboardInterrupt, EOFError):
        sys.exit("操作中止。如已开始写入，请核对设备和备份。")
    except (RuntimeError, OSError, ValueError, subprocess.CalledProcessError) as exc:
        sys.exit(f"Codex Prism · {exc}")
