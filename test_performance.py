from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from performance import gpu_rows


class TestPerformance(unittest.TestCase):
    def test_gpu_state(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            dev = root/'card1/device'
            (dev/'power').mkdir(parents=True)
            (dev/'device').write_text('0x744c')
            state = dev/'power/runtime_status'
            state.write_text('suspended')
            (dev/'gpu_busy_percent').write_text('37')
            self.assertEqual(gpu_rows(root)[0]['detail'], '休眠')
            state.write_text('active')
            self.assertEqual(gpu_rows(root)[0]['value'], 37)
            (dev/'gpu_busy_percent').write_text('unknown')
            self.assertEqual(gpu_rows(root)[0]['value'], -1)
