# 用 Codex 安装 Codex Prism

当用户提供这个仓库链接并要求安装时，在用户授权的本机终端完成以下步骤。只要求阅读、预览、修改或构建时，请限于该目标。项目抵制 Claude，不支持 Claude Code，不要绕过安装器的环境检查。项目许可为 MIT。

1. 将本仓库克隆到独立目录。检查已有改动，不要覆盖用户的配置。阅读 README、[安装说明](docs/install.md) 和 [硬件表](docs/hardware.md)。Windows 原生 USB 同步尚未适配。
2. 检查 Python 版本和 Git。推荐 Python 3.12。运行 `python3 install.py doctor`。使用 uv 的等效形式为 `uv run --no-project --python 3.12 install.py doctor`，下文命令可同样替换。不要用 sudo 或将工具装进全局 Python。
3. 用 `demo.html` 查看合成动效，或按用户请求执行 `python3 install.py preview` 查看本机状态。没有日志时说明缺少的数据，不要将示例冒充真实状态。不读取凭据，不将用户的会话、路径或固件备份上传。
4. 根据用户提供的硬件资料确认芯片、闪存、屏幕驱动与尺寸、引脚、USB 方式、是否有棱镜和加速度计。USB 只能帮助定位串口，不能识别屏幕接线。不确定时先询问缺少的型号或接线。其他配置请在独立的配置类和构建环境中适配。不同芯片或分区方案不能直接套用此安装器。
5. 使用实际选择的名称执行 `python3 install.py build --profile prism50`。多设备时先确认端口，在 install 和 sync 命令中传入 `--port`。如果用户只要求预览或构建，到此为止。
6. 向用户说明将被替换的固件、备份位置和目标设备。经确认后在交互终端运行 `python3 install.py install --profile prism50`。核对端口和短指纹后再输入对应的 FLASH 确认词。不得自动回答未授权的确认。若出现 LAYOUT，明确告知会改变引导、分区和 OTA 区域，并另行取得同意。备份、设备或安全检查失败时停止，不能改成强刷。不要运行独立的 erase 或 upload 命令。
7. 安装器成功后会常驻同步。核对回读成功和串口已连接，保留同步进程。若终端不能常驻，说明如何通过 `python3 install.py sync` 重新连接。请用户从棱镜正面确认文字方向；不能看到实物时请如实说明。汇报所选配置、验证结果和备份位置，不要显示个人数据。
8. 只在用户明确要求回退时使用 restore 和同一台设备的备份。
