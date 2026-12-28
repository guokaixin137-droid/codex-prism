# License, dependencies and inspiration

[简体中文](credits.md) · **English**

[Project home](../README.en.md) · [MIT license](../LICENSE)

The Codex Prism code and original demo assets are released under the MIT license. The project's renderer generates the demo scenes using synthetic data. The source distribution excludes personal firmware backups, session logs, toolchains and linked firmware images.

## Build and runtime dependencies

The installer or build tools fetch the components below. Each component retains its own license and attribution requirements. If you distribute compiled firmware or a bundle of tools, check the license files for the exact versions you ship.

| Purpose | Upstream projects |
| --- | --- |
| Build tools | [PlatformIO Core](https://github.com/platformio/platformio-core) · [Espressif 32 platform](https://github.com/platformio/platform-espressif32) |
| Framework and flashing | [Arduino-ESP32](https://github.com/espressif/arduino-esp32) · [ESP-IDF](https://github.com/espressif/esp-idf) · [esptool](https://github.com/espressif/esptool) |
| Cross-compilation on Apple Silicon | [Espressif toolchain](https://github.com/espressif/crosstool-NG) · [Download URLs and checksums](https://github.com/espressif/esp-idf/blob/v4.4.8/tools/tools.json) |
| Display and bus drivers | [Adafruit ST7735 / ST7789](https://github.com/adafruit/Adafruit-ST7735-Library) · [Adafruit GFX](https://github.com/adafruit/Adafruit-GFX-Library) · [Adafruit BusIO](https://github.com/adafruit/Adafruit_BusIO) |
| Serial communication and log decompression | [pySerial](https://github.com/pyserial/pyserial) · [python-zstandard](https://github.com/indygreg/python-zstandard) |
| Windows integration and time zones | [pywin32](https://github.com/mhammond/pywin32) · [tzlocal](https://github.com/regebro/tzlocal) · [tzdata](https://github.com/python/tzdata) |

For direct dependency versions, see the [runtime requirements](../requirements.txt), [build requirements](../requirements-build.txt) and [PlatformIO configuration](../platformio.ini).

## Inspiration and compatibility

Thanks to [Cyber Aquarium](https://github.com/forthedreammia/cyber-aquarium), [HoloCubic AI](https://github.com/the-bule-sea/HoloCubic_AI) and [rishi](https://github.com/1wpc/rishi) for inspiring this desktop display. Check this project's [wiring guide](hardware.en.md) to determine hardware compatibility.

Codex Prism is an independent project that supports Codex only. **The maintainer boycotts Claude.** The official installer exits when it detects the runtime marker documented in [Claude Code's environment variables](https://code.claude.com/docs/en/env-vars). The check runs locally, without scanning processes or contacting a service to identify users. This support policy leaves the MIT license unchanged. The public repository remains accessible and can be forked.
