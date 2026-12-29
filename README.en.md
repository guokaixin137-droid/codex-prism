<div align="center">

[简体中文](README.md)　·　**English**

![Codex Prism displaying four chats at once, including coding, testing, working and an unread result](docs/media/cover.png)

**See what Codex is doing at a glance. Tap once to check today's token usage.**

[![MIT](https://img.shields.io/badge/license-MIT-75efcf?style=flat-square)](LICENSE)
[![ESP32-C3](https://img.shields.io/badge/ESP32--C3-4%20MB-67c8ff?style=flat-square)](docs/hardware.en.md)
[![Python](https://img.shields.io/badge/Python-3.11%2B-ffca72?style=flat-square)](docs/collector.en.md)
[![USB](https://img.shields.io/badge/USB-local%20sync-bda5ff?style=flat-square)](docs/collector.en.md)
[![Windows 10/11](https://img.shields.io/badge/Windows_10%2F11-preview-67c8ff?style=flat-square)](docs/install.en.md#windows)

[Download the bilingual demo](https://github.com/guokaixin137-droid/codex-prism/releases/latest/download/Codex-Prism-Demo.html)　·　[Install with Codex](#install-with-codex)　·　[Features](#features)　·　[Board comparison](docs/boards.en.md)　·　[Manual setup](#manual-setup)

</div>

Codex Prism is a desktop display for Codex. A local collector reads activity from your computer and sends a summary over USB to an ESP32-C3. The prism shows animated particles for each activity, parallel chats, token usage and weekly quota. This repository includes the firmware, collector, browser preview and installer.

> [!IMPORTANT]
> **This project boycotts Claude. Claude and Claude Code are unsupported.** The official installer exits when it detects a Claude Code environment. This support policy leaves the [MIT license](LICENSE) unchanged.

## Install with Codex

Send this prompt to **Codex with access to your local terminal and USB devices**. Include the board model, product page or pinout if you have it.

```text
Please install https://github.com/guokaixin137-droid/codex-prism for my prism.
Follow AGENTS.md. Preview it first, check my chip, display, sensor and wiring, then select or adapt a hardware profile.
Confirm the device and flash regions with me before backing up the current firmware, flashing the build, verifying it and starting the local collector.
```

The [installation instructions for Codex](AGENTS.md#install-with-codex) guide the local steps. Opening the repository does not grant USB access. You confirm the device before flashing. To try it first, open the [single-file demo](https://github.com/guokaixin137-droid/codex-prism/releases/latest/download/Codex-Prism-Demo.html) in a browser. It works without a board, login or Python.

## Features

![The three tabs from left to right, Home, token usage and weekly quota](docs/media/tabs.png)

**Tap once to advance one tab.** The order is Home → Tokens → Weekly quota → Home. Your selected tab stays visible while the data updates. Tabs never advance on a timer. Double and triple taps have no special actions.

| Tab | At rest | When you tilt the prism |
| --- | --- | --- |
| **Home** | A single chat's current state or a group of active chats | See depth through parallax. Tilt sideways to focus a chat |
| **Tokens** | Today's total, input and output, plus a seven-day total and trend | Step through individual days to inspect their breakdowns |
| **Weekly quota** | Percentage left, last update and next reset | See a countdown to the reset |

*The cover and browser screenshots simulate the prism. The black-background examples come from the firmware's 240 × 240 renderer. All examples use synthetic data. Reflections and brightness depend on the display, prism and room lighting.*

### Four ways to see work in progress

![Moving trails for Working, intersecting orbits for Thinking, particle text for Coding and a bubbling flask for Testing](docs/media/states.gif)

| State | Single chat | Icon in a group |
| --- | --- | --- |
| **WORKING** | Three streams weave through the foreground and background. This includes searches, reading and general tool use | Infinity loop `∞` |
| **THINKING** | Three orbits cross in front of and behind a glowing core | Three dots `···` |
| **CODING** | Lines appear and dissolve into particles. The renderer cycles through 10 built-in snippets, keeping your source code off the display | Code brackets `</>` |
| **TESTING** | A vortex spins inside an amber flask as bubbles rise to the surface | Flask |

The collector infers activity from local events and smooths out short changes. When an activity changes, the particles move into the next shape. [View a still frame](docs/media/states.png)

### Idle, questions and results

![From left to right, an idle Codex prompt, a question mark, a green check and a red cross](docs/media/signals.gif)

- **CODEX**　At idle, points of light slowly gather and disperse around the `>_` prompt.
- **QUESTION**　A gold question mark appears when Codex needs an answer or approval. Other tabs also show a reminder.
- **DONE**　A green check marks a completed turn. In a group, an unread result keeps its position.
- **ERROR**　A logged error produces a red cross. Cancellation and a lost connection never trigger a success animation.

A single chat's result appears on Home for about 3.6 seconds. It will not pull you away from a data tab or replay when you return. [View a still frame](docs/media/signals.png)

### One node per chat

![Three chats become four. One chat needs an answer and one has an unread result. Reading the result brings the count back to three.](docs/media/parallel.png)

**Follow the count from left to right, 3 → 4 → 4 → 3.** A fourth chat joins at the bottom. The chat on the left asks a question. When the bottom chat finishes, its check stays on screen and the count stays at four. Reading the result releases the node and brings the count back to three.

| Parallax and transitions | Chats joining, waiting and leaving |
| :---: | :---: |
| ![Simulated tilt and a transition from Working through Thinking to Coding](docs/media/parallax.gif) | ![A chat joins, finishes, keeps its check until read and then leaves](docs/media/parallel.gif) |

- **Count conversations.** Home looks for top-level chats active in the past 24 hours. One chat using several subagents still counts as one.
- **Follow a position and color.** Each chat gets a slot and color. Its icon changes as it works. Neighbors keep their places where possible. The last remaining chat expands to the single-chat view.
- **Inspect a group.** Each group holds up to eight nodes. The USB protocol carries details for up to 64. Tilt sideways to step through them and read each activity at the bottom. Focus returns to the overview after about 4.5 seconds. The live browser preview has a next-group button.
- **Keep unread results visible.** This requires read receipts in the local Codex index. Without receipts, completed nodes leave the group because the collector cannot tell when you read a result.

### Check past usage without missing a question

![The selected question is on the left. July 12 is selected on the Token tab. The quota tab shows 3 days and 18 hours until reset. Both data tabs have a left-pointing blue arc.](docs/media/inspect.png)

Look at the **upper-left corner** of both data tabs. The amber light means a chat needs you. The small blue arc points to its matching blue node on the left of Home. You can finish checking the numbers before switching back.

- **Tokens**　The large number shows the day's total, above separate input and output counts. The chart covers seven days including today. Hold a tilt to move through the week and release to return to today. On July 12, 16.56M input tokens and 1.24M output tokens add up to 17.80M.
- **Weekly quota**　The ring shows how much remains. Subtle shadows lift the numbers and key icons above the surface. Here, 72% remains with 3 days and 18 hours until reset. Local readings older than five minutes show `STALE`. After a reset, the display waits for a new reading.
- **How to read the numbers**　Days roll over at local midnight on your computer. Historical events use the offset in effect at the time, including daylight saving changes. Quota readings and resets use local time too. Input includes cached tokens and output includes reasoning tokens. Totals depend on available local logs. The collector reads quota separately. Dashes mark missing values.

## Try it in a browser

![English offline demo showing the Coding scene, playback controls and all eleven scene buttons](docs/media/preview.en.png)

| | [Bilingual offline demo](https://github.com/guokaixin137-droid/codex-prism/releases/latest/download/Codex-Prism-Demo.html) | [Live preview](docs/collector.en.md#check-the-live-browser-view) |
| --- | --- | --- |
| Data | 11 sample scenes, no installation | Local Codex activity and usage |
| Start | Open the downloaded HTML file or [extract the source](https://github.com/guokaixin137-droid/codex-prism/archive/refs/heads/main.zip) and open `demo.html` | Run `python3 install.py preview` in the project folder |
| Controls | Choose Chinese or English, select scenes, drag for parallax, pause and resume | Click the scene or use Enter or Space to switch tabs. Drag to inspect data and check the legend for each group |

**The live preview and installer follow the system language.** They use Chinese on Chinese-language systems and English elsewhere. Switch languages in the upper right of the preview without losing your current tab, playback state or selected date. The offline demo follows the browser language. Firmware status labels stay in English.

Add `--lang en` or `--lang zh` to choose a language, for example `python3 install.py preview --lang en`. Run `doctor` to check the detected language and local time. After changing your system time zone, restart sync and the preview, then refresh the page.

## Supported hardware

**[Compare off-the-shelf displays and boards](docs/boards.en.md)**, including HoloCubic, Waveshare, LILYGO and M5Stack. Check the chip, resolution, GPIOs, USB and sensor details. The comparison also covers boards that need porting before they can run Codex Prism.

Both profiles require an **ESP32-C3 with 4 MB flash, native USB and an SPI ST7789 display**. Prisms of the same size can use different wiring. Check the [pinout and sensor requirements](docs/hardware.en.md) first.

| Profile | Panel and orientation | Controls | Verification |
| --- | --- | --- | --- |
| `prism50` | 50 mm prism, 240 × 320 portrait display, centered 240 × 240 image, rotated 180° and mirrored horizontally by default | Compatible ADXL accelerometer or BOOT button | Prototype configuration, release build compiled |
| `square240` | 240 × 240 direct-view panel, no mirroring by default | BOOT button, motion sensor disabled | Compiled, awaiting hardware validation |

**Leave the device level for about two seconds after power-up** to calibrate a compatible sensor. The button works without a sensor. After startup, press BOOT briefly to change tabs. Hold for about 1.5 seconds and release to toggle mirroring, or about 3 seconds to rotate. The device saves the orientation. The renderer always uses its brightest preset. The hardware controls the backlight.

## Manual setup

Use Windows 10/11 x64, macOS or Linux with Python 3.11+ (3.12 recommended) and a USB data cable. Use Git or extract the [source archive](https://github.com/guokaixin137-droid/codex-prism/archive/refs/heads/main.zip). The first preview or build downloads dependencies into the project's `.venv`.

**Windows · [PowerShell setup](docs/install.en.md#windows)**

```powershell
git clone https://github.com/guokaixin137-droid/codex-prism.git
Set-Location .\codex-prism
.\install.ps1 doctor
.\install.ps1 preview
```

Press Ctrl+C to exit. If your prism already runs the P8 firmware, use `.\install.ps1 sync` without reflashing. Windows support is in preview. Native Windows USB, flashing and login sync still need hardware validation. For the commands below, replace `python3 install.py` with `.\install.ps1`. If scripts are restricted, use `py -3.12 .\install.py`.

**macOS / Linux**

```sh
git clone https://github.com/guokaixin137-droid/codex-prism.git
cd codex-prism
python3 install.py doctor
python3 install.py preview
```

Exit the preview with Ctrl+C. Once the wiring matches the chosen profile, connect USB and close other serial programs. The example uses `prism50`. Substitute `square240` for the direct-view example. To compile without flashing, run `python3 install.py build --profile prism50`.

```sh
python3 install.py install --profile prism50
```

The installer checks the chip and flash, asks you to confirm the target, backs up the entire flash and verifies the backup. It then writes the firmware, reads it back byte for byte and starts the collector. **If you see a `LAYOUT` prompt, check the existing partition layout before continuing.** Backups in `~/.codex-prism/backups/` may contain sensitive information. Keep them private.

After closing the sync terminal, you can reconnect manually from the project directory.

```sh
python3 install.py sync
```

### Start sync at login

To resume sync after restarting your computer, stop the foreground sync with Ctrl+C and enable login sync once.

```sh
python3 install.py autostart enable
python3 install.py autostart status
```

Sync starts immediately in the background and at each sign-in for this user. It waits when the device is unplugged. Windows uses Task Scheduler for the current user. macOS uses a LaunchAgent. Linux requires a systemd user manager. The job only runs the collector. Keep the project and `.venv` in place. Run `python3 install.py autostart disable` before flashing, restoring or moving the project. [Multiple devices and login sync](docs/install.en.md#start-sync-at-login)

[Full installation guide](docs/install.en.md) · [Restore a backup](docs/install.en.md#restore-a-backup) · [Visual troubleshooting guide](docs/install.en.md#troubleshooting)

## Local collector and privacy

```mermaid
flowchart LR
    C["Local Codex index and logs"] --> R["Python collector"]
    R -->|USB · P8 summary| P["ESP32-C3 prism"]
    R -->|127.0.0.1| V["Local browser preview"]
```

The included collector works without an API key or a separate dashboard. It opens the local Codex index and logs for reading, classifies activity and deduplicates usage on your computer. USB summaries omit chat titles, messages, raw IDs, commands and file paths.

The prism requests updates about every two seconds. Token totals refresh about every five seconds. The current animation continues through short interruptions. After 15 seconds without a valid update, all three tabs show the gently pulsing V2 idle animation with a soft amber dot at the bottom. At 60 seconds the dot becomes a small disconnected plug. You can still tap to select a tab while offline. Live data fades back into the selected tab when the connection returns.

Sync retries automatically. Update the collector and restart sync to enable the [local sync log](docs/collector.en.md#sync-diagnostics). Older P8 firmware still syncs. To see the new offline animation, [update the firmware](docs/install.en.md#build-and-flash).

## Adapt it to your setup

- **Board or display**　Copy a [hardware profile](CodexPrism/Hardware.h) and [PlatformIO environment](platformio.ini). Set the pins, orientation, motion sensor and bus speeds. Other chips and display controllers may require driver and installer changes.
- **Animation**　Start with the [firmware renderer](CodexPrism/PrismArt.h), [Home transitions](CodexPrism/HomeMotion.h) and [browser scene](prism_scene.js).
- **Data source**　See the [USB bridge](prism_bridge.py), [firmware parser](CodexPrism/StatusFrame.h) and [protocol tests](test_prism_bridge.py).
- **Local checks**　On Windows with Python and Node.js 22, run [`.\tools\check-windows.ps1`](tools/check-windows.ps1) to build both profiles and test the preview and simulated serial connection. On macOS or Linux with Python dependencies, Node.js 22 and a C++11 compiler installed, run `sh tools/check.sh`. The tests use synthetic logs and in-memory frames without flashing hardware. Build the offline demo with `python3 tools/package_demo.py > Codex-Prism-Demo.html`.

Hardware profiles and testing notes are welcome. Include the chip, display, wiring, sensor and what you verified. Remove personal chats, usage numbers, serial numbers and backups first.

## License and credits

The code and original demo assets use the [MIT license](LICENSE). Dependencies retain their respective licenses. [Third-party software and inspiration](docs/credits.en.md)

Codex Prism is an independent community project unaffiliated with OpenAI.
