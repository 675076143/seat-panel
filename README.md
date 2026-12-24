# Seat Panel · 席位控制台

面向 CachyOS 双席位主机的 Qt Quick 桌面工具。界面采用 QML 和 KDE Kirigami，跟随桌面的配色、字体和图标主题。通过 logind、udev 和 sysfs 展示 Robin 与 Ruby 的会话、显示器、USB 设备和游戏手柄。每 2.5 秒刷新一次，无需打开输入设备。

## 使用

在应用菜单打开「席位控制台」，或运行 `seat-panel`。点击设备查看 USB 端口、驱动、节点及席位。手柄详情中的传输频率来自 USB 请求计数，不能用来推断实际按键。连接记录只保留本次打开期间的最近 150 项，短于刷新间隔的事件可能遗漏。

将八位堂设备行拖到另一席位，松开并确认即可切换全部八位堂 USB 设备。按 Esc、拖回原席位或取消确认均不会执行切换。窄窗口会纵向排列，可拖到顶部归属栏，也可直接用切换按钮。操作前请暂停游戏，切换会重新枚举在线设备的输入接口。Ruby 也可用桌面上的「八位堂手柄」快捷方式接管或归还。重启后默认归 Robin。显示器与其他外设仅展示状态。

## 本机配置

| 项目 | 设置 |
|---|---|
| 默认席位 | `seat0`，系统账号 `robin` |
| 第二席位 | `seat1`，系统账号 `Ruby`，区分大小写 |
| 八位堂 USB | 厂商 ID `2dc8`，含待机与 XInput |
| Switch Pro 兼容模式 | 仅原接收器端口 `pci-0000:1a:00.4-usb-0:2.2` 上的 `057e:2009` |
| 北通 | 不在切换范围内 |

这是针对上述主机的配置。其他机器安装前须检查账号、席位、USB 端口与既有 udev 规则。尤其注意该端口上的同 ID Switch Pro 设备也会随之切换。

## 运行与安装

依赖 Python 3、PyQt6、Qt Quick、Kirigami 6、KDE 桌面控件样式（Arch 包名为 `python-pyqt6 qt6-declarative kirigami qqc2-desktop-style breeze-icons`）、systemd、udev、Polkit、util-linux、desktop-file-utils、xdg-user-dirs、kdialog 和 libnotify。图形会话需要可用的 Polkit 认证代理。

先以桌面用户运行检查和预览。

```sh
python3 test_panel.py
python3 panel.py
```

确认本机配置后安装。安装器会覆盖同名配置，安装桌面入口、受限服务和授权规则，重新加载 udev 并刷新八位堂 USB 父设备。已有显示器分配和北通驱动不在安装范围内。

```sh
sudo ./install.sh
seat-panel
```

## 权限与排查

面板以普通用户运行。切换调用 `8bitdo-seat@ruby.service` 或 `8bitdo-seat@robin.service`。附带的 Polkit 规则只给 seat1 上本地活跃的 Ruby 会话免认证启动这两个服务的权限。其他会话遵循系统策略。服务串行执行，使用 `/run/8bitdo-ruby` 记录当前选择。

- `loginctl seat-status seat0` 和 `loginctl seat-status seat1` 查看会话和设备树。
- `udevadm info -q property -n /dev/input/js1` 查看实际节点归属，节点编号以面板详情为准。
- `journalctl -b -u '8bitdo-seat@*.service'` 查看切换记录。

本仓库只包含控制台及切换所需文件，不包含手柄固件、xpad 驱动、会话日志或临时诊断模块。
