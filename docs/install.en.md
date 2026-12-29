# Preview, install and restore Codex Prism

[简体中文](install.md) · **English**

[Project home](../README.en.md) · [Board compatibility](boards.en.md) · [Check your wiring](hardware.en.md) · [Local collector](collector.en.md)

## Try it on your computer

Download and extract the [source archive](https://github.com/guokaixin137-droid/codex-prism/archive/refs/heads/main.zip), or clone the repository with Git. Double-click `demo.html` for the offline demo and keep `prism_scene.js` beside it. [Jump to the Windows PowerShell instructions](#windows).

Live preview, installation and sync require Windows 10/11 x64, macOS or Linux, Python 3.11 or later and `venv`. We recommend Python 3.12. Choose a permanent folder you can write to. On macOS, background jobs may be unable to access protected folders such as Desktop, Documents and Downloads. A good location is `~/codex-prism`.

```sh
git clone https://github.com/guokaixin137-droid/codex-prism.git ~/codex-prism
cd ~/codex-prism
python3 install.py doctor
python3 install.py preview
```

If you extracted the archive, open the folder containing `install.py` and start with `doctor`. If your system Python is older and you have [uv](https://docs.astral.sh/uv/) installed, replace `python3` in each command with `uv run --no-project --python 3.12`.

- `doctor` reports the system, Python version, language, local time and UTC offset, hardware profiles and availability of the local Codex index. It does not install dependencies, access USB or read chats. If the index is missing, check that `CODEX_HOME` points to the directory Codex uses. It defaults to `~/.codex`.
- `preview` starts the local live preview. Add `--no-open` to print the URL without launching a browser. Press Ctrl+C to quit.
- The installer and live preview default to Chinese on Chinese-language systems and English elsewhere. Use `python3 install.py preview --lang en` for English, `zh` for Chinese or `auto` to follow your system again. The `CODEX_PRISM_LANG` environment variable accepts the same values. The `--lang` flag takes precedence. You can switch languages in the top right of the preview.
- Token days start at local midnight on your computer. The computer converts times for the prism, and the preview uses the browser’s local time zone. Restart sync and preview after a system time zone change. See [Local time and day boundaries](collector.en.md#local-time-and-day-boundaries).

The first preview or sync creates `.venv` in the project and installs dependencies. Builds also need PlatformIO and esptool. The toolchain cache defaults to `~/.platformio`. On Apple Silicon, if no working RISC-V toolchain is available, the installer downloads Espressif’s macOS ARM64 archive (about 191 MB), checks the SHA-256 digest and extracts it under `.prism` in the project.

## Windows

**Preview for Windows 10/11 x64.** Native PowerShell, COM ports, collection, backup, flashing and login sync are included. The launcher has run under PowerShell 7 on macOS. Serial, flash and scheduler tests use simulated devices and jobs. Validation on Windows with a physical prism is pending. If your prism already runs P8 firmware, go straight to sync.

### Check your local data

Install [Python 3.12 x64](https://www.python.org/downloads/windows/) with `venv`. Open a regular PowerShell window in your extracted source directory or existing Git checkout. Choose a short, permanent path on a local NTFS drive.

```powershell
.\install.ps1 doctor
.\install.ps1 preview
```

- Replace `python3 install.py` in the commands below with `.\install.ps1` and keep the same arguments. If scripts are restricted, run commands such as `py -3.12 .\install.py doctor` directly. Leave the execution policy unchanged. The launcher reuses `.venv\Scripts\python.exe` when available.
- The default follows the [Windows display language](https://learn.microsoft.com/en-us/windows/win32/api/winnls/nf-winnls-getuserdefaultuilanguage). Use `--lang zh` or `--lang en` to override it. Press Ctrl+C to stop the preview.
- The native Windows index and logs default to `$HOME\.codex`. For a custom directory, set `$env:CODEX_HOME = 'D:\Codex Data'` in that window first, using your actual path. WSL sessions are separate. Network shares are unsupported.
- The first preview, sync or login management command installs runtime dependencies. The first build also downloads the toolchain. If the compiler reports a path error, try a short ASCII-only source path.

### Connect a prism

Compare ports in [Device Manager](https://docs.espressif.com/projects/esp-idf/en/stable/esp32c3/get-started/establish-serial-connection.html) before and after plugging in the device. Replace `COM12` with your actual port. Omit `--port COM12` when only one matching board is connected. The installer also checks for native USB ID `303A:1001`.

| Goal | Run in the project folder |
| --- | --- |
| Check an existing installation | `.\install.ps1 sync --port COM12 --once`. P8 firmware acknowledges with `P8 OK`. |
| Continuous sync | `.\install.ps1 sync --port COM12` retries after a disconnect. |
| Compile only | `.\install.ps1 build --profile prism50` leaves serial ports alone. |
| Install or update firmware | Read [Build and flash](#build-and-flash), check the wiring and stop sync before running `.\install.ps1 install --profile prism50 --port COM12`. |
| Restore the original device | Follow [Restore a backup](#restore-a-backup), verify the files and run `.\install.ps1 restore "$HOME\.codex-prism\backups\prism-YYYYMMDD-HHMMSS-ffffff.bin" --port COM12`. |

Keep matching `.bin` and `.json` files private in `$HOME\.codex-prism\backups`. Flashing stops if private storage cannot be verified. For a busy port, stop foreground sync, close other serial monitors or disable login sync. If the port number changes, update any explicit port selection.

### Optional login task

Press Ctrl+C to stop manual sync, then run both commands. Omit the port to discover a single matching device automatically.

```powershell
.\install.ps1 autostart enable --port COM12
.\install.ps1 autostart status
```

Find `Codex Prism Sync (user SID)` under **Task Scheduler → Task Scheduler Library**. The job runs just the collector in [your interactive login session](https://learn.microsoft.com/en-us/windows/win32/taskschd/security-contexts-for-running-tasks) without storing a password. A running job indicates process status. Check the display to verify USB. Run `.\install.ps1 autostart disable` before changing ports or data directories, moving the project or flashing again. If policies prevent registration, use manual sync.

Developers with Node.js 22 can run [`.\tools\check-windows.ps1`](../tools/check-windows.ps1). It tests the three preview tabs, serial protocol and backup/restore with synthetic data and builds both profiles. The checks never open real COM ports, register tasks or flash a device.

## Build and flash

**Check [board compatibility](boards.en.md) and [panel wiring](hardware.en.md) first.** Both profiles require a 4 MB ESP32-C3, native USB and an SPI ST7789 display. A serial connection cannot identify the panel, orientation or wiring. The examples use `prism50`. For a direct-view square display, see `square240`. For a custom profile, use your PlatformIO environment name.

```sh
python3 install.py build --profile prism50
```

You can build with the board disconnected. The installer prints the firmware SHA-256 digest on success. **If you enabled [login sync](#start-sync-at-login), run `python3 install.py autostart disable` before reflashing.** Stop manual sync, close serial monitors and connect a USB data cable.

```sh
python3 install.py install --profile prism50
```

1. The installer accepts only native USB devices with VID:PID `303a:1001`. If several match, disconnect the others or append `--port` and the actual port path. Compare the device list before and after connecting the board. CH340 and CP210x adapters are unsupported.
2. Entering the bootloader restarts the board. The installer checks the chip and flash capacity and rejects devices with secure boot or flash encryption enabled. Verify the port, device fingerprint, profile and wiring. Type the exact phrase shown, such as `FLASH prism50`. Any other input cancels.
3. The installer saves all 4 MB of flash in `~/.codex-prism/backups/`, reads the backup from disk and verifies it against the chip. **Keep the matching `.bin` and `.json` together.** Backups may contain sensitive data such as Wi-Fi settings. Never upload them.
4. If the bootloader, partition table and OTA selection data match, only the application at `0x10000` is updated. A blank chip also receives the bootloader at `0x0`, partition table at `0x8000` and initial OTA data at `0xe000`. A mismatch on a nonempty chip triggers a second prompt for `LAYOUT`. **Continuing replaces those regions and the application. Existing data may become unusable.** If unsure, cancel and check the original firmware layout.
5. Keep power connected through verification and byte-for-byte readback. The installer then starts sync. Keep the terminal open or add `--no-sync` to the install command to exit after verification.

## Check the display and reconnect

Set the device on a level surface for about two seconds and check the text from the front. Ask Codex to run a test in one chat and watch Home change. Tap once for token usage, again for weekly quota and once more for Home. Some numbers may stay blank until Codex records the relevant events.

Closing the terminal stops manual sync. Reconnect from the project folder without flashing again.

```sh
python3 install.py sync
```

Continuous sync retries after a disconnect. For a single check, run `python3 install.py sync --once`. The current protocol prints `P8 OK` on success and exits. For multiple devices, append `--port /dev/ttyACM0`, replacing the path with your actual port. Keep the full diagnostic output private.

## Start sync at login

This is optional. **Press Ctrl+C to stop manual sync started by `install` or `sync` first.** Run these commands in your own login session without `sudo`. On Windows, see [Optional login task](#optional-login-task). macOS uses a LaunchAgent in your graphical session. Linux requires a running systemd user manager accessible through `systemctl --user`. Otherwise, use manual sync.

```sh
python3 install.py autostart enable
python3 install.py autostart status
```

- `enable` starts background sync now and at future logins for this user. It waits if the board is disconnected. The job runs only the collector and never builds or flashes firmware.
- With multiple devices, use `python3 install.py autostart enable --port /dev/ttyACM0` instead. Substitute the actual port, such as `/dev/cu.usbmodem1101` on macOS. Of the `autostart` commands, only `enable` accepts `--port`.
- `status` reports the configuration path, whether the job is loaded and whether the process is running. **A running process does not confirm a USB connection.** Check the display for live updates.
- Keep the source folder and `.venv` at their original paths. The job records the current `CODEX_HOME` and any port specified at setup. It does not save your shell’s language or `TZ` settings.

The following command stops the background process and removes the managed login configuration. If the port, source path or `CODEX_HOME` changes, run `disable`, then `enable` with the new settings. Before moving the source, disable sync. Extract or clone a fresh copy at the new location so the installer can recreate `.venv`.

```sh
python3 install.py autostart disable
```

## Restore a backup

**Restore only to the original board.** If login sync is enabled, run `python3 install.py autostart disable` first. Stop manual sync, keep the original `.json` beside its matching `.bin` and replace the example filename below. With multiple devices, append `--port` and the correct serial port path.

```sh
python3 install.py restore ~/.codex-prism/backups/prism-YYYYMMDD-HHMMSS-ffffff.bin
```

The installer checks the device fingerprint, file size and digest. After you type `RESTORE`, it saves and verifies a separate full backup of the current board, overwrites all flash with the selected backup and checks the result byte for byte. If you restore different firmware, the Codex collector may no longer work with the board.

## Troubleshooting

![From left to right, an amber dot on the idle screen, a disconnected plug, NO DATA, STALE on weekly quota and SYNCING on Token usage](media/diagnostics.png)

**The first two screens show the prism waiting for sync.** At power-up, the prism shows the gently pulsing V2 idle animation. It measures time from the last valid update, or from power-up before the first update.

| Time without a valid update | Display |
| --- | --- |
| Under 15 seconds | The current scene keeps animating. |
| 15 to under 60 seconds | The idle animation covers the current tab. A soft amber dot appears at the bottom. |
| 60 seconds or more | The idle animation continues. A small disconnected plug replaces the dot. |

The prism keeps your tab selection while offline. Tap to select a different tab and check the indicator at the bottom. Live data fades back into the selected tab when sync resumes. [Update older P8 firmware](#build-and-flash) to see these animations.

**The last three screens show data availability.** `NO DATA` means the tab has no usable records. `STALE` marks an older reading, and `SYNCING` means usage is loading. Dashes indicate missing values. A measured zero appears as a number.

| Symptom | What to check |
| --- | --- |
| Missing or busy port | Use a data cable, confirm native USB and close other collectors or serial tools. On Linux, check your user’s serial port permissions. |
| Login sync fails or the process is stopped | Check `autostart status`, your login session, source path and `.venv`. Avoid protected folders on macOS. Check `systemctl --user` on Linux. If an unrelated job uses the same configuration path, leave it intact and use manual sync. |
| The amber dot or plug appears frequently | Power alone cannot sync. Check the [local sync log](collector.en.md#sync-diagnostics) first. For a separate handshake test, disable login sync and stop manual sync before running `sync --once`. Resume your usual sync mode afterward, using the new port if it changed. |
| Text is mirrored or upside down | After startup, hold the button for about 1.5 seconds and release to toggle mirroring, or about 3 seconds to rotate. Avoid holding BOOT during startup. |
| The button changes tabs, but taps or tilts have no effect | Check the [sensor requirements](hardware.en.md). The square display example disables motion sensing. |
| Only the numbers are missing | Check [log compatibility and usage calculations](collector.en.md). Keep credentials and session files private. |
| Backup verification or readback fails | Stop, keep the full backup and check power, wiring and the target chip. Do not force a write or erase the chip. |
