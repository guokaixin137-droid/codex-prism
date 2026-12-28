# 成品棱镜、带屏开发板与独立屏幕对照

**简体中文** · [English](boards.en.md)

[项目首页](../README.md) · [硬件接线与配置示例](hardware.md) · [安装与恢复](install.md)

**先看主控丝印和 PCB 版本，再看屏幕。** 如果只知道「50 mm 全息棱镜」「小电视」或「240 × 240」，先用 `demo.html` 预览，暂缓刷写。外壳相同的产品可能使用完全不同的主控和接线。

## 可以选哪个配置

[仓库提供的两套配置](../CodexPrism/Hardware.h) 均要求 **ESP32-C3、4 MB 闪存、原生 USB 串口、SPI ST7789**。屏幕管脚按 **SCK / MOSI / CS / DC / RST** 顺序列出，数字均为主控 GPIO。按键为 GPIO 9，按下接地。

| 配置 | 屏幕与光路 | 屏幕 GPIO | 敲击与倾斜 | 能否直接使用 |
| --- | --- | --- | --- | --- |
| `prism50` | 50 mm 原型，240 × 320 竖屏居中显示，默认旋转 180° 并水平镜像 | `4 / 6 / 7 / 5 / 10` | 兼容 ADXL 的传感器，SDA 0、SCL 1，地址 `0x53` | 原型采用的接线。逐项匹配后可选，其他同尺寸成品需单独核对 |
| `square240` | 240 × 240 直视方屏，默认 0°、不镜像 | `4 / 6 / 7 / 5 / 10` | 关闭传感器，用按键翻页 | **仅编译通过，尚未实机验证**。可作为自接方屏的起点 |

[传感器驱动](../CodexPrism/main.cpp) 检查设备 ID `0xE5` 或 `0xE6`，要求单敲锁存和 256 counts/g 三轴数据。有其他 I²C 外设或传感器型号不明时，请在独立配置中设 `motion=false`，先用按键。背光供电和使能线也需单独确认，固件的 `MAX LIGHT` 仅表示绘图亮度。

## 成品棱镜和带屏开发板

**下表各型号都没有可直接刷写的配置。** 型号链接指向厂家或原项目资料。移植建议来自与本仓库代码的比对，未在这些成品上验证。

