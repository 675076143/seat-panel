#!/usr/bin/python3 -I
"""One authenticated USB seat transaction. Never accepts arbitrary rules or paths."""
import fcntl
import os
from pathlib import Path
import re
import select
import subprocess
import sys
import tempfile

USB = Path('/sys/bus/usb/devices')
RULES = Path('/run/udev/rules.d')
FLAG = Path('/run/8bitdo-ruby')
PORT = r'[0-9]+-[0-9]+(?:[.][0-9]+)*'
LOCK = '/run/8bitdo-seat.lock'


def check(value, pattern):
    if not re.fullmatch(pattern, value):
        raise ValueError('设备信息不匹配')
    return value


def read(path):
    return path.read_text().strip()


def identity(path):
    return ':'.join(check(read(path / name), r'[a-f0-9]{4}') for name in ('idVendor', 'idProduct'))


def is_eight(path, code):
    return code.startswith('2dc8:') or (code == '057e:2009' and path.name.endswith('-2.2')
                                       and path.resolve().parents[2].name == '0000:1a:00.4')


def rule(port, code, target, hub=False):
    check(port, PORT)
    check(target, '[01]')
    vid, pid = check(code, '[a-f0-9]{4}:[a-f0-9]{4}').split(':')
    if code in ('20dd:5127', '20bc:5127'):
        vid = '20dd|20bc'  # The same Beitong receiver in idle and XInput modes.
    assignment = f'ENV{{ID_SEAT}}="seat{target}"'
    parent = (
        f'ACTION!="remove", SUBSYSTEM=="usb", ENV{{DEVTYPE}}=="usb_device", KERNEL=="{port}", '
        f'ATTR{{idVendor}}=="{vid}", ATTR{{idProduct}}=="{pid}", TAG+="seat", {assignment}\n'
    )
    if hub:
        return parent
    return parent + (
        f'ACTION!="remove", KERNELS=="{port}", ATTRS{{idVendor}}=="{vid}", '
        f'ATTRS{{idProduct}}=="{pid}", {assignment}\n'
    )


def inventory(port):
    root = USB / check(port, PORT)
    paths = [root]
    if read(root / 'bDeviceClass') == '09':
        paths += sorted(p for p in USB.glob(port + '.*') if re.fullmatch(PORT, p.name))
    return [(p, identity(p), read(p/'devnum')) for p in paths]


def command(*args):
    return subprocess.run(['/usr/bin/udevadm', *args], check=True, timeout=12,
                          text=True, stdout=subprocess.PIPE).stdout


def write_file(path, content):
    if content is None:
        path.unlink(missing_ok=True)
        return
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as tmp:
        tmp.write(content)
        os.fchmod(tmp.fileno(), 0o644)
    os.replace(tmp.name, path)


def same(device):
    path, code, number = device
    try:
        return read(path/'devnum') == number and identity(path) == code
    except FileNotFoundError:
        return False


def apply(devices, target=None):
    command('control', '--reload')
    for device in devices:
        p, code, number = device
        if not same(device):
            if target is not None:
                raise RuntimeError('设备已经重连，请重新选择')
            continue
        command('trigger', '--action=change', '--settle', str(p.resolve()))
        # Only the selected leaf's input drivers are reprobed. Never reset a hub,
        # storage controller, network adapter, display or USB audio interface.
        for iface in sorted(p.glob(p.name + ':*')):
            driver = (iface/'driver').resolve()
            if driver.name not in ('usbhid', 'xpad') or not same(device):
                continue
            (driver/'unbind').write_text(iface.name)
            try:
                (driver/'bind').write_text(iface.name)
            except OSError:
                if not (iface/'driver').exists():
                    Path('/sys/bus/usb/drivers_probe').write_text(iface.name)
        if read(p/'bDeviceClass') != '09':
            command('trigger', '--action=change', '--settle', '--parent-match=' + str(p.resolve()))
        if target is not None:
            nodes = [p, *p.glob(p.name + ':*/**/input/input*/event*')]
            for node in nodes:
                data = command('info', '-q', 'property', str(node)).splitlines()
                if 'ID_SEAT=seat' + target not in data:
                    raise RuntimeError('未能确认设备归属，已请求回退')


def changes(devices, target):
    edits = {}
    for p, code, number in devices:
        if is_eight(p, code):
            edits[FLAG] = b'' if target == '1' else None
        else:
            path = RULES / f'72-zz-seat-panel-{p.name}.rules'
            edits[path] = rule(p.name, code, target, read(p/'bDeviceClass') == '09').encode()
    return edits


def transaction(port, code, number, target, members):
    check(target, '[01]')
    devices = inventory(port)
    if devices[0][1:] != (code, number) or members != signature(devices):
        raise RuntimeError('设备列表已变化，请刷新后重试')
    if is_eight(*devices[0][:2]):
        raise ValueError('八位堂使用专用服务')
    if any(is_eight(p, c) for p, c, _ in devices):
        # The existing 8BitDo policy is global. Account for other receivers too.
        for p in USB.iterdir():
            if re.fullmatch(PORT, p.name) and not any(p == d[0] for d in devices):
                c = identity(p)
                if is_eight(p, c):
                    devices.append((p, c, read(p/'devnum')))
    RULES.mkdir(parents=True, exist_ok=True)
    edits = changes(devices, target)
    before = {path: path.read_bytes() if path.exists() else None for path in edits}
    keep = False
    try:
        for path, content in edits.items():
            write_file(path, content)
        apply(devices, target)
        print('READY', flush=True)
        if select.select([sys.stdin], [], [], 25)[0]:
            keep = os.read(0, 8) == b'keep\n'
    finally:
        if not keep:
            for path, content in before.items():
                write_file(path, content)
            apply(devices)
    return 0 if keep else 3


def signature(devices):
    return ','.join(sorted(f'{p.name}:{code}:{n}' for p, code, n in devices))


if __name__ == '__main__':
    with open(LOCK, 'a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        sys.exit(transaction(*sys.argv[1:]))
