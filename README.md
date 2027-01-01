# Seat Panel · 席位控制台

面向 CachyOS 双席位主机的 Qt Quick 桌面工具。界面采用 QML 和 KDE Kirigami，跟随桌面的配色、字体和图标主题。通过 logind、udev 和 sysfs 展示 Robin 与 Ruby 的会话、显示器、USB 设备和游戏手柄。设备变化时自动刷新，每分钟核对一次，事件监听不可用时每 10 秒核对一次。打开设备详情时每 2.5 秒刷新一次，常规刷新无需打开输入设备。

在所属席位打开鼠标或手柄详情，点击「测速」后持续移动 5 秒。面板以非独占方式统计 evdev SYN_REPORT 帧数，只保留计数。结果包含静止时间，重复状态可能被内核过滤。关闭详情即停止，键盘节点不参与测速。

## 使用

在应用菜单打开「席位控制台」，或运行 `seat-panel`。点击设备查看 USB 端口、驱动、节点及席位。输入设备列表显示 USB 中断 IN 端点中最快的标称轮询频率，详情列出所有不同频率。实际输入回报率还受固件、无线链路和使用状态影响。实时 USB 请求数取自整台设备的 urbnum 差值，包含其他接口的流量。电量和充电状态来自 Linux power_supply，按最近的 USB 父设备匹配。没有可用读数时，详情显示「未上报」。连接记录只保留本次打开期间的最近 150 项，短于刷新间隔的事件可能遗漏。

拖动设备到另一侧席位并确认，或悬停后点击箭头。按 Esc、拖回原席位或取消确认都不会执行切换。窄窗口使用席位标签页，拖到底栏即可切换。选择「全部」查看集线器、USB 音频、蓝牙等设备。搜索支持名称、USB ID、端口和状态。

### 管理菜单

北通驱动异常时，主页显示「查看诊断」。控制台随设备扫描检查当前内核及已安装的 CachyOS 标准稳定内核，检查间隔至少 30 秒。通过 modinfo 核对 xpad 与 xpad-beitong DKMS 构建记录，并比对运行中的模块。手柄待机且模块未加载时显示「已就绪」。检查无需提权，不自动重载驱动。

打开「管理」选择功能。页面按需读取数据，点击刷新图标重新检查。所有桌面操作都使用启动面板的用户身份。要控制 Ruby 的音频或显示，请在 Ruby 桌面打开面板。

- **性能监测** 仅在该页可见时每 2 秒读取 CPU、内存、显卡、用户资源和高占用进程。CPU 百分比按整机计算，首轮采样后才能计算增量。显卡负载为全局数据，显示器的连接位置无法证明游戏使用哪张卡渲染。
- **音频** 使用 PipeWire 的 PulseAudio 接口查看输出、设置默认设备、静音、调整音量或把某个播放流移到指定输出。默认输出和正在播放的应用可分别调整。
- **显示** 使用 Plasma 的 KScreen 查看分辨率、刷新率、缩放和 HDR。只允许在当前桌面已启用的接口上试用系统列出的模式。15 秒未确认、拒绝或确认管道关闭时，辅助程序会请求恢复原模式。拔线、桌面崩溃或辅助程序被强制终止可能使恢复失败。其他调整可进入 KDE 显示设置。
- **会话** 查看两个席位的登录状态、锁定状态、登录时间和用户级 cgroup 用量。CPU 是短时采样，每个逻辑核心计 100%。仅允许锁定本人活动桌面。
- **诊断** 检查音频、屏幕、Steam 共享任务与用户级失败单元。可按需查看本次启动的用户服务日志末尾六行。只提供启动本用户 PipeWire、pipewire-pulse 和 WirePlumber 的操作，不自动重启服务。

本机需安装 `pactl`（libpulse）、`kscreen-doctor`（libkscreen）、`kcmshell6`、KDE 设置模块、systemd 和 logind。面板不启动常驻管理服务。

### 借屏与归还

两边都登录 Plasma Wayland 后，在「管理 → 显示管理」操作。

1. Ruby 点击「允许借屏」。单次等待 90 秒，超时后自动取消。
2. Robin 点击「借用」，在 KDE 选择虚拟屏幕。把窗口移到新桌面，Ruby 会全屏显示该画面。可在 Robin 的显示设置里调整虚拟屏位置。
3. 任一方点击「归还」。Ruby 可用 Alt+Tab 回到控制台。关闭借屏窗口或退出图形会话也会结束连接。紧急停止可在本席位运行 `systemctl --user stop seat-panel-loan.service`。

