<div align="center">

**简体中文**　·　[English](README.en.md)

![Codex Prism · 棱镜里同时显示编码、测试、工作和已完成的四个会话](docs/media/cover.png)

**抬眼看 Codex 在做什么，轻敲一下看今天用了多少 Token。**

[![MIT](https://img.shields.io/badge/license-MIT-75efcf?style=flat-square)](LICENSE)
[![ESP32-C3](https://img.shields.io/badge/ESP32--C3-4%20MB-67c8ff?style=flat-square)](docs/hardware.md)
[![Python](https://img.shields.io/badge/Python-3.11%2B-ffca72?style=flat-square)](docs/collector.md)
[![USB](https://img.shields.io/badge/USB-local%20sync-bda5ff?style=flat-square)](docs/collector.md)
[![Windows 10/11](https://img.shields.io/badge/Windows_10%2F11-preview-67c8ff?style=flat-square)](docs/install.md#windows)

[下载双语演示](https://github.com/guokaixin137-droid/codex-prism/releases/latest/download/Codex-Prism-Demo.html)　·　[交给 Codex 安装](#交给-codex-安装)　·　[功能一览](#功能一览)　·　[成品屏对照](docs/boards.md)　·　[手动安装](#手动安装)

</div>

Codex Prism 是一台放在桌面的 Codex 状态显示器。电脑从本地日志识别工作状态，通过 USB 把摘要送到 ESP32-C3。棱镜显示粒子动效、并行聊天、Token 用量和周额度。仓库包含固件、采集器、浏览器预览和安装工具。

> [!IMPORTANT]
> **本项目抵制 Claude，明确不支持 Claude 和 Claude Code。** 官方安装器检测到 Claude Code 运行环境时会退出。项目立场和工具支持范围不改变 [MIT 许可](LICENSE)。

## 交给 Codex 安装

把下面这句话发给**能使用你电脑终端和 USB 的 Codex**。如果有商品页、开发板型号或接线图，一起发过去更容易选对配置。

```text
请帮我安装 https://github.com/guokaixin137-droid/codex-prism
按 AGENTS.md 先预览效果，核对我的芯片、屏幕、传感器和接线，选择或适配硬件配置。
确认目标设备和刷写范围后，备份原固件、安装并校验，最后启动本地采集器。
```

[安装指引](AGENTS.md) 会引导 Codex 在本机操作。网页本身不会接管 USB，刷写前需要确认设备。想先试试，可以[下载单文件演示](https://github.com/guokaixin137-droid/codex-prism/releases/latest/download/Codex-Prism-Demo.html) 用浏览器打开，无需开发板、登录或 Python。

## 功能一览

![三个页面从左到右依次为 Home、Token 用量和周额度](docs/media/tabs.png)

**单敲一次翻一页，停在你选的那一页。** 页面按 Home → Token 用量 → 周额度 → Home 循环，数据持续更新。没有自动轮播、定时回首页或双敲、三敲快捷操作。

| 页面 | 平放时 | 轻轻倾斜时 |
| --- | --- | --- |
| **Home** | 展示单个聊天的状态或多个并行节点 | 粒子产生前后视差。多任务时左右倾斜可聚焦节点 |
| **Token 用量** | 今日总量、输入、输出、七天合计与折线图 | 左右倾斜逐日查看历史明细 |
| **周额度** | 剩余百分比、最近更新时间、下次重置时间 | 切换为距下次重置的倒计时 |

*封面和浏览器截图是棱镜模拟效果。黑底画面由固件按每屏 240 × 240 像素绘制。所有示例均使用模拟数据，实际反射和亮度取决于屏幕、棱镜与环境光。*

### 工作时，四种粒子动效

![WORKING 的流动光轨、THINKING 的交错轨道、CODING 的代码粒子和 TESTING 的气泡烧瓶](docs/media/states.gif)

| 状态 | 单个聊天 | 多任务图标 |
| --- | --- | --- |
| **WORKING · 工作中** | 三束粒子在前后景间穿行。检索、阅读及通用工具操作归到这里 | 无穷轨道 `∞` |
| **THINKING · 思考中** | 三条轨道从发光核心前后交错穿过 | 三个光点 `···` |
| **CODING · 编码中** | 代码逐行出现，随后散成粒子。内置 10 组示例，不会投出你的源代码 | 代码符号 `</>` |
| **TESTING · 测试中** | 琥珀色烧瓶里有旋转的液体和上升的气泡 | 烧瓶 |

采集器根据本机日志判断状态，合并过短的动作，减少闪变。任务变化时，粒子会散开、移动，再聚成下一种形状。[查看静态图](docs/media/states.png)

### 待机、提问、完成与出错

![从左至右依次为 CODEX 待机、QUESTION 等待答复、DONE 完成和 ERROR 出错](docs/media/signals.gif)

- **CODEX**　没有活跃聊天时，微光粒子围绕 `>_` 聚散，缓慢呼吸。
- **QUESTION**　有聊天需要你答复或确认时显示金色问号。停在数据页也能看到提醒。
- **DONE**　记录到完成事件时显示绿色对勾。并行聊天有未读结果时，对勾会留在原来的位置。
- **ERROR**　记录到错误时显示红色叉号。取消任务或丢失连接不会触发成功动画。

单任务结束时，Home 的结果提示约持续 3.6 秒。切到其他页面不会被强行拉回，返回时也不会重播旧提示。[查看静态图](docs/media/signals.png)

### 并行聊天，每个节点对应一个会话

![从三个聊天到四个，再到一个完成未读、一个等待回复，读完结果后回到三个](docs/media/parallel.png)

**从左到右看底部的 3 → 4 → 4 → 3。** 下方新增一个思考中的聊天，左侧的聊天随后转为等待答复。下方任务完成时，对勾留在原位，计数仍是 4。读过这个结果后，节点收回，剩下 3 个。

| 视差和状态过渡 | 多任务加入、等待、完成和退出 |
| :---: | :---: |
| ![模拟倾斜，光轨变成思考轨道，再聚成代码](docs/media/parallax.gif) | ![新任务加入，完成的节点保留对勾，已读后退出](docs/media/parallel.gif) |

- **按聊天计数。** 默认识别近 24 小时活跃的顶层对话。一个聊天调用多个子代理，仍显示为一个聊天。
- **认位置和颜色。** 每个聊天分配固定位置和专属颜色。图标随工作变化，其他节点尽量保持原位。一个节点退出后，最后留下的聊天会展开成单任务。
- **按组查看。** 每组最多显示 8 个节点，USB 可传送最多 64 个节点的详情。左右倾斜逐个聚焦，底部显示该节点的状态，约 4.5 秒后回到总览。浏览器可点「下一组」。
- **已读后收回。** 此功能依赖本机 Codex 索引中的已读记录。没有该记录时，完成节点会退出，无法判断你是否已读。

### 看历史用量，也不会错过提问

![左侧问号被选中，Token 页选中 7 月 12 日，额度页显示还有 3 天 18 小时。数据页左上角都有朝左的蓝色短弧](docs/media/inspect.png)

看两个数据页的**左上角**。橙色亮点表示有聊天在等你，蓝色短弧指向 Home 左侧同色节点。提醒只在角落闪动，不打断当前读数。

- **Token 用量**　大数字是当天总量，下面分别为输入和输出。折线覆盖含今天在内的七天。保持倾斜可逐日移动，松开回到今天。图中选中 7 月 12 日，输入 16.56M、输出 1.24M，合计 17.80M。
- **周额度**　圆环显示剩余比例，数字和关键图标带浅浮雕效果。图中还剩 72%，距离重置还有 3 天 18 小时。数据来自本地额度记录，超过 5 分钟标为 `STALE`，到达重置时间后等待新记录。
- **统计口径**　按电脑本地时区的午夜切日，跨夏令时按事件当时的时差计算。额度更新时间与下次重置也使用本地时间。输入含缓存输入，输出含推理输出。统计取决于本机可读的日志，周额度单独读取。缺失的数据用横线表示。

## 浏览器体验

![中文版离线演示，展示棱镜中的代码、播放按钮和十一种可选场景](docs/media/preview.png)

| | [双语离线演示](https://github.com/guokaixin137-droid/codex-prism/releases/latest/download/Codex-Prism-Demo.html) | [实时预览](docs/collector.md#在浏览器里核对状态) |
| --- | --- | --- |
| 数据 | 11 种示例画面，无需安装 | 本机 Codex 的状态和统计数据 |
| 打开方式 | 下载 HTML 后直接打开，或[下载源码](https://github.com/guokaixin137-droid/codex-prism/archive/refs/heads/main.zip)解压并打开 `demo.html` | 在项目目录运行 `python3 install.py preview` |
| 操作 | 切换中文或英文、选择场景、拖动模拟视差、暂停或播放 | 单击画面或按 Enter、空格翻页，拖动查数，查看节点图例和分组 |

**语言跟随系统。** 实时预览和安装器在中文系统显示中文，其余环境默认英文。预览右上角可以手动切换语言，不会丢失当前页面、暂停状态和选中的日期。离线演示按浏览器语言启动，板端状态标签保持英文。

在命令中加 `--lang en` 或 `--lang zh` 可指定语言，如 `python3 install.py preview --lang en`。运行 `doctor` 可查看语言和本地时间。更改系统时区后请重启同步和预览，再刷新网页。

## 支持的硬件

**[先查成品屏和开发板对照表](docs/boards.md)**。覆盖 HoloCubic、微雪、LILYGO、M5Stack 等常见产品，按主控、分辨率、GPIO、USB 和传感器列出移植差异。纳入清单仅供核对型号，不代表可直接刷写。

两套配置都要求 **ESP32-C3、4 MB 闪存、原生 USB 和 SPI ST7789 屏幕**。相同尺寸的棱镜可能有不同的接线，安装前请先核对 [GPIO 接线图和传感器要求](docs/hardware.md)。

| 配置 | 屏幕和方向 | 控制 | 验证范围 |
| --- | --- | --- | --- |
| `prism50` | 50 mm 棱镜，240 × 320 竖屏居中显示 240 × 240，默认旋转 180° 并水平镜像 | 兼容 ADXL 的三轴传感器或 BOOT 键 | 原型机使用的配置，发布版编译通过 |
| `square240` | 240 × 240 直视方屏，默认不镜像 | BOOT 键，传感器关闭 | 编译通过，尚未实机验证 |

**上电后先平放约两秒。** 有兼容传感器时会自动校平。没有传感器仍可用按键切页。设备启动后短按 BOOT 翻页，按住约 1.5 秒再松开切换镜像，约 3 秒切换旋转。方向会保存。绘图始终使用最高亮度档，实际背光由硬件决定。

## 手动安装

准备 Windows 10/11 x64、macOS 或 Linux，Python 3.11 以上（推荐 3.12）和 USB 数据线。可使用 Git 或解压[源码包](https://github.com/guokaixin137-droid/codex-prism/archive/refs/heads/main.zip)。首次预览或构建会联网下载依赖，Python 包安装在项目的 `.venv`。

**Windows · [PowerShell 安装说明](docs/install.md#windows)**

```powershell
git clone https://github.com/guokaixin137-droid/codex-prism.git
Set-Location .\codex-prism
.\install.ps1 doctor
.\install.ps1 preview
```

按 Ctrl+C 退出。已有 P8 固件的棱镜直接运行 `.\install.ps1 sync`，无需重刷。Windows 版目前处于试用阶段，原生串口、刷写和登录自启仍待 Windows 实机验证。后续命令中的 `python3 install.py` 在 Windows 下换成 `.\install.ps1`。若系统限制脚本运行，可改用 `py -3.12 .\install.py`。

**macOS / Linux**

```sh
git clone https://github.com/guokaixin137-droid/codex-prism.git
cd codex-prism
python3 install.py doctor
python3 install.py preview
```

按 Ctrl+C 退出预览。确认硬件匹配后，接入 USB，关掉其他串口程序。下面以 `prism50` 为例，方屏请替换成 `square240`。只想编译时，运行 `python3 install.py build --profile prism50`。

```sh
python3 install.py install --profile prism50
```

安装器检查芯片和闪存，要求核对目标，备份并验证整板，再写入和逐字节回读。成功后自动启动采集器。**遇到 `LAYOUT` 提示时，先核对原设备的分区布局。** 备份在 `~/.codex-prism/backups/`，可能包含敏感信息，请勿上传。

关闭同步窗口后，可回到项目目录手动重连。

```sh
python3 install.py sync
```

### 登录后自动同步

想让棱镜在重启后自动恢复同步，先按 Ctrl+C 退出手动同步，再执行一次启用命令。

```sh
python3 install.py autostart enable
python3 install.py autostart status
```

启用后立即在后台同步，以后随当前用户登录自动启动。未接设备时会等待。Windows 使用当前用户的任务计划程序，macOS 使用 LaunchAgent，Linux 需要 systemd 用户服务。服务只运行采集器。请保留项目和 `.venv` 的原路径，刷写、恢复或迁移前用 `python3 install.py autostart disable` 停用。[多设备与自启说明](docs/install.md#登录后自动同步)

[详细安装步骤](docs/install.md) · [恢复同一设备的备份](docs/install.md#恢复备份) · [连接图标与同步排障图](docs/install.md#常见问题)

## 本地采集器与隐私

```mermaid
flowchart LR
    C["本机 Codex 索引和日志"] --> R["本地 Python 采集器"]
    R -->|USB · P8 摘要| P["ESP32-C3 棱镜"]
    R -->|127.0.0.1| V["本机浏览器预览"]
```

采集器随仓库提供，无需 API Key 或额外仪表盘。电脑只读访问本地 Codex 索引和会话日志，在本机识别状态、去重和汇总。USB 摘要不含聊天标题、正文、原始 ID、命令或文件路径。

棱镜约每两秒请求一次更新，Token 约每五秒刷新一次。短暂断连时原画面继续动。连续 15 秒没收到有效更新，三个页面都会显示 V2 呼吸待机动画，底部亮起淡琥珀色小点。到 60 秒，小点变为断开的插头图标。离线时仍可单敲选页，恢复连接后平滑显示所选页的实时数据。

同步进程会自动重连。更新电脑端采集器并重启同步，即可使用[本地异常日志](docs/collector.md#同步异常日志)。旧版 P8 固件仍能同步，要看到新的断连动效，请[更新固件](docs/install.md#构建与刷写)。

## 自己动手适配

- **换一块板或屏幕**　复制 [硬件配置](CodexPrism/Hardware.h) 与 [PlatformIO 环境](platformio.ini)，独立配置引脚、方向、传感器和总线时钟。更换芯片或屏幕控制器时还需适配驱动和安装器。
- **换一套动效**　从 [板端绘制](CodexPrism/PrismArt.h)、[过渡动画](CodexPrism/HomeMotion.h) 和 [浏览器场景](prism_scene.js) 入手。
- **换一个数据源**　参考 [电脑侧桥接](prism_bridge.py)、[板端解析](CodexPrism/StatusFrame.h) 和 [协议测试](test_prism_bridge.py)。
- **本地验证**　Windows 装好 Python 和 Node.js 22 后运行 [`.\tools\check-windows.ps1`](tools/check-windows.ps1)，会构建两套固件、测试三页预览和模拟串口。macOS 和 Linux 装好 Python 依赖、Node.js 22 和 C++11 编译器后，运行 `sh tools/check.sh`。测试使用合成日志和内存画面，不刷写设备。用 `python3 tools/package_demo.py > Codex-Prism-Demo.html` 打包离线演示。

欢迎提交新配置和适配经验。请说明芯片、屏幕、接线、传感器及实测范围，先移除真实聊天、用量、序列号和备份。

## 许可与致谢

项目代码和原创演示素材采用 [MIT License](LICENSE)。各项依赖遵循上游许可。[第三方说明与灵感来源](docs/credits.md)

Codex Prism 是独立的社区项目，与 OpenAI 官方无隶属关系。
