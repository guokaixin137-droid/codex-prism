# Adapting Codex Prism to your hardware

[简体中文](hardware.md) · **English**

[Project home](../README.en.md) · [Compare boards and displays](boards.en.md) · [Hardware profiles](../CodexPrism/Hardware.h) · [Build environments](../platformio.ini)

Both profiles target an **ESP32-C3 with 4 MB of flash, native USB serial and an SPI ST7789 display**. Check the chip, display controller, pinout and input method before choosing a profile. Enclosure size alone cannot establish compatibility.

| PlatformIO environment | Hardware profile | Display area | Default orientation | Change tabs |
| --- | --- | --- | --- | --- |
| `prism50` (default) | `Prism50` | 240 × 320 portrait, 40 pixels clear at the top and bottom | Rotated 180°, mirrored horizontally | Tap once or briefly press the button |
| `square240` (example) | `Square240` | 240 × 240 square | 0°, direct view | Briefly press the button. The I²C sensor is disabled. |

The prototype uses the first wiring configuration. The direct-view example builds successfully and still needs testing on the corresponding hardware. Both profiles draw a 240 × 240 RGB565 image. For other panel sizes, controllers or landscape displays, adapt both the display driver and the layout.

## Check the wiring first

The numbers below are GPIO numbers. Disconnect power before wiring. Check the board and display specifications for supply voltage, logic levels, available pins and backlight requirements. Keep the USB and flash lines free and check the boot strapping pins.

```mermaid
flowchart LR
    host["Computer · Codex collector"] <-->|USB · P8| c3["ESP32-C3<br/>4 MB"]
    c3 -->|"SPI clock 4 · data 6<br/>CS 7 · DC 5 · RST 10"| lcd["ST7789<br/>240 × 320 or 240 × 240"]
    button["Button · grounded when pressed"] -->|"GPIO 9"| c3
    c3 <-->|"I²C · SDA 0 · SCL 1"| motion["Optional accelerometer<br/>Tap and tilt"]
    classDef core fill:#122e42,color:#d4f9ff,stroke:#39daff
    classDef display fill:#142e2a,color:#cdfff3,stroke:#36dfb1
    classDef inputs fill:#352716,color:#ffebc6,stroke:#edae51
    class c3,host core
    class lcd display
    class button,motion inputs
```

The diagram shows signal lines only. Power, common ground and backlight wiring are omitted. The direct-view square display example skips the accelerometer.

| Signal | Default GPIO | Profile field | Notes |
| --- | --- | --- | --- |
| LCD SCK / CLK | 4 | `sck` | SPI clock |
| LCD MOSI / DIN | 6 | `mosi` | SPI data to the display. Leave MISO unconnected. |
| LCD CS | 7 | `cs` | Chip select |
| LCD DC | 5 | `dc` | Data or command |
| LCD RST | 10 | `rst` | Reset |
| BOOT or external button | 9 | `button` | Internal pull-up. Press to connect to ground. |
| Sensor SDA | 0 | `sda` | Only used with motion sensing enabled |
| Sensor SCL | 1 | `scl` | Only used with motion sensing enabled |

- **Display.** The display uses the global `SPI` bus with `spiHz=40000000` by default. If you see random colored pixels, try lowering the clock to `20000000` and check the cable. MAX controls rendering brightness. The firmware does not drive a backlight pin.
- **Motion sensor.** The driver uses `Wire` with `i2cHz=400000` and a 7-bit address of `0x53`. It checks for device ID `0xE5` or `0xE6` and expects an ADXL-compatible latched single-tap event and three-axis samples at 256 counts/g. For other sensors, adapt the configuration, reads and event handling in [main.cpp](../CodexPrism/main.cpp). Without a compatible sensor, set `motion=false` to skip all I²C initialization and retries.
- **Serial link.** Both profiles use the P8 protocol. The collector runs on the computer and sends the board only status and usage summaries. Stop the collector before opening a serial monitor. USB-to-UART boards require a review of the serial wiring and Arduino USB build flags. The [installer](install.en.md) only accepts native USB.

