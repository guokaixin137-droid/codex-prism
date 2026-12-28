<div align="center">

# Codex Prism

**把 Codex 放进一枚桌面棱镜。**

写代码时看粒子逐行打字，跑测试时看烧瓶翻起气泡。轻敲一下，看看今天用了多少 Token。

[![MIT](https://img.shields.io/badge/license-MIT-75efcf?style=flat-square)](LICENSE)
[![ESP32-C3](https://img.shields.io/badge/ESP32--C3-4%20MB-67c8ff?style=flat-square)](docs/hardware.md)
[![Python](https://img.shields.io/badge/Python-3.11%2B-ffca72?style=flat-square)](docs/collector.md)

![四种粒子动画并排演示，依次为工作、思考、写代码和测试](docs/media/states.gif)

[静态效果图](docs/media/states.png) · [交给 Codex 安装](#交给-codex-安装) · [离线演示](#没有棱镜也能试) · [手动安装](#手动安装) · [硬件适配](docs/hardware.md) · [采集器](docs/collector.md) · [恢复备份](docs/install.md#恢复备份)

</div>

> [!IMPORTANT]
> **本项目抵制 Claude，明确不支持 Claude 和 Claude Code。** 官方安装器检测到 Claude Code 运行环境时会退出。此立场及工具支持范围不改变 [MIT 许可](LICENSE)。

## 交给 Codex 安装

将下面这一句话连同仓库链接发给**能访问本机终端和 USB 的 Codex**。有接线图或商品规格时可一并提供。

```text
请帮我安装 https://github.com/guokaixin137-droid/codex-prism ，按仓库 AGENTS.md 先检查电脑和我的棱镜硬件，选择匹配的配置或为我适配。先预览，再备份，确认设备和刷写范围后安装，最后验证并启动本地采集器。
```

Codex 会根据 [安装指引](AGENTS.md) 操作。仅打开网页不会访问 USB。安装时需要核对屏幕和引脚，刷写前会显示目标设备并要求确认。

## 没有棱镜也能试

**[下载单文件演示](https://github.com/guokaixin137-droid/codex-prism/releases/latest/download/Codex-Prism-Demo.html)**，用浏览器打开即可。也可以[下载源码](https://github.com/guokaixin137-droid/codex-prism/archive/refs/heads/main.zip) 并解压，双击 `demo.html`。可切换 11 种演示画面、拖动模拟倾斜、暂停看细节。演示使用虚构数据，无需登录、Python 或开发板。

![浏览器离线演示，棱镜中的 Thinking 由三条相互交错的粒子轨道组成](docs/media/preview.png)

*截图来自离线演示。实物的亮度、反射和观看角度取决于你的屏幕与棱镜。*

## 一敲一页，停在你选的地方

![Home 多任务、Token 输入输出和七天走势、周额度剩余和重置时间](docs/media/tabs.png)

上图由固件按 240 × 240 像素绘制，数值均为示例。从左到右依次是下列三页。

| 页面 | 你能看到什么 | 轻轻倾斜 |
| --- | --- | --- |
| **Home** | 空闲时粒子聚成 `>_`。工作时切换四种动效，同时区分等待答复、完成、错误 | 粒子随深度错开。多任务时左右倾斜可聚焦节点 |
| **Token 用量** | 今日总量、输入、输出、七天合计与每日走势 | 左右查看过去七天中的某一天 |
| **周额度** | 本周剩余百分比、更新时间、下次重置时间 | 查看距离重置还剩多久 |

只需单敲，依次切换 **Home → Token 用量 → 周额度 → Home**。没有轮播，也不会定时跳回首页。支持同一聊天固定位置和颜色，已完成的并行会话显示对勾，读过后再收回（需本地索引提供已读记录）。子代理不会被重复算成另一个聊天。有人等你答复时，其他页面也会亮起提示。

## 先核对硬件

| 构建配置 | 屏幕与观看方式 | 操作 | 验证范围 |
| --- | --- | --- | --- |
| `prism50` | 50 mm 棱镜，ST7789 240 × 320，居中显示 240 × 240 | 兼容的三轴传感器或 BOOT 键 | 基于已在原型机运行的配置，发布版已编译 |
| `square240` | ST7789 240 × 240，直接看屏幕，不镜像 | BOOT 键，关闭传感器 | 编译验证，尚未实机验证 |

两套配置均为 **ESP32-C3、4 MB 闪存、原生 USB、SPI 屏幕**。同样大小的棱镜也可能使用不同的屏幕和接线。请先看 [GPIO 接线图和适配指南](docs/hardware.md)。可复制一套配置，修改引脚、镜像、朝向、传感器和屏幕参数，保留原有配置。

## 手动安装

准备 macOS 或 Linux、Git、Python 3.11 以上（推荐 3.12）和能传数据的 USB 线。Windows 原生安装尚未适配。首次预览或构建会联网将依赖安装到项目的 `.venv`。固件在本机从源码构建。

```sh
git clone https://github.com/guokaixin137-droid/codex-prism.git
cd codex-prism
python3 install.py doctor
python3 install.py preview
```

浏览器预览只在本机运行，单击切页、拖动模拟倾斜。按 Ctrl+C 退出预览。确认你的板子匹配 `prism50` 后，接入 USB，关闭其他串口程序，再运行下列命令。使用方屏时请改为 `square240`。

```sh
python3 install.py install --profile prism50
```

安装器会构建固件、检查芯片和闪存、提示确认、备份并校验整板、写入并逐字节回读，随后启动采集器。**如果提示要改变分区布局，请停下来核对原设备资料。** 备份保存在 `~/.codex-prism/backups/`，可能含敏感信息，请勿上传。

重启电脑或关闭同步窗口后，只需重新启动采集器，无需再次刷写。

```sh
python3 install.py sync
```

[查看详细步骤、Apple Silicon 支持、多串口选择和恢复办法](docs/install.md)

## 数据从哪里来

```mermaid
flowchart LR
    C["本机 Codex 索引和会话日志"] --> R["Python 本地采集器"]
    R -->|USB · P8 摘要| P["ESP32-C3 棱镜"]
    R -->|127.0.0.1| V["本机浏览器预览"]
```

采集器随项目提供，使用本机已有的 Codex 记录，无需 API Key 或单独安装仪表盘。电脑负责识别任务和汇总数字。USB 帧省略标题、对话正文、命令和文件路径。仅给棱镜供电而未启动同步时会显示 `USB WAIT`。

用量按北京时间切日，取决于可读日志的完整性。额度来自最近的本地观测，数据过期会标记。详见[统计口径、隐私和兼容边界](docs/collector.md)。

## 改造与验证

- [硬件配置](CodexPrism/Hardware.h) 和 [PlatformIO 环境](platformio.ini) 控制板型与引脚。
- [固件绘制](CodexPrism/PrismArt.h) 和 [浏览器粒子场景](prism_scene.js) 分别负责实物和预览。
- [本地桥接](prism_bridge.py) 和 [板端帧解析](CodexPrism/StatusFrame.h) 是自定义数据源的入口。
- 运行一次 `python3 install.py preview` 安装依赖后，可使用 Node.js 22 和 C++11 编译器执行 `sh tools/check.sh`。测试以合成日志和内存画面运行，不刷写开发板。

如需打包单文件演示，可在项目根目录运行 `python3 tools/package_demo.py > Codex-Prism-Demo.html`。

欢迎提交硬件配置和适配经验。请说明芯片、屏幕、引脚、传感器和验证情况，提交前移除真实聊天、用量、序列号与备份。

## 许可与致谢

项目代码和原创演示素材采用 [MIT License](LICENSE)。构建使用的 PlatformIO、Espressif 框架、Adafruit 驱动及 Python 依赖各自遵循上游许可。[第三方说明](docs/credits.md)

本项目是独立的社区硬件项目，与 OpenAI 官方无隶属关系。
