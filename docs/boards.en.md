# Comparing prism kits, display boards and standalone panels

[简体中文](boards.md) · **English**

[Project home](../README.en.md) · [Wiring and profile examples](hardware.en.md) · [Install and restore](install.en.md)

**Start with the chip markings and PCB revision, then check the display.** If all you know is “50 mm holographic prism”, “mini TV” or “240 × 240”, try `demo.html` and hold off on flashing. Identical enclosures can hide different chips and wiring.

## Which profile can I use?

[Both included profiles](../CodexPrism/Hardware.h) require an **ESP32-C3, 4 MB of flash, native USB serial and an SPI ST7789 panel**. Display pins are listed in **SCK / MOSI / CS / DC / RST** order using MCU GPIO numbers. Both use an active-low button on GPIO 9.

| Profile | Display and optics | Display GPIOs | Tap and tilt | Can I use it directly? |
| --- | --- | --- | --- | --- |
| `prism50` | 50 mm prototype, centered on a 240 × 320 portrait panel, rotated 180° and mirrored horizontally by default | `4 / 6 / 7 / 5 / 10` | ADXL-compatible sensor, SDA 0, SCL 1, address `0x53` | This is the prototype wiring. Use it after confirming a full match. Check other 50 mm products individually. |
| `square240` | Direct-view 240 × 240 square panel, 0° and no mirroring by default | `4 / 6 / 7 / 5 / 10` | Motion disabled. Press the button to change tabs. | **Build tested only. No hardware validation yet.** A starting point for a wired square display. |

The [motion driver](../CodexPrism/main.cpp) checks for device ID `0xE5` or `0xE6` and expects a latched single-tap event and three-axis data at 256 counts/g. If you have other I²C peripherals or an unknown sensor, set `motion=false` in a separate profile and start with button navigation. Check backlight power and enable wiring separately. The firmware’s `MAX LIGHT` setting controls rendering brightness only.

## Prism kits and integrated display boards

**None of the following boards has a ready-to-flash profile.** Model names link to the manufacturer or original project. The porting notes compare those sources with this repository. These boards have not been tested here.

