# 用 Codex 安装 Codex Prism

**简体中文** · [English](#install-with-codex)

安装器和实时预览会自动读取系统语言，必要时加 `--lang zh` 或 `--lang en`。请用用户的语言解释提示和操作后果，保留确认词的原始拼写。

当用户提供这个仓库链接并要求安装时，在用户授权的本机终端完成以下步骤。只要求阅读、预览、修改或构建时，请限于该目标。项目抵制 Claude，不支持 Claude Code，不要绕过安装器的环境检查。项目许可为 MIT。

1. 将本仓库克隆到独立目录。检查已有改动，不要覆盖用户的配置。阅读 README、[安装说明](docs/install.md)、[硬件表](docs/hardware.md) 和 [成品板差异](docs/boards.md)。Windows 10/11 x64 请阅读 [PowerShell 说明](docs/install.md#windows)，说明仍待 Windows 实机验证。以下 `python3 install.py` 换成 `.\install.ps1` 或 `py -3.12 .\install.py`。使用原生 Windows 终端和本机 Codex 数据目录，端口示例为 `COM12`。无需修改脚本执行策略。
2. 检查 Python 版本和 Git。推荐 Python 3.12。运行 `python3 install.py doctor`。使用 uv 的等效形式为 `uv run --no-project --python 3.12 install.py doctor`，下文命令可同样替换。不要用 sudo 或将工具装进全局 Python。
3. 用 `demo.html` 查看合成动效，或按用户请求执行 `python3 install.py preview` 查看本机状态。没有日志时说明缺少的数据，不要将示例冒充真实状态。不读取凭据，不将用户的会话、路径或固件备份上传。
4. 根据用户提供的硬件资料确认芯片、闪存、屏幕驱动与尺寸、引脚、USB 方式、是否有棱镜和加速度计。USB 只能帮助定位串口，不能识别屏幕接线。不确定时先询问缺少的型号或接线。其他配置请在独立的配置类和构建环境中适配。不同芯片或分区方案不能直接套用此安装器。
5. 刷写或恢复前先检查 `python3 install.py autostart status`。若已启用，请先停用，验证完成后按原端口设置恢复。使用实际选择的名称执行 `python3 install.py build --profile prism50`。多设备时先确认端口，在 install 和 sync 命令中传入 `--port`。如果用户只要求预览或构建，到此为止。
6. 向用户说明将被替换的固件、备份位置和目标设备。经确认后在交互终端运行 `python3 install.py install --profile prism50`。核对端口和短指纹后再输入对应的 FLASH 确认词。不得自动回答未授权的确认。若出现 LAYOUT，明确告知会改变引导、分区和 OTA 区域，并另行取得同意。备份、设备或安全检查失败时停止，不能改成强刷。不要运行独立的 erase 或 upload 命令。
7. 安装器成功后会常驻同步。核对回读成功和串口已连接，保留同步进程。若终端不能常驻，说明如何通过 `python3 install.py sync` 重新连接。请用户从棱镜正面确认文字方向；不能看到实物时请如实说明。汇报所选配置、验证结果和备份位置，不要显示个人数据。
8. 只有用户选择登录同步时才运行 `python3 install.py autostart enable`，先停止前台同步并按原设置保留 `--port`，再用 `autostart status` 核对进程。不要同时运行两个采集器。
9. 只在用户明确要求回退时使用 restore 和同一台设备的备份。

## Install with Codex

[简体中文](#用-codex-安装-codex-prism) · **English**

If the user shares this repository link and asks for installation, use their authorized local terminal. Stay within the requested scope when they ask only for a review, preview, change or build. The maintainer boycotts Claude and does not support Claude Code. Do not bypass the installer's environment check. The project uses the MIT license.

The installer and live preview follow the system language. Use `--lang en` or `--lang zh` if needed. Explain each prompt and its consequences in the user's language. Preserve the exact spelling of confirmation phrases.

1. Clone the repository into a dedicated directory. Check for existing changes and preserve the user's configuration. Read the [README](README.en.md), [installation guide](docs/install.en.md) [hardware guide](docs/hardware.en.md) and [board comparison](docs/boards.en.md). On Windows 10/11 x64, read the [PowerShell guide](docs/install.en.md#windows) and mention that native Windows hardware validation is pending. Replace `python3 install.py` below with `.\install.ps1` or `py -3.12 .\install.py`. Use a native Windows terminal, a local Codex data directory and a port such as `COM12`. Leave the execution policy unchanged.
2. Check Git and Python. Python 3.12 is recommended. Run `python3 install.py doctor`. With uv, use `uv run --no-project --python 3.12 install.py doctor`. The same substitution works for the commands below. Avoid `sudo` and global Python installs.
3. Use `demo.html` for synthetic animations or, if requested, run `python3 install.py preview` for local status. When logs are unavailable, explain what data is missing. Label demo data clearly. Never read credentials or upload the user's sessions, local paths or firmware backups.
4. Check the user's hardware information for the chip, flash capacity, display controller and dimensions, pin assignments, USB interface, prism and accelerometer. USB discovery can locate a port but cannot identify display wiring. If details are missing, ask for the board model or wiring before proceeding. Put hardware adaptations in a separate configuration class and build environment. Other chips or partition layouts require changes to the installer.
5. Before flashing or restoring, check `python3 install.py autostart status`. If enabled, disable it first and restore the original port configuration after verification. Run `python3 install.py build --profile prism50` with the actual profile name. If multiple devices are connected, confirm the port and pass `--port` to both `install` and `sync`. Stop at preview or build when that is all the user requested.
6. Explain which device and firmware will be affected and where the backup will be saved (`~/.codex-prism/backups/`). After the user confirms, run `python3 install.py install --profile prism50` in an interactive terminal with the selected profile. Check the port and short device fingerprint before entering the requested `FLASH` phrase. Never answer a confirmation on the user's behalf without authorization. If prompted for `LAYOUT`, explain that continuing replaces the bootloader, partition table and OTA selection area and may make previous data inaccessible. Obtain separate consent. Stop if backup, device or security checks fail. Never force a flash or run standalone erase or upload commands.
7. After installation, verify successful readback and the serial connection. Keep sync running. If the terminal cannot stay open, explain how to reconnect with `python3 install.py sync`. Ask the user to check text orientation from the front of the prism. Say when you cannot see the physical display. Report the selected profile, verification results and backup location without exposing personal data.
8. Only enable login sync if the user opts in. Stop foreground sync, run `python3 install.py autostart enable` with the same `--port` if applicable and verify with `autostart status`. Avoid duplicate collectors.
9. Use `restore` only if the user explicitly requests a rollback. Use a backup from the same physical device and follow [Restore a backup](docs/install.en.md#restore-a-backup).
