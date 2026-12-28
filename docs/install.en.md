# Preview, install and restore Codex Prism

[简体中文](install.md) · **English**

[Project home](../README.en.md) · [Check your wiring](hardware.en.md) · [Local collector](collector.en.md)

## Try it on your computer

Download and extract the [source archive](https://github.com/guokaixin137-droid/codex-prism/archive/refs/heads/main.zip), or clone the repository with Git. Use a separate folder you can write to. For an offline demo, double-click `demo.html` and keep `prism_scene.js` in the same folder.

```sh
git clone https://github.com/guokaixin137-droid/codex-prism.git
cd codex-prism
python3 install.py doctor
python3 install.py preview
```

- `doctor` reports your operating system, Python version, available hardware profiles and whether it found a local Codex index. It does not install dependencies, access USB or read conversations. If you see `未找到可用索引`, the index is unavailable. You can still try the offline demo.
- `preview` starts a live preview on your computer. Press Ctrl+C to quit. Add `--no-open` to print the local address without launching a browser.
- The installer requires macOS or Linux, Python 3.11 or later and `venv`. We recommend Python 3.12. If your system Python is older and you have [uv](https://docs.astral.sh/uv/) installed, you can use this command prefix throughout the guide.

```sh
uv run --no-project --python 3.12 install.py doctor
uv run --no-project --python 3.12 install.py preview
```

On first use, preview or sync creates `.venv` inside the project and installs the runtime dependencies. Building also requires PlatformIO and esptool. PlatformIO downloads the framework, compiler and drivers, caching them in `~/.platformio` by default. On Apple Silicon, if PlatformIO has no working RISC-V toolchain, the installer downloads Espressif’s macOS ARM64 archive (about 191 MB), checks its SHA-256 digest and extracts it under `.prism` in the project. If downloads are restricted, start with the offline demo.

## Build and flash

**Check the [hardware profiles and wiring](hardware.en.md) first.** Both profiles require an ESP32-C3 with 4 MB of flash and native USB. A serial connection cannot identify the panel, its orientation or the wiring. The commands below use `prism50`. For a direct-view square display, use `square240`. For a custom profile, use your PlatformIO environment name.

The installer displays its prompts in Chinese. The steps below explain what each confirmation authorizes. Type the confirmation phrases exactly as shown in your terminal.

```sh
python3 install.py build --profile prism50
```

You can build with the board disconnected. A successful build prints `固件 SHA-256` and the firmware digest. Connect a USB data cable, stop any running collector and close serial monitors. The next command checks the build again and starts syncing after a successful flash.

```sh
python3 install.py install --profile prism50
```

1. **Select the device.** The installer only accepts native USB devices with VID:PID `303a:1001`. If you see `找到多个 ESP 串口`, unplug the other devices or specify the correct port with `--port`. Typical names are `/dev/cu.usbmodem…` on macOS and `/dev/ttyACM0` on Linux. Compare the device list before and after plugging in the board. This workflow excludes CH340 and CP210x USB-to-serial adapters.
2. **Check the target.** Entering the bootloader restarts the device. The installer checks the chip, flash capacity, secure boot and flash encryption. It stops if either protection is enabled. Check the port, device fingerprint (`设备指纹`), profile (`配置`) and wiring. The prompt `如确认继续，请输入 FLASH prism50 再回车，其他输入取消 >` asks you to type the exact phrase shown, here `FLASH prism50`, and press Enter. Any other input cancels.
3. **Keep both backup files.** The installer reads all 4 MB of flash, saves a backup in `~/.codex-prism/backups/`, reads it back from disk and verifies it against the chip before writing. Look for `整板备份已保存` and the file path. Keep the matching `.bin` and `.json` together in a private location. The backup may contain sensitive data such as Wi-Fi settings. Never upload it to GitHub.
4. **Check for a layout warning.** If the bootloader, partition table and OTA selection data match the build, only the application at `0x10000` is updated. On a blank chip, the installer also writes the bootloader at `0x0`, the partition table at `0x8000` and initial OTA data at `0xe000`. On a nonempty chip, a mismatch triggers a second prompt for `LAYOUT`. **Continuing replaces these regions and the application. Existing settings and data may become unusable.** If unsure, cancel and check the layout of the original firmware.
5. **Keep power connected throughout the write.** The installer verifies the written regions and reads them back byte for byte. Look for `写入成功，逐字节回读一致。` (write and readback matched), followed by `已连接` (connected). Keep the terminal open for live updates. To exit after verification, add `--no-sync` to the install command.

## Check the display and reconnect

Set the device on a level surface for about two seconds and read the text through the front of the prism. Open a Codex chat and ask it to run a test. Watch Home change. Tap once to check Token usage, tap again to see weekly quota and tap once more to return Home. Some numbers may stay blank until Codex records the relevant events.

Closing the terminal stops sync. After restarting your computer, or whenever you need to reconnect, run this command from the original project folder. It leaves the firmware untouched.

```sh
python3 install.py sync
```

For a one-time check, run `python3 install.py sync --once`. With the current protocol, a successful exchange prints `P8 OK` and exits. Keep the full diagnostic output private. Continuous sync retries after a USB disconnect. If you specified a port and its name changed when you reconnected the board, restart sync with the new port.

## Restore a backup

**Only restore a backup to the device it came from.** Stop the collector. Keep the original `.json` file next to its matching `.bin` and replace the example filename below. With multiple devices connected, append `--port` and the correct serial port path.

```sh
python3 install.py restore ~/.codex-prism/backups/prism-YYYYMMDD-HHMMSS-ffffff.bin
```

The installer checks the device fingerprint, file size and digest. When prompted, type `RESTORE` to confirm. The installer first saves and verifies a separate full backup of the current device, then overwrites all flash memory with the selected backup and checks the result byte for byte. If you restore different firmware, the Codex collector may no longer work with the device.

## Troubleshooting

![Firmware screens showing USB WAIT, NO DATA, STALE on the weekly quota and SYNCING on the Token page](media/diagnostics.png)

From left to right, **USB WAIT** appears before the first valid sync frame or after a timeout. **NO DATA** means the current tab has no usable data. **STALE** marks an older reading, and **SYNCING** means usage is loading. Dashes indicate a missing value. A measured zero appears as a number.

| Symptom | What to check |
| --- | --- |
| USB device missing (`未找到指定的 ESP32-C3 USB 串口`) or port busy (`串口正在使用`) | Use a data cable. Confirm the chip and native USB interface, and close other collectors or serial tools. On Linux, check your user’s serial port permissions. |
| Display stays on `USB WAIT` | Check the sync terminal and the `READY` handshake. A power-only connection cannot sync. The display enters this state about 8.5 seconds after losing the link. |
| Text is mirrored or upside down | After startup, hold the button for about 1.5 seconds and release to toggle mirroring, or about 3 seconds to rotate. Avoid holding BOOT during startup. |
| The button changes tabs, but taps or tilts have no effect | Check the [sensor requirements](hardware.en.md). The square display example disables motion sensing. |
| Only the numbers are missing | Check [log compatibility and how the collector counts usage](collector.en.md). Keep credentials and session files private. |
| Backup verification or readback fails | Stop, keep the full backup and check power, wiring and the target chip. Do not force a write or erase the chip. |
