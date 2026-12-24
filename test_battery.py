import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import battery
from devices import vendor_levels


class BatteryTest(unittest.TestCase):
    def reply(self, reader, *frames):
        def receive(fd, packet, accept, *args):
            return next((d for d in frames if accept(d)), None)
        with patch.object(battery, 'exchange', receive):
            return reader(3)

    def test_receivers(self):
        self.assertEqual(self.reply(battery.kp40a, bytes.fromhex('02 ad a8 08 08').ljust(64, b'\0')), (16, False))
        self.assertEqual(self.reply(battery.nk, bytes.fromhex('08 72 00 01 00 07 01 38'),
                                    bytes.fromhex('08 72 00 01 00 0f 01 01')), (56, True))
        self.assertEqual(self.reply(battery.keyboard, bytes.fromhex('04 01 00 1a 00 00 00 00 5d 00')), (93, False))
        frame = bytearray(20)
        frame[:7] = bytes.fromhex('13 ca 01 00 00 20 01')
        frame[-1] = sum(frame) % 256
        self.assertEqual(self.reply(battery.by_keyboard, frame), (32, False))
        frame[-1] ^= 1
        self.assertIsNone(self.reply(battery.by_keyboard, frame))
        data = bytes.fromhex('02 04 04 00 21 01 06 00').ljust(18, b'\0') + b'\xb2'
        self.assertEqual(self.reply(battery.ultimate, data), (50, True))

    def test_reject_unrelated_and_invalid(self):
        for reader in (battery.kp40a, battery.nk, battery.keyboard, battery.by_keyboard, battery.ultimate):
            self.assertIsNone(self.reply(reader, b'', bytes(64), bytes([255])*64))
        self.assertIsNone(self.reply(battery.keyboard, bytes.fromhex('04 01 00 ff 00 00 00 00 00 00')))
        self.assertIsNone(self.reply(battery.nk, bytes.fromhex('08 72 ff 01 00 07 01 64')))
        self.assertIsNone(self.reply(battery.kp40a, bytes.fromhex('02 ad').ljust(64, b'\x08')))

    def test_razer(self):
        def feature(fd, op, data):
            if op == 0xc05b4806:
                self.command = data[8]
            else:
                data[1:11] = bytes([2,31,0,0,0,2,7,self.command,0,13])
                data[89] = 2 ^ 7 ^ self.command ^ 13
            return 91
        with patch.object(battery.fcntl, 'ioctl', feature):
            self.assertEqual(battery.razer(3), (5, False))

    def test_expiry(self):
        with TemporaryDirectory() as root:
            path = Path(root)/'levels'
            path.write_text('{"port:vid:pid:1": [16, false]}')
            self.assertEqual(vendor_levels(path)[0]['port:vid:pid:1'], [16, False])
            os.utime(path, (1, 1))
            self.assertEqual(vendor_levels(path), ({}, 0))


class HeadsetTest(unittest.TestCase):
    def test_headset(self):
        import json
        from devices import paired_headsets
        with TemporaryDirectory() as root:
            base = Path(root)
            (base/'hci0').symlink_to(base/'8-7'/'bluetooth'/'hci0')
            rows = [dict(key='8-7', seat='seat1', icon='radio')]
            props = dict(Name='Bose QC Ultra Headphones', Icon='audio-headset',
                         Adapter='/org/bluez/hci0', Paired=True, Connected=False)
            def scan():
                device = {'org.bluez.Device1': {k: dict(data=v) for k,v in props.items()},
                          'org.bluez.Battery1': {'Percentage': {'data': 0}}}
                with patch('devices.query', return_value=json.dumps({'data': [{'path': device}]})):
                    return paired_headsets(rows, base)
            self.assertFalse(scan()[0]['battery'])
            self.assertEqual(scan()[0]['seat'], 'seat1')
            props['Connected'] = True
            self.assertEqual(scan()[0]['battery'], '0%')
            props['Paired'] = False
            self.assertFalse(scan())
