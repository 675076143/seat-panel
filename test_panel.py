import os
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
os.environ.setdefault('QT_QUICK_BACKEND', 'software')

import unittest
from unittest.mock import patch

from PyQt6.QtCore import QObject, QPointF, Qt
from PyQt6.QtQuick import QQuickWindow
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication

from devices import is_um2
from panel import Backend, load_ui


def inventory(owner=0):
    return dict(owner=owner, sessions=['robin / Wayland', '登录界面'], rows=[
        dict(key='um', name='八位堂', detail='USB 3-2.2', kind='pad', status='已识别',
             seat=f'seat{owner}', active=True, count='12', number='4', more='XInput', um=True),
        dict(key='bt', name='北通', detail='USB 3-2.6', kind='pad', status='已识别',
             seat='seat0', active=True, count='15', number='5', more='XInput', um=False),
    ])


def visual(item, name):
    if item.objectName() == name:
        return item
    for child in item.childItems():
        found = visual(child, name)
        if found is not None:
            return found


class TestPanel(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_device_scope(self):
        port = 'pci-0000:1a:00.4-usb-0:2.2'
        for pid in ('2dc8:3109', '2dc8:310b', '057e:2009'):
            self.assertTrue(is_um2(pid, port))
        for pid in ('20dd:5127', '20bc:5127', '045e:0800'):
            self.assertFalse(is_um2(pid, port))
        self.assertFalse(is_um2('057e:2009', 'other'))

    def setUp(self):
        with patch('panel.scan', return_value=inventory()):
            self.backend = Backend()
            self.backend.stop()
            self.app.processEvents()
        self.engine = load_ui(self.backend)
        self.window = self.engine.rootObjects()[0]
        self.assertIsInstance(self.window, QQuickWindow)
        self.window.resize(1100, 750)
        QTest.qWait(120)

    def tearDown(self):
        self.window.close()
        self.engine.deleteLater()
        self.app.processEvents()

    def point(self, name):
        item = visual(self.window.contentItem(), name)
        self.assertIsNotNone(item, name)
        return item.mapToScene(QPointF(item.width()/2, item.height()/2)).toPoint()

    def drag(self, source, target):
        start, end = self.point(source), self.point(target)
        QTest.mousePress(self.window, Qt.MouseButton.LeftButton, pos=start)
        for i in range(1, 9):
            QTest.mouseMove(self.window, start + (end-start)*(i/8), 12)
        QTest.mouseRelease(self.window, Qt.MouseButton.LeftButton, pos=end)
        QTest.qWait(100)

    def test_drag_both_directions(self):
        dialog = self.window.findChild(QObject, 'confirm')
        with patch('panel.QProcess') as proc:
            for owner in (0, 1):
                self.backend.update_data(inventory(owner))
                QTest.qWait(100)
                self.drag('device-um', 'seat'+str(1-owner))
                self.assertTrue(dialog.property('visible'))
                self.assertEqual(dialog.property('targetSeat'), 1-owner)
                dialog.reject()
                QTest.qWait(200)
                proc.assert_not_called()

    def test_narrow_drag_and_escape(self):
        self.window.resize(420, 700)
        QTest.qWait(120)
        self.drag('device-um', 'banner')
        dialog = self.window.findChild(QObject, 'confirm')
        self.assertTrue(dialog.property('visible'))
        dialog.reject()
        QTest.qWait(220)
        QTest.mousePress(self.window, Qt.MouseButton.LeftButton, pos=self.point('device-um'))
        pos = self.point('banner')
        QTest.mouseMove(self.window, pos, 20)
        self.assertTrue(self.window.property('dragging'))
        QTest.keyClick(self.window, Qt.Key.Key_Escape)
        QTest.mouseRelease(self.window, Qt.MouseButton.LeftButton, pos=pos)
        self.assertFalse(self.window.property('dragging'))
        self.assertFalse(dialog.property('visible'))

    def test_polling_does_not_replace_rows(self):
        self.backend.update_data(inventory())
        snap = inventory()
        snap['rows'][0]['count'] = '100'
        self.backend.update_data(snap)
        QTest.qWait(60)
        item = visual(self.window.contentItem(), 'device-um')
        self.assertEqual(len(self.backend.history), 1)
        snap = inventory()
        snap['rows'][0]['count'] = '120'
        self.backend.update_data(snap)
        self.assertIs(item, visual(self.window.contentItem(), 'device-um'))
        self.assertIn('USB 请求', self.backend.details('um'))

    def test_no_transfer(self):
        dialog = self.window.findChild(QObject, 'confirm')
        self.drag('device-bt', 'seat1')
        self.assertFalse(dialog.property('visible'))
        self.drag('device-um', 'seat0')
        self.assertFalse(dialog.property('visible'))

    def test_confirmation_and_stale_owner(self):
        with patch('panel.FLAG') as flag, patch('panel.QProcess') as process:
            flag.exists.return_value = True
            with patch.object(self.backend, 'refresh'):
                self.backend.transfer(1)
            process.assert_not_called()
            flag.exists.return_value = False
            QTest.mouseClick(self.window, Qt.MouseButton.LeftButton, pos=self.point('transfer'))
            QTest.qWait(100)
            dialog = self.window.findChild(QObject, 'confirm')
            self.assertTrue(dialog.property('visible'))
            process.assert_not_called()
            dialog.accept()
            process.return_value.start.assert_called_once_with(
                '/usr/bin/systemctl', ['start','8bitdo-seat@ruby.service'])
            self.backend.job = None

    def test_filter_and_detail(self):
        bar = visual(self.window.contentItem(), 'filters')
        for index in (1, 2, 3, 0):
            bar.setProperty('currentIndex', index)
            QTest.qWait(50)
            self.assertEqual(visual(self.window.contentItem(), 'device-um') is None, index==2)
        QTest.mouseClick(self.window, Qt.MouseButton.LeftButton, pos=self.point('device-um'))
        QTest.qWait(100)
        self.assertTrue(self.window.findChild(QObject,'details').property('visible'))


if __name__ == '__main__':
    unittest.main()