曾经切换 IOC 信号源时发生 AMD 显示栈冻结。借屏不调用原切换脚本，不写 DDC，不启停物理输出，也不修改主屏刷新率。它使用 KDE 桌面门户提供的虚拟显示器和 PipeWire，经过本机 Unix 套接字将 1920 × 1080 画面送到 Ruby，存在缩放、传输延迟和额外资源开销。Ruby 需要保持登录，原有应用继续运行。双方按系统账号验证连接，仅接受单个虚拟屏幕，不传键鼠、音频，不监听网络端口。Ruby 及其会话中的程序可以看到扩展画面，请勿放入敏感内容。

借屏额外依赖 python-dbus、python-gobject、xdg-desktop-portal-kde、PipeWire、gstreamer、gst-plugin-pipewire、gst-plugins-base 和 gst-plugins-bad。若提示门户缺少 ScreenCast 接口，检查当前用户的桌面门户是否在 KDE 环境启动。用 `journalctl --user -u seat-panel-loan.service` 查看本席位的日志。

### Steam 游戏共享

「管理 → Steam 游戏共享」使用本机现有的双席位共享引擎。依赖 `/etc/steam-seat-library.json`、`/usr/local/libexec/steam-seat-library.py`、acl 和 systemd 的共享服务，面板安装脚本不会部署或更改它们。没有安装共享工具时，其他面板功能仍可使用。

- 两边都可以按游戏名或 AppID 查看登记、源清单、待更新和权限状态。共享源就绪不代表 Ruby 已安装或拥有游戏许可。
- Robin 可以对已登记且归本人所有的单个安装清单恢复 Ruby 只读访问。确认扫描后运行现有 `steam-seat-auto-share.service`，对所有符合条件的新游戏执行原有存档隔离检查。Ruby 使用 Steam 时禁用扫描。
- Ruby 可在本席位同步或通过 `/usr/local/bin/steam` 启动，保持原有网络隔离。面板不强退客户端、不重建主动卸载的游戏、不复制个人存档。启动请求后点击「重新检查」确认进程状态。

### 蓝牙耳机

「常用」和「全部」显示 USB 蓝牙适配器下已配对的耳机。通过 BlueZ 读取连接状态和 Battery1 电量，未连接也保留设备行。面板按适配器所属席位分组，不自动连接、不更改音频路由，也不单独迁移配对记录。

### 无线电量

电量直接显示在设备行右侧。面板启动时查询一次，打开期间每 10 分钟更新，也可点击刷新图标。关闭面板后停止定时查询。自动查询只使用当前账号的 HID 权限，不弹出认证窗口。如需读取受限接收器，可在设备详情选择「授权查电量」，通过 Polkit 对所有支持的设备查询一次。常规刷新只读系统电源信息和缓存。辅助程序不接收任意 HID 命令，不更改设备权限、驱动、配对或席位。使用厂商工具配置设备时请避开查询，以免争用同一报告通道。

