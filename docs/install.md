# 从预览到安装

**简体中文** · [English](install.en.md)

[项目首页](../README.md) · [核对接线](hardware.md) · [本地采集器](collector.md)

## 在电脑上试用

下载并解压 [源码包](https://github.com/guokaixin137-droid/codex-prism/archive/refs/heads/main.zip)，或使用下面的 Git 命令。把源码放在有写入权限的独立目录内。仅体验效果时，在目录里双击 `demo.html` 即可，保留旁边的 `prism_scene.js`。

```sh
git clone https://github.com/guokaixin137-droid/codex-prism.git
cd codex-prism
python3 install.py doctor
python3 install.py preview
```

- `doctor` 只检查系统、Python 版本、可选配置和本地 Codex 索引是否存在。它不会安装依赖、访问 USB 或读取对话。
- `preview` 在本机启动实时预览。按 Ctrl+C 退出。加 `--no-open` 可仅打印本机地址。没有 Codex 索引时仍可用离线演示。
- 需要 macOS 或 Linux、Python 3.11 以上和 venv。推荐 Python 3.12。若系统 Python 太旧，已安装 [uv](https://docs.astral.sh/uv/) 的用户可以把下面的命令前缀用于所有步骤。

```sh
uv run --no-project --python 3.12 install.py doctor
uv run --no-project --python 3.12 install.py preview
```

第一次使用预览或同步会在项目下创建 `.venv` 并安装运行依赖。构建时还需要 PlatformIO 和 esptool。PlatformIO 下载框架、编译器和驱动，默认缓存到 `~/.platformio`。Apple Silicon 若无可用的 RISC-V 工具链，安装器会下载 Espressif 的 macOS ARM64 压缩包（约 191 MB），校验 SHA-256 后解压到项目的 `.prism`。网络受限时可以先试离线演示。

## 构建与刷写

**先核对 [硬件配置](hardware.md)。** 两个配置都要求 4 MB ESP32-C3 和原生 USB。串口无法告诉你屏幕型号、方向和接线。下面以 `prism50` 为例。使用直视方屏请换成 `square240`，自定义配置请填自己的环境名。

```sh
python3 install.py build --profile prism50
```

构建不需要连接设备。成功后会打印固件的 SHA-256。接上数据线，停止已有采集器并关闭串口监视器。以下命令会重新检查构建，写入成功后直接启动同步。

```sh
python3 install.py install --profile prism50
```

1. 工具只从原生 USB 设备（VID:PID `303a:1001`）里选目标。识别到多个时，拔掉其他设备或用 `--port` 指定。macOS 常见端口为 `/dev/cu.usbmodem…`，Linux 常见为 `/dev/ttyACM0`。可对比插拔前后的设备列表。普通 CH340、CP210x 转串口板不在此流程内。
2. 接入引导程序会重启设备。安装器检查芯片型号、闪存大小、安全启动和加密标志。出现指纹和端口后，核对目标设备、配置与接线。确认无误再输入完整提示词，如 `FLASH prism50`。其他输入取消。
3. 安装器读取 4 MB 整片闪存，写到 `~/.codex-prism/backups/`，再从文件读回并与芯片校验。务必妥善保管同名的 `.bin` 和 `.json`。备份可能包含原设备上的无线网络配置等敏感数据，不要提交到 GitHub。
4. 若引导、分区表和 OTA 选择区与目标一致，只更新 `0x10000` 处的应用。全空芯片还会写入 `0x0` 引导、`0x8000` 分区表和 `0xe000` OTA 初始化区。非空且布局或内容不同会再次要求输入 `LAYOUT`。**继续会替换这些区域，旧设置和数据可能无法使用。** 不确定时请取消并核实原固件的布局。
5. 刷写期间请保持供电。成功标准是校验通过、写入区域逐字节回读一致，随后控制台显示已连接。保持终端运行。若只想刷写，加 `--no-sync`。

## 验收与重连

先平放约两秒，从棱镜正面查看文字。开一个 Codex 对话，让它执行一次测试。查看 Home 是否变化，单敲两次检查 Token 和周额度，再单敲一次回到 Home。没有对应日志时部分数值可能暂缺。

关闭终端会停止同步。重启电脑或需要重连时，在原源码目录执行以下命令。它不会刷写固件。

```sh
python3 install.py sync
```

单次诊断可运行 `python3 install.py sync --once`。成功时当前协议会打印 `P8 OK` 并退出。请勿公开完整诊断输出。连续同步会在 USB 断开时重试，若重插后设备名变化且之前指定了端口，请用新端口重启同步。

## 恢复备份

仅用于同一块设备。停止采集器，保留原始 `.json` 在 `.bin` 旁，替换下面的文件名。多个设备时还需追加 `--port` 和正确的串口路径。

```sh
python3 install.py restore ~/.codex-prism/backups/prism-YYYYMMDD-HHMMSS-ffffff.bin
```

安装器会核对原设备指纹、文件长度和摘要。输入 `RESTORE` 后，先另存当前整板备份，再用指定备份覆盖全部闪存并逐字节回读。恢复其他固件后，Codex 采集器可能不再适用。

## 常见问题

![从左到右依次为 USB WAIT、NO DATA、周额度 STALE、Token 正在 SYNCING](media/diagnostics.png)

从左到右，`USB WAIT` 表示尚未收到有效的同步帧或连接已超时，`NO DATA` 表示该页的数据不可用，`STALE` 表示仍在显示上次记录，`SYNCING` 表示用量正在加载。缺失数值显示为横线，与实际用量为零不同。

| 现象 | 排查方法 |
| --- | --- |
| 找不到 USB 或端口被占用 | 换用数据线，确认芯片与原生 USB 类型，退出其他采集器或串口程序。Linux 请检查当前用户的串口权限 |
| 长期显示 USB WAIT | 检查同步终端和 READY 应答。仅供电时不会同步。断开后约 8.5 秒进入等待 |
| 字反了或上下颠倒 | 设备正常运行时按住按键约 1.5 秒再松开切换镜像，约 3 秒切换旋转。请勿在开机时长按 BOOT |
| Tab 能切换但敲击或倾斜无效 | 查看 [传感器条件](hardware.md)。方屏示例默认禁用传感器 |
| 只有数字缺失 | 见 [日志兼容性和统计口径](collector.md)。不要为补充数据上传凭据或会话 |
| 备份或回读校验失败 | 停止操作，保留完整备份，核查供电、接线和目标芯片。请勿强刷或整片擦除 |