## Add a profile for your board

1. In [Hardware.h](../CodexPrism/Hardware.h), add a profile inside `namespace prismboard`, before `#ifndef PRISM_PROFILE`. Derive it from the closest existing profile and override only what changes. This example mirrors a square display for a prism and lowers the SPI clock.

   ```cpp
   struct MyPrism : Square240 {
     static constexpr bool mirror=true;
     static constexpr uint32_t spiHz=20000000;
     static constexpr const char *settings(){return "myprism";}
   };
   ```

2. Add a separate environment at the end of [platformio.ini](../platformio.ini). Check that the installer supports your target board and environment before using them. It expects the default ESP32-C3 4 MB partition layout.

   ```ini
   [env:myprism]
   build_flags =
     ${env.build_flags}
     -D PRISM_PROFILE=MyPrism
   ```

3. Build from the repository root and check for pin conflicts and available application space. This command leaves the device untouched.

   ```sh
   python3 install.py build --profile myprism
   ```

4. Keep a full backup of the original firmware before flashing a new profile. Confirm the chip, flash capacity, partition table and write offsets. **Never write `firmware.bin` at address zero.** This application image omits the bootloader and partition table.

The header checks for common pin conflicts, supported display dimensions and valid bus clock settings at compile time. It cannot check physical wiring. Choose a distinct `settings()` name so saved orientation preferences from another profile cannot override your defaults. Of the two supplied profiles, only `Prism50` enables `importAquarium`, which reads existing orientation and axis calibration data from the aquarium firmware.

## First boot and controls

| Action or observation | Expected behavior |
| --- | --- |
| Tap once or briefly press and release the button | Home → Token usage → Weekly quota → Home. The selected tab stays open as data updates. |
| Leave the device level for about two seconds after power-up | An attached compatible sensor calibrates automatically. Tilt gently to see parallax, browse past usage or show the quota reset countdown. |
| After startup, hold the button for about 1.5 seconds and release | Toggle horizontal mirroring. Check that you can read the text through the prism. |
| Hold for about 3 seconds and release | Switch between 0° and 180°. The device saves both rotation and mirroring settings. |
| Hold for about 5 seconds and release | The screen shows `MAX LIGHT` and keeps the highest rendering brightness. |
| Sensor missing or undetected | Button navigation still works. Motion parallax, taps and tilt selection are disabled. Here `ready=0` refers to the sensor. Check `online` for USB sync. |
| An amber dot or plug appears at the bottom of the idle screen | The dot appears after 15 seconds without a valid update. The plug replaces it at 60 seconds. Check the USB data cable, serial port and [local sync log](collector.en.md#sync-diagnostics). [See display examples](install.en.md#troubleshooting). |

Wait for startup to finish before holding the button to change orientation. For diagnostics, use a serial monitor at 115200 baud. Send `STATUS` followed by a newline to inspect `page`, `sensor`, `ready`, `mirror`, `rot` and `online`. The diagnostic line includes real usage figures. Remove personal data before sharing it.

The `age_ms` field counts milliseconds since the last valid update, or since power-up before the first update. The `link` field shows the [sync state](../CodexPrism/SyncDisplay.h). The board starts in `boot` and reports `live` when it has received a valid update in the past 15 seconds. The `quiet` and `lost` states correspond to the amber dot and plug. Asking for `STATUS` leaves the timer running.

## Build dependencies

PlatformIO pins `espressif32@6.12.0` with the Arduino framework, the `esp32-c3-devkitm-1` board, DIO flash at 80 MHz and `default.csv` partitions. The display libraries are Adafruit ST7735 and ST7789 Library 1.11.0, Adafruit GFX Library 1.12.1 and Adafruit BusIO 1.17.2. PlatformIO installs these dependencies, each under its upstream license.