普通查询结果保存在面板内存中，授权查询后两席位共享本机只读快照 `/run/seat-panel-battery.json`。面板优先展示系统电量，再按端口、USB ID 和设备编号匹配快照。详情显示查询时间，快照 15 分钟后过期。参照 [Wireless Device Battery Monitor](https://github.com/krisgfx9/Wireless-Device-Battery-Monitor) 的显示方式，设备仍在线但暂时无读数时，面板用灰色「上次」保留最近看到的电量最多 15 分钟。断开或更换设备即清除。休眠、离线或固件不支持时可能无回复，可在设备活动时重新查询。

| 设备 | USB ID | 本机验证 |
|---|---|---|
| 北通 BTP-KP40A XINPUT | 20bc:5127 | 已读到百分比 |
| Razer Basilisk V3 Pro | 1532:00ab | 已读到百分比 |
| 8BitDo UM 2 XInput | 2dc8:310b | 已接入查询，本机未返回有效值 |
| ATK / VXE NK | 373b:1216 | 已接入查询，本机未返回有效值 |
| Telink Wireless Gaming Keyboard | 320f:5088 | 已接入查询，本机未返回有效值 |
| BY 2.4G 接收器 | 3554:fa09 | 已接入查询，本机未返回有效值 |

协议依据来自 [Octans 的 KP40A 与 Ultimate 2 实现](https://github.com/s0ng1v/Octans/blob/b8bcede/engine/family_request.c)、[Battery 的 razer、atk_bitmouse、atk_keyboard、aula 和 eightbitdo 驱动](https://github.com/ahizechi/Battery/tree/fc95f7d/src/drivers)及 [Ultimate 2 协议文档](https://github.com/MiguelSanzBr/8bitdo-ultimate2-linux/blob/main/docs/PROTOCOL.md)。K20 GT（3837:60c6）不在查询范围，它是带屏桌面音箱。

### 切换范围

| 设备 | 操作和限制 |
|---|---|
| 键鼠、无线接收器、北通及其他 USB 外设 | 按物理 USB 设备切换。复合设备的多个接口及同一接收器上的外设一起移动 |
| USB Hub | 提交前列出当前下游设备。确认会同时移动这些外设，可能包含另一席位的输入设备 |
| 八位堂 | 同品牌接收器统一分配，继续使用原有服务。直接切换八位堂只需一次确认。Ruby 也可用桌面快捷方式 |
| 音频、蓝牙、网卡、存储 | 调整 logind 归属。系统服务、音频策略、配对、网络连接、挂载和已打开的文件不自动迁移 |
| 显示器 | 拖动可查看输出和显卡归属。logind 按 DRM 显卡分配，面板不移动整张显卡或中断桌面会话 |

通用 USB 切换使用系统认证。切换前请暂停游戏和正在使用的外设。确认后进入试用，**在发起切换的桌面上点击「保留」**。如果操作不便，等待约 25 秒就会尝试恢复原来的规则。手动「撤回」或关闭确认框也会请求恢复。应保留另一种输入方式，以防硬件重新绑定失败。点击「保留」后记住该端口和设备 ID 的最后一次分配，重启、原端口重插或重装控制台后仍生效。不同设备共用同一端口时分别保存。换端口后使用新端口的规则。直接切换八位堂时，服务成功后立即保存。

## 本机配置

| 项目 | 设置 |
|---|---|
| 默认席位 | `seat0`，系统账号 `robin` |
| 第二席位 | `seat1`，系统账号 `Ruby`，区分大小写 |
| VGN V98 Pro | 8-5.2，320f:5088，默认 Ruby |
| K75 V2 | 8-5.4，3554:fa09，默认 Robin |
| 八位堂 USB | 厂商 ID `2dc8`，含待机与 XInput |
| Switch Pro 兼容模式 | 仅原接收器端口 `pci-0000:1a:00.4-usb-0:2.2` 上的 `057e:2009` |
| 北通 | 可单独拖动，待机与 XInput 共用同一端口规则 |

这是针对上述主机的配置。其他机器安装前须检查账号、席位、USB 端口与既有 udev 规则。尤其注意该端口上的同 ID Switch Pro 设备也会随之切换。

## 运行与安装

依赖 Python 3、PyQt6、Qt Quick、Kirigami 6、KDE 桌面控件样式（Arch 包名为 `python-psutil python-evdev python-pyqt6 qt6-declarative kirigami qqc2-desktop-style breeze-icons`）、systemd、udev、Polkit、util-linux、desktop-file-utils、xdg-user-dirs、kdialog 和 libnotify。图形会话需要可用的 Polkit 认证代理。

先以桌面用户运行检查和预览。

```sh
python3 -m unittest -v
python3 panel.py
```

确认本机配置后安装。安装器会覆盖同名配置，安装桌面入口、受限服务和授权规则，重新加载 udev 并刷新八位堂 USB 父设备。已有显示器分配和北通驱动不在安装范围内。

```sh
sudo ./install.sh
seat-panel
```

## 权限与排查

面板以普通用户运行。通用 USB 操作通过 pkexec 启动 root 所有的 `/usr/local/libexec/seat-panel-usb`。它核对端口、设备 ID、设备编号及 Hub 成员，在 `/run/udev/rules.d/` 写入按端口和 ID 匹配的临时规则，并重新探测选中范围的 usbhid、xpad 接口。保留时写入 `/etc/udev/rules.d/72-zz-seat-panel-*.rules`，优先于键盘默认值，随后移除试用规则。不会重置整个 USB 控制器。规则不是安全隔离边界，原有系统组权限和独立服务的访问策略仍然有效。

八位堂直接切换调用 `8bitdo-seat@ruby.service` 或 `8bitdo-seat@robin.service`。附带的 Polkit 规则只给 seat1 上本地活跃的 Ruby 会话免认证启动这两个服务的权限。其他会话遵循系统策略。服务串行执行，使用 `/etc/udev/seat-panel-8bitdo-ruby` 记录当前选择。

- `loginctl seat-status seat0` 和 `loginctl seat-status seat1` 查看会话和设备树。
- `udevadm info -q property -n /dev/input/js1` 查看实际节点归属，节点编号以面板详情为准。
- `journalctl -b -u '8bitdo-seat@*.service'` 查看切换记录。

本仓库只包含控制台及切换所需文件，不包含手柄固件、xpad 驱动、会话日志或临时诊断模块。
