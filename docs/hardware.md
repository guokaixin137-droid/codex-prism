# 硬件适配

**简体中文** · [English](hardware.en.md)

[返回首页](../README.md) · [常见成品板与屏幕对照](boards.md) · [硬件配置](../CodexPrism/Hardware.h) · [编译环境](../platformio.ini)

两套配置都面向 **ESP32-C3、4 MB 闪存、原生 USB 串口、SPI ST7789**。先核对芯片型号、屏幕驱动、引脚和所需触发方式。仅凭外壳尺寸无法判断兼容性。

| PlatformIO 环境 | 硬件配置 | 显示区域 | 默认方向 | 翻页方式 |
| --- | --- | --- | --- | --- |
| `prism50`，默认 | `Prism50` | 240 × 320 竖屏，上下各留 40 像素 | 旋转 180°，水平镜像 | 敲击一次或短按按键 |
| `square240`，适配示例 | `Square240` | 240 × 240 方屏 | 0°，直接看屏 | 短按按键，关闭 I²C 传感器 |

原型设备使用第一套接线。第二套是可编译的直视屏示例，尚未在对应硬件上实测。两者均绘制 240 × 240 RGB565 画面。屏幕尺寸超出这两种、使用其他控制器或需要横屏时，请适配显示驱动与布局。

## 先核对接线

下表为 GPIO 编号。接线前断开电源，按开发板和屏幕各自的规格核对供电、电平、可用引脚和背光驱动。保留 USB 与闪存线路，注意启动配置脚。

```mermaid
flowchart LR
    host["电脑 · Codex 采集器"] <-->|USB · P8| c3["ESP32-C3<br/>4 MB"]
    c3 -->|"SPI 时钟 4 · 数据 6<br/>CS 7 · DC 5 · RST 10"| lcd["ST7789<br/>240 × 320 或 240 × 240"]
    button["按键 · 按下接地"] -->|"GPIO 9"| c3
    c3 <-->|"I²C · SDA 0 · SCL 1"| motion["加速度计 · 可选<br/>敲击和倾斜"]
    classDef core fill:#122e42,color:#d4f9ff,stroke:#39daff
    classDef display fill:#142e2a,color:#cdfff3,stroke:#36dfb1
    classDef inputs fill:#352716,color:#ffebc6,stroke:#edae51
    class c3,host core
    class lcd display
    class button,motion inputs
```

图中只列信号线，未画电源、共地和背光。直视方屏示例省去加速度计。

| 信号 | 默认 GPIO | 配置字段 | 说明 |
| --- | --- | --- | --- |
| LCD SCK / CLK | 4 | `sck` | SPI 时钟 |
| LCD MOSI / DIN | 6 | `mosi` | SPI 写入数据，MISO 空置 |
| LCD CS | 7 | `cs` | 片选 |
| LCD DC | 5 | `dc` | 数据或命令 |
| LCD RST | 10 | `rst` | 复位 |
| BOOT 或外接按键 | 9 | `button` | 内部上拉，按下接地 |
| 传感器 SDA | 0 | `sda` | 仅启用运动检测时使用 |
| 传感器 SCL | 1 | `scl` | 仅启用运动检测时使用 |

- 显示用全局 `SPI`，默认 `spiHz=40000000`。出现随机彩点时，可先降低到 20000000 检查排线和时钟。MAX 是绘图亮度设置，固件没有驱动背光引脚。
- 传感器用 `Wire`，默认 `i2cHz=400000`、7 位地址 `0x53`。当前驱动检查设备 ID `0xE5` 或 `0xE6`，依赖兼容 ADXL 的单敲锁存、三轴输出及 256 counts/g 采样格式。其他型号需修改 [main.cpp](../CodexPrism/main.cpp) 中的配置、读取及事件处理。若没有兼容传感器，设 `motion=false` 可完全跳过 I²C 初始化和重试。
- 两套配置沿用同一 P8 串口协议。采集器在电脑上运行，板端只接收状态和用量摘要。串口监视器与采集器不能同时占用端口。使用 USB 转 UART 的板子需检查串口接线和 Arduino 的 USB 编译选项。