| 型号与版本 | 主控与屏幕 | USB 与运动传感器 | GPIO 差异与移植范围 |
| --- | --- | --- | --- |
| [原版 HoloCubic](https://github.com/peng-zhihui/HoloCubic)，Naive / Ironman | ESP32-PICO-D4，1.3 英寸 ST7789，240 × 240 | 核对相应 PCB 的下载电路，MPU6050 | 先核对原版原理图的屏幕引脚。需移植到经典 ESP32，适配串口、镜像与 MPU6050。不能按 `square240` 刷写 |
| [微雪 ESP32-C3-LCD-1.47 / -M](https://docs.waveshare.com/ESP32-C3-LCD-1.47) | ESP32-C3FH4，4 MB，标称 172 × 320 | USB-C，片内 USB 串口。IMU 需核对实物版本 | [官方驱动](https://github.com/waveshareteam/ESP32-C3-LCD-1.47/blob/main/example/Arduino/libraries/ESP32_C3_LCD_1in47/ESP32_C3_LCD_1in47.cpp) 使用 SCK 7、MOSI 5、DC 8，CS 和 RST 由扩展器控制。需改驱动、背光、显示窗口与布局 |
| [微雪 ESP32-S3-LCD-1.54 / Touch 版](https://docs.waveshare.com/ESP32-S3-Touch-LCD-1.54) | ESP32-S3R8，16 MB，SPI ST7789，240 × 240 | USB D− / D+ 为 19 / 20，QMI8658 | `38 / 39 / 21 / 45 / 40`，背光 46，SDA 42、SCL 41。需移植 S3、按键、背光及 IMU。触摸需另写输入处理 |
| [微雪 ESP32-S3-LCD-2 / -2-C](https://docs.waveshare.com/ESP32-S3-LCD-2) | ESP32-S3R8，16 MB，SPI ST7789，240 × 320 | USB-C，IMU 从 QMI8658C 改为 QMI8658 | 按 PCB 查 [V1](https://files.waveshare.com/wiki/ESP32-S3-LCD-2/ESP32-S3-Touch-LCD-2-SchDoc.pdf) 或 [V2 原理图](https://files.waveshare.com/wiki/ESP32-S3-Touch-LCD-2/ESP32-S3-Touch-LCD-2_V2.pdf)。需移植 S3、屏幕引脚、背光与 IMU。[厂家说明](https://docs.waveshare.com/ESP32-S3-LCD-2/Resources-And-Documents) 标明与触控版共用 PCB，仅触控版使用触控电路 |
| [微雪 ESP32-S3-LCD-1.28](https://docs.waveshare.com/ESP32-S3-LCD-1.28)，非触控款 | ESP32-S3R2，16 MB，SPI GC9A01A，240 × 240 圆屏 | CH343P 转串口，QMI8658 | `10 / 11 / 9 / 8 / 12`，背光 40。需移植 S3、串口、圆屏驱动和 IMU。四角与底部页签需重排 |
| [LILYGO T-Display-S3](https://github.com/Xinyuan-LilyGO/T-Display-S3)，1.9 英寸 LCD 款 | ESP32-S3R8，16 MB，ST7789，170 × 320 | USB CDC / JTAG。没有确认兼容的运动输入 | [官方引脚表](https://github.com/Xinyuan-LilyGO/T-Display-S3/blob/main/examples/factory/pin_config.h) 为八位并口，D0–D7 接 39–42、45–48，供电控制 15、背光 38。需移植 S3、并口驱动、供电与窄屏布局 |
| [M5Stack Core2 v1.1](https://docs.m5stack.com/en/core/Core2_v1.1) | ESP32-D0WDQ6-V3，16 MB，ILI9342C 或 ILI9342E，320 × 240 | CH9102F 转串口，底座含 MPU6886 | SCK 18、MOSI 23、CS 5、DC 15。AXP2101 管理复位、背光和供电。需移植经典 ESP32、横屏驱动、串口与输入，先确认屏幕批次和底座 |

**微雪 C3-LCD-1.47 特别容易误选。** [规格页](https://docs.waveshare.com/ESP32-C3-LCD-1.47) 列出 ST7798 和 172 像素宽，[商品对照表](https://www.waveshare.com/product/esp32-c3-lcd-1.47.htm) 列出 ST7789，商品页对 IMU 的说明也不一致。[厂商示例](https://github.com/waveshareteam/ESP32-C3-LCD-1.47/blob/main/example/Arduino/libraries/ESP32_C3_LCD_1in47/ESP32_C3_LCD_1in47.cpp) 将 `LCD_W` 设为 180 并设置列偏移。请按手上版本的 [电路图](https://github.com/waveshareteam/ESP32-C3-LCD-1.47/tree/main/schematic) 与屏幕资料确认。扩展器的编号 0、1 不能直接填作主控 GPIO 0、1。无论采用哪种宽度，当前 240 像素方形画面都放不下。

## 自接屏幕时如何选板

下列 SPI 模组都需要另配主控。USB 和动作输入取决于所选主板和外接传感器。下表只比较面板，整套组合尚未实测。

| 微雪独立屏幕 | 标称显示参数 | 适配起点 |
| --- | --- | --- |
| [1.3inch LCD Module，15867](https://www.waveshare.com/product/displays/lcd-oled/lcd-oled-3/1.3inch-lcd-module.htm) | ST7789，240 × 240 | 参考 `square240`，核对排线和可视区域偏移 |
| [1.54inch LCD Module，18079](https://www.waveshare.com/product/displays/lcd-oled/1.54inch-lcd-module.htm) | ST7789，240 × 240 | 参考 `square240`，如加棱镜需确认镜像与光路 |
| [2inch LCD Module，17344](https://www.waveshare.com/2inch-LCD-Module.htm) | ST7789 系列，240 × 320 | 参考 `prism50` 的居中布局。直视时调整旋转与镜像，没有传感器时关闭运动输入 |

按模块信号名称核对 DIN、CLK、CS、DC、RST 和 BL，断电后接线。请勿照搬厂商树莓派示例中的针脚编号。缺少 CS 或需要额外背光控制时，先核实模块电路与驱动要求。

- [微雪 ESP32-C3-Zero / -M](https://docs.waveshare.com/ESP32-C3-Zero) 使用 4 MB ESP32-C3FH4 和原生 USB。GPIO 10 已接 WS2812，恰好与默认屏幕 RST 重合。请在新配置中为 RST 另选空闲引脚，核对 BOOT 和厂商下载流程。此组合待验证。
- [乐鑫 ESP32-C3-DevKitM-1](https://docs.espressif.com/projects/esp-dev-kits/en/latest/esp32c3/esp32-c3-devkitm-1/user_guide.html) 的板载 Micro-USB 接 USB 转串口芯片。[PlatformIO 配置](../platformio.ini) 中的同名项指定编译目标。通过该口连接时，当前安装器和采集器均无法使用。原生 USB 信号另在 GPIO 18 / 19，需另行设计和核对连接。

## 刷写前的最后检查

1. 对照原理图确认芯片、闪存、显示接口、全部引脚、按键、传感器和背光。只差 GPIO 或方向时，可按 [硬件指南](hardware.md) 添加独立配置，先在不连接开发板的情况下编译。
2. [串口筛选](../prism_bridge.py) 只接受原生 USB `303a:1001`。识别到串口仍不能证明屏幕或接线匹配。换芯片、容量、USB 方式或分区方案需要独立评估构建、刷写与同步流程，不能只改环境名。
3. [安装器](../install.py) 仅接受默认 4 MB C3 分区方案的构建，拒绝启用安全启动或闪存加密的设备。目标不明、备份失败或出现无法解释的 `LAYOUT` 提示时请停止。保留同设备的 `.bin` 和 `.json`，参阅 [恢复备份](install.md#恢复备份)。
