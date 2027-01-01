#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
[[ $EUID == 0 ]] || { echo "请使用 sudo ./install.sh" >&2; exit 1; }
for user in robin Ruby; do
    id "$user" >/dev/null
    test -d "$(runuser -u "$user" -- xdg-user-dir DESKTOP)"
done
/usr/bin/python3 -I -c 'from PyQt6 import QtWidgets, QtQml, QtQuick, QtQuickControls2, QtDBus; import psutil'
test -r /usr/lib/qt6/qml/org/kde/kirigami/qmldir || { echo "请安装 kirigami" >&2; exit 1; }
desktop-file-validate switch/8bitdo-seat.desktop
udevadm verify 72-z-8bitdo-seat.rules 72-z-seat-panel-keyboards.rules
desktop-file-validate seat-panel.desktop
install -d /usr/local/bin /usr/local/libexec
install -m 755 switch/8bitdo-seat /usr/local/libexec/
install -m 755 battery.py /usr/local/libexec/seat-panel-battery
install -m 755 usb_move.py /usr/local/libexec/seat-panel-usb
install -m 755 switch/8bitdo-switch /usr/local/bin/
install -m 644 switch/8bitdo-seat@.service /etc/systemd/system/
install -m 644 switch/48-8bitdo-seat.rules /etc/polkit-1/rules.d/
systemctl daemon-reload
install -d /usr/local/lib/seat-panel /usr/local/share/applications /usr/local/share/icons/hicolor/scalable/apps
install -m 644 panel.py devices.py events.py performance.py steam_panel.py SteamDialog.qml management.py loan.py ManageDialog.qml Main.qml Glyph.qml seat-panel.svg /usr/local/lib/seat-panel/
install -m 755 seat-panel /usr/local/bin/seat-panel
install -m 644 seat-panel.svg /usr/local/share/icons/hicolor/scalable/apps/
install -m 644 seat-panel.desktop /usr/local/share/applications/
install -m 644 72-z-8bitdo-seat.rules 72-z-seat-panel-keyboards.rules /etc/udev/rules.d/
udevadm control --reload
udevadm trigger --action=change --subsystem-match=usb --attr-match=idVendor=2dc8 --settle
for user in robin Ruby; do
    desktop=$(runuser -u "$user" -- xdg-user-dir DESKTOP)
    test -d "$desktop"
    runuser -u "$user" -- tee "$desktop/seat-panel.desktop" < seat-panel.desktop >/dev/null
    runuser -u "$user" -- chmod 755 "$desktop/seat-panel.desktop"
done
ruby_home=$(getent passwd Ruby | cut -d: -f6)
apps="$ruby_home/.local/share/applications"
runuser -u Ruby -- mkdir -p "$apps"
for dest in "$apps" "$(runuser -u Ruby -- xdg-user-dir DESKTOP)"; do
    runuser -u Ruby -- tee "$dest/8bitdo-seat.desktop" < switch/8bitdo-seat.desktop >/dev/null
    runuser -u Ruby -- chmod 755 "$dest/8bitdo-seat.desktop"
done
update-desktop-database /usr/local/share/applications
