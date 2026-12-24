import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock

from devices import batteries, polling
from panel import Backend, ecodes


class Metrics(unittest.TestCase):
    def test_battery(self):
        with TemporaryDirectory() as root:
            hub = Path(root)
            device = hub/'child'
            supply = device/'power_supply'/'pad'
            supply.mkdir(parents=True)
            (hub/'battery').symlink_to(supply)
            (supply/'type').write_text('Battery')
            (supply/'capacity').write_text('0')
            (supply/'status').write_text('Charging')
            self.assertEqual(batteries([hub, device], hub), {device: ['0% 充电中']})
            (supply/'present').write_text('0')
            self.assertFalse(batteries([hub, device], hub))

    def test_rates(self):
        with TemporaryDirectory() as root:
            dev = Path(root)
            for i, interval in enumerate(['1ms', '125us', '1us', '0ms']):
                ep = dev/(dev.name+':1.0')/f'ep_{i}'
                ep.mkdir(parents=True)
                (ep/'type').write_text('Interrupt')
                (ep/'direction').write_text('out' if i == 2 else 'in')
                (ep/'interval').write_text(interval)
            self.assertEqual(polling(dev), ['8000 Hz', '1000 Hz'])

    def test_frames(self):
        backend = Mock(meter=None)
        backend.cancelMeter.side_effect = lambda: backend.meter.close()
        meter = backend.meter = Mock()
        backend.frames = 0
        meter.read.return_value = [Mock(type=ecodes.EV_REL), Mock(type=0, code=0)]
        Backend.countFrames(backend)
        self.assertEqual(backend.frames, 1)
        meter.read.side_effect = OSError()
        Backend.countFrames(backend)
        meter.close.assert_called_once()