## 给自己的板子加配置

1. 在 [Hardware.h](../CodexPrism/Hardware.h) 的 `namespace prismboard` 内、`#ifndef PRISM_PROFILE` 之前新增一个配置。继承最接近的型号，只写差异项。以下例子展示如何给方屏增加棱镜镜像并降低 SPI 时钟。

   ```cpp
   struct MyPrism : Square240 {
     static constexpr bool mirror=true;
     static constexpr uint32_t spiHz=20000000;
     static constexpr const char *settings(){return "myprism";}
   };
   ```

2. 在 [platformio.ini](../platformio.ini) 末尾新增独立的环境。使用自定义目标前，先确认安装工具支持该环境和板型。

   ```ini
   [env:myprism]
   build_flags =
     ${env.build_flags}
     -D PRISM_PROFILE=MyPrism
   ```

3. 在仓库根目录单独编译，检查引脚冲突和应用空间。以下命令只构建，不会写入设备。

   ```sh
   python3 install.py build --profile myprism
   ```

4. 使用新配置前保留原固件的完整备份。确认目标芯片、闪存容量、分区表和固件写入位置。应用镜像 `firmware.bin` 不含完整引导程序和分区表，不能将它当成整板镜像写入地址 0。

配置头会在编译时检查常见引脚重用、屏幕尺寸与总线时钟。它无法检测实际接线。自定义配置建议使用独立的 `settings()` 名称，以免旧的屏幕方向设置覆盖新默认值。只有 `Prism50` 默认启用 `importAquarium`，会读取设备上已有的鱼缸方向与轴向校准数据。

## 开机检查

| 操作或现象 | 预期行为 |
| --- | --- |
| 单次敲击或短按并松开 | Home → Token 用量 → 周额度 → Home。页面保持选中，数据继续更新 |
| 通电后平放约两秒 | 有传感器时自动校平。轻倾查看视差、历史用量或额度重置倒计时 |
| 运行中按住按键约 1.5 秒再松开 | 切换水平镜像。以透过棱镜阅读文字为准 |
| 按住约 3 秒再松开 | 切换 0° 与 180° 方向。镜像与旋转设置均保存到设备 |
| 按住约 5 秒再松开 | 显示 `MAX LIGHT`，维持最高绘图亮度 |
| 无传感器或检测失败 | 仍可用按键翻页，重力视差、敲击和倾斜选择停用。此时 `ready=0` 表示传感器未就绪，USB 同步另看 `online` |
| 待机时底部出现琥珀色小点或插头图标 | 连续 15 秒无有效更新显示小点，满 60 秒改为插头图标。检查 USB 数据线、串口和[同步异常日志](collector.md#同步异常日志)。[查看实机画面示意](install.md#常见问题) |

切换方向时应等待设备启动完成再按键。调试串口的波特率为 115200，可发送 `STATUS` 加换行查看 `page`、`sensor`、`ready`、`mirror`、`rot` 和 `online`。诊断行还会包含实际用量，公开反馈时请先删去个人数据。

其中 `age_ms` 是上次有效更新至今的毫秒数，首次更新前从通电开始算。`link` 显示[同步状态](../CodexPrism/SyncDisplay.h)。`boot` 表示正在等首次更新，`live` 表示最近 15 秒内收到过有效更新，`quiet` 和 `lost` 分别对应琥珀色小点和插头图标。单独查询 `STATUS` 不会刷新计时。

## 构建依赖

PlatformIO 配置固定使用 `espressif32@6.12.0`、Arduino、`esp32-c3-devkitm-1`、DIO 80 MHz 和 `default.csv`。显示依赖为 Adafruit ST7735 and ST7789 Library 1.11.0、Adafruit GFX Library 1.12.1、Adafruit BusIO 1.17.2。依赖由 PlatformIO 安装，各自适用上游许可。
