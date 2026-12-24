#!/usr/bin/python3 -I
"""One-shot Linux HID battery queries. Protocol references in README.md."""
from concurrent.futures import ThreadPoolExecutor
import fcntl
import json
import os
from functools import reduce
from operator import xor
from pathlib import Path
import select
import time
import tempfile


def exchange(fd, packet, accept, timeout=1.5):
    if os.write(fd, packet) != len(packet):
        return None
    end = time.monotonic() + timeout
    while (left := end - time.monotonic()) > 0 and select.select([fd], [], [], left)[0]:
        data = os.read(fd, 128)
        if accept(data):
            return data


def razer(fd):
    def feature(cmd):
        # Linux HIDIOCSFEATURE / HIDIOCGFEATURE, report zero + 90 bytes.
        buf = bytearray(91)
        buf[2] = 0x1f
        buf[6:9] = bytes([2, 7, cmd])
        buf[89] = 2 ^ 7 ^ cmd
        fcntl.ioctl(fd, 0xc05b4806, buf)
        time.sleep(.025)
        reply = bytearray(91)
        if fcntl.ioctl(fd, 0xc05b4807, reply) != 91:
            return
        if reply[1] == 2 and reply[2:9] == buf[2:9] and reduce(xor, reply[3:90]) == 0:
            return reply[10]
    level = feature(0x80)
    if level is not None:
        return round(level * 100 / 255), feature(0x84) == 1


def nk(fd):
    def query(cmd):
        packet = bytearray(64)
        packet[:8] = bytes([8, 0, 0x72, 2, 0, 1, cmd, 1])
        packet[1] = sum(packet[2:]) & 255
        data = exchange(fd, packet, lambda d: len(d) >= 8 and d[:2] == b'\x08r'
                        and d[2] != 255 and d[5] == cmd)
        if data:
            return data[7]
    level = query(7)
    if level is not None and 1 <= level <= 100:
        return level, query(15) == 1


def keyboard(fd):
    prefix = bytes.fromhex('04 01 00 1a')
    data = exchange(fd, prefix.ljust(64, b'\0'), lambda d: len(d) >= 10 and
                    d.startswith(prefix) and not any(d[5:7]) and d[8] <= 100 and d[9] <= 2, 2.5)
    if data:
        return data[8], bool(data[9])


def by_keyboard(fd):
    def valid(d):
        return (len(d) == 20 and d[0] == 19 and d[1] & 127 == 74 and 1 <= d[5] <= 100
                and (sum(d[:19]) % 256 == d[19] or (d[19] == 0 and d[2:4] == b'\1\0')))
    for count in (0, 1):
        packet = bytearray(20)
        packet[:3] = bytes([19, 74, count])
        packet[-1] = sum(packet)
        data = exchange(fd, packet, valid)
        if data:
            return data[5], data[6] >> 4 == 1


def kp40a(fd):
    # Octans KP40A status report. KP30 shares its USB id but uses another format.
    prefix = bytes.fromhex('02 ad')
    data = exchange(fd, prefix.ljust(64, b'\x08'),
                    lambda d: len(d) == 64 and d.startswith(prefix))
    if data and data[4] in (8, 9):
        page = (0, 4, 6, 9, 12, 14, 2, 10, 15, 7, 1, 13, 5, 11, 8, 3)
        level = 16 * page[data[2] >> 4] + ((data[2] & 15) ^ 8)
        if 1 <= level <= 100:
            return level, data[4] == 9


def ultimate(fd):
    req = bytes.fromhex('81 04 21 01 00 00 06')
    header = bytes.fromhex('02 04 04 00 21 01')
    data = exchange(fd, req.ljust(64, b'\0'), lambda d: len(d) >= 19 and d.startswith(header))
    if data and 0 < (data[18] & 127) <= 100:
        return data[18] & 127, bool(data[18] & 128)


# VID:PID, interface, vendor collection or feature signature.
READERS = {
    '20bc:5127': ('01', '05ff0903a1018502', kp40a),
    '1532:00ab': ('00', '0600ff0902150025017508955ab1', razer),
    '373b:1216': ('02', '0605ff0901a1018508', nk),
    '320f:5088': ('01', '061cff0992a1018504', keyboard),
    '3554:fa09': ('01', '0602ff0902a1018513', by_keyboard),
    '2dc8:310b': ('02', '067aff0901a1018502', ultimate),
}


def sample(node):
    hid = (node/'device').resolve(strict=True)
    iface = hid.parent
    usb = iface.parent
    code = ':'.join((usb/k).read_text().strip() for k in ('idVendor', 'idProduct'))
    if code not in READERS:
        return
    number, signature, reader = READERS[code]
    if reader is kp40a and (usb/'product').read_text().strip() != 'BTP-KP40A XINPUT':
        return
    if (iface/'bInterfaceNumber').read_text().strip() != number:
        return
    if bytes.fromhex(signature) not in (hid/'report_descriptor').read_bytes():
        return
    if (usb/'power/runtime_status').read_text().strip() == 'suspended':
        return
    key = f"{usb.name}:{code}:{(usb/'devnum').read_text().strip()}"
    fd = os.open('/dev/'+node.name, os.O_RDWR | os.O_NONBLOCK | os.O_NOFOLLOW)
    try:
        if (node/'device').resolve(strict=True) != hid:
            return
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        value = reader(fd)
        return key, value
    finally:
        os.close(fd)


def safe_sample(node):
    try:
        return sample(node)
    except OSError:
        return None


def collect():
    with ThreadPoolExecutor(max_workers=6) as pool:
        return dict(filter(None, pool.map(safe_sample, Path('/sys/class/hidraw').glob('hidraw[0-9]*'))))


if __name__ == '__main__':
    values = collect()
    if os.geteuid() == 0:
        with tempfile.NamedTemporaryFile(dir='/run', delete=False, mode='w') as f:
            json.dump(values, f)
            os.fchmod(f.fileno(), 0o644)
        os.replace(f.name, '/run/seat-panel-battery.json')
    print(sum(v is not None for v in values.values()))
