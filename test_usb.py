"""Simulate USB device trees. No live hardware, udev actions, or privileges required."""
import contextlib
import io
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

import usb_move as usb


class UsbTransactions(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        base = Path(tmp.name)
        self.enterContext(patch.multiple(usb, USB=base / 'devices', RULES=base / 'rules',
                                         FLAG=base / 'flag', RUNTIME=base / 'run'))
        usb.USB.mkdir()
        usb.RULES.mkdir()
        self.hub = self.add('3-2', '1a40:0201', '09')
        self.mouse = self.add('3-2.1', '1532:00ab')
        self.pad = self.add('3-2.6', '20bc:5127')
        self.other = self.add('3-20.1', 'ffff:2222')
        self.command = self.enterContext(patch.object(usb, 'command'))
        self.apply = self.enterContext(patch.object(usb, 'apply'))
        self.enterContext(contextlib.redirect_stdout(io.StringIO()))

    def add(self, port, code, kind='00'):
        p = usb.USB / port
        p.mkdir()
        for name,value in [('idVendor',code[:4]),('idProduct',code[5:]),
                           ('bDeviceClass',kind),('devnum','42')]:
            (p/name).write_text(value)
        return p

    def handoff(self, dev, response=b'keep\n', target='1'):
        sig = usb.signature(usb.inventory(dev.name))
        with patch.object(usb.select,'select',return_value=([0] if response is not None else [],[],[])), \
             patch.object(usb.os,'read',return_value=response):
            return usb.transaction(dev.name,usb.identity(dev),'42',target,sig)

    def test_only_selected(self):
        self.assertEqual(self.handoff(self.mouse),0)
        files=list(usb.RULES.iterdir())
        self.assertEqual(len(files),1)
        self.assertIn('seat1',files[0].read_text())
        self.assertNotIn('5127',files[0].read_text())
        self.assertEqual(self.apply.call_args.args[0],usb.inventory(self.mouse.name))
        self.assertEqual(self.handoff(self.mouse,target='0'),0)
        self.assertIn('seat0',files[0].read_text())

    def test_deadline_and_cancel_restore_previous_rules(self):
        self.handoff(self.pad)
        rule=next(usb.RULES.iterdir())
        original=rule.read_bytes()
        self.assertIn(b'20dd|20bc',original)
        for response in (None,b'undo\n',b''):
            self.assertEqual(self.handoff(self.pad,response,'0'),3)
            self.assertEqual(original,rule.read_bytes())

    def test_failed_probe_rolls_back(self):
        self.apply.side_effect=[RuntimeError('test'),None]
        with self.assertRaises(RuntimeError):
            self.handoff(self.mouse)
        self.assertEqual(self.apply.call_count,2)
        self.assertFalse(list(usb.RULES.iterdir()))

    def test_hub_scope_and_rule_syntax(self):
        self.add('3-2.2','2dc8:3109')
        self.handoff(self.hub)
        self.assertTrue(usb.FLAG.exists())
        files=list(usb.RULES.iterdir())
        self.assertEqual(len(files),3)
        self.assertFalse(any('3-20' in p.name for p in files))
        subprocess.run(['udevadm','verify',*files],check=True,capture_output=True)

    def test_trial_does_not_replace_saved_rule_until_confirmed(self):
        self.handoff(self.mouse)
        saved, = usb.RULES.iterdir()
        def inspect(devices, target):
            trial, = (usb.RUNTIME / 'udev/rules.d').glob('*.rules')
            self.assertGreater(trial.name, saved.name)
            self.assertIn('seat0', trial.read_text())
            self.assertIn('seat1', saved.read_text())
        self.apply.side_effect = inspect
        self.handoff(self.mouse, target='0')
        self.assertIn('seat0', saved.read_text())
        self.assertFalse(list(usb.RUNTIME.rglob('*.rules')))

    def test_reuse_port_and_receiver_mode(self):
        self.handoff(self.pad)
        (self.pad/'idVendor').write_text('20dd')
        self.handoff(self.pad, target='0')
        saved, = usb.RULES.iterdir()
        self.assertIn('seat0', saved.read_text())
        (self.pad/'idVendor').write_text('abcd')
        self.handoff(self.pad)
        self.assertEqual(len(list(usb.RULES.iterdir())), 2)
        self.assertIn('seat0', saved.read_text())

    def test_save_failure_restores_entire_hub(self):
        self.add('3-2.2', '2dc8:3109')
        self.handoff(self.hub)
        original = {p: p.read_bytes() for p in usb.RULES.iterdir()}
        self.command.side_effect = OSError('reload failed')
        with self.assertRaises(OSError):
            self.handoff(self.hub, target='0')
        self.assertEqual(original, {p: p.read_bytes() for p in usb.RULES.iterdir()})
        self.assertTrue(usb.FLAG.exists())
        self.assertFalse([p for p in usb.RUNTIME.rglob('*') if p.is_file()])

    def test_keyboard_defaults_and_precedence(self):
        defaults = Path(__file__).with_name('72-z-seat-panel-keyboards.rules')
        for port, code, target in [('8-5.2', '320f:5088', '1'), ('8-5.4', '3554:fa09', '0')]:
            self.assertIn(usb.rule(port, code, target), defaults.read_text())
            self.handoff(self.add(port, code), target=str(1-int(target)))
            saved, = usb.RULES.glob(f'*{port}-*.rules')
            self.assertGreater(saved.name, defaults.name)
            self.assertIn(usb.rule(port, code, str(1-int(target))), saved.read_text())

    def test_hotplug_and_invalid_target(self):
        old=usb.signature(usb.inventory('3-2'))
        self.add('3-2.4','1234:5678')
        with self.assertRaises(RuntimeError):
            usb.transaction('3-2','1a40:0201','42','1',old)
        for invalid in ('*','3-2/..','../usb','3-2:1.0','3-2\n'):
            with self.assertRaises(ValueError):
                usb.inventory(invalid)
        with self.assertRaises(ValueError):
            self.handoff(self.mouse,target='2')
        self.apply.assert_not_called()


if __name__ == '__main__':
    unittest.main()
