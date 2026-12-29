# 从预览到安装

**简体中文** · [English](install.en.md)

[项目首页](../README.md) · [成品板清单](boards.md) · [核对接线](hardware.md) · [本地采集器](collector.md)

## 在电脑上试用

下载并解压 [源码包](https://github.com/guokaixin137-droid/codex-prism/archive/refs/heads/main.zip)，或用 Git 克隆。双击 `demo.html` 可看离线演示，保留旁边的 `prism_scene.js`。[Windows 用户跳转到 PowerShell 步骤](#windows)。

实时预览、安装和同步需要 Windows 10/11 x64、macOS 或 Linux，以及 Python 3.11 以上及 `venv`，推荐 Python 3.12。请选择长期可写的目录。macOS 后台任务可能无法访问桌面、文稿和下载等受保护目录，建议把源码放在 `~/codex-prism`。

```sh
git clone https://github.com/guokaixin137-droid/codex-prism.git ~/codex-prism
cd ~/codex-prism
python3 install.py doctor
python3 install.py preview
```

已解压源码时，直接进入含 `install.py` 的目录，从 `doctor` 开始。系统 Python 太旧且已安装 [uv](https://docs.astral.sh/uv/) 时，可把各命令的 `python3` 换成 `uv run --no-project --python 3.12`。

- `doctor` 显示系统、Python、语言、本地时间与 UTC 时差、硬件配置和本机 Codex 索引检查结果。它不会安装依赖、访问 USB 或读取对话。索引缺失时，确认 `CODEX_HOME` 指向 Codex 实际使用的目录，默认为 `~/.codex`。
- `preview` 在本机启动实时预览。加 `--no-open` 可仅打印本机地址。按 Ctrl+C 退出。
- 安装器和实时预览默认跟随系统语言，中文系统用中文，其余用英文。可用 `python3 install.py preview --lang en` 指定英文，换成 `zh` 指定中文，`auto` 恢复自动选择。环境变量 `CODEX_PRISM_LANG` 接受相同的值，命令行 `--lang` 优先。预览右上角可随时切换语言。
- Token 按电脑当地午夜切日，棱镜上的时间由电脑换算，实时预览按浏览器当地时区显示。改系统时区后请重启同步和预览，详见[时区和跨日](collector.md#时区和跨日)。

首次预览或同步会在项目内创建 `.venv` 并安装依赖。构建还需要 PlatformIO 和 esptool，工具链默认缓存在 `~/.platformio`。Apple Silicon 若无可用的 RISC-V 工具链，安装器会下载 Espressif 的 macOS ARM64 压缩包（约 191 MB），校验 SHA-256 后解压到项目的 `.prism`。

## Windows

**Windows 10/11 x64 试用版。** 本版加入原生 PowerShell、COM 串口、采集、备份刷写和登录同步。启动脚本已在 macOS 的 PowerShell 7 中运行，串口、刷写和任务计划程序使用模拟测试，仍需在 Windows 上接板验证。原来已使用 P8 固件的棱镜可以直接同步。

### 先看本机状态

安装 [Python 3.12 x64](https://www.python.org/downloads/windows/)（含 `venv`），在普通 PowerShell 窗口进入解压后的源码目录。建议选择本地 NTFS 磁盘上的短路径。若已用 Git 克隆，请保留该目录。

```powershell
.\install.ps1 doctor
.\install.ps1 preview
```

- 下文所有 `python3 install.py` 命令都可以换成 `.\install.ps1`，参数相同。脚本受限时直接运行 `py -3.12 .\install.py doctor` 等命令，无需放宽执行策略。启动器优先复用 `.venv\Scripts\python.exe`。
- 自动语言跟随 [Windows 显示语言](https://learn.microsoft.com/en-us/windows/win32/api/winnls/nf-winnls-getuserdefaultuilanguage)，可加 `--lang zh` 或 `--lang en`。按 Ctrl+C 结束预览。
- 默认从 `$HOME\.codex` 读取 Windows 本机索引和日志。使用自定义目录时，先在同一窗口设置 `$env:CODEX_HOME = 'D:\Codex Data'`，换成自己的真实路径。WSL 中的 Linux 会话不会自动合并，不能直接指定网络共享。
- 首次预览、同步或管理自启会安装运行依赖。首次构建会额外下载工具链。编译器遇到路径错误时可尝试较短的纯英文源码目录。

### 连接棱镜

在[设备管理器的端口列表](https://docs.espressif.com/projects/esp-idf/en/stable/esp32c3/get-started/establish-serial-connection.html)里对比插拔前后出现的端口。示例 `COM12` 需要换成实际端口。只接了一台符合条件的设备时，可省略 `--port COM12`。安装器还会核对原生 USB 标识 `303A:1001`。

| 使用场景 | 在源码目录执行 |
| --- | --- |
| 检查已刷好的设备 | `.\install.ps1 sync --port COM12 --once`，P8 固件会返回 `P8 OK` |
| 持续同步 | `.\install.ps1 sync --port COM12`，断开后会重试 |
| 仅构建 | `.\install.ps1 build --profile prism50`，不访问串口 |
| 首次安装或更新固件 | 先阅读[构建与刷写](#构建与刷写)，确认接线并停止同步，再运行 `.\install.ps1 install --profile prism50 --port COM12` |
| 恢复原设备 | 按[恢复备份](#恢复备份)核对文件，再运行 `.\install.ps1 restore "$HOME\.codex-prism\backups\prism-YYYYMMDD-HHMMSS-ffffff.bin" --port COM12` |

备份目录是 `$HOME\.codex-prism\backups`。保留同名的 `.bin` 和 `.json`，不能上传。无法验证私有目录权限时安装器会停止写入。端口被占用时，先退出前台同步、串口监视器或停用登录同步。COM 编号变化后要更新显式指定的端口。

### 可选的登录同步

先按 Ctrl+C 停止手动同步，再运行下面两条命令。未指定端口时会自动寻找唯一的匹配设备。

```powershell
.\install.ps1 autostart enable --port COM12
.\install.ps1 autostart status
```

打开 **任务计划程序 → 任务计划程序库** 可以看到 `Codex Prism Sync (用户 SID)`。任务使用[当前用户的交互登录会话](https://learn.microsoft.com/en-us/windows/win32/taskschd/security-contexts-for-running-tasks)，仅运行采集器，不保存密码。运行中表示进程已启动，请在棱镜上核实连接。端口或数据目录有变、移动项目或重新刷写前，运行 `.\install.ps1 autostart disable`。如果系统策略禁止注册，继续使用手动同步。

开发者可在安装 Node.js 22 后运行 [`.\tools\check-windows.ps1`](../tools/check-windows.ps1)。它通过合成数据检查三页预览、串口协议和备份恢复，并编译两套配置。测试不会占用真实串口、注册任务或写入设备。

## 构建与刷写

**先查[成品板清单](boards.md)并核对[屏幕和接线](hardware.md)。** 两套配置均要求 4 MB ESP32-C3、原生 USB 和 SPI ST7789。串口无法识别屏幕、方向或接线。以下以 `prism50` 为例。直视方屏可参考 `square240`，自定义配置请填自己的 PlatformIO 环境名。

```sh
python3 install.py build --profile prism50
```

构建无需连接设备，成功后会打印固件 SHA-256。**重新刷写前，已启用[登录后自动同步](#登录后自动同步)的用户先运行 `python3 install.py autostart disable`。** 停止手动同步，关闭串口监视器，接上 USB 数据线。

```sh
python3 install.py install --profile prism50
```

1. 安装器只接受原生 USB 设备（VID:PID `303a:1001`）。有多个时请拔掉其他设备，或追加 `--port` 和实际串口路径。可对比插拔前后的设备列表。此流程不支持 CH340 或 CP210x 转串口板。
2. 进入引导程序会重启设备。安装器检查芯片和闪存，拒绝启用安全启动或闪存加密的设备。核对端口、设备指纹、配置和接线，确认后按提示输入完整短语，如 `FLASH prism50`。其他输入取消。
3. 安装器读取全部 4 MB 闪存，将备份写到 `~/.codex-prism/backups/`，再从磁盘读回并与芯片校验。**请将同名的 `.bin` 和 `.json` 一起妥善保管。** 备份可能含无线网络配置等敏感数据，切勿上传。
4. 引导程序、分区表和 OTA 选择区匹配时，只更新 `0x10000` 处的应用。空芯片还会写入 `0x0` 引导、`0x8000` 分区表和 `0xe000` OTA 初始化区。非空芯片存在差异时需再次输入 `LAYOUT`。**继续会替换这些区域和应用，旧数据可能无法使用。** 不确定时请取消并核实原固件布局。
5. 保持供电，等待校验通过、写入区域逐字节回读一致。安装器随后启动同步，请保持终端运行。若只想刷写，加 `--no-sync`。

## 验收与重连

平放约两秒，从正面确认文字方向。让 Codex 在一个对话中运行测试，观察 Home 状态。逐次单敲，依次检查 Token 用量、周额度和 Home。部分数值需等 Codex 记录相应事件才会显示。

关闭终端会停止手动同步。在源码目录运行以下命令即可重连，无需刷写。

```sh
python3 install.py sync
```

连续同步会在断开后重试。只检查一次可运行 `python3 install.py sync --once`，当前协议成功时打印 `P8 OK` 并退出。多个设备时可追加 `--port /dev/ttyACM0`，请换成实际路径。请勿公开完整诊断输出。

## 登录后自动同步

可选。**先按 Ctrl+C 停止 `install` 或 `sync` 启动的手动同步。** 在当前用户自己的登录会话中执行，无需 `sudo`。Windows 见[可选的登录同步](#可选的登录同步)。macOS 使用图形登录会话的 LaunchAgent，Linux 需要可用的 `systemctl --user` 和正在运行的 systemd 用户服务管理器。条件不满足时请继续手动同步。

```sh
python3 install.py autostart enable
python3 install.py autostart status
```

- `enable` 立即启动后台同步，之后随该用户登录启动。未接设备时会等待。它只运行采集器，不构建或刷写固件。
- 多设备时，改用 `python3 install.py autostart enable --port /dev/ttyACM0`。请换成实际端口，macOS 例如 `/dev/cu.usbmodem1101`。在 `autostart` 下，只有 `enable` 接受 `--port`。
- `status` 显示计划任务名称或配置文件路径、加载和进程状态。**进程运行中不代表 USB 已连通。** 请在棱镜上核对状态。
- 保留源码目录和 `.venv` 的原路径。配置会记录启用时的 `CODEX_HOME` 和指定的端口，不保存终端里的语言或 `TZ` 设置。

下方命令会停止后台进程并移除本工具的登录配置。端口、源码路径或 `CODEX_HOME` 有变时，先执行 `disable`，再用新设置执行 `enable`。换目录时先停用，在新位置解压或克隆源码，让安装器重新创建 `.venv`。

```sh
python3 install.py autostart disable
```

## 恢复备份

**只恢复到原设备。** 若已开启登录同步，先运行 `python3 install.py autostart disable`。停止手动同步，确保原始 `.json` 与 `.bin` 在同一目录，替换示例文件名。多个设备时追加 `--port` 和正确的串口路径。

```sh
python3 install.py restore ~/.codex-prism/backups/prism-YYYYMMDD-HHMMSS-ffffff.bin
```

安装器会核对原设备指纹、文件长度和摘要。输入 `RESTORE` 后，先另存并校验当前整板备份，再用指定备份覆盖全部闪存并逐字节回读。恢复其他固件后，Codex 采集器可能不再适用。

## 常见问题

![从左到右依次为待机时的琥珀色小点、断开的插头图标、NO DATA、周额度 STALE 和 Token 用量 SYNCING](media/diagnostics.png)

**前两格表示正在等待同步。** 刚通电时，棱镜直接显示 V2 呼吸待机动画。从最后一次有效更新开始计时，首次更新前从通电开始算。

| 未收到有效更新的时间 | 棱镜显示 |
| --- | --- |
| 不足 15 秒 | 保留原画面，动效继续 |
| 15 秒至不足 60 秒 | 待机动画覆盖当前页，底部亮起淡琥珀色小点 |
| 60 秒及以上 | 待机动画继续，小点变为断开的插头图标 |

断连时不会自动切回 Home。单敲仍能选择页面，底部指示条显示当前选择。同步恢复后，所选页会平滑过渡到实时画面。旧版 P8 固件需要[更新](#构建与刷写)才能显示这些动效。

**后三格表示数据状态。** `NO DATA` 表示该页没有可用记录，`STALE` 表示仍在显示上次读数，`SYNCING` 表示正在加载用量。缺失值显示为横线，实测为零时显示数字。

| 现象 | 排查方法 |
| --- | --- |
| 端口缺失或占用 | 换用数据线，确认原生 USB，关闭其他采集器和串口程序。Linux 检查当前用户的串口权限 |
| 自启失败或进程未运行 | 查看 `autostart status`，检查登录会话、源码路径和 `.venv`。macOS 避开受保护目录，Linux 确认 `systemctl --user` 可用。同名配置不属于本工具时请保留原配置，改用手动同步 |
| 经常出现琥珀色小点或插头图标 | 仅供电时无法同步。先看[本地异常日志](collector.md#同步异常日志)。若需单独检查握手，停用自启并停止手动同步，再运行 `sync --once`。检查后恢复原同步方式，端口名变更时改用新端口 |
| 字反了或上下颠倒 | 开机后按住按键约 1.5 秒再松开切换镜像，约 3 秒切换旋转。请勿在开机时长按 BOOT |
| 按键能翻页，敲击或倾斜无效 | 查看[传感器条件](hardware.md)。方屏示例默认关闭传感器 |
| 只有数字缺失 | 见[日志兼容性和统计口径](collector.md)。请勿上传凭据或会话 |
| 备份或回读校验失败 | 停止操作，保留完整备份，核查供电、接线和目标芯片。请勿强刷或整片擦除 |
