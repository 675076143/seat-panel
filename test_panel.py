import os
os.environ['QT_QPA_PLATFORM']='offscreen'
import unittest
from unittest.mock import patch
from PyQt6.QtCore import QTimer
from PyQt6.QtWidgets import QApplication, QMessageBox
from devices import is_um2
from panel import Panel, STYLE, ROOT, QIcon


class TestPanel(unittest.TestCase):
    def test_device_scope(self):
        port='pci-0000:1a:00.4-usb-0:2.2'
        for pid in ('2dc8:3109','2dc8:310b','057e:2009'):
            self.assertTrue(is_um2(pid,port))
        for pid in ('20dd:5127','20bc:5127','045e:0800'):
            self.assertFalse(is_um2(pid,port))
        self.assertFalse(is_um2('057e:2009','other'))

    def test_local_inventory(self):
        app=QApplication.instance() or QApplication([])
        app.setWindowIcon(QIcon(str(ROOT/'seat-panel.svg')))
        app.setStyle('Fusion')
        app.setStyleSheet(STYLE)
        panel=Panel()
        panel.show()
        panel.worker.wait()
        app.processEvents()
        self.assertIsNotNone(panel.snapshot)
        self.assertTrue(panel.old)
        panel.timer.stop()
        panel.refresh()
        panel.worker.wait()
        app.processEvents()
        self.assertEqual(len(panel.history),1)
        if os.getenv('SEAT_PREVIEW'):
            panel.grab().save(os.environ['SEAT_PREVIEW'])
        for i in (1,2,3,0):
            panel.select(i)
            app.processEvents()
            self.assertTrue(all(c[0].widget() for c in panel.cards))
        with patch('panel.QProcess') as proc:
            QTimer.singleShot(20,lambda: QApplication.activeModalWidget().reject())
            panel.switch.click()
            proc.assert_not_called()
        panel.close()


if __name__=='__main__':
    unittest.main()
