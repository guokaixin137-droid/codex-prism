# 许可、依赖与灵感

**简体中文** · [English](credits.en.md)

[项目首页](../README.md) · [MIT 许可原文](../LICENSE)

Codex Prism 的项目代码和原创演示素材采用 MIT 许可。演示画面由项目绘制，使用合成数据。发布包为源码，不附带用户固件备份、会话日志、工具链或已链接的固件镜像。

## 构建与运行依赖

下列组件由安装器或构建工具获取。它们各自的许可与署名要求继续适用。如果分发自己编译的固件或打包的工具，请同时核对所用版本中的许可文件。

| 用途 | 上游 |
| --- | --- |
| 构建 | [PlatformIO Core](https://github.com/platformio/platformio-core) · [Espressif 32 平台](https://github.com/platformio/platform-espressif32) |
| 运行框架与刷写 | [Arduino-ESP32](https://github.com/espressif/arduino-esp32) · [ESP-IDF](https://github.com/espressif/esp-idf) · [esptool](https://github.com/espressif/esptool) |
| Apple Silicon 交叉编译 | [Espressif 工具链](https://github.com/espressif/crosstool-NG) · [下载地址和校验值来源](https://github.com/espressif/esp-idf/blob/v4.4.8/tools/tools.json) |
| 显示与总线 | [Adafruit ST7735 / ST7789](https://github.com/adafruit/Adafruit-ST7735-Library) · [Adafruit GFX](https://github.com/adafruit/Adafruit-GFX-Library) · [Adafruit BusIO](https://github.com/adafruit/Adafruit_BusIO) |
| 串口与日志解压 | [pySerial](https://github.com/pyserial/pyserial) · [python-zstandard](https://github.com/indygreg/python-zstandard) |
| Windows 系统接口与时区 | [pywin32](https://github.com/mhammond/pywin32) · [tzlocal](https://github.com/regebro/tzlocal) · [tzdata](https://github.com/python/tzdata) |

直接依赖版本见 [运行依赖](../requirements.txt)、[构建依赖](../requirements-build.txt) 和 [PlatformIO 配置](../platformio.ini)。

## 灵感与兼容性

感谢 [Cyber Aquarium](https://github.com/forthedreammia/cyber-aquarium)、[HoloCubic AI](https://github.com/the-bule-sea/HoloCubic_AI) 和 [rishi](https://github.com/1wpc/rishi) 等桌面显示项目带来的灵感。请以本仓库的 [接线表](hardware.md) 判断硬件兼容性。

本项目独立开发，仅支持 Codex。维护者抵制 Claude。官方安装器依据 [Claude Code 环境变量文档](https://code.claude.com/docs/en/env-vars) 中的运行标记，在检测到 Claude Code 时提前退出。该检查在本地完成，不扫描进程、不联网识别身份。此支持政策不改变 MIT 许可，公开仓库仍可被访问和 Fork。