| Model and revision | Chip and display | USB and motion sensing | GPIO differences and work required |
| --- | --- | --- | --- |
| [Original HoloCubic](https://github.com/peng-zhihui/HoloCubic), Naive / Ironman | ESP32-PICO-D4, 1.3-inch ST7789, 240 × 240 | Check the programming circuit for the PCB revision. MPU6050. | Check the original schematic for LCD pins. Port to the classic ESP32 and adapt serial, mirroring and MPU6050 support. Do not flash `square240`. |
| [Waveshare ESP32-C3-LCD-1.47 / -M](https://docs.waveshare.com/ESP32-C3-LCD-1.47) | ESP32-C3FH4, 4 MB, nominally 172 × 320 | USB-C with on-chip USB serial. Verify the IMU on your revision. | The [vendor driver](https://github.com/waveshareteam/ESP32-C3-LCD-1.47/blob/main/example/Arduino/libraries/ESP32_C3_LCD_1in47/ESP32_C3_LCD_1in47.cpp) uses SCK 7, MOSI 5, DC 8 and an expander for CS and RST. Adapt the driver, backlight, display window and layout. |
| [Waveshare ESP32-S3-LCD-1.54 / Touch variant](https://docs.waveshare.com/ESP32-S3-Touch-LCD-1.54) | ESP32-S3R8, 16 MB, SPI ST7789, 240 × 240 | USB D− / D+ on 19 / 20, QMI8658 | `38 / 39 / 21 / 45 / 40`, backlight 46, SDA 42, SCL 41. Port to S3 and adapt buttons, backlight and IMU. Touch requires its own input handler. |
| [Waveshare ESP32-S3-LCD-2 / -2-C](https://docs.waveshare.com/ESP32-S3-LCD-2) | ESP32-S3R8, 16 MB, SPI ST7789, 240 × 320 | USB-C. The IMU changed from QMI8658C to QMI8658. | Check the [V1](https://files.waveshare.com/wiki/ESP32-S3-LCD-2/ESP32-S3-Touch-LCD-2-SchDoc.pdf) or [V2 schematic](https://files.waveshare.com/wiki/ESP32-S3-Touch-LCD-2/ESP32-S3-Touch-LCD-2_V2.pdf) for your PCB. Port to S3 and adapt display pins, backlight and IMU. [Waveshare confirms](https://docs.waveshare.com/ESP32-S3-LCD-2/Resources-And-Documents) that the Touch version shares the PCB and alone uses the touch circuit. |
| [Waveshare ESP32-S3-LCD-1.28](https://docs.waveshare.com/ESP32-S3-LCD-1.28), non-touch | ESP32-S3R2, 16 MB, SPI GC9A01A, round 240 × 240 | CH343P USB-to-UART, QMI8658 | `10 / 11 / 9 / 8 / 12`, backlight 40. Port to S3, adapt serial, display driver and IMU, and reposition corner elements and tab indicators inside the circle. |
| [LILYGO T-Display-S3](https://github.com/Xinyuan-LilyGO/T-Display-S3), 1.9-inch LCD version | ESP32-S3R8, 16 MB, ST7789, 170 × 320 | USB CDC / JTAG. Compatible motion input unconfirmed. | The [official pin map](https://github.com/Xinyuan-LilyGO/T-Display-S3/blob/main/examples/factory/pin_config.h) uses an 8-bit parallel bus, D0–D7 on 39–42 and 45–48, power enable 15 and backlight 38. Port to S3 and adapt the parallel driver, power controls and narrow layout. |
| [M5Stack Core2 v1.1](https://docs.m5stack.com/en/core/Core2_v1.1) | ESP32-D0WDQ6-V3, 16 MB, ILI9342C or ILI9342E, 320 × 240 | CH9102F USB-to-UART, MPU6886 in the base | SCK 18, MOSI 23, CS 5, DC 15. The AXP2101 handles reset, backlight and power. Check the LCD revision and base, then port to the classic ESP32 and adapt the landscape display, serial and input drivers. |

**Check the Waveshare C3-LCD-1.47 particularly carefully.** Its [specifications](https://docs.waveshare.com/ESP32-C3-LCD-1.47) list ST7798 and a width of 172 pixels. The [product comparison table](https://www.waveshare.com/product/esp32-c3-lcd-1.47.htm) lists ST7789, and the product page gives conflicting information about the IMU. The [vendor example](https://github.com/waveshareteam/ESP32-C3-LCD-1.47/blob/main/example/Arduino/libraries/ESP32_C3_LCD_1in47/ESP32_C3_LCD_1in47.cpp) sets `LCD_W` to 180 with a column offset. Check the [schematic](https://github.com/waveshareteam/ESP32-C3-LCD-1.47/tree/main/schematic) and panel documentation for your revision. Expander channels 0 and 1 cannot be entered as MCU GPIOs 0 and 1. Both widths are too narrow for the current 240-pixel canvas.

## Pairing a controller with a standalone display

These SPI modules need a separate controller. USB and motion input depend on the board and any external sensor you choose. This table compares panels only. The assembled combinations remain untested.

| Waveshare standalone panel | Nominal display specifications | Starting point |
| --- | --- | --- |
| [1.3inch LCD Module, 15867](https://www.waveshare.com/product/displays/lcd-oled/lcd-oled-3/1.3inch-lcd-module.htm) | ST7789, 240 × 240 | Start from `square240`. Verify the cable and visible-area offset. |
| [1.54inch LCD Module, 18079](https://www.waveshare.com/product/displays/lcd-oled/1.54inch-lcd-module.htm) | ST7789, 240 × 240 | Start from `square240`. If adding a prism, check the reflection and mirroring. |
| [2inch LCD Module, 17344](https://www.waveshare.com/2inch-LCD-Module.htm) | ST7789 family, 240 × 320 | Use the centered layout from `prism50`. Adjust rotation and mirroring for direct viewing. Disable motion if there is no sensor. |

Match the module signals by name, including DIN, CLK, CS, DC, RST and BL. Disconnect power before wiring. Avoid copying Raspberry Pi pin numbers from vendor examples. If CS is unavailable or the backlight needs additional control, check the module circuit and driver requirements first.

- The [Waveshare ESP32-C3-Zero / -M](https://docs.waveshare.com/ESP32-C3-Zero) has an ESP32-C3FH4, 4 MB of flash and native USB. GPIO 10 already drives a WS2812 LED and conflicts with the default display RST. Choose a free RST pin in a new profile and check the BOOT button and vendor download procedure. This combination still needs testing.
- The onboard Micro-USB port on the [Espressif ESP32-C3-DevKitM-1](https://docs.espressif.com/projects/esp-dev-kits/en/latest/esp32c3/esp32-c3-devkitm-1/user_guide.html) uses a USB-to-UART bridge. The matching name in [platformio.ini](../platformio.ini) selects a compiler target. The current installer and collector cannot use that port. Native USB signals are available separately on GPIO 18 / 19 and require their own wiring design and checks.

## Final checks before flashing

1. Use the schematic to verify the chip, flash, display interface, all pins, buttons, sensors and backlight. If only pins or orientation differ, follow the [hardware guide](hardware.en.md) to add a separate profile and build it with the board disconnected.
2. The [serial port filter](../prism_bridge.py) accepts only native USB `303a:1001`. Port discovery cannot verify the panel or wiring. Changes to the chip, flash size, USB connection or partition layout require a separate review of building, flashing and syncing. Renaming the environment is insufficient.
3. The [installer](../install.py) accepts builds with the default 4 MB C3 partition layout and rejects devices with secure boot or flash encryption enabled. Stop if the target is unclear, backup fails or you cannot explain a `LAYOUT` prompt. Keep the device’s matching `.bin` and `.json` files together. See [Restore a backup](install.en.md#restore-a-backup).
